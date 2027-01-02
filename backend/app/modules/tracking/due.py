"""A lead that something waits on goes to the top of its agent's call list (Today's follow-ups read follow_up_due_at): the one
place outside a person's own edit that moves a lead's due time, so the contacts collection keeps one writer (ARCHITECTURE §4)."""
import logging
from datetime import datetime
from typing import Optional

from app.platform.hours import add_working

from .stages import STILL_OPEN, is_closed

log = logging.getLogger(__name__)

# How long the team has for a lead the system puts on the call list, in working minutes (9 am to 9 pm IST), before it reads Overdue.
# Such a lead was due the moment it was flagged, so one that came in at 9:54 pm read "Overdue" from 9:59 pm with the office shut
# (owner, 30 Dec 2026). The alerts and escalations are not timed by this (inbox/clock.py, inbox/waiting.py).
CALL_WITHIN = 120


def call_by(now: datetime) -> datetime:
    """When a lead the system flags at `now` is due: CALL_WITHIN working minutes on, so one flagged at night is due next morning."""
    return add_working(now, CALL_WITHIN)


async def followup_due(db, lead_id: str, due: datetime, why: str, at: Optional[datetime] = None) -> bool:
    """Due no later than `due`, with `why` as a note (by "system") dated `at` (`due` when not given). -> False when the lead is gone
    or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or is_closed(doc):
        return False
    changes = {}
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > due:
        changes["follow_up_due_at"] = due
    note = {"text": why[:300], "ts": at or due, "stage": doc.get("stage"), "by": "system"}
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


# ---- an agent's sales person on a lead (docs/plan/agent-teams.md) ----------------------------------------------------------------
# assigned_to works the lead for the account that holds it (agent_id); number_shown_to {for, by, at} is the agent showing them the
# number. All of it ends when the lead changes account or the person leaves the team.
# kept_by_agent {at}: the agent took it back, so their areas rule leaves it alone (assigning.by_area).
TEAM_FIELDS = ("assigned_to", "assigned_by", "assigned_at", "number_shown_to", "kept_by_agent")
CLEAR_TEAM = {f: "" for f in TEAM_FIELDS}   # for $unset, wherever a lead changes account


def for_account(account: str, only: Optional[str] = None, lead_id: Optional[str] = None) -> dict:
    """The filter for the leads a chair may read and change: the account's, and with `only` (a sales chair, onboarding/seats.py) just
    those assigned to that person. With `lead_id`, that one lead if the chair has it."""
    return {**({"_id": lead_id} if lead_id else {}), "agent_id": account, **({"assigned_to": only} if only else {})}


def worker_of(lead: dict) -> Optional[str]:
    """Who is told about this lead: the sales person it is assigned to, else the account that holds it."""
    return lead.get("assigned_to") or lead.get("agent_id")


def lead_screen(lead: dict, path: Optional[str] = None) -> str:
    """The Studio screen an alert to worker_of(lead) opens (`path`, else the lead's page). A sales person's names the team, so
    Studio sits in the right chair."""
    path = path or f"/studio/leads/{lead['_id']}"
    return f"{path}{'&' if '?' in path else '?'}team={lead['agent_id']}" if lead.get("assigned_to") else path


def lead_ref(lead: dict, path: Optional[str] = None) -> dict:
    """An alert's ref for worker_of(lead): the lead, the screen it opens and, for a sales person, the team (chair) it is in."""
    return {"lead_id": lead["_id"], "screen": lead_screen(lead, path), **({"team": lead["agent_id"]} if lead.get("assigned_to") else {})}


async def lock_phone(db, lead_id: str, agent_id: str, now: datetime) -> None:
    """The lead's number stays hidden from `agent_id` until the team approves it (tracking.numbers; owner, 18 Dec 2026). Every
    screen and card reads `phone_locked` through phone_hidden (service._view, inbox threads, desk, handover)."""
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$set": {"phone_locked": {"for": agent_id, "at": now}},
                                                                     # hidden from the agent, hidden from their sales person too, and
                                                                     # showing it to the agent again does not show it to them
                                                                     "$unset": {"number_shown_to": ""}})


async def unlock_phone(db, lead_id: str, by: str, now: datetime) -> None:
    """Show the number with no approval record. Kept for old callers; Studio's approvals go through tracking.numbers.approve."""
    await db.get_collection("contacts").update_one({"_id": lead_id}, {"$unset": {"phone_locked": ""},
                                                                     "$set": {"phone_claimed": {"by": by, "at": now}}})


def phone_hidden(lead: dict, viewer: str) -> bool:
    """Whether `viewer` may not see this lead's number. The account (`agent_id`): it is locked for them (given to them, not approved
    yet). The account's sales person (`assigned_to`): unless the account may see it and has shown it to this very person."""
    lock = lead.get("phone_locked") or {}
    if viewer and viewer == lead.get("assigned_to") and viewer != lead.get("agent_id"):
        return (bool(lock) and lock.get("for") == lead.get("agent_id")) or (lead.get("number_shown_to") or {}).get("for") != viewer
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


async def book_time(db, lead_id: str, start: datetime, end: datetime, said: str, now: datetime, by: str = "website_chat") -> bool:
    """A call back the buyer booked at a time, kept where the reminders read it (inbox/appointments.py): callback_at/callback_end;
    due at its start. -> False when the lead is gone or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or is_closed(doc):
        return False
    changes = {"callback": True, "callback_time": said[:100], "callback_at": start, "callback_end": end,
               "last_activity_at": now, "buyer_at": now}
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > start:
        changes["follow_up_due_at"] = start
    note = {"text": f"Website chat: booked a call back {said}"[:300], "ts": now, "stage": doc.get("stage"), "by": by}
    await contacts.update_one({"_id": lead_id}, {"$set": changes, "$push": {"notes": note}})
    return True


async def visit_asked(db, lead_id: str, said: str, project: Optional[str], now: datetime, by: str = "website_chat") -> bool:
    """A site visit the buyer asked for, with the days they prefer. Nothing is booked (owner, 1 Jan 2027): no slot is set and the
    lead is due by call_by(now), so a person checks with sales and books it. -> False when the lead is gone or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or is_closed(doc):
        return False
    changes = {"visit_request": {"when": said[:120], "project": project, "asked_at": now, "start": None, "end": None},
               "last_activity_at": now, "buyer_at": now}
    due = call_by(now)
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > due:
        changes["follow_up_due_at"] = due
    note = {"text": f"Website chat: wants a site visit{' of ' + project if project else ''}, prefers {said}"[:300], "ts": now,
            "stage": doc.get("stage"), "by": by}
    await contacts.update_one({"_id": lead_id}, {"$set": changes, "$push": {"notes": note}})
    return True


async def callback_wanted(db, lead_id: str, now: datetime, by: str = "website_chat") -> bool:
    """A call back the buyer asked for with no time (owner, 29 Dec 2026: we never ask one): the lead is marked and due by
    call_by(now). -> False when it was already marked, or the lead is gone or closed."""
    contacts = db.get_collection("contacts")
    doc = await contacts.find_one({"_id": lead_id})
    if not doc or is_closed(doc) or doc.get("callback"):
        return False
    changes = {"callback": True, "last_activity_at": now, "buyer_at": now}
    due = call_by(now)
    if not doc.get("follow_up_due_at") or doc["follow_up_due_at"] > due:
        changes["follow_up_due_at"] = due
    note = {"text": "Website chat: asked for a call back", "ts": now, "stage": doc.get("stage"), "by": by}
    await contacts.update_one({"_id": lead_id}, {"$set": changes, "$push": {"notes": note}})
    return True


# ---- the follow-up time a person picked (docs/plan/agent-teams.md): contacts.reminder {at, by, set_at, alerted_at, skipped} -------
# Apart from follow_up_due_at, which the system also moves. inbox/reminders.py alerts when it comes; the writes are here because
# contacts keeps one writer.


def reminder_at(lead: dict) -> Optional[datetime]:
    """When the lead's reminder rings; None without one, or once it has rung (the lead is then due or overdue like any other)."""
    r = lead.get("reminder") or {}
    return r.get("at") if not r.get("alerted_at") else None


def reminder_ahead(lead: dict, now: datetime) -> Optional[datetime]:
    at = reminder_at(lead)
    return at if at and at > now else None


async def due_reminders(db, now: datetime, limit: int = 500) -> list:
    """The leads whose reminder time has come and that nobody was alerted about yet, oldest first."""
    return await db.get_collection("contacts").find(
        {"reminder.at": {"$lte": now}, "reminder.alerted_at": None}).sort("reminder.at", 1).limit(limit).to_list(limit)


async def claim_reminder(db, lead_id: str, at: datetime, now: datetime) -> Optional[dict]:
    """Take the reminder set for `at`, once: the lead as it is now, or None when another worker took it, the person changed or
    removed the time, or the lead was closed. Taken before the alert goes out, so a crash in between never rings twice."""
    return await db.get_collection("contacts").find_one_and_update(
        {"_id": lead_id, "reminder.at": at, "reminder.alerted_at": None, "stage": STILL_OPEN},
        {"$set": {"reminder.alerted_at": now}})


async def skip_reminder(db, lead_id: str, at: datetime, now: datetime, why: str) -> None:
    """Mark the reminder set for `at` as dealt with, with no alert (`why`: closed or late)."""
    await db.get_collection("contacts").update_one(
        {"_id": lead_id, "reminder.at": at, "reminder.alerted_at": None},
        {"$set": {"reminder.alerted_at": now, "reminder.skipped": why}})
