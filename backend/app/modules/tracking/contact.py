"""Contact status of a lead: has anyone on our side reached them, and who is waiting for whom (owner, 2026-10-23: two form leads sat
unanswered for 10 hours and 3 days and nothing in Studio said so).

Worked out from what is already stored, never typed in:
  whatsapp_conversations  by lead_id, or by the lead's mobile on our number (read only; owned by the whatsapp module)
  dm_conversations        by lead_id (Messenger / Instagram)
  chat_sessions           by the number the visitor gave in the website chat
  contacts.calls          calls a person logged on the lead ("Answered" / "No answer")

States, from the latest thing that happened:
  not_contacted  nothing sent, no call, still New (at = when the lead came in)
  waiting_you    their message is the last one: nobody answered it (bot held back, or a person has to)
  no_reply       we wrote (bot, person or follow-up template) and they never wrote back
  no_answer      the last thing is a call nobody picked up
  in_touch       they wrote and the last word is ours (by = bot or you), or a call was answered
  not_delivered  the last thing is our WhatsApp message that Meta could not deliver (status failed, `error` says why): call them
  contacted      moved past New by hand, with nothing here to show how
  closed         won, lost or not interested

`person` beside the state: whether a person on our side ever tried them, by a call (picked up or not), a message they wrote, a
note of what they did (Act now's Mark done keeps one), or by moving the lead on by hand. False while only the bot and automatic messages have answered: such a lead is still New (owner, 27 Dec
2026), and the card says nobody has called.
"""
import re
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from .stages import CLOSED

THEM = {"user", "in"}
MAX = 1000
MAX_CHATS = 5000                    # chats with a message in the last weeks, and their leads
SAME_SEND = timedelta(seconds=2)    # one clock reading, stored twice; Mongo keeps milliseconds
PERSON = {"agent", "human", "person"}
AUTOMATIC = ("auto", "materials", "alert")    # `sent_by` of what the system sends by itself, whatever role it is stored under
HANDOVER_FIELDS = {"handover_at": 1, "person_at": 1, "team_at": 1, "human_until": 1}   # tracking/botoff.py
WA_FIELDS = {"messages": 1, "lead_id": 1, "wa_id": 1, "data.visit_feedback": 1, **HANDOVER_FIELDS}


NOT_A_PERSON = (None, "auto", "system", "whatsapp_bot", "website_chat")    # `by` of the notes the system writes
HANDED_OVER = ("Assigned to ", "Taken back from ", "Not assigned: ", "Moved from ", "Merged with ", "Removed a wrong call entry")
MARKED = "Marked done on the lead board"          # what a lead given to somebody shows of the owner's Mark done, whose words are the owner's
NO_CONTACT = f"{MARKED}, nobody contacted"        # the same when those words tell of no contact ("Repeated lead")
# a note about the record, and one that only says what to do: neither is a human contacting the buyer (owner, 27 Dec 2026: "Contacted is
# when human contacts")
_RECORD = re.compile(r"\b(repeat(ed)?|duplicate|same|test|wrong) (lead|enquiry|entry)\b|\bduplicate\b", re.I)
_REACHED = re.compile(r"\b(call(ed|ing)?|rang|ring\w*|rign\w*|spoke|talk\w*|said|says|msg|messaged?|sent|received|connected|respond\w*)\b", re.I)
_TO_DO = re.compile(r"(please|pls|need to|have to|to (call|send|share)|share|send|assign|check|follow ?up|call (him|her|them|back|the|this))\b", re.I)


def wa_digits(phone) -> Optional[str]:
    """'+91 98765 43210' -> '919876543210'; '+971501234567' -> '971501234567'; None for anything
    else (same rule as the inbox)."""
    d = re.sub(r"\D", "", str(phone or ""))
    if str(phone or "").strip().startswith("+") and not d.startswith("91"):   # from abroad, stored with its country code
        return d if 8 <= len(d) <= 15 else None
    if len(d) == 10 and d[0] in "6789":
        d = "91" + d
    return d if len(d) == 12 and d.startswith("91") and d[2] in "6789" else None


def spellings(phone) -> List[str]:
    """The ways a number may be stored, the given one first."""
    raw = str(phone or "").strip()
    if not raw:
        return []
    digits = wa_digits(raw)
    if not digits:
        return [raw]
    out = [raw, f"+{digits}", digits]
    if len(digits) == 12 and digits.startswith("91"):
        local = digits[2:]
        out += [local, f"0{local}", f"+91 {local}", f"{local[:5]} {local[5:]}", f"+91 {local[:5]} {local[5:]}"]
    return list(dict.fromkeys(out))


def _who(m: dict) -> str:
    role = m.get("role") or ""
    if role in THEM:
        return "them"
    if m.get("sent_by") in AUTOMATIC:   # stored with the role "agent": 26 of 38 New leads read "We wrote" (27 Dec 2026)
        return "bot"
    return "you" if role in PERSON or m.get("sent_by") in ("owner", "agent", "person") else "bot"


def _failed(m: dict) -> bool:
    return m.get("status") == "failed" and _who(m) != "them"


def _touches(convs: List[dict], calls: List[dict]) -> List[dict]:
    """What reached someone, oldest first. A message of ours that failed reached nobody (18 Dec 2026: an undelivered welcome
    read "You messaged on WhatsApp"); undelivered() lists those."""
    out = [{"who": _who(m), "at": m["ts"], "channel": c["channel"]}
           for c in convs for m in (c["doc"].get("messages") or []) if isinstance(m.get("ts"), datetime) and not _failed(m)]
    out += [{"who": "call", "at": k["ts"], "answered": k.get("outcome") == "answered", "channel": "call"}
            for k in calls if isinstance(k.get("ts"), datetime)]
    return sorted(out, key=lambda t: t["at"])


def moved_by_itself(contact: dict, convs: List[dict]) -> bool:
    """Contacted only because an automatic message went out, as happened until 27 Dec 2026."""
    if contact.get("stage") != "contacted":
        return False
    move = next((m for m in reversed(contact.get("stage_changes") or []) if m.get("to") == "contacted"), None)
    if move and move.get("by"):
        return move["by"] == "auto"
    at = contact.get("contacted_at")    # from before a move kept who made it: the message and the move share one clock reading
    return isinstance(at, datetime) and any(
        m.get("sent_by") in AUTOMATIC and isinstance(m.get("ts"), datetime) and abs(m["ts"] - at) <= SAME_SEND
        for c in convs for m in c["doc"].get("messages") or [])


def worked_note(note: dict) -> bool:
    """A note in which somebody says what they did with the buyer ("Talk done", "Ringing"). Not one the system wrote, nor the line kept
    when a lead changes hands. 27 Dec 2026: six buyers the desk had rung, noted only like this, read "nobody has called"."""
    by, text = note.get("by"), (note.get("text") or "").strip()
    if not text or by in NOT_A_PERSON or str(by).startswith("assistant:") or text.startswith((*HANDED_OVER, NO_CONTACT)):
        return False
    return tells_of_contact(text)


def tells_of_contact(text: str) -> bool:
    """Whether the words of a note or a Mark done can stand for a human having contacted the buyer: any do, but for the two kinds above."""
    done = text.startswith("Done: ")
    text = text.removeprefix("Done: ").strip()
    if not done and _TO_DO.match(text):
        return False
    return not _RECORD.search(text) or bool(_REACHED.search(text))


def tried_at(contact: dict, convs: List[dict]) -> List[datetime]:
    """When a human on our side called, wrote to, or noted a contact with this buyer, oldest first."""
    times = [t["at"] for t in _touches(convs, contact.get("calls") or []) if t["who"] in ("you", "call")]
    return sorted(times + [n["ts"] for n in contact.get("notes") or [] if worked_note(n) and isinstance(n.get("ts"), datetime)])


def by_person(contact: dict, convs: List[dict]) -> bool:
    """Whether a person on our side ever tried this buyer."""
    if any(t["who"] in ("you", "call") for t in _touches(convs, contact.get("calls") or [])):
        return True
    if any(worked_note(n) for n in contact.get("notes") or []):
        return True
    return (contact.get("stage") or "new") != "new" and not moved_by_itself(contact, convs)


def state_of(contact: dict, convs: List[dict]) -> dict:
    """`noted_at`: when a human noted a contact ("Talk done") after the last message or call on record: then that is the last thing that
    happened, not the bot's message before it (27 Dec 2026: a buyer House Deal had spoken to read "Bot wrote")."""
    out = {**_state(contact, convs), "person": by_person(contact, convs)}
    handed = handed_over(contact, convs)   # the bot's "our consultant will reach you" is not an answer: they wait for a person
    if handed and out["state"] in ("in_touch", "no_reply", "not_contacted"):
        out = {**out, "state": "waiting_you", "at": handed["at"], "by": "them", "channel": handed["channel"]}
    noted = max((n["ts"] for n in contact.get("notes") or [] if worked_note(n) and isinstance(n.get("ts"), datetime)), default=None)
    return {**out, "noted_at": noted} if noted and (not out["at"] or noted > out["at"]) else out


def handed_over(contact: dict, convs: List[dict]) -> Optional[dict]:
    """{at, channel} when the bot handed this buyer to a person (tracking/botoff.py) and nobody has written, called or noted a
    contact since; None when nobody is waiting, or a person turned the bot back on."""
    on = contact.get("bot_on_at") or datetime.min
    marks = [(c["doc"]["handover_at"], c["channel"]) for c in convs
             if isinstance(c["doc"].get("handover_at"), datetime) and c["doc"]["handover_at"] > on]
    if not marks:
        return None
    at, channel = max(marks)
    return None if any(t >= at for t in tried_at(contact, convs)) else {"at": at, "channel": channel}


def _state(contact: dict, convs: List[dict]) -> dict:
    stage = contact.get("stage") or "new"
    if stage in CLOSED:
        return {"state": "closed", "at": None, "by": None, "channel": None}
    touches = _touches(convs, contact.get("calls") or [])
    lost = undelivered(convs)
    if lost and (not touches or lost["at"] > touches[-1]["at"]):
        return {"state": "not_delivered", "at": lost["at"], "by": lost["who"], "channel": lost["channel"], "error": lost["error"]}
    if not touches:
        if stage == "new":
            return {"state": "not_contacted", "at": contact.get("created_at"), "by": None, "channel": None}
        return {"state": "contacted", "at": contact.get("contacted_at"), "by": "you", "channel": None}
    last = touches[-1]
    if last["who"] == "them":
        return {"state": "waiting_you", "at": last["at"], "by": "them", "channel": last["channel"]}
    if last["who"] == "call":
        return {"state": "in_touch" if last["answered"] else "no_answer", "at": last["at"], "by": "you", "channel": "call"}
    heard = any(t["who"] == "them" or (t["who"] == "call" and t["answered"]) for t in touches)
    return {"state": "in_touch" if heard else "no_reply", "at": last["at"], "by": last["who"], "channel": last["channel"]}


def undelivered(convs: List[dict]) -> Optional[dict]:
    """Our latest message that failed to arrive: {who, at, channel, error}, or None."""
    lost = [{"who": _who(m), "at": m["ts"], "channel": c["channel"], "error": m.get("error") or ""}
            for c in convs for m in (c["doc"].get("messages") or []) if isinstance(m.get("ts"), datetime) and _failed(m)]
    return max(lost, key=lambda t: t["at"]) if lost else None


def last_heard(convs: List[dict]) -> Optional[datetime]:
    """When the buyer last wrote on any channel; None when they never have."""
    h = heard(convs)
    return h["at"] if h else None


def heard(convs: List[dict]) -> Optional[dict]:
    """The buyer's latest message on any channel: {at, channel}, or None when they never wrote."""
    them = [t for t in _touches(convs, []) if t["who"] == "them"]
    return {"at": them[-1]["at"], "channel": them[-1]["channel"]} if them else None


async def leads_in_chats(db, since: datetime, mine: dict) -> List[dict]:
    """The leads (of `mine`) with a chat that has a message since `since`, for Act now to pick the unanswered from. Read off the chats,
    because not every message moves the lead: a website visitor's later ones did not, so a lead that had been quiet stayed out of sight.
    A chat that names no lead, or one that is gone, is matched by its number; conversations_by_lead says whose each message is."""
    col = db.get_collection
    chats = []
    for name in ("whatsapp_conversations", "dm_conversations", "chat_sessions"):
        chats += await col(name).find({"messages.ts": {"$gte": since}}, {"lead_id": 1, "wa_id": 1, "data.phone": 1}).to_list(MAX_CHATS)
    named = list({d["lead_id"] for d in chats if d.get("lead_id")})
    real = [d["_id"] for d in await col("contacts").find({"_id": {"$in": named}}, {"_id": 1}).to_list(len(named) + 5)]
    loose = [d for d in chats if d.get("lead_id") not in set(real)]
    numbers = [f"+{d['wa_id']}" if d.get("wa_id") else (d.get("data") or {}).get("phone") for d in loose]
    ways = list({way for number in numbers for way in spellings(number)})
    return await col("contacts").find({**mine, "$or": [{"_id": {"$in": real}}, {"phone": {"$in": ways}},
                                                       {"other_phones": {"$in": ways}}]}).to_list(MAX_CHATS)


def _site_lead(leads: List[dict], site: Optional[str]) -> Optional[str]:
    """Which of one number's leads a chat on an account's website is: the account's own, else one it passed on. Never another's."""
    for field in ("agent_id", "passed_by"):
        found = [c["_id"] for c in leads if c.get(field) == site]
        if found:
            return found[-1]
    return None


async def conversations_by_lead(db, contacts: List[dict]) -> Dict[str, List[dict]]:
    """{lead id: [{channel, doc}]} for the given leads, three reads in all (the leads list asks for up to 200 at once)."""
    ids = [c["_id"] for c in contacts]
    digits = {wa_digits(p): c["_id"] for c in contacts for p in [*(c.get("other_phones") or []), c.get("phone")] if wa_digits(p)}
    out: Dict[str, List[dict]] = {i: [] for i in ids}
    if not ids:
        return out
    col = db.get_collection
    wa = await col("whatsapp_conversations").find({"lead_id": {"$in": ids}}, WA_FIELDS).to_list(MAX)
    seen = {d["_id"] for d in wa}
    wa += [d for d in await col("whatsapp_conversations").find({"wa_id": {"$in": list(digits)}}, WA_FIELDS).to_list(MAX)
           if d["_id"] not in seen]
    for d in wa:
        lid = d.get("lead_id") if d.get("lead_id") in out else digits.get(d.get("wa_id"))
        if lid in out:
            out[lid].append({"channel": "whatsapp", "doc": d})
    for d in await col("dm_conversations").find({"lead_id": {"$in": ids}}, {"messages": 1, "lead_id": 1, "platform": 1, **HANDOVER_FIELDS}).to_list(MAX):
        out[d["lead_id"]].append({"channel": d.get("platform") or "messenger", "doc": d})
    # website chats: by the lead they name, else by the number given in them, on the site of the account that holds or passed the lead
    holders = list({x for c in contacts for x in (c["agent_id"], c.get("passed_by")) if x})
    profs = await col("agent_public_profiles").find({"agent_id": {"$in": holders}}, {"slug": 1, "agent_id": 1}).to_list(MAX)
    sites = {p["slug"]: p["agent_id"] for p in profs if p.get("slug")}
    numbered: Dict[str, List[dict]] = {}
    for c in contacts:
        for way in {w for p in (c.get("phone"), *(c.get("other_phones") or [])) for w in spellings(p)}:
            numbered.setdefault(way, []).append(c)
    wanted = [{"lead_id": {"$in": ids}}, {"agent_slug": {"$in": list(sites)}, "data.phone": {"$in": list(numbered)}}]
    for d in await col("chat_sessions").find({"$or": wanted}, {"messages": 1, "data.phone": 1, "lead_id": 1, "agent_slug": 1,
                                                              **HANDOVER_FIELDS}).to_list(MAX):
        lid = d.get("lead_id") if d.get("lead_id") in out else _site_lead(
            numbered.get((d.get("data") or {}).get("phone")) or [], sites.get(d.get("agent_slug")))
        if lid:
            out[lid].append({"channel": "website", "doc": d})
    return out
