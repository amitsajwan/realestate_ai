"""What a Health row is made of (docs/plan/system-health.md): the component it is about, the three statuses, the row itself.

Each module's `health.py` declares its COMPONENTS and answers `rows(Round)`; admin/watch.py gathers them for Studio's Health screen
and for the system watch. `finish` then says the same things about every row, whoever wrote it: who hears about it (`level`), what
it waits for when the cause is elsewhere, and when something that should put work out has gone quiet.
"""
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from app.platform import heartbeats

OK, WARN, BAD = "ok", "warn", "bad"
# who hears about a red row. down: buyers cannot use us, the outside check fails. degraded: something stopped, the site is fine;
# the outside check names it and passes. todo: a person's work waits; not a fault, so the outside check does not name it.
DOWN, DEGRADED, TODO = "down", "degraded", "todo"
GROUPS = ("foundations", "services", "buyers", "search", "content", "facts")
LOOPS = "loops"   # the row about every background loop: one dead container is one message, not one for each of its loops


@dataclass(frozen=True)
class Component:
    """One thing we run. `needs`: keys of components it cannot work without. `loops`: the worker loops (app/worker.py) that do its
    work. `quiet_after`: how long it may go without putting anything out. `tells`: an amber row is worth the owner's phone (each
    turns into a stop within days: credits run out, reads keep coming back empty)."""
    key: str
    label: str
    group: str
    level: str = DEGRADED
    needs: Tuple[str, ...] = ()
    loops: Tuple[str, ...] = ()
    quiet_after: Optional[timedelta] = None
    tells: bool = False

    @property
    def causes(self) -> Tuple[str, ...]:
        return self.needs + ((LOOPS,) if self.loops else ())


@dataclass(frozen=True)
class Round:
    """What one reading of the rows is given: the database, the time (aware UTC), every loop's heartbeat and the owner's switches."""
    db: Any
    now: datetime
    beats: Dict[str, dict] = field(default_factory=dict)
    controls: Dict[str, Any] = field(default_factory=dict)
    intervals: Dict[str, Optional[float]] = field(default_factory=dict)   # loop -> seconds between rounds, None when switched off


def iso(dt) -> Optional[str]:
    if isinstance(dt, datetime):
        return dt.isoformat() + ("Z" if dt.tzinfo is None else "")
    return dt


def row(key: str, label: str, status: str, text: str, fix: str = "") -> Dict:
    return {"key": key, "label": label, "status": status, "text": text, "fix": fix}


async def run_status(db, coll: str) -> dict:
    """The last run a loop recorded in its own status collection (calendar_status, newsroom_status)."""
    d = await db.get_collection(coll).find_one({"_id": "runner"}) or {}
    return {"last_run_at": d.get("last_run_at"), "last_error": d.get("last_error")}


def runner_row(key: str, label: str, enabled: bool, paused: Any, run: dict, off_fix: str, extra: str = "") -> Dict:
    """A loop with an owner's pause switch and its own last run: Posting, Comments, News."""
    last = run.get("last_run_at")
    if paused:
        return row(key, label, WARN, "Paused by you", "Use the switch under Controls to resume")
    if not enabled:
        return row(key, label, WARN, "Switched off on the server", off_fix)
    if run.get("last_error"):
        return row(key, label, BAD, f"Last run had a problem: {str(run['last_error'])[:140]}", "Open the screen to see which item failed")
    return row(key, label, OK, ("Running" + extra) if last else "On, has not run yet")


def ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{round(h)} hours" if h < 48 else f"{round(h / 24)} days"


def loop_row(key: str, label: str, beat: Optional[dict], interval_s: Optional[float], now: datetime, off_fix: str,
             what: str) -> Optional[Dict]:
    """A background loop the pages depend on (docs/plan/seo-system.md 8a, step 1), from its heartbeat: a loop that stopped
    fails quietly (pages keep old dates), so it shows here, not only in `python -m app.worker --check` on the VM. None when the
    loop has nothing to do (`interval_s` None and no off_fix)."""
    if interval_s is None:
        return row(key, label, WARN, f"Off: {what}", off_fix) if off_fix else None
    age = heartbeats.age_s(beat, now)
    log_fix = "Restart the newsroom worker, then read its log: docker logs gcp-newsroom-1 | grep pipeline=" + key
    if heartbeats.stale(beat, interval_s, now):
        text = f"Stopped: no round for {ago(age)}" if age is not None else "Has not run since the worker started"
        return {**row(key, label, BAD, f"{text}; {what}", log_fix), "last_run_at": iso((beat or {}).get("last_ok_at"))}
    err_at, ok_at = heartbeats._aware((beat or {}).get("last_error_at")), heartbeats._aware((beat or {}).get("last_ok_at"))
    if err_at and (not ok_at or err_at > ok_at):
        return {**row(key, label, WARN, f"Last round had a problem: {str(beat.get('last_error') or '')[:140]}", log_fix),
                "last_run_at": iso(ok_at)}
    return {**row(key, label, OK, "Running"), "last_run_at": iso(ok_at)}


def loop_only_rows(components: Sequence[Component], have: Sequence[str], r: Round) -> List[Dict]:
    """A row from the heartbeat alone for each component whose module writes none. Loops that run elsewhere (`intervals` does not
    name them) say nothing."""
    out = []
    for c in components:
        mine = [n for n in c.loops if n in r.intervals]
        if c.key in have or not mine:
            continue
        on = [n for n in mine if r.intervals[n] is not None]
        if not on:
            out.append({**row(c.key, c.label, OK, "Switched off on the server"), "off": True})
            continue
        rows = [loop_row(c.key, c.label, r.beats.get(n), float(r.intervals[n] or 0), r.now, "", "its work is not being done") for n in on]
        out.append(max((x for x in rows if x), key=lambda x: (OK, WARN, BAD).index(x["status"])))
    return out


def _quiet(x: Dict, c: Component, now: datetime) -> Dict:
    at = x.get("last_output_at")
    if c.quiet_after is None or x["status"] != OK or not isinstance(at, datetime):
        return x
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    if now - at <= c.quiet_after:
        return x
    return {**x, "status": WARN, "quiet": True, "text": f"Runs, but nothing has come out for {ago((now - at).total_seconds())}",
            "fix": x["fix"] or "Open its screen: is anything approved and due? If yes, tell Claude"}


def finish(rows: Sequence[Dict], components: Sequence[Component], now: datetime) -> List[Dict]:
    """Every row with its component's group, level and `tells`; `waits_for`: the red components it needs, when it is not fine
    itself; `stops`: on a red row, what needs it."""
    by_key = {c.key: c for c in components}
    out = []
    for x in rows:
        c = by_key.get(x["key"]) or Component(x["key"], x["label"], "foundations")
        out.append({**_quiet(x, c, now), "group": c.group, "level": c.level, "tells": c.tells})
    red = {x["key"]: x["label"] for x in out if x["status"] == BAD}
    off = {x["key"] for x in out if x.get("off")}
    shown = {x["key"]: x["label"] for x in out}
    for x in out:
        c = by_key.get(x["key"])
        waits = [red[k] for k in (c.causes if c else ()) if k in red and k != x["key"]]
        x["waits_for"] = waits if x["status"] != OK else []
        x["stops"] = [shown[o.key] for o in components if x["key"] in o.needs and o.key in shown and o.key not in off] \
            if x["status"] == BAD else []
        x["last_output_at"] = iso(x.get("last_output_at"))
    return out
