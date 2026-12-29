"""The rows of Studio's Admin -> Health, gathered in one place, and the system watch that reads them.

The Health screen shows the rows; the watch (a loop in the conversations worker, so it does not stop with the newsroom worker
whose loops it watches) tells the owner when one goes wrong. One set of rows, so the screen and the alarm never disagree.
Serper sat at 0 credits on 2026-11-19 and the pages it feeds stopped growing while the Health row said so to nobody: the badge
had 54 unread notifications and phone alerts were off.

- Alarm: a BAD row, or a WARN row whose component `tells`, is told once (Studio badge and the owner's phones), again every REPEAT
  while it lasts, and "working again" when it clears. A row that waits for another (Site from above for Gemini) does not ring: the
  cause does, and names it.
- Daily report at DAILY_HOUR IST, problems or not: a missing morning report is itself the sign that something is down.
- `alive()` for the outside check (.github/workflows/watchdog.yml): not OK when the watch has stopped or a `down` row is red, so a
  dead server or a dead watch still reaches the owner by GitHub's email, and nothing smaller does.

State: `component_days` (owned here: each component's rounds and fine rounds by day), and `system_watch` (owned here): one document per row in alarm {_id: key, status, label, text, since, told_at},
`_daily` {day}, `_vm` (admin/vmcheck.py) and `_loops` {row, intervals}, the background loops row worked out by the watch (it alone
is given the worker's intervals).
"""
import asyncio
import logging
import shutil
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

import httpx

from app.core import brand
from app.core.database import get_database
from app.modules.areastats import searchconsole
from app.modules.engage.config import load as engage_cfg
from app.modules.inbox import clockloop, desk as lead_desk
from app.modules.notifications import notify
from app.platform import heartbeats
from app.platform.components import DEGRADED, DOWN, TODO, Component, Round, finish, loop_only_rows
from app.platform.heartbeats import heartbeat

from . import health, vmcheck
from .service import AdminService

log = logging.getLogger(__name__)


_sources: Dict[str, Any] = {}


def configure(sources: Dict[str, Any]) -> None:
    """Every module's `health.py`, by module name, in the order the screen lists them (app/wiring.py passes them): its COMPONENTS,
    and `rows(Round)` when it has more to say than its loops' heartbeats."""
    _sources.clear()
    _sources.update(sources)


def components() -> List[Component]:
    return [c for m in (*_sources.values(), health) for c in m.COMPONENTS]


async def health_rows(svc: AdminService, ai_ping: Callable = health.default_ai_ping, ctl: Optional[dict] = None) -> List[dict]:
    """Every Health row, as /admin/overview returns them. Each source is read on its own: one that fails never hides the others,
    and says so in a row of its own."""
    loops = await svc.db.get_collection(COLLECTION).find_one({"_id": "_loops"}) or {}
    now = svc.now()   # the service's clock, naive UTC
    r = Round(svc.db, now if now.tzinfo else now.replace(tzinfo=timezone.utc), await heartbeats.read_all(svc.db),
              ctl if ctl is not None else await svc.controls(), loops.get("intervals") or {})

    async def ai(_: Round) -> List[dict]:
        return [health.ai_row(await health.ai_status(ai_ping))] + await health.provider_rows(r.db, r.now)

    rows: List[dict] = []
    own = {name: m.rows for name, m in _sources.items() if hasattr(m, "rows")}
    for name, source in {**own, "ai": ai, "leads": _lead_rows, "server": _server_rows}.items():
        try:
            rows += [x for x in await source(r) if x]
        except Exception:
            log.exception("health: the %s rows were not read", name)
            rows.append(health.row(f"{UNREAD}{name}", f"Checks of {name}", health.BAD, "Could not be read just now",
                                   "If it stays: the server's log has the reason (health: the ... rows were not read)"))
    known = components()
    rows += loop_only_rows(known, [x["key"] for x in rows], r)
    kept = await month(svc.db, r.now)
    return [{**x, "fine_30d": kept.get(x["key"])} for x in finish(rows, known, r.now)]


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
    for name, fn in (("site", _site_row), ("impressions", _impressions_row), ("robots", _robots_row), ("memory", _memory_row)):
        try:
            rows.append(await fn(r.db, r.now))
        except Exception:
            log.exception("health: %s row not read", name)
    kept = {d["_id"]: d for d in await r.db.get_collection(COLLECTION).find({"_id": {"$in": ["_loops", "_vm"]}}).to_list(2)}
    rows += vmcheck.rows(kept.get("_vm"), r.now)
    rows.append((kept.get("_loops") or {}).get("row"))
    rows.append(health.loop_row(NAME, "System watch", r.beats.get(NAME), float(INTERVAL_S), r.now, "",
                                "nobody is told when something stops"))
    return rows


GSC_EVERY = timedelta(hours=6)
ROBOTS_EVERY = timedelta(minutes=14)
SITE_RETRY_S = 20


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


SITE_PAGES = ("/", "/projects", "/studio", health.API_PATH)
SITE_EVERY = timedelta(minutes=4)


async def _site_row(db, now: datetime) -> dict:
    """Our own pages, asked for as a visitor would. The home page and the API get a second try: a deploy restarts
    them for some seconds. The API is asked by itself: Studio's page opens without it and then waits forever (2026-12-29)."""
    async def ask(c: httpx.AsyncClient, path: str) -> dict:
        start = time.monotonic()
        try:
            status = (await c.get(f"{brand.SITE}{path}", headers={"User-Agent": "AvasetuHealth/1.0"})).status_code
        except Exception:
            status = None
        return {"path": path, "status": status, "seconds": round(time.monotonic() - start, 2)}

    async def fetch():
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as c:
            got = list(await asyncio.gather(*(ask(c, p) for p in SITE_PAGES)))
            again = [i for i, p in enumerate(got) if p["path"] in ("/", health.API_PATH) and p["status"] != 200]
            if again:
                await asyncio.sleep(SITE_RETRY_S)
                for i in again:
                    got[i] = await ask(c, got[i]["path"])
        return got
    return health.site_row(await _cached(db, "_site", SITE_EVERY, now, fetch) or [])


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
DAYS = "component_days"               # one document per component and day (IST): rounds, and how many were fine
INTERVAL_S = 15 * 60
REPEAT = timedelta(hours=24)          # a problem that lasts is told again once a day, not every round
DAILY_HOUR, DAILY_MINUTE = 9, 30      # IST: the owner's morning summary (leads first, then health; spec of 6 Dec 2026)
IST = timezone(timedelta(hours=5, minutes=30))
UNREAD = "unread_"                    # the key of a source that could not be read: its rows are missing, not fixed
SCREEN = {"screen": "/studio/admin"}

Tell = Callable[[str, str], Awaitable[None]]


def _rings(r: dict) -> bool:
    if r.get("level") == DOWN:
        return r.get("status") == health.BAD
    if r.get("waits_for"):
        return False              # its cause rings, and names it
    if r.get("status") == health.WARN:
        return bool(r.get("tells") or r.get("quiet"))
    return r.get("status") == health.BAD and (r.get("level") != TODO or bool(r.get("tells")))   # overdue leads ring by the lead clock


def alarms(rows: List[dict]) -> Dict[str, dict]:
    return {r["key"]: r for r in rows if _rings(r)}


def _said(r: dict) -> str:
    return (f"{r['label']}: {r['text']}" + (f". Also stopped by it: {', '.join(r['stops'])}" if r.get("stops") else "")
            + (f". Fix: {r['fix']}" if r.get("fix") else ""))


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
        fields["level"] = r.get("level") or DEGRADED
        await coll.update_one({"_id": key}, {"$set": fields}, upsert=True)
    by_key, unread = {r["key"]: r for r in rows}, any(r["key"].startswith(UNREAD) for r in rows)
    for key, k in known.items():
        if key.startswith("_") or key in current:
            continue
        if key not in by_key and unread:
            continue                                   # not read this round: neither wrong nor fixed
        now_ = by_key.get(key) or {}
        if now_.get("waits_for") or now_.get("status") == health.BAD:   # still not working, but its cause (or the lead clock) rings
            await coll.delete_one({"_id": key})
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


async def remember(db, now: datetime, rows: List[dict]) -> None:
    """Count this round in each component's day: with a month of these beside what a component costs, keeping, improving or retiring
    it is a judgement and not a feeling (docs/plan/system-health.md, step 5)."""
    day = now.astimezone(IST).date().isoformat()
    for r in rows:
        if r.get("off") or r["key"].startswith(UNREAD):
            continue
        await db.get_collection(DAYS).update_one({"_id": f"{day}|{r['key']}"}, {
            "$inc": {"rounds": 1, "fine": int(r["status"] == health.OK)}, "$set": {"key": r["key"], "at": now}}, upsert=True)


async def month(db, now: datetime) -> Dict[str, int]:
    """{key: per cent of the last 30 days' rounds that were fine}, for what has at least a day of rounds."""
    seen: Dict[str, List[int]] = {}
    for d in await db.get_collection(DAYS).find({"at": {"$gte": now - timedelta(days=30)}}).to_list(5000):
        n = seen.setdefault(d["key"], [0, 0])
        n[0] += d.get("rounds", 0)
        n[1] += d.get("fine", 0)
    return {k: round(100 * fine / rounds) for k, (rounds, fine) in seen.items() if rounds >= 24 * 3600 // INTERVAL_S}


async def alive(db, now: datetime) -> dict:
    """For the outside check: OK while the watch runs and no row that means "buyers cannot use us" (level `down`) is red. What else
    has stopped is in `degraded` and does not fail it: 40 checks in a row failed on overdue leads in December 2026, so a real
    outage would have looked like any other day. Names the rows, nothing more (it is a public answer)."""
    age = heartbeats.age_s((await heartbeats.read_all(db)).get(NAME), now)
    if age is None or age > 3 * INTERVAL_S:
        return {"ok": False, "failing": [NAME], "degraded": []}
    bad = await db.get_collection(COLLECTION).find({"status": health.BAD}).to_list(200)
    down = sorted(d["_id"] for d in bad if d.get("level") == DOWN)
    return {"ok": not down, "failing": down, "degraded": sorted(d["_id"] for d in bad if d.get("level") not in (DOWN, TODO))}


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
    await db.get_collection(COLLECTION).update_one({"_id": "_loops"}, {"$set": {"row": loops, "intervals": intervals, "at": now}}, upsert=True)
    rows = await (rows_of() if rows_of else health_rows(AdminService(db)))
    try:
        await remember(db, now, rows)
    except Exception:
        log.exception("system watch: the day's counts were not kept")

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
