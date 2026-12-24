"""Who may see a buyer's number (owner, 18 Dec 2026: "not show number until user asks for call me, or visit... Admin, presales can
see anytime. Agents when assigned can only chat using Studio, and when they ask for site visit or call me or they request for phone
number, admin or presales can approve that number"). The plan and the rules are docs/plan/studio-numbers.md.

A lead the house gives to someone whose role cannot see numbers (onboarding.roles `see_numbers`: agents and sales today) is locked
for that person (`phone_locked: {for}` on the lead, due.lock_phone). Every screen and card already hides a locked number
(`due.phone_hidden`), and the person still works the lead: stages, notes, Studio's chat and our approved WhatsApp templates, which
the server sends to the number without showing it. The number shows to them only when someone with `approve_numbers` approves it,
and it can be hidden again. Claiming a lead no longer shows it.

When to approve: the buyer asked to be called or asked for a site visit (`buyer_asked`, read from the lead, so every way a buyer can
ask counts, the website form, the website chat and WhatsApp), or the holder asked for the number with a reason. Both land in one list
for the people who approve (`waiting`).

Inside an agent's team (docs/plan/agent-teams.md) the same question has a second step: the lead's sales person (`assigned_to`) sees
the number only once their agent shows it to them (`show_to_team`, `number_shown_to` on the lead), and only while the agent may see
it. They ask their agent, never the house; the request is kept under their own id, so it is not on the house's list.

Two collections, both written only here (tracking owns them, as it owns `contacts`):
  number_requests  one per lead and holder: what was asked, by whom and why, and what was decided, by whom and when
  number_log       the record of who was shown, approved, refused or asked for which lead's number, and when. A person who opens a
                   lead with its number showing is logged once a day per lead (`shown`), from the lead page and Act now
"""
import logging
import re
from datetime import datetime
from typing import Iterable, List, Optional, Tuple

from .due import lead_ref, lock_phone, phone_hidden, worker_of
from .stages import STILL_OPEN

log = logging.getLogger(__name__)

REQUESTS, LOG = "number_requests", "number_log"
WAITING, APPROVED, DECLINED, HIDDEN = "waiting", "approved", "declined", "hidden"
# why a number is wanted: the buyer asked (read from the lead), or the person holding the lead asked
BUYER_CALL, BUYER_VISIT, ASKED = "buyer_call", "buyer_visit", "asked"
WHY_TEXT = {BUYER_CALL: "The buyer asked to be called", BUYER_VISIT: "The buyer asked for a site visit", ASKED: "Asked for the number"}
# the project page form's line, 'About Site visit: <topic>' or 'Call back: <topic>' (inbox/handover.ask_of reads the same)
_FORM_ASK = re.compile(r"^\s*(?:About\s+)?(Site visit|Call back):", re.I)
# a run of 7 or more digits, with the spaces, dashes and dots people type between them: a phone number in someone's words
_NUMBER = re.compile(r"(?<![\w])\+?\d(?:[\s\-.()]*\d){6,}")
MAX_NOTE = 300


class NumberError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def redact(text: Optional[str]) -> Optional[str]:
    """Words with any phone number in them taken out, for someone who may not see this buyer's number: what the buyer typed in a
    chat ("my number is 98765 43210"), a note or the form's message."""
    if not text:
        return text
    return _NUMBER.sub("[number hidden]", str(text))


def for_worker(lead: dict, text: str, path: Optional[str] = None) -> Tuple[Optional[str], str, dict]:
    """(who, text, ref) of an alert about a lead for the person working it: the number taken out of the text when it is hidden from
    them, and the screen it opens in the right chair."""
    who = worker_of(lead)
    if who and phone_hidden(lead, who):
        text = redact(text) or ""
    return who, text, lead_ref(lead, path)


async def worker_alert(db, to: str, text: str, ref: dict) -> Tuple[str, str, dict]:
    """The same for an alert the chat modules send to the account a lead is with (`ref.lead_id`): when that account gave the lead to
    a sales person, it goes to them instead. When the number is hidden from the account, it is not in the words, nor in the chat's id
    (a WhatsApp chat's key ends in it). Anything else goes as it was."""
    lead = await db.get_collection("contacts").find_one({"_id": ref["lead_id"]}) if (ref or {}).get("lead_id") else None
    if not lead or lead.get("agent_id") != to or not (lead.get("assigned_to") or phone_hidden(lead, to)):
        return to, text, ref
    who, text, own = for_worker(lead, text)
    return who, text, {**own, **({"silent": ref["silent"]} if ref.get("silent") else {})}


def buyer_asked(lead: dict) -> Optional[str]:
    """BUYER_VISIT or BUYER_CALL when the buyer asked for a site visit or a call back, wherever they asked: the bot's booking
    (`visit_request`, `callback_at`), a call time they gave (`callback_time`), the call-back tick, or the project page form."""
    if lead.get("visit_request"):
        return BUYER_VISIT
    if lead.get("callback_at") or lead.get("callback_time") or lead.get("callback"):
        return BUYER_CALL
    m = _FORM_ASK.match(str(lead.get("message") or ""))
    if m:
        return BUYER_VISIT if m.group(1).lower().startswith("site") else BUYER_CALL
    return None


def holder_of(lead: dict) -> Optional[str]:
    """Whom the number is hidden from: the person the lead is locked for, else nobody."""
    return (lead.get("phone_locked") or {}).get("for")


def _rid(lead_id: str, holder: str) -> str:
    return f"{lead_id}:{holder}"


async def _log(db, lead_id: str, what: str, who: str, now: datetime, holder: Optional[str] = None, why: Optional[str] = None,
               note: str = "", where: Optional[str] = None) -> None:
    await db.get_collection(LOG).insert_one({
        "lead_id": lead_id, "what": what, "who": who, "for": holder, "why": why, "note": (note or "")[:MAX_NOTE] or None,
        "where": where, "at": now})


async def shown(db, lead: dict, who: str, now: datetime, where: str) -> None:
    """Record that `who` was shown this lead's number: once a day per lead and person, so the record says who saw which number
    without a line for every reload. Never raises: a missed line must not stop the screen."""
    if not lead or not lead.get("phone"):
        return
    try:
        day = now.strftime("%Y-%m-%d")
        await db.get_collection(LOG).update_one(
            {"_id": f"shown:{lead['_id']}:{who}:{day}"},
            {"$setOnInsert": {"lead_id": lead["_id"], "what": "shown", "who": who, "for": None, "why": None, "note": None,
                              "where": where, "at": now}}, upsert=True)
    except Exception:
        log.exception("number view not recorded for lead %s", lead.get("_id"))


async def _lead(db, lead_id: str) -> dict:
    lead = await db.get_collection("contacts").find_one({"_id": lead_id})
    if not lead:
        raise NumberError("Lead not found", 404)
    return lead


# what a sales person who only looks at a lead (due.read_only) is told about its number: hidden, and not theirs to ask for
OUT_OF_REACH = {"hidden": True, "hidden_from": None, "buyer_asked": None, "request": None}


async def state(db, lead: dict, viewer: str) -> dict:
    """What a screen needs about this lead's number for this viewer: hidden or not, whether the buyer asked for a call or visit,
    and the request (asked, waiting, declined) for the person it is hidden from. For the agent, a request of their sales person that
    waits for their answer is `request` (asked_by says whose it is), unless they are waiting for the house's answer themselves; what
    the sales person asked last is always in `team_request`."""
    worker = lead.get("assigned_to")
    if worker and worker == viewer != lead.get("agent_id"):   # a sales person: hidden from them, asked of their agent
        hidden = phone_hidden(lead, viewer)
        req = await db.get_collection(REQUESTS).find_one({"_id": _rid(lead["_id"], viewer)})
        if hidden and req and req.get("status") == APPROVED:   # shown to them once, before the lead went to someone else and back
            req = None
        return {"hidden": hidden, "hidden_from": viewer if hidden else None, "buyer_asked": buyer_asked(lead),
                "request": _public(req) if req else None}
    team = await db.get_collection(REQUESTS).find_one({"_id": _rid(lead["_id"], worker)}) if worker and lead.get("agent_id") == viewer else None
    holder = holder_of(lead)
    req = await db.get_collection(REQUESTS).find_one({"_id": _rid(lead["_id"], holder)}) if holder else None
    if team and team.get("status") == WAITING and (req or {}).get("status") != WAITING:
        req = team
    return {"hidden": phone_hidden(lead, viewer), "hidden_from": holder, "buyer_asked": buyer_asked(lead),
            "request": _public(req) if req else None, **({"team_request": _public(team)} if team else {})}


def _public(req: dict) -> dict:
    return {"status": req.get("status"), "why": req.get("why"), "why_text": WHY_TEXT.get(req.get("why") or "", ""),
            "note": req.get("note"), "asked_at": req.get("asked_at"), "asked_by": req.get("asked_by"),
            "decided_at": req.get("decided_at"), "decided_by": req.get("decided_by"), "decided_note": req.get("decided_note")}


async def ask(db, lead_id: str, by: str, now: datetime, note: str = "", viewer: Optional[str] = None,
              only: Optional[str] = None) -> dict:
    """The person holding a lead asks for its number. `viewer` is the account they work (their own), `by` the person signed in,
    `only` the account's sales person asking their agent. Asking again while waiting changes the note; after a no they may ask
    again."""
    lead = await _lead(db, lead_id)
    viewer = viewer or by
    if lead.get("agent_id") != viewer or (only and lead.get("assigned_to") != only):
        raise NumberError("Lead not found", 404)
    viewer = only or viewer
    if not phone_hidden(lead, viewer):
        raise NumberError("You can already see this number", 409)
    note = " ".join((note or "").split())[:MAX_NOTE]
    reqs = db.get_collection(REQUESTS)
    rid = _rid(lead_id, viewer)
    why = ASKED
    await reqs.update_one({"_id": rid}, {"$set": {
        "lead_id": lead_id, "for": viewer, "status": WAITING, "why": why, "note": note or None, "asked_by": by, "asked_at": now,
        "buyer_asked": buyer_asked(lead), "decided_at": None, "decided_by": None, "decided_note": None}}, upsert=True)
    await _log(db, lead_id, "asked", by, now, holder=viewer, why=why, note=note)
    return await state(db, await _lead(db, lead_id), viewer)


async def approve(db, lead_id: str, by: str, now: datetime, note: str = "") -> dict:
    """Show the number to the person the lead is locked for. Only someone with approve_numbers calls this (the routes check)."""
    lead = await _lead(db, lead_id)
    holder = holder_of(lead)
    if not holder:
        raise NumberError("This number is not hidden from anyone", 409)
    if lead.get("agent_id") != holder:
        raise NumberError("This lead is with someone else now", 409)
    note = " ".join((note or "").split())[:MAX_NOTE]
    await db.get_collection("contacts").update_one({"_id": lead_id}, {
        "$unset": {"phone_locked": ""}, "$set": {"phone_granted": {"for": holder, "by": by, "at": now}}})
    why = buyer_asked(lead) or ASKED
    await db.get_collection(REQUESTS).update_one({"_id": _rid(lead_id, holder)}, {
        "$set": {"lead_id": lead_id, "for": holder, "status": APPROVED, "decided_by": by, "decided_at": now, "decided_note": note or None},
        "$setOnInsert": {"why": why, "asked_by": None, "asked_at": None, "note": None}}, upsert=True)
    await _log(db, lead_id, "approved", by, now, holder=holder, why=why, note=note)
    return {"lead_id": lead_id, "for": holder, "status": APPROVED}


async def decline(db, lead_id: str, by: str, now: datetime, note: str = "") -> dict:
    """Keep the number hidden and tell them why. They may ask again."""
    lead = await _lead(db, lead_id)
    holder = holder_of(lead)
    if not holder:
        raise NumberError("This number is not hidden from anyone", 409)
    note = " ".join((note or "").split())[:MAX_NOTE]
    await db.get_collection(REQUESTS).update_one({"_id": _rid(lead_id, holder)}, {
        "$set": {"lead_id": lead_id, "for": holder, "status": DECLINED, "decided_by": by, "decided_at": now, "decided_note": note or None},
        "$setOnInsert": {"why": buyer_asked(lead) or ASKED, "asked_by": None, "asked_at": None, "note": None}}, upsert=True)
    await _log(db, lead_id, "declined", by, now, holder=holder, note=note)
    return {"lead_id": lead_id, "for": holder, "status": DECLINED}


async def hide(db, lead_id: str, by: str, now: datetime, note: str = "") -> dict:
    """Hide the number again from the person holding a lead the house gave them (it was approved, or shown before this rule)."""
    lead = await _lead(db, lead_id)
    holder = lead.get("agent_id")
    if not lead.get("passed_by") or not holder or holder == lead.get("passed_by"):
        raise NumberError("Only a lead the team gave to someone can be hidden from them", 409)
    if phone_hidden(lead, holder):
        raise NumberError("It is already hidden from them", 409)
    await lock_phone(db, lead_id, holder, now)
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$unset": {"phone_granted": ""}})
    await db.get_collection(REQUESTS).update_one({"_id": _rid(lead_id, holder)}, {
        "$set": {"lead_id": lead_id, "for": holder, "status": HIDDEN, "decided_by": by, "decided_at": now,
                 "decided_note": " ".join((note or "").split())[:MAX_NOTE] or None},
        "$setOnInsert": {"why": None, "asked_by": None, "asked_at": None, "note": None}}, upsert=True)
    await _log(db, lead_id, "hidden", by, now, holder=holder, note=note)
    return {"lead_id": lead_id, "for": holder, "status": HIDDEN}


async def show_to_team(db, account: str, lead_id: str, show: bool, by: str, now: datetime) -> dict:
    """The agent shows this lead's number to the sales person working it, or hides it again (a request they had waiting is answered
    either way). Only a number the agent can see can be shown. -> the lead as it was, for who to tell."""
    lead = await db.get_collection("contacts").find_one({"_id": lead_id, "agent_id": account})
    if not lead:
        raise NumberError("Lead not found", 404)
    person = lead.get("assigned_to")
    if not person:
        raise NumberError("Give the lead to a sales person first", 409)
    if show and phone_hidden(lead, account):
        raise NumberError("This number is hidden from you, so you can't show it. Ask the Avasetu team for it on the lead.", 409)
    if show and not phone_hidden(lead, person):
        return lead   # shown already: nothing to change, nothing to tell
    shown_to = {"for": person, "by": by, "at": now}
    # the person is in the filter: a lead given to someone else in between is not shown to the wrong one
    await db.get_collection("contacts").update_one({"_id": lead_id, "agent_id": account, "assigned_to": person},
                                                   {"$set": {"number_shown_to": shown_to}} if show else {"$unset": {"number_shown_to": ""}})
    reqs = db.get_collection(REQUESTS)
    had = await reqs.find_one({"_id": _rid(lead_id, person)}) or {}
    status = APPROVED if show else DECLINED if had.get("status") == WAITING else HIDDEN
    await reqs.update_one({"_id": _rid(lead_id, person)}, {
        "$set": {"lead_id": lead_id, "for": person, "status": status, "decided_by": by, "decided_at": now, "decided_note": None},
        "$setOnInsert": {"why": buyer_asked(lead) if show else None, "asked_by": None, "asked_at": None, "note": None}}, upsert=True)
    await _log(db, lead_id, status, by, now, holder=person, where="team")
    return lead


async def waiting(db, passed_by: Iterable[str], limit: int = 200) -> List[dict]:
    """What waits for someone who approves numbers, newest first: every lead the house gave out whose number is hidden from its
    holder and either the holder asked for it or the buyer asked for a call or a visit. A request that was refused shows again only
    when asked again. -> [{lead_id, for, why, why_text, note, asked_at, asked_by, buyer_asked}]."""
    houses = [h for h in dict.fromkeys(passed_by) if h]
    if not houses:
        return []
    leads = await db.get_collection("contacts").find(
        {"passed_by": {"$in": houses}, "phone_locked": {"$exists": True}, "stage": STILL_OPEN}
    ).sort("last_activity_at", -1).limit(limit * 2).to_list(limit * 2)
    out = []
    for lead in leads:
        holder = holder_of(lead)
        if not holder or lead.get("agent_id") != holder:
            continue
        req = await db.get_collection(REQUESTS).find_one({"_id": _rid(lead["_id"], holder)}) or {}
        asked = buyer_asked(lead)
        if req.get("status") == WAITING:
            why, at = req.get("why") or ASKED, req.get("asked_at")
        elif asked and req.get("status") not in (DECLINED, HIDDEN):
            why, at = asked, lead.get("last_activity_at")
        else:
            continue
        out.append({"lead_id": lead["_id"], "name": lead.get("name"), "for": holder, "why": why, "why_text": WHY_TEXT[why],
                    "note": req.get("note") if req.get("status") == WAITING else None, "asked_at": at,
                    "asked_by": req.get("asked_by"), "buyer_asked": asked, "stage": lead.get("stage")})
        if len(out) >= limit:
            break
    out.sort(key=lambda r: r["asked_at"] or datetime.min, reverse=True)
    return out


async def history(db, lead_id: str, limit: int = 100) -> List[dict]:
    """The record for one lead's number, newest first: who asked, who approved, refused or hid it, and who was shown it."""
    rows = await db.get_collection(LOG).find({"lead_id": lead_id}).sort("at", -1).limit(limit).to_list(limit)
    return [{"what": r.get("what"), "who": r.get("who"), "for": r.get("for"), "why": r.get("why"), "note": r.get("note"),
             "where": r.get("where"), "at": r.get("at")} for r in rows]
