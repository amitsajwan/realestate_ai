"""An agent gives a lead to one of their sales people (docs/plan/agent-teams.md; owner, 22 Dec 2026: "once with agent, they will
assign to sales team"). The lead stays the agent's: `assigned_to` records who works it, and that person sees no other lead of the
account (onboarding/seats.py). The fields and how they end are in due.py (TEAM_FIELDS, CLEAR_TEAM).
"""
from datetime import datetime
from typing import Dict, Optional

from app.modules.onboarding import seats

from .due import CLEAR_TEAM
from .summary import CLOSED


class AssignError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


async def assign(db, account: str, lead_id: str, to: Optional[str], by: str, now: datetime) -> Optional[dict]:
    """Give the lead to `to`, or take it back with None. The number is hidden from the new person until the agent shows it to them.
    -> the lead as it is now when it went to someone new, else None (nobody to tell)."""
    contacts = db.get_collection("contacts")
    lead = await contacts.find_one({"_id": lead_id, "agent_id": account})
    if not lead:
        raise AssignError("Lead not found", 404)
    if (lead.get("assigned_to") or None) == (to or None):
        return None
    stage = lead.get("stage")
    if not to:
        name = (await seats.member_names(db, [(account, lead["assigned_to"])])).get((account, lead["assigned_to"])) or "the sales person"
        note = {"text": f"Taken back from {name}", "ts": now, "stage": stage, "by": by}
        await contacts.update_one({"_id": lead_id, "agent_id": account}, {"$unset": CLEAR_TEAM, "$push": {"notes": note}})
        return None
    if to == account or not await seats.member(db, account, to):
        raise AssignError("Pick someone in your team who is switched on", 422)
    name = (await seats.member_names(db, [(account, to)])).get((account, to)) or "a sales person"
    sets = {"assigned_to": to, "assigned_by": by, "assigned_at": now}
    await contacts.update_one({"_id": lead_id, "agent_id": account}, {
        "$set": sets, "$unset": {"number_shown_to": ""},
        "$push": {"notes": {"text": f"Assigned to {name}", "ts": now, "stage": stage, "by": by}}})
    return {**{k: v for k, v in lead.items() if k != "number_shown_to"}, **sets}


async def unassign_person(db, account: str, person: str, by: str, now: datetime) -> int:
    """The person left the team: every lead of the account they worked is the agent's own again (closed ones too, so nothing of the
    account names them as its worker). -> how many."""
    contacts = db.get_collection("contacts")
    mine = {"agent_id": account, "assigned_to": person}
    n = 0
    for lead in await contacts.find(mine, {"stage": 1}).to_list(None):
        note = {"text": "Not assigned: the sales person is no longer in the team", "ts": now, "stage": lead.get("stage"), "by": by}
        await contacts.update_one({"_id": lead["_id"], **mine}, {"$unset": CLEAR_TEAM, "$push": {"notes": note}})
        n += 1
    return n


async def open_counts(db, account: str) -> Dict[str, int]:
    """{sales person: open leads they have} in this account."""
    out: Dict[str, int] = {}
    for c in await db.get_collection("contacts").find(
            {"agent_id": account, "assigned_to": {"$exists": True, "$ne": None}, "stage": {"$nin": list(CLOSED)}}, {"assigned_to": 1}).to_list(None):
        out[c["assigned_to"]] = out.get(c["assigned_to"], 0) + 1
    return out
