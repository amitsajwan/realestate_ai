"""Hot projects: which register projects people are talking about, searching for and buying now, so we work on them first.

Once a day (inside the enrichment loop) every project in our areas or on the watch list gets a `hot_score` (0-100) from signals,
each kept with what it saw and where (`hot_signals`), so an agent can see WHY a project is hot and every number has a source:
- launch:   MahaRERA registration date in the last LAUNCH_DAYS (a new project or a new tower: "Lodha Camelot, new tower");
- bookings: homes booked in the last BOOKING_DAYS, from the dated `booked_history` the register's details step keeps;
- news:     news stories linked to the project (newsroom pipeline) in the last NEWS_DAYS;
- search:   Google Search Console impressions of its page, and their growth since the previous read;
- google:   where the project ranks in Google for buyers' searches in its area, and how many sites market it (areastats.websearch,
            on only with SERPER_API_KEY);
- more:     any module or outside source registers `add_signal(name, fn)` at startup (app/wiring.py). The YouTube signal below is one,
            on only when YOUTUBE_API_KEY is set (the official Data API; never scraping).
Each signal gives a raw value; `score` turns it into 0..1 with a saturating curve (the first few stories count most) and adds them
with WEIGHTS. A signal that fails is logged and left out; it never stops the others.

What it changes: `enrich.priority` puts hot projects first (after urgent campaign requests) and refreshes them sooner, so the pages
people are about to search for get the facts first. Agents read the list with `top(store, area)`.
Read-only towards every outside service; nothing here posts anything.
"""
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlencode

import httpx

from app.core.areas import BY_KEY
from app.modules.newsroom.store import Store
from app.core import paths
from app.core import definitions
from app.platform.text import share_pct

log = logging.getLogger(__name__)

READ_EVERY = timedelta(hours=24)
MARK = "hot_projects"          # newsroom_status document: when we last scored
LAUNCH_DAYS = definitions.LAUNCH_DAYS
BOOKING_DAYS = 90
NEWS_DAYS = 30
HOT_MIN = 25                   # a score at or above this counts as hot (enrichment first, sooner refresh)
# how much each signal can add, and the raw value that counts as "half way" (saturating: v / (v + half))
WEIGHTS: Dict[str, float] = {"launch": 1.0, "bookings": 1.5, "news": 1.0, "search": 1.0, "google": 1.5, "youtube": 1.0}
# the weighted total that counts as 100: fixed, so adding a signal (or a source being off) never lowers every other project's score
SCALE = 4.0
HALF: Dict[str, float] = {"launch": 1.0, "bookings": 10.0, "news": 2.0, "search": 200.0, "google": 4.0, "youtube": 3.0}

# fn(store, projects, now) -> {regno: {"value": float, "evidence": str, "source": str}}; the store lets a signal keep what it read
Signal = Callable[[Store, List[dict], datetime], Awaitable[Dict[str, dict]]]
_SIGNALS: Dict[str, Signal] = {}


def add_signal(name: str, fn: Signal) -> None:
    _SIGNALS[name] = fn


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _when(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return _aware(v)
    try:
        return _aware(datetime.fromisoformat(str(v)[:19])) if v else None
    except ValueError:
        return None


def _ours(d: dict) -> bool:
    return d.get("locality") in BY_KEY or bool(d.get("watched_by"))


# ---- signals from what we already store (no network) -------------------------------------------------------------------------

def _said(t: datetime) -> str:
    """A day as a card says it, "14 Jul 2026": buyers read these lines (the home page said "between 2026-08-21 and …")."""
    return f"{t.day} {t:%b %Y}"


def launch(d: dict, now: datetime) -> Optional[dict]:
    on = _when(d.get("registered_on"))
    if on is None or now - on > timedelta(days=LAUNCH_DAYS) or on > now:
        return None
    days = (now - on).days
    return {"value": 1.0 - days / LAUNCH_DAYS * 0.5, "evidence": f"registered with MahaRERA on {_said(on)}",
            "source": "MahaRERA"}


def booking_window(d: dict, now: datetime) -> Optional[Tuple[int, datetime, datetime]]:
    """(homes booked, window start, last reading) inside BOOKING_DAYS from the dated readings (needs two at least); None when
    the count did not go up. The top lists add these up over a project's registrations (seo.facets)."""
    hist = sorted(((t, h["booked"]) for h in d.get("booked_history") or []
                   if (t := _when(h.get("at"))) is not None and isinstance(h.get("booked"), int)), key=lambda x: x[0])
    if len(hist) < 2:
        return None
    since = now - timedelta(days=BOOKING_DAYS)
    base = next(((t, b) for t, b in hist if t >= since), None)
    before = [x for x in hist if x[0] < since]
    if before:
        base = before[-1]                       # the reading just before the window is the fairest start
    if base is None or hist[-1][0] <= base[0]:
        return None
    sold = hist[-1][1] - base[1]
    if sold <= 0:
        return None
    # the history keeps a reading only when the count changed, so the count at the window's start is the reading before it
    return sold, max(base[0], since), hist[-1][0]


def bookings(d: dict, now: datetime) -> Optional[dict]:
    """Homes booked since the oldest reading inside BOOKING_DAYS (needs two readings at least)."""
    got = booking_window(d, now)
    if got is None:
        return None
    sold, start, end = got
    total = d.get("units_total")
    share = f" ({share_pct(sold, total)}% of its {total} homes)" if isinstance(total, int) and total > 0 else ""
    return {"value": float(sold), "evidence": f"{sold} homes booked{share} between {_said(start)} and {_said(end)}",
            "source": "MahaRERA"}


def news(d: dict, now: datetime) -> Optional[dict]:
    recent = [n for n in d.get("news") or [] if (t := _when(n.get("published_at"))) and now - t <= timedelta(days=NEWS_DAYS)]
    if not recent:
        return None
    titles = "; ".join(str(n.get("title") or "")[:80] for n in recent[:3])
    return {"value": float(len(recent)), "evidence": f"{len(recent)} news stories in {NEWS_DAYS} days: {titles}",
            "source": ", ".join(sorted({str(n.get("source") or "news") for n in recent}))}


def search(d: dict, now: datetime) -> Optional[dict]:
    seen, prev = int(d.get("gsc_impressions") or 0), int(d.get("gsc_impressions_prev") or 0)
    if seen <= 0:
        return None
    growth = max(0, seen - prev) if prev else 0
    value = seen + 2 * growth                   # rising searches count double
    more = f", up from {prev}" if prev and seen > prev else ""
    return {"value": float(value), "evidence": f"{seen} Google impressions in 28 days{more}", "source": "Google Search Console"}


LOCAL = {"launch": launch, "bookings": bookings, "news": news, "search": search}


# ---- an outside signal: YouTube (official Data API, needs YOUTUBE_API_KEY) ---------------------------------------------------

YT_SEARCH = "https://www.googleapis.com/youtube/v3/search"
YT_DAYS = 30
YT_PROJECTS = 20               # a search costs 100 of the 10,000 daily quota units: only the projects already scoring highest


_SUFFIX = re.compile(r"\s*(?:[-,(].*|\b(?:phase|ph|tower|towers|wing|wings|building|bldg|sector|plot|stage|part|cluster)\b.*)$", re.I)


def search_name(name: str) -> str:
    """The name people use for a project, from the registered one: "LODHA CAMELOT PHASE 1 - TOWER A" -> "Lodha Camelot".
    Empty when what is left is too short to search for without matching unrelated videos."""
    short = _SUFFIX.sub("", name or "").strip()
    return short.title() if len(short) >= 6 else ""


def youtube_signal(transport: Optional[httpx.AsyncBaseTransport] = None, limit: int = YT_PROJECTS) -> Signal:
    async def fn(store: Optional[Store], projects: List[dict], now: datetime) -> Dict[str, dict]:
        key = (os.environ.get("YOUTUBE_API_KEY") or "").strip()
        if not key:
            return {}
        out: Dict[str, dict] = {}
        after = (now - timedelta(days=YT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
        async with httpx.AsyncClient(timeout=20, transport=transport) as c:
            for d in projects[:limit]:
                name = search_name(d.get("name", ""))
                if not name:
                    continue
                area = BY_KEY.get(d.get("locality") or "")
                q = f"\"{name}\" {area.name if area else ''} Pune".strip()
                try:
                    r = await c.get(YT_SEARCH + "?" + urlencode({"part": "snippet", "q": q, "type": "video", "publishedAfter": after,
                                                                 "maxResults": 25, "regionCode": "IN", "key": key}))
                    r.raise_for_status()
                except httpx.HTTPStatusError as e:
                    if e.response.status_code == 403:      # quota spent or key refused: the rest would fail the same way
                        log.warning("hot: YouTube refused (%s), stopping for today", e.response.status_code)
                        break
                    log.warning("hot: YouTube search for %s failed (%s)", name, e.response.status_code)
                    continue
                low = name.lower()
                items = [i for i in r.json().get("items") or []
                         if low in str((i.get("snippet") or {}).get("title", "")).lower()]
                if items:
                    channels = sorted({str(i["snippet"].get("channelTitle") or "") for i in items} - {""})
                    out[d.get("regno") or d["_id"]] = {
                        "value": float(len(items)), "source": "YouTube",
                        "evidence": f"{len(items)} videos in {YT_DAYS} days by {', '.join(channels[:5])}"}
        return out
    return fn


# ---- scoring -----------------------------------------------------------------------------------------------------------------

def score(signals: Dict[str, dict]) -> int:
    total = sum(WEIGHTS.get(k, 1.0) * (s["value"] / (s["value"] + HALF.get(k, 1.0))) for k, s in signals.items() if s["value"] > 0)
    return min(100, round(100 * total / SCALE))


async def refresh(store: Store, now: datetime, force: bool = False) -> Optional[dict]:
    """Score every project of ours at most once per READ_EVERY; store `hot_score`, `hot_signals`, `hot_at`. None when skipped."""
    last = (await store.get_mark(MARK)).get("at")
    if not force and isinstance(last, datetime) and now - _aware(last) < READ_EVERY:
        return None
    docs = [d for d in await store.all_projects() if _ours(d)]
    found: Dict[str, Dict[str, dict]] = {d["_id"]: {} for d in docs}
    for name, fn in LOCAL.items():
        for d in docs:
            s = fn(d, now)
            if s:
                found[d["_id"]][name] = s
    # outside signals see the projects in the order the local signals rank them, so a quota goes to the likeliest first
    docs.sort(key=lambda d: -score(found[d["_id"]]))
    for name, fn in list(_SIGNALS.items()):
        try:
            for regno, s in (await fn(store, docs, now) or {}).items():
                if regno in found and s.get("value", 0) > 0:
                    found[regno][name] = s
        except Exception:
            log.exception("hot: signal %s failed", name)
    hot = 0
    for d in docs:
        sigs = found[d["_id"]]
        n = score(sigs)
        hot += n >= HOT_MIN
        if n or d.get("hot_score"):
            await store.set_project(d["_id"], hot_score=n, hot_at=now,
                                    hot_signals=[{"signal": k, **v, "at": now} for k, v in sigs.items()])
    await store.set_mark(MARK, at=now, projects=len(docs), hot=hot)
    return {"projects": len(docs), "hot": hot}


async def top(store: Store, area: Optional[str] = None, limit: int = 10) -> List[dict]:
    """The hottest projects (in one area when given), with the reasons: for agents' briefs and the agent app."""
    docs = [d for d in await store.all_projects() if _ours(d) and (d.get("hot_score") or 0) > 0
            and (area is None or d.get("locality") == area)]
    docs.sort(key=lambda d: -(d.get("hot_score") or 0))
    return [{"regno": d.get("regno") or d["_id"], "name": d.get("name", ""), "area": d.get("locality"),
             "page": paths.project_path(d) if d.get("page_slug") else None, "hot_score": d["hot_score"],
             "why": [{"signal": s["signal"], "evidence": s["evidence"], "source": s["source"]} for s in d.get("hot_signals") or []],
             "marketed_by": d.get("web_marketers") or []}            # agent-only: never on the public page
            for d in docs[:limit]]
