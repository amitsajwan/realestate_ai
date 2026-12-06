"""A lead that something waits on goes to the top of its agent's call list (Today's follow-ups read follow_up_due_at): the one
place outside a person's own edit that moves a lead's due time, so the contacts collection keeps one writer (ARCHITECTURE §4)."""
import logging
from datetime import datetime

log = logging.getLogger(__name__)


async def followup_due(db, lead_id: str, due: datetime, why: str) -> bool:
    """Due no later than `due`, with `why` as a note (by "system"). -> False when the lead is gone or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or doc.get("stage") in ("won", "lost"):
        return False
    changes = {}
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > due:
        changes["follow_up_due_at"] = due
    note = {"text": why[:300], "ts": due, "stage": doc.get("stage"), "by": "system"}
    await contacts.update_one({"_id": lead_id}, {"$set": changes, "$push": {"notes": note}} if changes else {"$push": {"notes": note}})
    return True


async def add_note(db, lead_id: str, text: str, by: str, now: datetime) -> bool:
    """A handover note on a lead from outside a person's own edit (the Studio assistant, with the owner's yes in chat). -> False
    when the lead is gone."""
    text = " ".join((text or "").split())[:300]
    if not text:
        return False
    res = await db.get_collection("contacts").update_one(
        {"_id": lead_id}, {"$push": {"notes": {"text": text, "ts": now, "by": by[:60]}}, "$set": {"last_activity_at": now}})
    return bool(getattr(res, "matched_count", 0))
