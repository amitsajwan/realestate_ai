"""Booked times kept: a call back, a site visit and a promise to send something each get a reminder at their time and a check after
it (docs/plan/buyer-asks.md step 4; 14 Dec 2026 review: three buyers told our check-in "nobody called", and the bot could book a
time that nothing would remind anyone of).

From the lead follow-ups loop (every 5 minutes), each booking on a lead (`callback_at`/`callback_end`, `visit_request.start/end`,
set by whatsapp/adapters.add_lead_task) or on a WhatsApp chat (`promise.due_at`, whatsapp/materials._promise) goes:

  call    CALL_REMIND before its start: the person the lead is with (passed_to, else its agent, else the owner) gets a Studio alert
          and a WhatsApp ("Call X now"), and the lead is due at the start.
          MISSED_AFTER past its end with no call that connected and nothing a person wrote: the buyer is told on WhatsApp (sorry,
          or "we tried, it didn't connect", whatsapp/appointments.missed_call) with the next times to pick; the owner and the
          person get "callback_missed", and the lead is due now.
  visit   the morning of the visit (VISIT_REMIND before its start, not before REMIND_FROM IST): the buyer gets the time, the map pin
          and Confirmed / Change time; the person gets "visit_today". FEEDBACK_AFTER past its end (in the evening: the next morning)
          the buyer is asked how it went.
  send    a promised brochure, plan or price sheet: sent by itself as soon as the project's page has it (whatsapp/appointments.
          deliver_owed); else the person is reminded PROMISE_REMIND before it is due, and the owner is told
          PROMISE_LATE after it if no person has written in the chat since.

The buyer's messages are free text, so they go only inside WhatsApp's 24 hours; outside them the person is told to call instead.
A booking first seen after STALE is only marked (the backlog on the first run: no burst of messages). Each step runs once: the
collection `lead_appointments` (written only here) keeps what was done for each booking (_id "<kind>:<lead or chat>:<time>").
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from app.modules.areastats import materials as page_materials
from app.modules.notifications.service import notify as _notify
from app.modules.tracking import numbers
from app.modules.tracking.due import followup_due, phone_hidden
from app.modules.tracking.stages import is_closed
from app.modules.whatsapp import appointments as wa

from . import handover
from .service import InboxService, _lead_digits, lead_slug
from .waiting import IST, Notify, _person

log = logging.getLogger(__name__)

COLLECTION = "lead_appointments"
CALL_REMIND = timedelta(minutes=10)
MISSED_AFTER = timedelta(minutes=30)
CALL_GRACE = timedelta(minutes=30)       # a call logged this long before the window still keeps it (they rang a little early)
VISIT_REMIND = timedelta(hours=2)
REMIND_FROM = (8, 30)                    # IST: no reminder before this in the morning
FEEDBACK_AFTER = timedelta(hours=2)
FEEDBACK_UNTIL = 20                      # IST hour: a later "how was it?" waits for the next morning
FEEDBACK_MORNING = (10, 30)
PROMISE_REMIND = timedelta(minutes=30)
PROMISE_LATE = timedelta(minutes=30)
STALE = timedelta(hours=6)
LOOK_BACK = timedelta(days=2)
MAX = 300

CALL_DUE, CALL_MISSED, VISIT_TODAY, PROMISE_DUE, PROMISE_LATE_KIND = (
    "callback_due", "callback_missed", "visit_today", "promise_due", "promise_late")


def _ist(dt: datetime) -> str:
    t = dt + IST
    return f"{t.day} {t:%b}, {t:%I:%M %p}".replace(" 0", " ").replace("AM", "am").replace("PM", "pm")


def _at_local(day_of: datetime, hm: Tuple[int, int]) -> datetime:
    """That IST clock time on the IST day of `day_of`, as naive UTC."""
    local = (day_of + IST).replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    return local - IST


def visit_remind_at(start: datetime) -> datetime:
    return max(start - VISIT_REMIND, min(_at_local(start, REMIND_FROM), start))


def feedback_at(end: datetime) -> datetime:
    at = end + FEEDBACK_AFTER
    if (at + IST).hour >= FEEDBACK_UNTIL:
        return _at_local(at + timedelta(days=1), FEEDBACK_MORNING)
    return at


def call_outcome(lead: dict, convs: List[dict], since: datetime) -> Optional[str]:
    """What happened to a booked call since `since`: 'call' (one that connected), 'message' (a person wrote in the chat), 'tried' (a
    call logged that did not connect), else None."""
    calls = [k for k in lead.get("calls") or [] if isinstance(k.get("ts"), datetime) and k["ts"] >= since]
    if any(k.get("outcome") == "answered" for k in calls):
        return "call"
    if any(_person(m) and isinstance(m.get("ts"), datetime) and m["ts"] >= since for c in convs for m in c.get("messages") or []):
        return "message"
    return "tried" if calls else None


def _cannot(status: str) -> str:
    """Why the buyer got nothing from us, for the person's alert."""
    if status == "no_chat":
        return "they have no WhatsApp chat with us (a website lead)"
    if status == "refused":
        return "WhatsApp lets us message them only within 24 hours of their last message"
    return "our WhatsApp message to them did not go"


def _worker(lead: dict) -> Optional[str]:
    """Who keeps the lead's booking: the sales person the agent gave it to, else the agent it was passed to, else its account."""
    return lead.get("assigned_to") or lead.get("passed_to") or lead.get("agent_id")


def _key(kind: str, ref: str, at: datetime) -> str:
    return f"{kind}:{ref}:{at:%Y%m%d%H%M}"


async def _buyer_chat(db, lead_id: str) -> Optional[dict]:
    """The buyer's own WhatsApp chat with us for this lead (the one they wrote in last)."""
    convs = await db.get_collection("whatsapp_conversations").find({"lead_id": lead_id}).to_list(5)
    convs = [c for c in convs if c.get("role") != "agent"]
    return max(convs, key=lambda c: c.get("last_inbound_at") or datetime.min) if convs else None


async def _tell(db, inbox: InboxService, to: str, lead: Optional[dict], text: str, line: str, now: datetime) -> str:
    """The person's WhatsApp: free text inside their own 24 hours with our number, else the lead_passed_v2 card with `line` as its
    note (as inbox.waiting). -> status."""
    prof = await inbox.reach(to)
    digits = _lead_digits(prof or {})
    wa_svc = inbox.whatsapp
    if not digits or wa_svc is None or not getattr(wa_svc.cfg, "phone_number_id", None):
        return "no_whatsapp"
    own = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{wa_svc.cfg.phone_number_id}:{digits}"})
    try:
        if own and wa_svc.in_window(own, now):
            return (await wa_svc._send(own, text, now))["status"]
        if not lead:
            return "no_lead"
        card = handover.card(lead, await inbox.project_of(lead), hide_phone=phone_hidden(lead, to))
        params = handover.template_params(card)
        params[3] = line[:160].replace("\n", " ")
        return (await inbox._tell_agent(prof, card, now, params=params))["whatsapp_status"]
    except Exception as e:   # the Studio alert went either way
        log.warning("appointment WhatsApp to %s failed: %s", to, type(e).__name__)
        return "failed"


async def _alert(db, inbox, notify: Notify, to_list, kind: str, text: str, line: str, lead: Optional[dict], ref: dict, now: datetime) -> str:
    """Studio alert to each, and one WhatsApp each. -> the WhatsApp statuses, joined."""
    out = []
    for to in dict.fromkeys(x for x in to_list if x):
        said, short, opens = text, line, ref
        # the agent's sales person, in their chair; and for them or the agent, no number they may not see (the chat's id holds it too)
        if lead and (to == lead.get("assigned_to") or phone_hidden(lead, to)):
            _, said, opens = numbers.for_worker(lead, text)
            short = numbers.redact(line) if phone_hidden(lead, to) else line
        await notify(db, to, kind, said, opens, now)
        out.append(await _tell(db, inbox, to, lead, said, short, now))
    return ",".join(out) or "nobody"


async def _state(col, key: str, doc: dict, now: datetime) -> Tuple[dict, bool]:
    st = await col.find_one({"_id": key})
    if st:
        return st, False
    st = {"_id": key, "seen_at": now, **doc}
    await col.insert_one(st)
    return st, True


async def _calls(db, inbox, owner: str, now: datetime, notify: Notify, out: Dict[str, int]) -> None:
    col = db.get_collection(COLLECTION)
    leads = await db.get_collection("contacts").find(
        {"callback_at": {"$gte": now - LOOK_BACK, "$lte": now + CALL_REMIND}}).to_list(MAX)
    for lead in leads:
        start, end = lead["callback_at"], lead.get("callback_end") or lead["callback_at"]
        if is_closed(lead):
            continue
        try:
            st, new = await _state(col, _key("call", lead["_id"], start), {"kind": "call", "lead_id": lead["_id"], "start": start, "end": end}, now)
            if new and now - end > STALE:
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "closed_at": now, "outcome": "stale"}})
                continue
            if st.get("closed_at"):
                continue
            to = _worker(lead) or owner
            who = lead.get("name") or "A buyer"
            conv = await _buyer_chat(db, lead["_id"])
            ref = {"lead_id": lead["_id"], **({"conversation_id": conv["_id"]} if conv else {})}
            when = wa.said(start, end, now)
            if not st.get("reminded_at") and now >= start - CALL_REMIND:
                text = f"Call {who} now: they asked us to call {when}. Log the call in Studio when done."
                status = await _alert(db, inbox, notify, [to], CALL_DUE, text, f"CALL NOW: booked {when}", lead, ref, now)
                await followup_due(db, lead["_id"], start, f"Booked call back {when}")
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "remind_whatsapp": status}})
                out["reminded"] += 1
            if now < end + MISSED_AFTER:
                continue
            done = call_outcome(lead, [conv] if conv else [], start - CALL_GRACE)
            if done in ("call", "message"):
                await col.update_one({"_id": st["_id"]}, {"$set": {"closed_at": now, "outcome": done}})
                continue
            buyer = await wa.missed_call(inbox.whatsapp, conv, start, end, done == "tried", now) if conv and inbox.whatsapp else "no_chat"
            told = "the buyer was asked for a new time on WhatsApp" if buyer in ("sent", "dry_run") else _cannot(buyer) + ", so please call them"
            text = f"Nobody reached {who} at the call they booked ({when}); {told}."
            status = await _alert(db, inbox, notify, [owner, to], CALL_MISSED, text, f"MISSED CALL booked {when}", lead, ref, now)
            await followup_due(db, lead["_id"], now, f"Missed the booked call back ({when}); buyer message: {buyer}")
            await col.update_one({"_id": st["_id"]}, {"$set": {"closed_at": now, "outcome": done or "missed", "buyer": buyer, "alert_whatsapp": status}})
            out["missed"] += 1
        except Exception:
            log.exception("call back check failed for lead %s", lead.get("_id"))


async def _pin(db, conv: Optional[dict], lead: dict, now: datetime) -> Optional[dict]:
    pin = ((conv or {}).get("sales") or {}).get("pin")
    if pin:
        return pin
    slug = lead_slug(lead)
    if not slug:
        return None
    try:
        return ((await page_materials.for_page(db, slug, now)) or {}).get("pin")
    except Exception:
        log.exception("visit pin not read for %s", slug)
        return None


async def _visits(db, inbox, owner: str, now: datetime, notify: Notify, out: Dict[str, int]) -> None:
    col = db.get_collection(COLLECTION)
    leads = await db.get_collection("contacts").find(
        {"visit_request.start": {"$gte": now - LOOK_BACK, "$lte": now + VISIT_REMIND + timedelta(hours=12)}}).to_list(MAX)
    for lead in leads:
        v = lead["visit_request"]
        start, end = v["start"], v.get("end") or v["start"]
        if is_closed(lead):
            continue
        try:
            st, new = await _state(col, _key("visit", lead["_id"], start), {"kind": "visit", "lead_id": lead["_id"], "start": start, "end": end}, now)
            if new and now - start > STALE:
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "feedback_at": now, "outcome": "stale"}})
                continue
            to = _worker(lead) or owner
            who = lead.get("name") or "A buyer"
            conv = await _buyer_chat(db, lead["_id"])
            ref = {"lead_id": lead["_id"], **({"conversation_id": conv["_id"]} if conv else {})}
            booked_here = conv is not None and ((conv.get("visit") or {}).get("start") in (None, start))
            if not st.get("reminded_at") and now >= visit_remind_at(start):
                when = wa.said(start, end, now)
                pin = await _pin(db, conv, lead, now)
                buyer = (await wa.visit_reminder(inbox.whatsapp, conv, start, end, v.get("project"), pin, now)
                         if conv and booked_here and inbox.whatsapp else "no_chat")
                told = "they were reminded on WhatsApp with the location" if buyer in ("sent", "dry_run") else _cannot(buyer) + ", so please call to confirm"
                text = f"Site visit {when}: {who}{' at ' + v['project'] if v.get('project') else ''}; {told}."
                status = await _alert(db, inbox, notify, [to], VISIT_TODAY, text, f"VISIT {when}", lead, ref, now)
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "buyer": buyer, "remind_whatsapp": status}})
                out["visits"] += 1
            if not st.get("feedback_at") and now >= feedback_at(end):
                buyer = "no_chat"
                if conv and booked_here and inbox.whatsapp and (conv.get("visit") or {}).get("stage") == "booked":
                    buyer = await wa.visit_feedback(inbox.whatsapp, conv, v.get("project"), now)
                await col.update_one({"_id": st["_id"]}, {"$set": {"feedback_at": now, "feedback": buyer}})
                out["feedback"] += 1
        except Exception:
            log.exception("visit check failed for lead %s", lead.get("_id"))


async def _promises(db, inbox, owner: str, now: datetime, notify: Notify, out: Dict[str, int]) -> None:
    col = db.get_collection(COLLECTION)
    convs = await db.get_collection("whatsapp_conversations").find(
        {"promise.due_at": {"$gte": now - LOOK_BACK}}).to_list(MAX)   # every open one: what we owe may have turned up since
    for conv in convs:
        p = conv["promise"]
        try:
            st, new = await _state(col, _key("send", conv["_id"], p["due_at"]), {"kind": "send", "conversation_id": conv["_id"],
                                                                               "lead_id": conv.get("lead_id"), "due_at": p["due_at"]}, now)
            if new and now - p["due_at"] > STALE:
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "closed_at": now, "outcome": "stale"}})
                continue
            if st.get("closed_at"):
                continue
            sent = await wa.deliver_owed(inbox.whatsapp, conv, now) if inbox.whatsapp else None
            if sent in ("sent", "dry_run"):   # the project's reading found it since: the buyer has it, nobody needs reminding
                await col.update_one({"_id": st["_id"]}, {"$set": {"closed_at": now, "outcome": "sent_by_itself"}})
                out["delivered"] += 1
                continue
            if any(_person(m) and isinstance(m.get("ts"), datetime) and m["ts"] > p["at"] for m in conv.get("messages") or []):
                await col.update_one({"_id": st["_id"]}, {"$set": {"closed_at": now, "outcome": "kept"}})
                continue
            lead = await db.get_collection("contacts").find_one({"_id": conv["lead_id"]}) if conv.get("lead_id") else None
            to = _worker(lead or {}) or conv.get("passed_to") or conv.get("agent_id") or owner
            who = conv.get("name") or "A buyer"
            ref = {"conversation_id": conv["_id"], **({"lead_id": conv["lead_id"]} if conv.get("lead_id") else {})}
            if not st.get("reminded_at") and now >= p["due_at"] - PROMISE_REMIND:
                text = f"{p['what']} to {who} on WhatsApp by {_ist(p['due_at'])} IST: we told them that time."
                status = await _alert(db, inbox, notify, [to], PROMISE_DUE, text, f"SEND BY {_ist(p['due_at'])}: {p['what']}", lead, ref, now)
                await col.update_one({"_id": st["_id"]}, {"$set": {"reminded_at": now, "remind_whatsapp": status}})
                out["promised"] += 1
            if now >= p["due_at"] + PROMISE_LATE:
                text = f"Late: we promised {who} \"{p['what']}\" by {_ist(p['due_at'])} IST and nobody has sent it yet."
                status = await _alert(db, inbox, notify, [owner, to], PROMISE_LATE_KIND, text, f"LATE: {p['what']}", lead, ref, now)
                if conv.get("lead_id"):
                    await followup_due(db, conv["lead_id"], now, f"Promised and not sent: {p['what']}")
                await col.update_one({"_id": st["_id"]}, {"$set": {"closed_at": now, "outcome": "late", "alert_whatsapp": status}})
                out["late"] += 1
        except Exception:
            log.exception("promise check failed for chat %s", conv.get("_id"))


async def run(db, inbox: InboxService, owner: str, now: datetime, notify: Notify = _notify) -> Dict[str, int]:
    """One pass over booked calls, visits and promises. -> counts."""
    out = {"reminded": 0, "missed": 0, "visits": 0, "feedback": 0, "promised": 0, "late": 0, "delivered": 0}
    await _calls(db, inbox, owner, now, notify, out)
    await _visits(db, inbox, owner, now, notify, out)
    await _promises(db, inbox, owner, now, notify, out)
    return out
