"""The follow-up time a person picked on a lead, rung when it comes (docs/plan/agent-teams.md; Sharad, 22 Dec 2026: "add date and
time and show notification once the time reach").

Not another clock on a waiting buyer (docs/plan/one-lead-clock.md): nothing here is worked out by us, a person asked for it, so it
rings once, at that minute, day or night, whatever LEAD_CLOCK says. The lead_clock loop runs `ring_due` every minute.

The reminder is `contacts.reminder` {at, by, set_at, alerted_at}, written only by tracking (service.update_stage, due.py). It is
claimed before the alert is sent and only for the time that was read, so two workers or a crash never ring twice and a time
changed in between still rings. A reminder found more than STALE_AFTER late (the server was down) is marked, not sent: a burst of
old alerts helps nobody, and the lead is on Today as overdue. It goes to Studio and the person's phones; not to WhatsApp, where a
message outside 24 hours is a paid template with other words.
"""
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Dict, Iterable, Optional

from app.modules.notifications.service import notify as _notify
from app.modules.onboarding import roles
from app.modules.tracking import due, numbers
from app.modules.tracking.stages import is_closed

log = logging.getLogger(__name__)

KIND = "followup_due"
STALE_AFTER = timedelta(hours=6)
MAX_NOTE = 140

Notify = Callable[..., Awaitable[Optional[str]]]


def words(lead: dict) -> str:
    """The alert: who, and the last note. No phone number, typed into a note or standing where a name should be; taken out before
    the note is cut short, so half a number can't be left behind."""
    name = " ".join(str(lead.get("name") or "").split())
    if not name or numbers.redact(name) != name:
        name = "a buyer"
    note = next((n["text"] for n in reversed(lead.get("notes") or []) if (n.get("text") or "").strip()), "")
    note = numbers.redact(" ".join(note.split()))
    if len(note) > MAX_NOTE:
        note = note[:MAX_NOTE - 1].rstrip() + "…"
    return f"Time to follow up with {name}." + (f" Last note: {note}" if note else "")


def who(lead: dict, desk: Iterable[str]) -> str:
    """The person working the lead: the agent's sales person it is assigned to, else the account it is on. The house account is a
    desk several people share, so there it is whoever set the reminder, while they are still on that desk (`desk`): an agent who
    set one and gave the lead back does not hear about it. On a lead the house gave out, a reminder its desk set after the pass is
    theirs too (owner, 25 Dec 2026: the desk follows up on passed leads): the agent is not told of the desk's own follow-up."""
    worker = due.worker_of(lead)
    r = lead.get("reminder") or {}
    by = r.get("by")
    house = roles.house_accounts()
    if (lead.get("passed_by") in house and (by in set(desk) or by in house) and r.get("set_at") and lead.get("passed_at")
            and r["set_at"] >= lead["passed_at"]):
        return by
    if lead.get("assigned_to"):
        return worker
    if lead.get("agent_id") in house and by in set(desk):
        return by
    return worker or ""


async def ring_due(db, now: datetime, notify: Notify = _notify) -> Dict[str, int]:
    """One pass. -> {rung, skipped, failed}. One lead that fails does not stop the others."""
    out = {"rung": 0, "skipped": 0, "failed": 0}
    rows = await due.due_reminders(db, now)
    desk = await roles.with_permission(db, "assign_leads") if rows else []
    for row in rows:
        at = row["reminder"]["at"]
        try:
            if is_closed(row) or now - at > STALE_AFTER:
                await due.skip_reminder(db, row["_id"], at, now, "closed" if is_closed(row) else "late")
                out["skipped"] += 1
                continue
            lead = await due.claim_reminder(db, row["_id"], at, now)
            if lead is None:
                continue
            await notify(db, who(lead, desk), KIND, words(lead), due.lead_ref(lead), now)
            out["rung"] += 1
        except Exception:
            log.exception("follow-up reminder for lead %s failed", row["_id"])
            out["failed"] += 1
    return out
