"""Leads that read Contacted although nobody contacted them go back to New, once (owner, 27 Dec 2026: "what is new, what is contacted").

Until that day the automatic WhatsApp follow-up moved a New lead to Contacted by itself, so of 34 leads read on the board as Contacted, 23
had never had a call or a message from a person. It no longer does (inbox/service.py start); this puts the ones from before right.

Left as they are, because a person did or may have done something the record does not show:
  - any lead an agent or a sales person has, or had: they may have called from their own phone
  - a lead a person called, wrote to, noted something on, or moved to Contacted by hand

Runs at every start of the API like stages.split_lost: a moved lead no longer matches, so running it again changes nothing.
"""
import logging
from datetime import datetime, timedelta

from . import contact

log = logging.getLogger(__name__)

WITH_SOMEONE = ("passed_by", "passed_back", "assigned_to", "kept_by_agent")   # has it now, or had it and gave it back
NOT_A_PERSON = (None, "auto", "system", "whatsapp_bot", "website_chat")    # `by` of the notes the system writes
AUTO_FOLLOW_UP = timedelta(days=2)     # the follow-up date the automatic move used to set
SAME = timedelta(seconds=2)


async def _wrote_before(db, leads: list) -> set:
    """Numbers a person has written to at any time. A chat keeps only its last 20 messages; whatsapp_messages keeps them all."""
    numbers = [n for n in (contact.wa_digits(lead.get("phone")) for lead in leads) if n]
    sent = await db.get_collection("whatsapp_messages").find(
        {"wa_id": {"$in": numbers}, "direction": "out"}, {"wa_id": 1, "sent_by": 1, "status": 1}).to_list(None)
    return {m["wa_id"] for m in sent if m.get("sent_by") and m["sent_by"] not in contact.AUTOMATIC and m.get("status") != "failed"}


async def back_to_new(db, now: datetime) -> int:
    """-> how many moved."""
    contacts = db.get_collection("contacts")
    leads = [c for c in await contacts.find({"stage": "contacted"}).to_list(None)
             if not any(c.get(k) for k in WITH_SOMEONE) and not c.get("calls") and not c.get("visit_results")
             and not any(n.get("by") not in NOT_A_PERSON for n in c.get("notes") or [])]
    moved = 0
    written = await _wrote_before(db, leads) if leads else set()
    for start in range(0, len(leads), 200):
        some = leads[start:start + 200]
        convs = await contact.conversations_by_lead(db, some)
        for lead in some:
            if contact.wa_digits(lead.get("phone")) in written or contact.by_person(lead, convs[lead["_id"]]):
                continue
            unset = {"contacted_at": "", "column": ""}
            at, due = lead.get("contacted_at"), lead.get("follow_up_due_at")
            if at and due and abs(due - at - AUTO_FOLLOW_UP) <= SAME:   # the date the move set; one somebody picked stays
                unset["follow_up_due_at"] = ""
            res = await contacts.update_one({"_id": lead["_id"], "stage": "contacted"}, {
                "$set": {"stage": "new"}, "$unset": unset,
                "$push": {"stage_changes": {"from": "contacted", "to": "new", "at": now, "by": "auto",
                                            "why": "only automatic messages went out, nobody had contacted them"}}})
            moved += res.modified_count
    if moved:
        log.info("%d leads back to New: only automatic messages had gone to them", moved)
    return moved
