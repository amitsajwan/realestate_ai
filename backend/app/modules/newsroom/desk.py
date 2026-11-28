"""The news desk: stories from our own records (`kind: "data"`), written and stored once a newsroom cycle (runner.py).

Which stories and on what facts is original.py (pure). Here they are written and kept:
1. the model may write the prose, through the newsroom's own article writer (stages/draft.write_article) from the story's fact
   lines only, and its text must pass the same check as every story (stages/check.check: every figure, date and name in the
   facts, nothing copied, no hype, no forecast);
2. when the model has nothing or its text fails the check, the story's fixed text, written by code from the same facts, is
   checked and used; when that fails too, the story is not written (logged) and is tried again next cycle.
A written story is a normal item (`pending_review`, then `approved` with auto-approve on, as a checked report is), with
`kind: "data"`, a `table` the site renders, the MahaRERA records and our pages it stands on (`records`), and `desk`
{story, keys, regnos} so nothing is told twice. Its sources are our records, never an outlet.

The register's rules (names, pages, whole-project counts, filed date moves) are areastats' and the place research is the
neighbourhood module's; both sit above the newsroom, so app/wiring.py passes them in with `configure`.
"""
import hashlib
import inspect
import logging
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.core import brand

from . import codec, original, our_check, policy
from .original import Register, Story
from .stages import draft as draft_stage
from .store import Store
from .types import Draft, Fact, Facts, RawItem, Relevance

log = logging.getLogger(__name__)

DAILY_KINDS = ("launch", "delay", "delays")
RESEARCH_MARK = "desk_research"   # newsroom_status: each place's last research readings, to tell what moved month on month
TRIES_MARK = "desk_tries"         # newsroom_status: stories whose text failed, so a bad one is not written every cycle
RETRY_AFTER = timedelta(hours=20)


@dataclass
class Research:
    """The neighbourhood module's reads (wiring.py): a place's centre, its research view, and the places that have research."""
    centre: Optional[Callable[[Any, str], Awaitable[Optional[tuple]]]] = None
    area_view: Optional[Callable[[Any, str], Awaitable[Optional[dict]]]] = None
    places: Optional[Callable[[Any], Awaitable[List[str]]]] = None


_deps: Dict[str, Any] = {"register": Register(), "research": Research()}


def configure(register: Optional[Register] = None, research: Optional[Research] = None) -> None:
    if register is not None:
        _deps["register"] = register
    if research is not None:
        _deps["research"] = research


def register() -> Register:
    return _deps["register"]


def research() -> Research:
    return _deps["research"]


def item_id(story_id: str) -> str:
    """The stored id of a story: a hash like every collected report's, because the public address ends in the id's first 6
    characters (public.slug) and "data-l" would be the same for every launch story. The readable id stays in `desk.id`."""
    return hashlib.sha1(story_id.encode()).hexdigest()[:16]


# --- writing ---------------------------------------------------------------------------------------------------------------------

def _source_line(story: Story, as_of: str) -> str:
    cited = [f"{n} ({u})" if u else n for n, u in story.sources]
    return f"Sources: {'; '.join(cited)}, as of {as_of}."


def _as_of(now: datetime) -> str:
    ist = now.astimezone(original.IST)
    return f"{ist.day} {ist.strftime('%b %Y')}"


def materials(story: Story, now: datetime) -> tuple:
    """(raw item, facts, relevance) the writer and the check see: the story's fact lines are the whole source."""
    ist = now.astimezone(original.IST)
    raw = RawItem(id=item_id(story.id), source=original.SOURCE, url=story.sources[0][1] or story.link, title="MahaRERA register",
                  text="\n".join(story.facts), published_at=ist, fetched_at=ist)
    facts = Facts([Fact(text=f, quote=f, source=original.SOURCE) for f in story.facts], as_of=ist)
    rel = Relevance(keep=True, pillar=story.pillar, areas=list(story.areas), reason=f"our records: {story.kind}")
    return raw, facts, rel


def fixed_draft(story: Story, now: datetime) -> Draft:
    """The story's text written by code from its facts."""
    paras = list(story.paras) + [f"What to check: {story.check}", _source_line(story, _as_of(now)), policy.DISCLAIMER]
    return Draft("article", "\n\n".join(paras), story.title, story.link, [n for n, _ in story.sources], [u for _, u in story.sources])


def _ours(d: Draft, story: Story, now: datetime) -> Draft:
    """The model's article with our sources: its source line names the records, not 'MahaRERA' with one link."""
    paras = [p for p in d.text.split("\n\n") if p.strip()]
    line = _source_line(story, _as_of(now))
    paras = [line if p.lstrip().lower().startswith(("source:", "sources:")) else p for p in paras]
    if line not in paras:
        paras.insert(max(0, len(paras) - 1), line)
    return replace(d, text="\n\n".join(paras), title=d.title or story.title, link=story.link,
                   source_names=[n for n, _ in story.sources], source_urls=[u for _, u in story.sources])


async def _checked(checker: Callable, d: Draft, facts: Facts, raw: RawItem):
    res = checker(d, facts, raw)
    return await res if inspect.isawaitable(res) else res


async def write(story: Story, llm, checker: Callable, now: datetime) -> Optional[tuple]:
    """(draft, check result, written_by) for a story, or None when no text passes the check. `written_by` is "model" or "code"."""
    raw, facts, rel = materials(story, now)
    if llm is not None:
        try:
            d = await draft_stage.write_article(raw, facts, rel, llm, None)
        except Exception as e:   # the model never stops the desk
            log.warning("newsroom desk: model text for %s failed: %s", story.id, e)
            d = None
        fallback = draft_stage.template_article(raw, facts, rel, None)
        if d is not None and (fallback is None or d.text != fallback.text):   # the writer's own fallback is not the model's text
            d = _ours(d, story, now)
            res = await _checked(checker, d, facts, raw)
            if res.ok:
                return d, res, "model"
            log.info("newsroom desk: model text for %s failed the check: %s", story.id, "; ".join(res.problems)[:200])
    d = fixed_draft(story, now)
    res = await _checked(checker, d, facts, raw)
    if res.ok:
        return d, res, "code"
    log.warning("newsroom desk: fixed text for %s failed the check: %s", story.id, "; ".join(res.problems)[:300])
    return None


def item_doc(story: Story, d: Draft, res, by: str, now: datetime) -> dict:
    raw, facts, rel = materials(story, now)
    return {"_id": item_id(story.id), "status": "pending_review", "kind": "data", "raw": codec.to_doc(raw), "relevance": codec.to_doc(rel),
            "facts": codec.to_doc(facts), "draft": codec.to_doc(d), "check": codec.to_doc(res), "table": story.table,
            "records": story.records + [{"kind": "page", "name": n, "url": u} for n, u in story.sources if u.startswith(brand.SITE)],
            "desk": {"id": story.id, "story": story.kind, "keys": story.keys, "regnos": story.regnos, "written_by": by},
            "history": [{"at": now, "status": "pending_review", "note": f"from our records ({story.kind}), text by {by}"}],
            "created_at": now, "updated_at": now}


def _aware(d: datetime, now: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=now.tzinfo)


def _mark_key(story_id: str) -> str:
    return story_id.replace(".", "_")   # a field name in Mongo


async def publish_story(store: Store, story: Story, llm, checker: Callable, now: datetime, render: Optional[Callable] = None,
                        auto_approve: bool = False) -> tuple:
    """Write, check and store one story: ("written", doc), ("failed", None) when no text passed (tried again after
    RETRY_AFTER), or ("skipped", None) when it is stored already or waits for its retry."""
    if await store.get(item_id(story.id)):
        return "skipped", None
    tries = {k: v for k, v in ((await store.get_mark(TRIES_MARK)).get("failed") or {}).items()
             if isinstance(v, datetime) and now - _aware(v, now) < timedelta(days=7)}
    last = tries.get(_mark_key(story.id))
    if last is not None and now - _aware(last, now) < RETRY_AFTER:
        return "skipped", None
    written = await write(story, llm, checker, now)
    if written is None:
        await store.set_mark(TRIES_MARK, failed={**tries, _mark_key(story.id): now})
        return "failed", None
    doc = item_doc(story, *written, now)
    if render is not None:
        try:
            out = render(doc)
            doc["card"] = await out if inspect.isawaitable(out) else out
        except Exception:   # no card yet: the owner screen and the publisher draw it when needed
            log.warning("newsroom desk: cards for %s failed", story.id, exc_info=True)
    if not await store.insert_item(doc):
        return "skipped", None
    if auto_approve:
        await store.move(doc["_id"], "approved", "auto-approved: a story from our records passed the checks")
    return "written", doc


async def check_report(store: Store, doc: dict, now: datetime) -> Optional[dict]:
    """`our_check` for an outside report (our_check.build), with the register's rules and the place research wired in."""
    rs = research()
    return await our_check.build(store, doc, now, register(), rs.centre, rs.area_view)


# --- choosing -----------------------------------------------------------------------------------------------------------------

async def covered(store: Store) -> tuple:
    """(registration numbers a launch story told, "<regno>|<date>" keys a date story told)."""
    regnos, keys = set(), set()
    for d in await store.desk_items():
        desk = d.get("desk") or {}
        if desk.get("story") == "launch":
            regnos |= set(desk.get("regnos") or [])
        elif desk.get("story") in ("delay", "delays"):
            keys |= set(desk.get("keys") or [])
    return regnos, keys


def _interleave(a: List[Story], b: List[Story]) -> List[Story]:
    out = []
    for i in range(max(len(a), len(b))):
        out += a[i:i + 1] + b[i:i + 1]
    return out


async def daily_stories(store: Store, docs: List[dict], now: datetime) -> List[Story]:
    """Launch and date stories not told yet, a launch and a date in turn, each list most homes first."""
    reg = register()
    told, keys = await covered(store)
    launches = original.launches(docs, reg, now, told)
    delays = original.delay_stories(original.moved_dates(docs, reg, now, keys))
    return _interleave(launches, delays)


async def _research_changes(store: Store, now: datetime) -> List[dict]:
    """Rent and drive times that moved since the place's last reading. Readings are kept on newsroom_status (ours) because the
    research keeps only its latest; with no research wired, or nothing to compare yet, there is nothing to say."""
    rs = research()
    if rs.places is None or rs.area_view is None:
        return []
    history = dict((await store.get_mark(RESEARCH_MARK)).get("places") or {})
    names = {}
    for place in await rs.places(store.db):
        try:
            view = await rs.area_view(store.db, place)
        except Exception:
            log.warning("newsroom desk: research of %s failed", place, exc_info=True)
            continue
        reading = original.research_reading(view)
        if reading:
            names[place] = (view or {}).get("place_name") or place
            history = original.remember(history, place, reading)
    await store.set_mark(RESEARCH_MARK, places=history, at=now)
    return original.research_changes({p: history[p] for p in names}, names)


async def weekly_story(store: Store, docs: List[dict], now: datetime) -> Optional[Story]:
    if not original.week_due(now):
        return None
    nums = original.week_numbers(docs, register(), now)
    if nums is None:
        return None
    start, _ = original.last_week(now)
    y, w, _ = start.isocalendar()
    if await store.get(item_id(f"data-week-{y}-w{w:02d}")):
        return None
    try:
        changes = await _research_changes(store, now)
    except Exception:
        log.warning("newsroom desk: research changes failed", exc_info=True)
        changes = []
    return original.week_story(nums, changes, now)


async def run(store: Store, llm, checker: Callable, now: datetime, cap: int, render: Optional[Callable] = None,
              auto_approve: bool = False) -> dict:
    """One desk pass: the week's numbers when due, then launch and date stories up to `cap` in any 24 hours."""
    out = {"data": 0, "data_failed": 0}
    docs = await store.all_projects()
    week = await weekly_story(store, docs, now)
    if week is not None:
        state, _ = await publish_story(store, week, llm, checker, now, render, auto_approve)
        out["data"] += state == "written"
        out["data_failed"] += state == "failed"
    room = cap - await store.desk_written_since(DAILY_KINDS, now - timedelta(hours=24))
    for story in await daily_stories(store, docs, now):
        if room <= 0:
            break
        state, _ = await publish_story(store, story, llm, checker, now, render, auto_approve)
        out["data"] += state == "written"
        out["data_failed"] += state == "failed"
        room -= state == "written"
    return out
