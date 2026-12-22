"""Which chair a person sits in for this request: the house's desk, their own agent account, or a sales chair in an agent's team
(docs/plan/agent-teams.md; owner, 22 Dec 2026: "pre-sales can send to agent, once with agent, they will assign to sales team", and
"a pre-sales at root can be sales at agent also").

A person's house role stays on `users.studio_role` (roles.py). A chair in an agent's team is a row of `team_members`, written only
here: {_id "<team>:<person>", team_id (the agent's account), user_id, role "sales", active, added_by, added_at, changed_by, changed_at}.
One login may have several chairs. Studio names the one in use in the `X-Studio-Team` header ("own" or an agent's account id); the
server checks it on every request, so a chair that was taken away stops at once and a made-up one is refused, never swapped for another.

`Seat.account` is the account whose leads a screen reads and writes (what roles.desk_id was). `Seat.only` is set for a sales chair:
that person sees a lead of the account only while it is assigned to them (`contacts.assigned_to`). A route that does not know about
`only` must depend on `whole_desk`, which refuses a sales chair: forgetting to narrow a list then shows nothing, not everything.
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, List, Optional

from fastapi import Depends, Header, HTTPException

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User

from . import roles

log = logging.getLogger(__name__)

MEMBERS = "team_members"
OWN = "own"
TEAM_ROLES = (roles.SALES,)   # an agent's own pre-sales can come later: one more role here and its row in roles.CAN


@dataclass(frozen=True)
class Seat:
    person: str                 # who is signed in: what notes, calls and changes record
    account: str                # whose leads
    role: str
    only: Optional[str] = None  # a sales chair in an agent's team: only leads assigned to this person
    team: str = OWN             # the header value of this chair

    def can(self, permission: str) -> bool:
        return roles.role_can(self.role, permission)

    @property
    def runs_team(self) -> bool:
        """An agent on their own account: adds sales people, assigns leads to them and shows them numbers."""
        return self.team == OWN and self.role == roles.AGENT


def member_id(team_id: str, user_id: str) -> str:
    return f"{team_id}:{user_id}"


async def memberships(db, user_id: str, active_only: bool = True) -> List[dict]:
    rows = await db.get_collection(MEMBERS).find({"user_id": str(user_id)}).to_list(50)
    rows = [r for r in rows if r.get("active") or not active_only]
    return sorted(rows, key=lambda r: (r.get("added_at") or datetime.min, r["_id"]))


async def has_own_desk(db, user: Any) -> bool:
    """A house role, or an agent's site of their own. Someone added only as an agent's sales person has neither."""
    if roles.role_of(user) != roles.AGENT:
        return True
    return await db.get_collection("agent_public_profiles").find_one({"agent_id": str(user.id)}) is not None


def own_seat(user: Any) -> Seat:
    return Seat(person=str(user.id), account=roles.desk_id(user), role=roles.role_of(user))


def _team_seat(user: Any, row: dict) -> Seat:
    return Seat(person=str(user.id), account=row["team_id"], role=row["role"], only=str(user.id), team=row["team_id"])


async def resolve(db, user: Any, wanted: Optional[str] = None) -> Seat:
    """The chair asked for, or the person's usual one: their own desk when they have one, else the first team they are in."""
    wanted = (wanted or "").strip()
    if wanted and wanted != OWN:
        row = await db.get_collection(MEMBERS).find_one({"_id": member_id(wanted, str(user.id))})
        if not row or not row.get("active") or row.get("role") not in TEAM_ROLES:
            raise HTTPException(403, "You are not in this team any more. Switch team in Studio.")
        return _team_seat(user, row)
    rows = await memberships(db, str(user.id), active_only=False)
    if not rows or await has_own_desk(db, user):
        return own_seat(user)
    # no desk of their own: a sales person whose chairs were all taken away does not turn into an agent
    active = [r for r in rows if r.get("active") and r.get("role") in TEAM_ROLES]
    if wanted == OWN or not active:
        raise HTTPException(403, "You are not in a team any more. Ask the agent you work with to add you.")
    return _team_seat(user, active[0])


async def current_seat(user: User = Depends(current_active_user), x_studio_team: Optional[str] = Header(None)) -> Seat:
    return await resolve(get_database(), user, x_studio_team)


async def whole_desk(seat: Seat = Depends(current_seat)) -> Seat:
    """For a route that reads or changes the whole account: refused to a sales chair."""
    if seat.only:
        raise HTTPException(403, "Your role works the leads given to you.")
    return seat
