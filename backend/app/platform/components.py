"""What a Health row is made of (docs/plan/system-health.md): the three statuses, the row itself, and the two rows any background
loop can have. The rows about one domain live with it, in its `health.py`; admin/watch.py gathers them for Studio's Health screen
and for the system watch.
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

from app.platform import heartbeats

OK, WARN, BAD = "ok", "warn", "bad"


@dataclass(frozen=True)
class Round:
    """What one reading of the rows is given: the database, the time (aware UTC), every loop's heartbeat and the owner's switches."""
    db: Any
    now: datetime
    beats: Dict[str, dict] = field(default_factory=dict)
    controls: Dict[str, Any] = field(default_factory=dict)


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
