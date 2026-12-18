"""A lead that something waits on goes to the top of its agent's call list (Today's follow-ups read follow_up_due_at): the one
place outside a person's own edit that moves a lead's due time, so the contacts collection keeps one writer (ARCHITECTURE §4)."""
import logging
from datetime import datetime
from typing import Optional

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


async def add_note(db, lead_id: str, text: str, by: str, now: datetime) -> bool:
    """A handover note on a lead from outside a person's own edit (the Studio assistant, with the owner's yes in chat). -> False
    when the lead is gone."""
    text = " ".join((text or "").split())[:300]
    if not text:
        return False
    res = await db.get_collection("contacts").update_one(
        {"_id": lead_id}, {"$push": {"notes": {"text": text, "ts": now, "by": by[:60]}}, "$set": {"last_activity_at": now}})
    return bool(getattr(res, "matched_count", 0))


async def lock_phone(db, lead_id: str, agent_id: str, now: datetime) -> None:
    """The lead's number stays hidden from `agent_id` until the team approves it (tracking.numbers; owner, 18 Dec 2026). Every
    screen and card reads `phone_locked` through phone_hidden (service._view, inbox threads, desk, handover)."""
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$set": {"phone_locked": {"for": agent_id, "at": now}}})


async def unlock_phone(db, lead_id: str, by: str, now: datetime) -> None:
    """Show the number with no approval record. Kept for old callers; Studio's approvals go through tracking.numbers.approve."""
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$unset": {"phone_locked": ""},
                                                                     "$set": {"phone_claimed": {"by": by, "at": now}}})


def phone_hidden(lead: dict, viewer: str) -> bool:
    """Whether `viewer` may not see this lead's number: it is locked for them (given to them, not approved yet)."""
    lock = lead.get("phone_locked") or {}
    return bool(lock) and lock.get("for") == viewer


ASK_POINTS = 25         # scoring.POINTS["inquiry"]: a project asked about on WhatsApp is an enquiry, as the website form is
FIRST_ASK_POINTS = 15   # a WhatsApp lead starts at 10 for writing to us: its first project brings it to 25, like one form enquiry


async def credit_asks(db, lead_id: str, slugs: list) -> int:
    """Count projects the buyer asked about on WhatsApp ("price sheet for X") as enquiries in the lead's score, each once (6 Dec
    2026: three projects asked in 11 minutes scored "Cold 10"). -> points added."""
    lead = await db.get_collection("contacts").find_one({"_id": lead_id}, {"asked_projects": 1})
    if not lead:
        return 0
    had = [str(x) for x in lead.get("asked_projects") or []]
    new = [s for s in dict.fromkeys(slugs) if s and s not in had]
    if not new:
        return 0
    points = sum(FIRST_ASK_POINTS if not had and i == 0 else ASK_POINTS for i, _ in enumerate(new))
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$set": {"asked_projects": (had + new)[-20:]},
                                                                     "$inc": {"score_base": points}})
    return points


async def book_time(db, lead_id: str, kind: str, start: datetime, end: datetime, said: str, project: Optional[str], now: datetime,
                    by: str = "website_chat") -> bool:
    """A call back ('call') or site visit ('visit') the buyer booked at a time, kept where the reminders read it (inbox/appointments.py):
    callback_at/callback_end, or visit_request {when, project, start, end}; due at its start. -> False when the lead is gone or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or doc.get("stage") in ("won", "lost"):
        return False
    if kind == "visit":
        changes = {"visit_request": {"when": said[:120], "project": project, "asked_at": now, "start": start, "end": end}}
        note = f"Website chat: booked a site visit{' of ' + project if project else ''}, {said}"
    else:
        changes = {"callback": True, "callback_time": said[:100], "callback_at": start, "callback_end": end}
        note = f"Website chat: booked a call back {said}"
    changes["last_activity_at"] = now
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > start:
        changes["follow_up_due_at"] = start
    await contacts.update_one({"_id": lead_id}, {"$set": changes, "$push": {"notes": {"text": note[:300], "ts": now, "stage": doc.get("stage"), "by": by}}})
    return True
