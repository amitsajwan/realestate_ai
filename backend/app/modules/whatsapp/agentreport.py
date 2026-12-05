"""The agent's report on a lead we passed (owner, 5 Dec 2026: 53 leads passed to House Deal, 49 cards read, and not one word back,
in Studio or on WhatsApp; their office phone has no Studio login, and the card gave no way to answer).

inbox.followups sends the approved template TEMPLATE from our number to the number the pass card went to, once per pass, some
hours after it (InboxService.ask_agent_report). Its three buttons answer here. A tap arrives as a "button" message whose context is
the template we sent (`report_lead` on that record names the lead):
  - SPOKE: they reached the buyer. Logged on the lead as a call that was picked up; a New lead becomes Contacted.
  - NO_ANSWER: they called, nobody picked up. Logged as a call with no answer; the buyer is still waiting, so the lead stays on the
    owner's Act now (inbox/promises.py: only a call picked up closes what the buyer asked for).
  - NOT_INTERESTED: they spoke and the buyer is not looking. Logged as a call picked up, with the note; a person closes the lead.
Each answer is kept on the lead (`agent_report`) with a note saying who told us and how, which the owner's board shows.
"""
import logging
from datetime import datetime
from typing import Optional

from . import adapters

log = logging.getLogger(__name__)

TEMPLATE = "lead_report_v1"   # UTILITY, submitted 2026-12-05; BODY must match Meta's copy word for word
BODY = ("Avasetu passed you a buyer on {}: {}, asking about {}.\n\n"
        "Did you reach them? Tap one answer below. It goes on the buyer's lead, so we know who is still waiting for a call.\n\n"
        "Avasetu team")
SPOKE, NO_ANSWER, NOT_INTERESTED = "Spoke to them", "No answer", "Not interested"
BUTTONS = (SPOKE, NO_ANSWER, NOT_INTERESTED)
ANSWERS = {SPOKE: "spoke", NO_ANSWER: "no_answer", NOT_INTERESTED: "not_interested"}
NOTES = {"spoke": "spoke to the buyer", "no_answer": "called, no answer", "not_interested": "spoke to the buyer, not interested"}
REPLIES = {
    "spoke": "Thank you, noted on the lead.",
    "no_answer": "Thank you, noted. Please try them again today.",
    "not_interested": "Thank you, noted on the lead. We will not chase this buyer for you.",
}


def answer_of(text: str) -> Optional[str]:
    """'spoke' | 'no_answer' | 'not_interested' for a tap on one of the buttons; None for anything else."""
    return ANSWERS.get((text or "").strip())


async def answer(db, conv: dict, asked: dict, text: str, now: datetime) -> Optional[str]:
    """The reply to a tap on the report's buttons (None when it is not one): records it on the template's record and the lead."""
    key = answer_of(text)
    lead_id = asked.get("report_lead")
    if not key or not lead_id:
        return None
    await db.get_collection("whatsapp_messages").update_one({"_id": asked["_id"]}, {"$set": {"report_answer": key, "report_answered_at": now}})
    who = asked.get("report_agent_name") or "The agent"
    lead = await adapters.record_agent_report(db, lead_id, key, asked.get("report_agent") or conv.get("agent_id"),
                                              f"{who} on WhatsApp: {NOTES[key]}", now)
    if lead is None:
        log.info("agent report: lead %s is gone", lead_id)
    return REPLIES[key]
