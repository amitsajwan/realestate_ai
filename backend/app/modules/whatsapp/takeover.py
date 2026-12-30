"""Where the bot stops and a person takes over, on WhatsApp and the DMs (tracking/botoff.py has the rule and the why).

`bot_off` is asked before a buyer's message is answered. `hand_over` is asked after: once the bot has what it needs, its reply ends
with "our consultant will reach you shortly", the chat is marked (`handover_at`) and whoever works the lead is told it is their turn.
"""
import logging
import re
from datetime import datetime
from typing import Optional

from . import adapters, lang as L

log = logging.getLogger(__name__)

HANDOVER_LINE = {
    "en": "Our consultant will reach you shortly.",
    "hi": "हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "hinglish": "Hamare consultant jald hi aapse contact karenge.",
    "mr": "आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क करतील.",
    "mr_latn": "Aamche consultant lavkarach tumchyashi contact kartil.",
}
SAYS_IT = re.compile(r"consultant|कंसल्टेंट|कन्सल्टंट", re.I)
LINK = re.compile(r"https?://\S+")


async def bot_off(db, conv: dict) -> Optional[dict]:
    """{why, at} when a person has this buyer now; None and the bot answers. A read problem leaves the bot answering only when the
    chat itself shows nothing."""
    try:
        lead = await adapters.chat_lead(db, conv)
    except Exception:
        log.exception("takeover: lead not read")
        lead = None
    return adapters.bot_off(lead, [conv])


def our_question(conv: dict) -> bool:
    """Our own visit reminder, "how was it?" or missed-call message is waiting for an answer: the answer is still recorded and
    booked after a person has the buyer (whatsapp/appointments.py)."""
    visit, call = conv.get("visit") or {}, conv.get("callback") or {}
    if visit.get("stage") == "feedback" or (visit.get("stage") == "booked" and visit.get("reminded_at") and not visit.get("confirmed")):
        return True
    if visit.get("stage") == "when" and (visit.get("rescheduled_from") or visit.get("feedback") == "missed"):
        return True
    return bool(call.get("missed")) and call.get("stage") in ("when", "promised", "waiting")


async def hand_over(db, conv: dict, reply: Optional[str], lang: str, said: int, now: datetime) -> Optional[str]:
    """The bot's reply to send; ends with the handover line, once a buyer, when the first conversation is done. `said`: how many
    messages the buyer has sent in this chat, these ones included. A buyer whose bot a person turned back on is not handed over
    again: the person decides when to take over."""
    if conv.get("handover_at") or conv.get("role") in ("agent", "seller") or conv.get("opted_out"):
        return reply
    lead = await adapters.chat_lead(db, conv)
    if not lead or lead.get("bot_on_at"):
        return reply
    visit, call = conv.get("visit") or {}, conv.get("callback") or {}
    booked = visit.get("stage") == "booked" or call.get("stage") == "booked" or bool(conv["data"].get("callback_requested"))
    asking = visit.get("stage") == "when" or bool(conv.get("_buttons")) or "?" in LINK.sub("", reply or "")
    if call.get("stage") == "promised" and not call.get("invited"):
        call["invited"] = asking = True   # "any preferences?": their answer is still the bot's to take
    project = bool((conv.get("context") or {}).get("slug") or (conv.get("sales") or {}).get("slug"))
    if not adapters.first_talk_done(conv["data"], project=project, booked=booked, asking=asking, turns=said):
        return reply
    conv["handover_at"] = now
    conv.pop("_buttons", None)   # nothing left to tap: a person answers from here
    if booked or (reply and SAYS_IT.search(reply)):   # a booking's own words already say who calls next
        return reply
    line = L.pick(HANDOVER_LINE, lang)
    return f"{reply}\n\n{line}" if reply else line
