"""An agent gives a lead to one of their sales people (docs/plan/agent-teams.md; owner, 22 Dec 2026: "once with agent, they will
assign to sales team"). The lead stays the agent's: `assigned_to` records who works it, and that person sees no other lead of the
account that they can work (onboarding/seats.py). The fields and how they end are in due.py (TEAM_FIELDS, CLEAR_TEAM).

A sales person may handle areas (owner, 25 Dec 2026: "when agent create a sales, it should select areas that sale will handle, then by
default it will go to that sales"): `by_area` gives them the new leads there. It is one pass over the leads nobody has, run by the
lead_clock loop every minute, so it does not matter how a lead reached the agent (passed on, their site, WhatsApp, typed in) or that
its area was only learnt later. The agent's own hand always wins: a lead they moved or took back is left alone.
"""
from datetime import datetime
from typing import Awaitable, Callable, Dict, List, Optional

from app.core import pune_places
from app.modules.onboarding import seats

from .due import CLEAR_TEAM
from .requirement import is_conversation_only
from .stages import STILL_OPEN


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
        gone = {k: v for k, v in CLEAR_TEAM.items() if k != "kept_by_agent"}
        await contacts.update_one({"_id": lead_id, "agent_id": account}, {
            "$unset": gone, "$set": {"kept_by_agent": {"at": now}}, "$push": {"notes": note}})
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
            {"agent_id": account, "assigned_to": {"$exists": True, "$ne": None}, "stage": STILL_OPEN}, {"assigned_to": 1}).to_list(None):
        out[c["assigned_to"]] = out.get(c["assigned_to"], 0) + 1
    return out


def came_at(lead: dict) -> Optional[datetime]:
    """When the lead reached the account that has it: when it was passed to them, else when it came in."""
    return (lead.get("passed_at") if lead.get("passed_to") == lead.get("agent_id") else None) or lead.get("created_at")


async def by_area(db, now: datetime, place_of: Callable[[List[dict]], Awaitable[Dict[str, str]]]) -> List[dict]:
    """Give each open lead nobody has to the sales person who handles its place; with several, the one with the fewest open leads.
    `place_of(leads)` -> {lead id: place key}. -> the leads given, as they are now."""
    teams: Dict[str, List[dict]] = {}
    for p in await seats.with_areas(db):
        teams.setdefault(p["team"], []).append(p)
    if not teams:
        return []
    contacts = db.get_collection("contacts")
    free = await contacts.find({"agent_id": {"$in": list(teams)}, "assigned_to": None, "kept_by_agent": None, "stage": STILL_OPEN}).to_list(None)
    # a lead older than what everyone in the team was given their areas for is nobody's: its place need not be looked up
    free = [l for l in free if any(_theirs(p, l) for p in teams[l["agent_id"]]) and not is_conversation_only(l)]
    places = await place_of(free) if free else {}
    counts: Dict[str, Dict[str, int]] = {}
    out = []
    for lead in sorted(free, key=lambda l: (came_at(l) or now, l["_id"])):
        team, place = lead["agent_id"], places.get(lead["_id"])
        fit = [p for p in teams[team] if place in p["areas"] and _theirs(p, lead)]
        if not fit:
            continue
        if team not in counts:
            counts[team] = await open_counts(db, team)
        to = min(fit, key=lambda p: (counts[team].get(p["person"], 0), p["person"]))
        sets = {"assigned_to": to["person"], "assigned_by": "area", "assigned_at": now}
        # only while still nobody's: the agent may have given it to someone since it was read
        done = await contacts.find_one_and_update(
            {"_id": lead["_id"], "agent_id": team, "assigned_to": None, "kept_by_agent": None},
            {"$set": sets, "$unset": {"number_shown_to": ""},
             "$push": {"notes": {"text": f"Assigned to {to['name']}, who handles {pune_places.BY_KEY[place].name}", "ts": now,
                                 "stage": lead.get("stage"), "by": None}}})
        if done:
            counts[team][to["person"]] = counts[team].get(to["person"], 0) + 1
            out.append({**lead, **sets})
    return out


def _theirs(person: dict, lead: dict) -> bool:
    came = came_at(lead)
    return person["since"] is None or (came is not None and came >= person["since"])
