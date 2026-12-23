"""The newsroom's rows on Studio's Health: News, and the trackers that stopped moving."""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Sequence

from app.core import pune_infra
from app.platform.components import OK, TODO, WARN, Component, Round, iso, row, run_status, runner_row

from . import trackers
from .config import load
from .store import Store

COMPONENTS = (
    Component("news", "News", "content", needs=("ai",), loops=("newsroom",), quiet_after=timedelta(days=3)),
    Component("trackers", "Trackers", "content", level=TODO, tells=True),
)

HELD_HOURS = 48     # a tracker line waiting for the owner longer than this is told
QUIET_DAYS = 21     # a tracker with reference facts and no new report this long: its searches likely stopped answering


def trackers_row(held: List[str], quiet: List[str], stale: List[str], passed: Sequence[str] = ()) -> Dict:
    """Trackers that stopped moving (2026-12-04: Line 3's lines waited a month for the owner, Purandar had no report for 16 days):
    `held` lines waiting for the owner over HELD_HOURS, `quiet` trackers with reference facts and no report in QUIET_DAYS,
    `stale` reference facts (core/pune_infra) not checked in 90 days, `passed` trackers whose status waits for a day that has gone by
    (trackers.date_passed: MHADA's draw "set for December 1" was still on the home page on 23 December 2026)."""
    label = "Trackers"
    parts = [f"{what}: {', '.join(names)}" for what, names in (
        ("waiting for you", held), ("date passed, not confirmed", passed),
        (f"no new report in {QUIET_DAYS} days", quiet), ("facts to check again", stale)) if names]
    if not parts:
        return row("trackers", label, OK, "Every tracker is moving")
    fix = "; ".join(x for x in ([("Studio > News > Trackers: put the waiting line live or dismiss it") if held else ""]
                                + [("Studio > News > Trackers: write what happened on the day, or that it slipped") if passed else ""]
                                + [("check the tracker's searches in the newsroom log (google_news: searches failed)") if quiet else ""]
                                + [("re-read the sources and edit backend/app/core/data/infra/<tracker>.json, then its checked_on") if stale else ""]) if x)
    return row("trackers", label, WARN, "; ".join(parts), fix)


async def trackers_now(db, now: datetime) -> dict:
    """The Trackers row: lines held for the owner too long, big trackers gone quiet, reference facts due a check, statuses whose
    day has gone by."""
    store = Store(db)
    held, quiet = [], []
    for st in await store.tracker_states():
        sug = st.get("suggestion") or {}
        at = sug.get("at")
        at = at.replace(tzinfo=timezone.utc) if isinstance(at, datetime) and at.tzinfo is None else at
        if sug.get("held") and not sug.get("applied_at") and isinstance(at, datetime) and now - at > timedelta(hours=HELD_HOURS):
            held.append(st["_id"])
    stale = []
    for slug in ("pune-ring-road", "purandar-airport", "pune-metro-line-3"):
        ref = pune_infra.get(slug)
        if ref is None:
            continue
        if pune_infra.stale(ref, now.date()):
            stale.append(slug)
        latest = (await store.tracker_reports(slug, limit=1) or [{}])[0].get("date")
        latest = latest.replace(tzinfo=timezone.utc) if isinstance(latest, datetime) and latest.tzinfo is None else latest
        if not isinstance(latest, datetime) or now - latest > timedelta(days=QUIET_DAYS):
            quiet.append(slug)
    await trackers.refresh(store)
    states = {st["_id"]: st for st in await store.tracker_states()}
    passed = [slug for slug, defn in trackers.definitions().items() if trackers.date_passed(defn, states.get(slug), now)]
    return trackers_row(sorted(held), quiet, stale, passed)


async def rows(r: Round) -> List[Dict]:
    run = await run_status(r.db, "newsroom_status")
    news = runner_row("news", "News", load().enabled, r.controls.get("news_paused"), run, "Set NEWSROOM_ENABLED=true on the server")
    last = await r.db.get_collection("newsroom_items").find_one({"status": "published"}, sort=[("published_at", -1)])
    return [{**news, "last_run_at": iso(run.get("last_run_at")), "last_output_at": (last or {}).get("published_at")}, await trackers_now(r.db, r.now)]
