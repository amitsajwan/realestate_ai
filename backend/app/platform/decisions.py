"""The decision log: which automatic choice a loop made, from what, and what came of it later, in one place.

Several loops already learn from their own results (the SEO page doctor from `seo_actions`, the radar's bandit, the ad-reel
formats, post insights), each in its own store. This log does not replace them and decides nothing: a loop that adopts it
writes one `decisions` row when it chooses, and one `decision_outcomes` row each time it measures that choice afterwards, so a
question like "which rule version did better" can be asked across loops without reading each loop's own collection.

  decisions          {_id, kind ("seo_fix"), subject (a page path, a lead id), choice, options, inputs, version, at}
  decision_outcomes  {decision_id, metric, value, at}: append-only, a decision may get several over time

Both are append-only and expire after KEEP_DAYS (core/indexes.py). Writing here never raises into the caller: a log must
never cost the decision it records, so a failed write is logged and answered with None.
"""
import logging
import uuid
from datetime import datetime
from typing import Any, Optional

log = logging.getLogger(__name__)

DECISIONS = "decisions"
OUTCOMES = "decision_outcomes"
KEEP_DAYS = 400   # long enough to compare a season with the same one a year later


async def record(db, kind: str, subject: str, choice: Any, *, inputs: Optional[dict] = None, options: Optional[list] = None,
                 version: Optional[str] = None, now: datetime) -> Optional[str]:
    """Log one choice; its id (a string, so a loop can keep it on its own record), or None when it could not be written."""
    if not kind or subject in (None, ""):
        log.warning("decision not recorded: kind and subject are needed (kind=%r)", kind)
        return None
    doc = {"_id": uuid.uuid4().hex, "kind": kind, "subject": str(subject), "choice": choice, "options": options,
           "inputs": inputs or {}, "version": version, "at": now}
    try:
        await db.get_collection(DECISIONS).insert_one(doc)
    except Exception:   # the loop goes on with its choice whatever happens here
        log.exception("decision not recorded (%s %s)", kind, subject)
        return None
    return doc["_id"]


async def outcome(db, decision_id: Optional[str], metric: str, value: Any, *, now: datetime) -> bool:
    """Append one measured result of a decision. False (never an exception) when there is no id or the write failed."""
    if not decision_id or not metric:
        return False
    try:
        await db.get_collection(OUTCOMES).insert_one({"decision_id": decision_id, "metric": metric, "value": value, "at": now})
    except Exception:
        log.exception("decision outcome not recorded (%s %s)", decision_id, metric)
        return False
    return True


async def decisions_of(db, kind: str, subject: Optional[str] = None, limit: int = 500) -> list[dict]:
    """The decisions of one kind (and subject), newest first: how other code reads the log."""
    flt: dict = {"kind": kind}
    if subject is not None:
        flt["subject"] = subject
    return await db.get_collection(DECISIONS).find(flt).sort("at", -1).limit(limit).to_list(limit)


async def outcomes_of(db, decision_id: str) -> list[dict]:
    """Every measured result of one decision, oldest first."""
    return await db.get_collection(OUTCOMES).find({"decision_id": decision_id}).sort("at", 1).to_list(None)
