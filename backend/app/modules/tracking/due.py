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
