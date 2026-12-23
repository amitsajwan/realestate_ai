"""The rows of Studio's Admin -> Health, gathered in one place, and the system watch that reads them.

The Health screen shows the rows; the watch (a loop in the conversations worker, so it does not stop with the newsroom worker
whose loops it watches) tells the owner when one goes wrong. One set of rows, so the screen and the alarm never disagree.
Serper sat at 0 credits on 2026-11-19 and the pages it feeds stopped growing while the Health row said so to nobody: the badge
had 54 unread notifications and phone alerts were off.

- Alarm: a BAD row, or a WARN row in ALARM_WARN, is told once (Studio badge and the owner's phones), again every REPEAT while it
  lasts, and "working again" when it clears.
- Daily report at DAILY_HOUR IST, problems or not: a missing morning report is itself the sign that something is down.
- `alive()` for the outside check (.github/workflows/watchdog.yml): not OK when the watch has stopped or a row is BAD, so a dead
  server or a dead watch still reaches the owner by GitHub's email.

State: collection `system_watch` (owned here): one document per row in alarm {_id: key, status, label, text, since, told_at},
`_daily` {day} and `_loops` {row}, the background loops row worked out by the watch (it alone is given the worker's intervals).
"""
import asyncio
import logging
import shutil
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

from app.core import brand
from app.core.database import get_database
from app.modules.areastats import searchconsole
from app.modules.engage.config import load as engage_cfg
from app.modules.inbox import clockloop, desk as lead_desk
from app.modules.notifications import notify
from app.platform import heartbeats
from app.platform.components import Round
from app.platform.heartbeats import heartbeat

from . import health
from .service import AdminService

log = logging.getLogger(__name__)


Source = Callable[[Round], Awaitable[List[dict]]]
_sources: Dict[str, Source] = {}


def configure(sources: Dict[str, Source]) -> None:
    """The modules' own Health rows, by module name, in the order the screen lists them (app/wiring.py passes them)."""
    _sources.clear()
    _sources.update(sources)


async def health_rows(svc: AdminService, ai_ping: Callable = health.default_ai_ping, ctl: Optional[dict] = None) -> List[dict]:
    """Every Health row, as /admin/overview returns them. Each source is read on its own: one that fails never hides the others."""
    r = Round(svc.db, datetime.now(timezone.utc), await heartbeats.read_all(svc.db), ctl if ctl is not None else await svc.controls())

    async def ai(_: Round) -> List[dict]:
        return [health.ai_row(await health.ai_status(ai_ping))]

    rows: List[dict] = []
    for name, source in {**_sources, "ai": ai, "leads": _lead_rows, "server": _server_rows}.items():
        try:
            rows += [x for x in await source(r) if x]
        except Exception:
            log.exception("health: the %s rows were not read", name)
    return rows


def _naive(now: datetime) -> datetime:
    return now.astimezone(timezone.utc).replace(tzinfo=None) if now.tzinfo else now


async def _lead_rows(r: Round) -> List[dict]:
    d = clockloop.desk_for(r.db, _naive(r.now))
    late = await d.overdue()
    untouched = await r.db.get_collection(lead_desk.CLOCKS).count_documents({"responded_at": None, "closed_at": None})
    return [lead_desk.health_row(late, untouched, d.cfg.mode)]


async def _server_rows(r: Round) -> List[Optional[dict]]:
    """The machine and the watch itself: disk, memory, robots.txt, Google's impressions, the background loops (as the watch last
    worked them out). One that fails to read never hides the others."""
    rows: List[Optional[dict]] = [health.disk_row(*_disk_usage())]
    for name, fn in (("impressions", _impressions_row), ("robots", _robots_row), ("memory", _memory_row)):
        try:
            rows.append(await fn(r.db, r.now))
        except Exception:
            log.exception("health: %s row not read", name)
    kept = await r.db.get_collection(COLLECTION).find_one({"_id": "_loops"}) or {}
    rows.append(kept.get("row"))
    rows.append(health.loop_row(NAME, "System watch", r.beats.get(NAME), float(INTERVAL_S), r.now, "",
                                "nobody is told when something stops"))
    return rows


GSC_EVERY = timedelta(hours=6)
ROBOTS_EVERY = timedelta(minutes=14)


async def _cached(db, key: str, every: timedelta, now: datetime, fetch) -> Optional[dict]:
    coll = db.get_collection(COLLECTION)
    kept = await coll.find_one({"_id": key}) or {}
    at = heartbeats._aware(kept.get("at"))
    if at and now - at < every:
        return kept.get("value")
    value = await fetch()
    await coll.update_one({"_id": key}, {"$set": {"value": value, "at": now}}, upsert=True)
    return value


async def _impressions_row(db, now: datetime) -> Optional[dict]:
    sa = searchconsole.key()
    if sa is None:
        return None

    async def fetch():
        return await searchconsole.daily_totals(sa, now.date())
    return health.impressions_row(await _cached(db, "_gsc_daily", GSC_EVERY, now, fetch) or [])


async def _robots_row(db, now: datetime) -> dict:
    async def fetch():
        try:
            async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
                r = await c.get(f"{brand.SITE}/robots.txt", headers={"User-Agent": "AvasetuHealth/1.0"})
            return {"status": r.status_code, "text": r.text[:20000]}
        except Exception as e:
            return {"status": None, "text": "", "error": type(e).__name__}
    got = await _cached(db, "_robots", ROBOTS_EVERY, now, fetch) or {}
    return health.robots_row(got.get("status"), got.get("text") or "")


def _swap_used(path: str = "/proc/meminfo") -> Optional[int]:
    try:
        info = {}
        with open(path) as f:
            for line in f:
                k, _, v = line.partition(":")
                info[k.strip()] = int(v.split()[0]) * 1024
        return info["SwapTotal"] - info["SwapFree"]
    except (OSError, KeyError, ValueError, IndexError):
        return None


def _oom_count(path: str = "/sys/fs/cgroup/memory.events") -> Optional[int]:
    """This container's out-of-memory kills since it started (cgroup v2)."""
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("oom_kill "):
                    return int(line.split()[1])
    except (OSError, ValueError):
        return None
    return 0


async def _memory_row(db, now: datetime) -> dict:
    """Swap in use (the VM's, as /proc shows it) and the backend container's OOM kills counted over 24 hours (`_oom`: the counter's
    last value and the times it went up). A kill in another container shows in the Studio assistant's server_load."""
    coll = db.get_collection(COLLECTION)
    kept = await coll.find_one({"_id": "_oom"}) or {}
    count = _oom_count()
    kills = [k for k in kept.get("kills") or [] if heartbeats._aware(k) and now - heartbeats._aware(k) < timedelta(hours=24)]
    if count is not None:
        before = kept.get("count")
        if before is not None and count > before:
            kills += [now] * min(count - before, 50)
        await coll.update_one({"_id": "_oom"}, {"$set": {"count": count, "kills": kills, "at": now}}, upsert=True)
    return health.memory_row(_swap_used(), len(kills))


def _disk_usage(path: str = "/") -> Tuple[Optional[int], Optional[int]]:
    """(bytes used, bytes in all) of the disk this container's files sit on: the VM's root disk."""
    try:
        u = shutil.disk_usage(path)
    except OSError:
        return None, None
    return u.used, u.total


# ---- the system watch ---------------------------------------------------------------------------------------------------------
NAME = "system_watch"                 # loop, lease and heartbeat name
COLLECTION = "system_watch"
INTERVAL_S = 15 * 60
REPEAT = timedelta(hours=24)          # a problem that lasts is told again once a day, not every round
DAILY_HOUR, DAILY_MINUTE = 9, 30      # IST: the owner's morning summary (leads first, then health; spec of 6 Dec 2026)
IST = timezone(timedelta(hours=5, minutes=30))
# warnings worth a phone alert: each turns into a stop within days (credits run out, reads keep coming back empty)
ALARM_WARN = frozenset({"google_search", "reading", "from_above", "trackers", "disk", "whatsapp_funds", "google_impressions"})
SCREEN = {"screen": "/studio/admin"}

Tell = Callable[[str, str], Awaitable[None]]


def alarms(rows: List[dict]) -> Dict[str, dict]:
    return {r["key"]: r for r in rows
            if r.get("status") == health.BAD or (r.get("status") == health.WARN and r.get("key") in ALARM_WARN)}


def _said(r: dict) -> str:
    return f"{r['label']}: {r['text']}" + (f". Fix: {r['fix']}" if r.get("fix") else "")


def daily_report(rows: List[dict]) -> str:
    """One line for the morning: what needs the owner first, then the reading and search numbers."""
    need = list(alarms(rows).values())
    by_key = {r["key"]: r for r in rows}
    facts = [f"{by_key[k]['label']}: {by_key[k]['text']}" for k in ("reading", "google_search") if k in by_key]
    head = (f"{len(need)} need you: " + "; ".join(r["label"] for r in need)) if need else f"All {len(rows)} checks fine"
    return ". ".join([head] + facts)


async def watch_once(db, now: datetime, rows: List[dict], tell: Tell, brief: str = "") -> dict:
    """Tell what went wrong, what lasts (once per REPEAT) and what was fixed; the daily report once a day after DAILY_HOUR IST."""
    coll = db.get_collection(COLLECTION)
    known = {d["_id"]: d for d in await coll.find({}).to_list(200)}
    current, told = alarms(rows), []
    for key, r in current.items():
        k = known.get(key)
        at = heartbeats._aware((k or {}).get("told_at"))
        if not k or k.get("status") != r["status"] or not at or now - at >= REPEAT:
            await tell("system_alert", _said(r))
            told.append(key)
            fields = {"status": r["status"], "label": r["label"], "text": r["text"], "told_at": now,
                      "since": (k or {}).get("since") or now}
        else:
            fields = {"text": r["text"]}
        await coll.update_one({"_id": key}, {"$set": fields}, upsert=True)
    for key, k in known.items():
        if key.startswith("_") or key in current:
            continue
        await tell("system_alert", f"Fixed: {k.get('label') or key} is working again")
        await coll.delete_one({"_id": key})
        told.append(key)
    day, daily = now.astimezone(IST), known.get("_daily") or {}
    if (day.hour, day.minute) >= (DAILY_HOUR, DAILY_MINUTE) and daily.get("day") != day.date().isoformat():
        report = daily_report(rows)
        if brief:
            report = f"{brief} Health: {report}"
        await tell("system_daily", report)
        await coll.update_one({"_id": "_daily"}, {"$set": {"day": day.date().isoformat(), "at": now}}, upsert=True)
        told.append("_daily")
    return {"alarms": sorted(current), "told": told}


async def alive(db, now: datetime) -> dict:
    """For the outside check: OK while the watch runs and nothing is BAD. Names the rows, nothing more (it is a public answer)."""
    age = heartbeats.age_s((await heartbeats.read_all(db)).get(NAME), now)
    if age is None or age > 3 * INTERVAL_S:
        return {"ok": False, "failing": [NAME]}
    bad = [d["_id"] for d in await db.get_collection(COLLECTION).find({"status": health.BAD}).to_list(200)]
    return {"ok": not bad, "failing": sorted(bad)}


async def _tell_owner(db, kind: str, summary: str) -> None:
    owner = engage_cfg().owner_agent_id
    if not owner:
        log.warning("system watch: no ENGAGE_OWNER_AGENT_ID, nobody to tell: %s", summary)
        return
    await notify(db, owner, kind, summary, SCREEN)
    # and on WhatsApp, inside the owner's own 24 hours with our number (no paid template carries these yet)
    try:
        await clockloop.desk_for(db, datetime.utcnow()).tell_owner_whatsapp(f"Avasetu: {summary}")
    except Exception:
        log.exception("system watch: owner WhatsApp failed")


async def cycle(db, now: datetime, intervals: Dict[str, Optional[float]], tell: Optional[Tell] = None,
                rows_of: Optional[Callable[[], Awaitable[List[dict]]]] = None) -> dict:
    """One round: work out the loops row (stored for the Health screen), read every row, tell what changed."""
    loops = health.loops_row(await heartbeats.read_all(db), intervals, now)
    await db.get_collection(COLLECTION).update_one({"_id": "_loops"}, {"$set": {"row": loops, "at": now}}, upsert=True)
    rows = await (rows_of() if rows_of else health_rows(AdminService(db)))

    async def to_owner(kind: str, summary: str) -> None:
        await _tell_owner(db, kind, summary)
    brief = ""
    try:
        brief = (await clockloop.desk_for(db, _naive(now)).brief())["text"]
    except Exception:
        log.exception("system watch: the leads summary was not read")
    return await watch_once(db, now, rows, tell or to_owner, brief)


def loop_with(intervals: Callable[[], Dict[str, Optional[float]]]) -> Callable[[], Awaitable[None]]:
    """The watch loop, given the worker's `expected_intervals` (app.worker passes it: no module imports the worker)."""
    async def loop() -> None:
        while True:
            try:
                async with heartbeat(NAME, get_database):
                    out = await cycle(get_database(), datetime.now(timezone.utc), intervals())
                    if out["told"]:
                        log.info("system watch: told %s; in alarm %s", out["told"], out["alarms"])
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("system watch: cycle failed")
            await asyncio.sleep(INTERVAL_S)
    return loop
