"""Buyers waiting for a person: every WhatsApp chat the bot handed to a person gets an owner, an alert and an escalation (5 Dec 2026
review: chats were flagged "needs human" and nothing made sure anyone acted. A Ravet buyer asked for floor plans on 30 Nov at 17:46
IST, while the bot was holding back after the owner's reply, and the next message was the bot's fallback the next afternoon).

A chat is waiting when the buyer wrote and no person has answered since, and either
  - the bot handed it to a person (data.needs_human, with a question we had not seen when the last wait closed), or
  - nobody answered at all: their message is the chat's last one (the bot stays quiet for 12 hours after a person replies from the
    Studio inbox, and a message in that hold was only an in-app line).
`since` is the buyer's latest message when the wait is first seen (the loop runs every 5 minutes, so it is that close).

Each wait (collection `lead_waits`, written only here; _id = "wa:<conversation id>") is handled by `run`, from the lead follow-ups
loop:
  ALERT_AFTER   the person the chat is with (its agent; the owner's chats: the owner) gets a Studio alert ("buyer_waiting", rings
                the phone) and a WhatsApp from our number: plain text when their own chat with us is inside WhatsApp's 24 hours,
                else the approved lead_passed_v2 card (the only template that carries a buyer's details to a person; the other
                approved ones are about posts, check-ins and enquiries)
  REMIND_AFTER  still nobody: the person is reminded ("lead_remind", 10 minutes, the spec of 6 Dec 2026)
  ESCALATE_AFTER  still nobody (30 minutes; it was 2 hours until 6 Dec 2026): the owner gets "buyer_waiting_escalated" in Studio and on WhatsApp, and the lead goes on
                the call list (due by tracking.due.call_by)
  STALE         a wait first seen this old (the backlog when this went live) goes only on the morning list
  a person writes in the chat after `since`: the wait is closed (resolved_at), and the questions seen so far are remembered so the
                same hand-off does not open it again.
Every morning after DAILY_AT (IST) the owner gets one "buyers_waiting_daily" alert listing who is waiting and since when; Studio
reads the same list (`open_waits`, GET /inbox/waiting).
"""
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Dict, Iterable, List, Optional

from app.modules.notifications.service import notify as _notify
from app.modules.tracking import botoff, numbers
from app.modules.tracking.due import call_by, followup_due, for_account, phone_hidden, worker_of

from . import handover
from .service import InboxService, _enc, _lead_digits, team_tid

log = logging.getLogger(__name__)

COLLECTION = "lead_waits"
ALERT_AFTER = timedelta(minutes=5)       # "within minutes": one loop cycle
REMIND_AFTER = timedelta(minutes=10)
ESCALATE_AFTER = timedelta(minutes=30)
STALE = timedelta(hours=6)               # a wait first seen this late is only on the morning list: no burst of alerts at once
LOOK_BACK = timedelta(days=7)            # an older chat is the daily list's, not a fresh alert's
SILENT_AFTER = timedelta(minutes=2)      # a buyer's message nobody answered for this long counts as unanswered
DAILY_AT = 9                             # IST hour of the daily list
IST = timedelta(hours=5, minutes=30)
MAX_CHATS = 500
ALERT_KIND, ESCALATED_KIND, DAILY_KIND = "buyer_waiting", "buyer_waiting_escalated", "buyers_waiting_daily"
REMIND_KIND = "lead_remind"

Notify = Callable[..., Awaitable[Optional[str]]]


def _ist(dt: datetime) -> str:
    t = dt + IST
    return f"{t.day} {t:%b}, {t:%I:%M %p}".replace(" 0", " ").replace("AM", "am").replace("PM", "pm")


def _took(d: timedelta) -> str:
    """'35 minutes', '3 hours'."""
    mins = int(d.total_seconds() // 60)
    return f"{mins} minutes" if mins < 120 else f"{mins // 60} hours"


def _person(m: dict) -> bool:
    """A message a person on our side wrote (Studio inbox); the machine's templates (check-in, follow-up) are sent_by "auto"."""
    return m.get("role") == "agent" and m.get("sent_by") not in ("auto", "materials")


def waiting_since(conv: dict, now: datetime, seen_questions: int = 0, seen_handover: Optional[datetime] = None) -> Optional[datetime]:
    """When this chat started waiting for a person, or None when it is not. `seen_questions`: how many hand-off questions the last
    closed wait had seen (a hand-off a person already answered does not count again); `seen_handover`: the same for the bot's
    handover (tracking/botoff.py)."""
    if conv.get("opted_out") or conv.get("auto_sender") or conv.get("role") == "agent":
        return None
    # a thumbs-up on our message is stored as "[reaction]" with no reply: nobody waits on it
    msgs = [m for m in conv.get("messages") or [] if isinstance(m.get("ts"), datetime) and m.get("text") != "[reaction]"]
    last_person = max((m["ts"] for m in msgs if _person(m)), default=None)
    pending = [m for m in msgs if m.get("role") == "user" and (last_person is None or m["ts"] > last_person)]
    handed_at = conv.get("handover_at")   # the bot said our consultant will reach them: they wait from that moment
    if isinstance(handed_at, datetime) and handed_at != seen_handover and (last_person is None or handed_at > last_person):
        return pending[-1]["ts"] if pending else handed_at
    if not pending:
        return None
    asked = len((conv.get("data") or {}).get("questions") or [])
    handed = bool(conv.get("needs_human")) and asked > seen_questions
    silent = msgs[-1].get("role") == "user" and now - msgs[-1]["ts"] >= SILENT_AFTER
    return pending[-1]["ts"] if handed or silent else None


def _what(conv: dict) -> str:
    """What they are waiting for: their own last message when nobody answered it, else the question the bot handed on."""
    msgs = conv.get("messages") or []
    said = next((m.get("text") for m in reversed(msgs) if m.get("role") == "user" and m.get("text")), "")
    q = ((conv.get("data") or {}).get("questions") or [""])[-1]
    return ((said if msgs and msgs[-1].get("role") == "user" else q) or said or "a message")[:140]


async def _alert_whatsapp(db, inbox: InboxService, to_agent: str, conv: dict, wait: dict, now: datetime, head: str) -> str:
    """The WhatsApp to the person: free text inside their own 24 hours with our number, else the lead_passed_v2 card. -> status."""
    prof = await inbox.reach(to_agent)
    digits = _lead_digits(prof or {})
    wa = inbox.whatsapp
    if not digits or wa is None or not getattr(wa.cfg, "phone_number_id", None):
        return "no_whatsapp"
    lead = await inbox._thread_lead("wa", conv)
    if lead and phone_hidden(lead, to_agent):
        conv, wait = {**conv, "name": numbers.redact(conv.get("name"))}, {**wait, "what": numbers.redact(wait["what"])}
    text = (f"{head}: {conv.get('name') or 'A buyer'} has waited since {_ist(wait['since'])} IST for: \"{wait['what']}\". "
            f"Reply in Studio > Inbox, or call them.")
    own = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{wa.cfg.phone_number_id}:{digits}"})
    try:
        if own and wa.in_window(own, now):
            rec = await wa._send(own, text, now)
            return rec["status"]
        if not lead:
            return "no_lead"
        card = handover.card(lead, await inbox.project_of(lead), hide_phone=phone_hidden(lead, to_agent))   # not claimed yet
        params = handover.template_params(card)
        params[3] = f"WAITING since {_ist(wait['since'])} IST: {wait['what']}"[:160].replace("\n", " ")
        sent = await inbox._tell_agent(prof, card, now, params=params)
        return sent["whatsapp_status"]
    except Exception as e:   # the Studio alert went either way
        log.warning("waiting alert WhatsApp to %s failed: %s", to_agent, type(e).__name__)
        return "failed"


class _Teller:
    """Alerts about one waiting chat for the person who should answer it."""
    def __init__(self, db, notify: Notify, now: datetime, to: str, lead: Optional[dict]):
        self.db, self.notify, self.now, self.lead = db, notify, now, lead
        self.who = worker_of(lead) if lead else to

    async def __call__(self, kind: str, text: str, ref: dict) -> None:
        if self.lead:   # a sales person, or an agent the number is hidden from: not in the words, nor in the chat's id
            _, text, ref = numbers.for_worker(self.lead, text)
        await self.notify(self.db, self.who, kind, text, ref, self.now)


async def _teller(db, inbox: InboxService, conv: dict, to: str, notify: Notify, now: datetime) -> _Teller:
    lead = await inbox._thread_lead("wa", conv)
    given = lead is not None and lead.get("agent_id") == to and (lead.get("assigned_to") or phone_hidden(lead, to))
    return _Teller(db, notify, now, to, lead if given else None)


async def _acted(db, conv: dict, since: datetime) -> bool:
    """For a chat the bot handed over: a person has logged a call or a note on the lead since, or turned the bot back on. No
    message in the chat shows either, and the alerts must stop."""
    if not conv.get("handover_at") or not conv.get("lead_id"):
        return False
    lead = await db.get_collection("contacts").find_one({"_id": conv["lead_id"]}) or {}
    done = [k.get("ts") for k in lead.get("calls") or []] + [n.get("ts") for n in lead.get("notes") or [] if botoff.person_note(n)]
    return any(isinstance(at, datetime) and at >= since for at in [*done, lead.get("bot_on_at")])


async def run(db, inbox: InboxService, owner: str, now: datetime, notify: Notify = _notify) -> Dict[str, int]:
    """One pass: open, alert, escalate and close waits. -> counts {opened, alerted, escalated, closed}."""
    waits = db.get_collection(COLLECTION)
    out = {"opened": 0, "alerted": 0, "escalated": 0, "closed": 0}
    convs = await db.get_collection("whatsapp_conversations").find({"updated_at": {"$gte": now - LOOK_BACK}}).to_list(MAX_CHATS)
    for conv in convs:
        key = f"wa:{conv['_id']}"
        try:
            wait = await waits.find_one({"_id": key})
            open_ = wait is not None and not wait.get("resolved_at")
            if open_:
                answered = any(_person(m) and isinstance(m.get("ts"), datetime) and m["ts"] > wait["since"] for m in conv.get("messages") or [])
                if answered or conv.get("opted_out") or await _acted(db, conv, wait["since"]):
                    await waits.update_one({"_id": key}, {"$set": {"resolved_at": now, "seen_questions": len((conv.get("data") or {}).get("questions") or []),
                                                                   "seen_handover": conv.get("handover_at")}})
                    out["closed"] += 1
                    continue
            else:
                since = waiting_since(conv, now, (wait or {}).get("seen_questions", 0), (wait or {}).get("seen_handover"))
                if since is None:
                    continue
                to = conv.get("passed_to") or conv.get("agent_id") or owner
                wait = {"_id": key, "conversation_id": conv["_id"], "lead_id": conv.get("lead_id"), "agent_id": to, "name": conv.get("name"),
                        "since": since, "what": _what(conv), "opened_at": now, "alerted_at": None, "reminded_at": None, "escalated_at": None, "resolved_at": None,
                        "seen_questions": (wait or {}).get("seen_questions", 0)}
                if now - since >= STALE:   # older than this when first seen (the backlog on the first run): the morning list's
                    wait.update(alerted_at=now, escalated_at=now, alert_whatsapp="stale", escalate_whatsapp="stale")
                if await waits.find_one({"_id": key}):
                    await waits.update_one({"_id": key}, {"$set": {k: v for k, v in wait.items() if k != "_id"}})
                else:
                    await waits.insert_one(wait)
                out["opened"] += 1
            # the account it is with, or that account's sales person when the lead was given to one
            tell = await _teller(db, inbox, conv, wait["agent_id"], notify, now)
            who = tell.who
            ref = {"conversation_id": conv["_id"], "lead_id": conv.get("lead_id"), "screen": f"/studio/inbox/{_enc('wa', str(conv['_id']))}"}
            if not wait.get("alerted_at") and now - wait["since"] >= ALERT_AFTER:
                await tell(ALERT_KIND,
                             f"{wait.get('name') or 'A buyer'} is waiting for a person on WhatsApp since {_ist(wait['since'])}: \"{wait['what']}\"", ref)
                status = await _alert_whatsapp(db, inbox, who, conv, wait, now, "A buyer is waiting")
                await waits.update_one({"_id": key}, {"$set": {"alerted_at": now, "alert_whatsapp": status}})
                wait["alerted_at"] = now
                out["alerted"] += 1
            if wait.get("alerted_at") and not wait.get("reminded_at") and not wait.get("escalated_at") and REMIND_AFTER <= now - wait["since"] < ESCALATE_AFTER:
                await tell(REMIND_KIND,
                             f"{wait.get('name') or 'A buyer'} is still waiting for your reply on WhatsApp: \"{wait['what']}\"", ref)
                await waits.update_one({"_id": key}, {"$set": {"reminded_at": now}})
                wait["reminded_at"] = now
            if not wait.get("escalated_at") and now - wait["since"] >= ESCALATE_AFTER:
                hours = _took(now - wait["since"])
                text = f"Still nobody has answered {wait.get('name') or 'a buyer'} on WhatsApp after {hours}: \"{wait['what']}\". Please call them now."
                if owner:
                    await notify(db, owner, ESCALATED_KIND, text, ref, now)
                if who and who != owner:
                    await tell(ESCALATED_KIND, text, ref)
                if wait["agent_id"] and wait["agent_id"] not in (who, owner):   # their sales person has it: the agent hears it too
                    hide = tell.lead is not None and phone_hidden(tell.lead, wait["agent_id"])
                    await notify(db, wait["agent_id"], ESCALATED_KIND, numbers.redact(text) if hide else text,
                                 {"lead_id": wait["lead_id"], "screen": f"/studio/leads/{wait['lead_id']}"}, now)   # the chat's id holds the number
                status = await _alert_whatsapp(db, inbox, owner, conv, wait, now, f"Waiting {hours}") if owner else "no_owner"
                if conv.get("lead_id"):
                    await followup_due(db, conv["lead_id"], call_by(now),
                                       f"Waiting for a person on WhatsApp since {_ist(wait['since'])}: {wait['what']}", at=now)
                await waits.update_one({"_id": key}, {"$set": {"escalated_at": now, "escalate_whatsapp": status}})
                out["escalated"] += 1
        except Exception:
            log.exception("waiting check failed for chat %s", conv.get("_id"))
    if owner:
        await daily(db, owner, now, notify)
    return out


async def open_waits(db, agent_id: Optional[str] = None, only: Optional[str] = None,
                     house: Optional[Iterable[str]] = None) -> List[dict]:
    """Who is waiting now, longest first: the daily list and Studio's (agent_id: only theirs; None: everyone's; `only`: the
    account's sales person, just the leads assigned to them; `house`: the house's accounts, for root presales, who do not see an agent's own buyers)."""
    q: dict = {"resolved_at": None, "conversation_id": {"$exists": True}}
    if agent_id:
        q["agent_id"] = agent_id
    rows = await db.get_collection(COLLECTION).find(q).to_list(MAX_CHATS)
    rows.sort(key=lambda w: w["since"])
    if house is not None:
        house = list(house)
        given = {l["_id"] for l in await db.get_collection("contacts").find(
            {"_id": {"$in": [w["lead_id"] for w in rows if w.get("lead_id")]}, "passed_by": {"$in": house}}).to_list(MAX_CHATS)}
        rows = [w for w in rows if w.get("agent_id") in house or w.get("lead_id") in given]
    if only:
        leads = {l["_id"]: l for l in await db.get_collection("contacts").find(
            {"_id": {"$in": [w["lead_id"] for w in rows if w.get("lead_id")]}, **for_account(agent_id or "", only)}).to_list(MAX_CHATS)}
        rows = [w for w in rows if w.get("lead_id") in leads]
        hide = {k for k, l in leads.items() if phone_hidden(l, only)}
        return [_open_row(w, team_tid(w["lead_id"], str(w["conversation_id"])), w["lead_id"] in hide) for w in rows]
    locked = await db.get_collection("contacts").find({"phone_locked.for": agent_id}).to_list(MAX_CHATS) if agent_id and rows else []
    by_id, by_phone = {l["_id"]: l for l in locked}, {l["phone"]: l for l in locked if l.get("phone")}
    out = []
    for w in rows:   # an agent the number is hidden from: not in the words, nor in the chat's id
        raw = str(w["conversation_id"])
        lead = by_id.get(w.get("lead_id")) or by_phone.get("+" + raw.rpartition(":")[2])
        out.append(_open_row(w, team_tid(lead["_id"], raw) if lead else _enc("wa", raw), lead is not None))
    return out


def _open_row(w: dict, tid: str, hide: bool = False) -> dict:
    name, what = w.get("name") or None, w.get("what") or ""
    return {"id": tid, "name": numbers.redact(name) if hide else name, "lead_id": w.get("lead_id"), "agent_id": w.get("agent_id"),
            "since": w["since"], "since_text": _ist(w["since"]) + " IST", "what": numbers.redact(what) if hide else what,
            "escalated": bool(w.get("escalated_at"))}


async def relink_lead(db, old_id: str, new_id: str, only: Optional[dict] = None) -> dict:
    """Two leads were merged (tracking.merging): the waits on chats of one are the other's. `only`: as whatsapp's relink_lead."""
    col = db.get_collection(COLLECTION)
    flt = {"lead_id": old_id, **({"_id": {"$in": only.get(COLLECTION) or []}} if only is not None else {})}
    ids = [d["_id"] for d in await col.find(flt, {"_id": 1}).to_list(None)]
    if ids:
        await col.update_many({"_id": {"$in": ids}}, {"$set": {"lead_id": new_id}})
    return {COLLECTION: ids} if ids else {}


async def daily(db, owner: str, now: datetime, notify: Notify = _notify) -> bool:
    """The morning list for the owner, once a day after DAILY_AT IST. -> True when sent (nothing when nobody waits)."""
    local = now + IST
    if local.hour < DAILY_AT:
        return False
    key = f"daily:{local.date().isoformat()}"
    waits = db.get_collection(COLLECTION)
    if await waits.find_one({"_id": key}):
        return False
    rows = await open_waits(db)
    await waits.insert_one({"_id": key, "at": now, "count": len(rows)})
    if not rows:
        return False
    lines = "; ".join(f"{r['name'] or 'A buyer'} since {r['since_text']}" for r in rows[:8])
    more = f" and {len(rows) - 8} more" if len(rows) > 8 else ""
    await notify(db, owner, DAILY_KIND, f"{len(rows)} buyer{'s' if len(rows) != 1 else ''} waiting for a person: {lines}{more}.",
                 {"screen": "/studio/inbox"}, now)
    return True
