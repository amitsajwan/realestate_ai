"""A WhatsApp message Meta took and then could not deliver (its status webhook says "failed", e.g. 131026: the number is not on
WhatsApp or takes no messages from businesses).

18 Dec 2026: a form lead read "Contacted" and "You messaged on WhatsApp 29m ago" while the only message to her had failed 11 seconds
after it went out. Sending moves a New lead to Contacted at once (inbox/service.py start), because Meta's answer comes later. When
the failed message is the one that moved it, the lead goes back to New, so it reads again as someone nobody has reached. A lead a
person moved some other way (a call, by hand) keeps its stage.
"""
import logging
from datetime import datetime, timedelta

log = logging.getLogger(__name__)

# the send stores the lead's contacted_at and the message's time from one clock reading; Mongo keeps milliseconds
SAME_SEND = timedelta(seconds=2)


async def undelivered(db, lead_id: str, sent_at: datetime, error: str, now: datetime) -> bool:
    """Undo the move to Contacted that the failed message at `sent_at` made. True when the lead went back to New."""
    contacts = db.get_collection("contacts")
    c = await contacts.find_one({"_id": lead_id}, {"stage": 1, "contacted_at": 1})
    if not c or c.get("stage") != "contacted" or not isinstance(c.get("contacted_at"), datetime):
        return False
    if abs(c["contacted_at"] - sent_at) > SAME_SEND:
        return False
    await contacts.update_one({"_id": lead_id, "stage": "contacted"}, {
        "$set": {"stage": "new"},
        "$unset": {"contacted_at": "", "follow_up_due_at": ""},
        "$push": {"stage_changes": {"from": "contacted", "to": "new", "at": now, "by": "auto",
                                    "why": f"WhatsApp did not deliver: {error}"[:200]}}})
    log.info("lead %s back to New: its WhatsApp message was not delivered", lead_id)
    return True
