"""Real-world ports for the newsroom: Facebook Page publisher, HTTP fetcher, default LLM."""
import asyncio
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import httpx

from app.platform.llm import default_llm as _default_llm
from app.platform.meta_graph import config as social_config
from app.core import brand
from app.core.database import get_database
from app.modules.social.distribution import graph_publisher, page_feed_post, send as ledger_send, youtube_short
from app.platform import youtube_upload as yt
from app.platform.meta_graph.publisher import Post, PublishError, sanitize

from . import captions, cards
from . import presentation as pr
from .pipeline import MAX_AHEAD, MIN_AHEAD

FETCH_TIMEOUT_S = 20.0  # fetching news sources (was borrowed from the Graph client's request timeout, same value)

log = logging.getLogger(__name__)


def default_llm():
    """The shared LLM client, or None when no key is configured (the pipeline then pauses its LLM stages)."""
    return _default_llm()


def make_fetcher(transport: Optional[httpx.AsyncBaseTransport] = None):
    """A `Fetcher` (url -> body text) for sources."""
    async def get(url: str) -> str:
        async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_S, transport=transport, follow_redirects=True,
                                     headers={"User-Agent": "AvasetuNewsroom/1.0"}) as c:
            r = await c.get(url)
            r.raise_for_status()
            return r.text
    return get


GOOGLE_DECODE_URL = "https://news.google.com/_/DotsSplashUi/data/batchexecute"
_BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"


def make_google_resolver(transport: Optional[httpx.AsyncBaseTransport] = None):
    """url -> the publisher's own article url behind a news.google.com link, or None. Google News feeds give only an encoded link; its
    article page carries a signature and timestamp that Google's own decoder accepts (the same call the site makes on a click)."""
    import json
    import re
    from urllib.parse import urlencode, urlsplit

    async def resolve(url: str) -> Optional[str]:
        gid = urlsplit(url).path.rstrip("/").split("/")[-1]
        if not gid:
            return None
        try:
            async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_S, transport=transport, follow_redirects=True,
                                         headers={"User-Agent": _BROWSER_UA}) as c:
                page = (await c.get(f"https://news.google.com/articles/{gid}")).text
                sg, ts = re.search(r'data-n-a-sg="([^"]+)"', page), re.search(r'data-n-a-ts="([^"]+)"', page)
                if not (sg and ts):
                    return None
                inner = ["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                                        "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts.group(1)), sg.group(1)]
                req = [[["Fbv4je", json.dumps(inner, separators=(",", ":")), None, "generic"]]]
                r = await c.post(GOOGLE_DECODE_URL, content=urlencode({"f.req": json.dumps(req, separators=(",", ":"))}),
                                 headers={"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"})
            m = re.search(r'\\"garturlres\\",\\"(https?://[^"\\]+)\\"', r.text)
            real = m.group(1) if m else None
            return real if real and (urlsplit(real).hostname or "") != "news.google.com" else None
        except Exception as e:
            log.info("newsroom: could not resolve a Google News link: %s", sanitize(e))
            return None
    return resolve


def uploads_dir() -> Path:
    return Path(os.environ.get("UPLOAD_DIRECTORY") or "uploads")


def render_cards(doc: dict, uploads: Optional[Path] = None) -> dict:
    """Render the social cards of an item (or the digest) to uploads/news/. Paths in the result are relative to the uploads folder."""
    return cards.render_doc(doc, uploads or uploads_dir())


async def wide_cards(store, limit: int = 20, uploads: Optional[Path] = None) -> int:
    """Draw the site's wide card for public items that have none yet (stories from before 2026-11-15), newest first, a few per
    cycle. The social cards are left exactly as they were posted. An item whose wide card cannot be drawn is marked (None) so it
    is not tried every cycle. Returns how many were drawn."""
    done = 0
    for doc in await store.public_without_wide(limit):
        rel = await asyncio.to_thread(cards.render_web, doc, uploads or uploads_dir())
        # "" and not None for one that could not be drawn: a value that exists, so the item is not listed again
        await store.set_card(doc["_id"], {**(doc.get("card") or {}), "web": rel or ""})
        done += bool(rel)
    return done


async def card_stage(doc: dict) -> dict:
    """The pipeline's optional `cards` stage: drawing is CPU work, so it runs off the event loop."""
    card = await asyncio.to_thread(render_cards, doc)
    try:  # warm the visual review (photoquality) for the queue's quality chip; never blocks or fails the stage
        from app.modules.photoquality.targets import news_target, warm
        warm(*news_target({**doc, "card": card}))
    except Exception:
        pass
    return card


def _owner_agent() -> str:
    return os.environ.get("INTEREST_OWNER_AGENT_ID") or os.environ.get("ENGAGE_OWNER_AGENT_ID") or ""


async def register_hub(db, doc: dict, permalink: str = "") -> None:
    """Best effort: show a published news item on the link-in-bio hub (/go) with a 'NEWS' subtitle and an interest button.
    Never raises, never blocks publishing."""
    try:
        agent = _owner_agent()
        if db is None or not agent or (doc.get("draft") or {}).get("format") == "digest":
            return
        from app.modules.interest.service import interest_url, upsert_hub_item
        ref = pr.hub_ref(doc["_id"])
        title = pr.headline(doc)[:140]
        url = await interest_url(db, kind="post", ref=ref, agent_id=agent, channel="instagram", title=title, subtitle="NEWS")
        base = os.environ.get("PUBLIC_MEDIA_BASE_URL", "").rstrip("/")
        fb = (doc.get("card") or {}).get("fb")
        await upsert_hub_item(db, "post", ref, title, f"{base}/uploads/{fb}" if base and fb else "", "NEWS", url.rsplit("/", 1)[-1], permalink or "")
    except Exception:
        log.warning("newsroom: hub registration failed", exc_info=True)


async def after_publish(db, doc: dict, channels: dict) -> None:
    """The pipeline's optional `after_publish` stage: put the item on the link-in-bio hub, pointing at its Page post, and the story
    as a Short on our YouTube channel."""
    await register_hub(db, doc, (channels.get("facebook") or {}).get("permalink") or (channels.get("instagram") or {}).get("permalink") or "")
    out = [c for c in channels.values() if isinstance(c, dict) and c.get("ok")]
    if out and not all(c.get("dry_run") for c in out):  # a dry run stays a dry run: nothing goes to YouTube either
        await to_youtube(db, doc)


# ---- the story as a YouTube Short (docs/plan/visibility-base.md step 1) ----------------------------------------------------------------

SHORTS_DIR = "news/shorts"
_render_short: Optional[Callable] = None  # (slides: list of Paths, dest: Path, hook: str) -> Path; reels' slide renderer, from wiring


def configure(render_short: Optional[Callable] = None) -> None:
    """The composition root (app/wiring.py) passes reels' slide-video renderer in: reels sits beside the newsroom, not below it."""
    global _render_short
    _render_short = render_short


def youtube_meta(doc: dict) -> yt.VideoMeta:
    """Our headline (never the source's) with the place, the story's page first in the description, then the supporting fact and
    who reported it. Nothing here that is not already on the checked card or the page."""
    digest = (doc.get("draft") or {}).get("format") == "digest"
    places = pr.area_names(doc)
    head = pr.headline(doc)
    where = f"{' · '.join(places)}, Pune" if places else "Pune"
    if not any(p.lower() in head.lower() for p in (places or ["Pune"])):  # searches are by area: "kharadi" more than "pune"
        head = f"{head} | {where}"
    page = ((doc.get("draft") or {}).get("link") or f"{pr.site_url()}/news") if digest else pr.news_url(doc["_id"])
    lines = [f"Full story with its sources: {page}"]
    if digest:
        lines += [f"• {s.get('hook')} ({s.get('source')})" for s in (doc.get("digest") or {}).get("items") or [] if s.get("hook")]
    else:
        line = pr.support_line(doc)
        if line:
            lines.append(line if line.endswith((".", "!", "?")) else line + ".")
        who, when = ", ".join(pr.source_names(doc)), pr.as_of_label(doc)
        if who:
            lines.append(f"Reported by {who}" + (f", as of {when}." if when else "."))
    lines.append(f'Search "{brand.NAME} {places[0] if places else "Pune"}" on Google for every project and its MahaRERA record.')
    tags = places + ["Pune", "Pune real estate news", pr.pillar_label(doc), "MahaRERA", brand.NAME]
    return yt.VideoMeta(title=head, description="\n\n".join(lines), tags=[t for t in tags if t], language="en")


def short_slides(doc: dict, uploads: Path) -> list:
    """The card images the Short is made of, in order: a story's portrait and square cards, or the digest's carousel. Empty when
    any is missing."""
    card = doc.get("card") or {}
    ig = card.get("ig") if isinstance(card.get("ig"), list) else [card.get("ig")] if card.get("ig") else []
    rels = ig + ([card["fb"]] if card.get("fb") and len(ig) < 2 else [])
    paths = [Path(uploads) / r for r in rels]
    return paths if len(paths) >= 2 and all(p.is_file() for p in paths) else []


async def to_youtube(db, doc: dict, uploads: Optional[Path] = None, render: Optional[Callable] = None):
    """Best effort, after the story is out on Facebook or Instagram: the same cards as a vertical video on our YouTube channel, once
    per story (ledger key youtube:news-<id>, social.distribution). Nothing is drawn while the upload is not set up. None when not
    set up, paused, capped, or the cards or renderer are missing; never raises."""
    render = render or _render_short
    try:
        if db is None or render is None or not yt.load().ready:
            return None
        uploads = uploads or uploads_dir()
        slides = short_slides(doc, uploads)
        if not slides:
            log.info("newsroom: no cards for a YouTube Short of %s", doc.get("_id"))
            return None
        dest = Path(uploads) / SHORTS_DIR / f"{doc['_id']}.mp4"
        if not (dest.is_file() and dest.stat().st_size > 0):
            dest.parent.mkdir(parents=True, exist_ok=True)
            hook = ((doc.get("digest") or {}).get("cover") if (doc.get("draft") or {}).get("format") == "digest" else None) or pr.hook(doc)
            await asyncio.to_thread(render, slides, dest, hook)
        res = await youtube_short(db, f"news-{doc['_id']}", dest, youtube_meta(doc))
        if res:
            log.info("newsroom: %s is on YouTube: %s", doc.get("_id"), res.permalink or res.external_id)
        return res
    except Exception as e:  # a YouTube refusal or a render failure must never touch the story that is already out
        log.warning("newsroom: YouTube Short of %s failed: %s", doc.get("_id"), sanitize(f"{type(e).__name__}: {e}"))
        return None


def _fail(msg) -> dict:
    return {"ok": False, "error": sanitize(msg)}


class SocialPublisher:
    """Publishes an approved item to the Page and, when configured, Instagram.

    `publish(text, link, when)` is the original text-first Page post (kept for the `Publisher` port). `publish_item(doc, when)` is the news path:
    a Facebook Page photo post and an Instagram image (or carousel) post, each with its own final caption (`captions.build`), each recorded
    separately so one channel failing never blocks the other. SOCIAL_DRY_RUN returns fake ids and makes no network call."""

    def __init__(self, cfg=None, transport: Optional[httpx.AsyncBaseTransport] = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc), uploads: Optional[Path] = None,
                 render: Optional[Callable[[dict, Path], dict]] = None, checker: Optional[Callable] = None, db=None):
        self._cfg, self.transport, self.clock, self._db = cfg, transport, clock, db
        self.uploads, self.render, self.checker = uploads, render or render_cards, checker

    async def _card(self, doc: dict) -> Optional[dict]:
        """The item's card paths, rendering them when the stored ones are missing or the files are gone."""
        uploads = self.uploads or uploads_dir()
        card = doc.get("card") or {}
        igs = card.get("ig") if isinstance(card.get("ig"), list) else [card.get("ig")] if card.get("ig") else []
        if igs and card.get("fb") and all((uploads / p).is_file() for p in igs + [card["fb"]]):
            return card
        try:
            return await asyncio.to_thread(self.render, doc, uploads)
        except Exception:
            log.warning("newsroom: card rendering failed for %s", doc.get("_id"), exc_info=True)
            return None

    async def publish_item(self, doc: dict, when: Optional[datetime] = None) -> dict:
        """{'facebook': {...}, 'instagram': {...}, 'card': {...}}; each channel has ok, id, permalink, error. Never raises for a channel failure."""
        cfg = self._cfg or social_config.load()
        texts = captions.build(doc)
        problems = await captions.verify(doc, self.checker) if self.checker else {"facebook": [], "instagram": []}
        card = await self._card(doc)
        out: dict = {"card": card}
        graph = graph_publisher(cfg, transport=self.transport)

        async def send(channel: str, key: str, post_channel: str, urls: list) -> dict:
            if problems.get(channel):
                return _fail("caption failed the checks: " + "; ".join(problems[channel])[:200])
            if cfg.dry_run:
                return {"ok": True, "id": f"dry-run-{uuid.uuid4().hex[:12]}", "permalink": None, "dry_run": True}
            if not cfg.configured(key):
                return _fail("Facebook Page is not configured" if channel == "facebook" else "Instagram is not configured")
            try:
                post = Post(post_channel, texts[channel], urls, pr.news_url(doc["_id"]) if not urls else None)
                # each item is posted at most once per channel, even if recording the outcome fails and the item is retried
                res = await ledger_send(self._db if self._db is not None else get_database(), f"news:{doc['_id']}:{channel}",
                                 lambda: graph.publish(post))  # the pause is checked per cycle by the runner: a failed item is final
            except PublishError as e:
                return _fail(e)
            except Exception as e:  # a bug or an odd response must not stop the other channel
                return _fail(f"{type(e).__name__}: {e}")
            return {"ok": True, "id": res.external_id, "permalink": res.permalink}

        def media(rels) -> list:
            return [f"{cfg.media_base_url}/uploads/{p}" for p in rels]

        fb_rel = [card["fb"]] if card and card.get("fb") else []
        out["facebook"] = await send("facebook", "facebook_page", "facebook_page", media(fb_rel))  # no card: a text post with our link
        if not cfg.ig_id:
            out["instagram"] = {"ok": False, "skipped": True, "error": "Instagram is not configured (META_IG_BUSINESS_ID)"}
        elif not card or not card.get("ig"):
            out["instagram"] = _fail("Instagram needs a card image and none could be made")
        else:
            igs = card["ig"] if isinstance(card["ig"], list) else [card["ig"]]
            out["instagram"] = await send("instagram", "instagram", "instagram", media(igs))
        return out

    async def publish(self, text: str, link: Optional[str], when: Optional[datetime]) -> str:
        cfg = self._cfg or social_config.load()
        if when is not None:
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            ahead = when - self.clock()
            if not (MIN_AHEAD <= ahead <= MAX_AHEAD):
                raise PublishError("Facebook needs a scheduled time between 10 minutes and 30 days ahead")
        if cfg.dry_run:
            return f"dry-run-{uuid.uuid4().hex[:12]}"
        if not cfg.configured("facebook_page"):
            raise PublishError("Facebook Page is not configured")
        return await page_feed_post(cfg, text, link, when, transport=self.transport)
