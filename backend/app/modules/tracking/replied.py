"""A New lead is Contacted once a person has written to the buyer in their chat, as it is once a call is logged or our approved
message goes out (owner, 22 Dec 2026: 66 buyers stood in New, some of them already answered by hand). The bot's own answers move
nothing: nobody has contacted the buyer yet."""
import logging
from datetime import datetime, timedelta
from typing import Optional

from .due import reminder_ahead

log = logging.getLogger(__name__)

NEXT_FOLLOW_UP = timedelta(days=2)


async def replied(db, lead_id: str, by: Optional[str], now: datetime) -> bool:
    """`now` is the message's time: delivery.undelivered finds this move by it, should WhatsApp fail to deliver the message.
    True when the lead moved."""
    contacts = db.get_collection("contacts")
    lead = await contacts.find_one({"_id": lead_id})
    if not lead or (lead.get("stage") or "new") != "new":
        return False
    res = await contacts.update_one({"_id": lead_id, "stage": lead.get("stage")}, {
        "$set": {"stage": "contacted", "contacted_at": now, "last_activity_at": now,
                 # a time a person picked stands
                 "follow_up_due_at": reminder_ahead(lead, now) or now + NEXT_FOLLOW_UP},
        "$push": {"stage_changes": {"from": "new", "to": "contacted", "at": now, "by": by, "why": "replied in the chat"}}})
    return bool(getattr(res, "matched_count", 1))
