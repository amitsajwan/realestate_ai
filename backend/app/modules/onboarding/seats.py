"""Which chair a person sits in for this request: the house's desk, their own agent account, or a sales chair in an agent's team
(docs/plan/agent-teams.md; owner, 22 Dec 2026: "pre-sales can send to agent, once with agent, they will assign to sales team", and
"a pre-sales at root can be sales at agent also").

A person's house role stays on `users.studio_role` (roles.py). A chair in an agent's team is a row of `team_members`, written only
here: {_id "<team>:<person>", team_id (the agent's account), user_id, role "sales", active, added_by, added_at, changed_by, changed_at,
areas, areas_from}. `areas` are the places (core/pune_places.py keys) whose leads go to this person by themselves, and `areas_from` since
when: a lead that came before it stays where it is; None means the open ones nobody has go to them too (tracking/assigning.by_area).
One login may have several chairs. Studio names the one in use in the `X-Studio-Team` header ("own" or an agent's account id); the
server checks it on every request, so a chair that was taken away stops at once and a made-up one is refused, never swapped for another.

`Seat.account` is the account whose leads a screen reads and writes (what roles.desk_id was). `Seat.only` is set for a sales chair:
that person sees a lead of the account only while it is assigned to them (`contacts.assigned_to`). A route that does not know about
`only` must depend on `whole_desk`, which refuses a sales chair: forgetting to narrow a list then shows nothing, not everything.
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

from bson import ObjectId
from fastapi import Depends, Header, HTTPException

from app.core import brand, pune_places
from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.platform.text import normalize_indian_mobile

from . import roles

log = logging.getLogger(__name__)

MEMBERS = "team_members"
OWN = "own"
MAX_TEAM = 30        # active sales people one agent can have
MAX_ROWS = 200       # and everyone they ever added: each new number gets an account and a way to sign in
TEAM_ROLES = (roles.SALES,)   # an agent's own pre-sales can come later: one more role here and its row in roles.CAN


# What the buyers domain does for a team, passed in by app/wiring.py (tracking sits above identity and owns `contacts`):
#   unassign(db, account, person, by, now)  takes the person off every lead of the account they were working
#   open_leads(db, account)                 {person: how many open leads they have there}
#   sent_places(db, account)                [place key]: whose leads we send this agent (inbox/coverage.py)
#   regions(db)                             {place key: the zone it is in}, as the admin set it in Coverage
_hooks: Dict[str, Optional[Callable[..., Awaitable[Any]]]] = {"unassign": None, "open_leads": None, "sent_places": None,
                                                           "regions": None}


def configure(unassign: Optional[Callable[..., Awaitable[Any]]] = None,
              open_leads: Optional[Callable[..., Awaitable[Any]]] = None,
              sent_places: Optional[Callable[..., Awaitable[Any]]] = None,
              regions: Optional[Callable[..., Awaitable[Any]]] = None) -> None:
    _hooks.update(unassign=unassign, open_leads=open_leads, sent_places=sent_places, regions=regions)


@dataclass(frozen=True)
class Seat:
    person: str                 # who is signed in: what notes, calls and changes record
    account: str                # whose leads
    role: str
    only: Optional[str] = None  # a sales chair in an agent's team: only leads assigned to this person
    team: str = OWN             # the header value of this chair

    def can(self, permission: str) -> bool:
        # a sales chair in an agent's team works leads only: listings are the house staff's, never the team's
        if self.only is not None and permission in ("listings", "all_listings"):
            return False
        return roles.role_can(self.role, permission)

    @property
    def house_only(self) -> bool:
        """Root presales: the house's leads and the ones it gave out. A buyer an agent brought in themselves is not theirs to see
        (owner, 22 Dec 2026); admin still oversees every lead."""
        return self.only is None and self.role == roles.PRESALES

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


async def runs_team(seat: Seat = Depends(current_seat)) -> Seat:
    """For what only an agent does on their own account: their sales people, who works a lead, who of them sees its number."""
    if not seat.runs_team:
        raise HTTPException(403, "Only an agent on their own account runs a team.")
    return seat


# ---- the chairs a person can switch between (GET /team/me) ----------------------------------------------------------------------

async def team_names(db, team_ids: Iterable[str]) -> Dict[str, str]:
    """{account: how its team is called}: the agent's business name, else theirs."""
    ids = list(dict.fromkeys(team_ids))
    if not ids:
        return {}
    rows = await db.get_collection("agent_public_profiles").find({"agent_id": {"$in": ids}}).to_list(len(ids) + 5)
    out = {str(p["agent_id"]): ((p.get("branding_data") or {}).get("business_name") or p.get("agent_name") or p.get("slug") or "").strip()
           for p in rows}
    out = {k: v for k, v in out.items() if v}
    rest = [i for i in ids if i not in out]
    return {**(await roles.names(db, rest) if rest else {}), **out}


async def me(db, user: Any, seat: Seat) -> dict:
    """roles.me for the chair in use, and every chair they can switch to, their own desk first."""
    own = seat.team == OWN
    rows = [r for r in await memberships(db, seat.person) if r.get("role") in TEAM_ROLES]
    names = await team_names(db, [r["team_id"] for r in rows])
    chairs = [{"team": r["team_id"], "name": names.get(r["team_id"]) or "An agent", "role": r["role"]} for r in rows]
    if own or await has_own_desk(db, user):
        role = roles.role_of(user)
        name = brand.NAME if role != roles.AGENT else (await team_names(db, [seat.person])).get(seat.person) or "My desk"
        chairs.insert(0, {"team": OWN, "name": name, "role": role})
    return {"role": seat.role, "can": {p: seat.can(p) for p in roles.PERMISSIONS}, "owner": own and roles.is_owner_account(user),
            "team": seat.team, "sales_chair": seat.only is not None, "runs_team": seat.runs_team, "chairs": chairs}


# ---- an agent's own sales people: `team_members`, written only here ------------------------------------------------------------

def _oid(user_id: str) -> Any:
    try:
        return ObjectId(user_id)
    except Exception:
        return user_id


def _member_name(row: dict) -> str:
    """How the agent named them. Never the name on their account: that would tell the agent the number already had one."""
    return row.get("name") or f"Sales person …{(row.get('phone') or '')[-4:]}"


def _public(row: dict, open_leads: int = 0) -> dict:
    return {"user_id": row["user_id"], "name": _member_name(row), "phone": row.get("phone") or "", "active": bool(row.get("active")),
            "added_at": row.get("added_at"), "open_leads": open_leads, "areas": list(row.get("areas") or []),
            "area_names": [pune_places.BY_KEY[k].name for k in row.get("areas") or [] if k in pune_places.BY_KEY]}


async def member(db, team_id: str, user_id: str) -> Optional[dict]:
    """The person's chair in this team while it is on, else None: whom the agent may give a lead to."""
    row = await db.get_collection(MEMBERS).find_one({"_id": member_id(team_id, str(user_id))})
    return row if row and row.get("active") and row.get("role") in TEAM_ROLES else None


async def phone_of(db, user_id: str) -> str:
    """The number a person signs in with: where our WhatsApp reaches a sales person, who has no agent profile."""
    return ((await db.get_collection("users").find_one({"_id": _oid(user_id)})) or {}).get("phone") or ""


async def member_names(db, pairs: Iterable[tuple]) -> Dict[tuple, str]:
    """{(team, person): the name the agent gave them}, for the leads they work."""
    want = {member_id(t, p): (t, p) for t, p in pairs if t and p}
    if not want:
        return {}
    rows = await db.get_collection(MEMBERS).find({"_id": {"$in": list(want)}}).to_list(len(want))
    return {want[r["_id"]]: _member_name(r) for r in rows}


async def mine(db, team_id: str) -> List[dict]:
    """GET /team/mine: the agent's sales people, those switched on first."""
    rows = await db.get_collection(MEMBERS).find({"team_id": team_id}).to_list(MAX_ROWS)
    counts = await _hooks["open_leads"](db, team_id) if _hooks["open_leads"] else {}
    out = [_public(r, counts.get(r["user_id"], 0)) for r in rows]
    return sorted(out, key=lambda r: (not r["active"], r["name"].lower(), r["phone"]))


async def own_places(db, team_id: str) -> List[str]:
    """The agent's own areas, as place keys (owner, 25 Dec 2026: "agent is given areas like kharadi, wagholi ... it need to check only
    areas it have"): where Coverage sends them leads, or while they were given none, the areas they name on their own site."""
    given = set(await _hooks["sent_places"](db, team_id)) if _hooks["sent_places"] else set()
    if not given:
        profile = await db.get_collection("agent_public_profiles").find_one({"agent_id": team_id}) or {}
        hits = [pune_places.in_search(str(t)) for t in (profile.get("branding_data") or {}).get("areas") or profile.get("areas") or []]
        given = {h[0].key for h in hits if h}
    return [p.key for p in pune_places.PLACES if p.key in given]


def _taken(rows: Iterable[dict], but: Optional[str]) -> Dict[str, str]:
    """{place key: who handles it} for everyone switched on in the team but this person: an area is one sales person's (owner, 25 Dec
    2026: "if one area is already given to a sales person, it should not be checked for other one")."""
    return {k: _member_name(r) for r in rows if r.get("active") and r["user_id"] != but for k in r.get("areas") or []}


async def _areas(db, team_id: str, keys: Iterable[str], rows: List[dict], person: Optional[str]) -> List[str]:
    """The areas picked for a person: the agent's own that no colleague handles, and any the person already had (Coverage may have
    changed since)."""
    out = list(dict.fromkeys(str(k) for k in keys))
    new = set(out) - {k for r in rows if r["user_id"] == person and r.get("active") for k in r.get("areas") or []}
    if new - set(await own_places(db, team_id) if new else ()):
        raise roles.RoleError("Pick from your own areas", 422)
    taken = _taken(rows, person)
    clash = next((k for k in out if k in new and k in taken), None)
    if clash:
        raise roles.RoleError(f"{taken[clash]} already handles {pune_places.BY_KEY[clash].name}. Take it off them first.", 409)
    return out


async def set_areas(db, team_id: str, user_id: str, areas: Iterable[str], open_too: bool, by: str, now: datetime) -> dict:
    """The areas this person handles: new leads there go to them by themselves, and with `open_too` the open ones nobody has."""
    row = await member(db, team_id, user_id)
    if not row:
        raise roles.RoleError("That person is not in your team", 404)
    keys = await _areas(db, team_id, areas, await db.get_collection(MEMBERS).find({"team_id": team_id}).to_list(MAX_ROWS + 1), user_id)
    upd = {"areas": keys, "areas_from": None if open_too else now, "changed_by": by, "changed_at": now}
    await db.get_collection(MEMBERS).update_one({"_id": row["_id"]}, {"$set": upd})
    counts = await _hooks["open_leads"](db, team_id) if _hooks["open_leads"] else {}
    return _public({**row, **upd}, counts.get(user_id, 0))


async def regions(db) -> Dict[str, str]:
    """{place key: the zone it is in}: East, West or Central Pune, or Others, unless the admin moved it."""
    return await _hooks["regions"](db) if _hooks["regions"] else {p.key: p.region for p in pune_places.PLACES}


async def places(db, team_id: str) -> List[dict]:
    """The agent's own areas, to pick a sales person's from."""
    own, zone = await own_places(db, team_id), await regions(db)
    return [{"key": k, "name": pune_places.BY_KEY[k].name, "zone": zone[k]} for k in own]


async def with_areas(db) -> List[dict]:
    """Every switched-on sales person who handles areas, in any agent's team."""
    rows = await db.get_collection(MEMBERS).find({"active": True}).to_list(None)
    return [{"team": r["team_id"], "person": r["user_id"], "name": _member_name(r), "areas": set(r["areas"]), "since": r.get("areas_from")}
            for r in rows if r.get("role") in TEAM_ROLES and r.get("areas")]


def _back_on(row: dict, rows: List[dict], now: datetime) -> dict:
    """Switched on again, a person has the areas nobody took over meanwhile, for the leads from now on."""
    taken = _taken(rows, row["user_id"])
    return {"areas": [k for k in row.get("areas") or [] if k not in taken], "areas_from": now}


async def add(db, team_id: str, phone: str, name: str, by: str, now: datetime,
              create_user: Callable[[str], Awaitable[Any]], areas: Optional[Iterable[str]] = None) -> dict:
    """A sales person in this agent's team by mobile number, or their chair switched on again. An account they already have is left
    exactly as it is (its role, its name, on or off); a new number gets one. Nothing in the answer says which it was."""
    try:
        number = normalize_indian_mobile(phone)
    except ValueError as e:
        raise roles.RoleError(str(e))
    clean = " ".join((name or "").split())[:60]
    users, members = db.get_collection("users"), db.get_collection(MEMBERS)
    agent = await users.find_one({"_id": _oid(team_id)}) or {}
    doc = await users.find_one({"phone": number})
    if number == agent.get("phone") or (doc and str(doc["_id"]) == team_id):
        raise roles.RoleError("That is your own number", 409)
    rows = await members.find({"team_id": team_id}).to_list(MAX_ROWS + 1)
    old = next((r for r in rows if doc and r["user_id"] == str(doc["_id"])), None)
    handles = {}
    if areas is not None:
        handles = {"areas": await _areas(db, team_id, areas, rows, old["user_id"] if old else None), "areas_from": now}
    elif old and not old.get("active"):
        handles = _back_on(old, rows, now)
    if not (old and old.get("active")):
        if sum(1 for r in rows if r.get("active")) >= MAX_TEAM:
            raise roles.RoleError(f"A team can have {MAX_TEAM} people. Switch someone off first.", 409)
        if not old and len(rows) >= MAX_ROWS:
            raise roles.RoleError("You have added too many numbers. Write to us and we will help.", 409)
    if doc is None:
        await create_user(number)
        doc = await users.find_one({"phone": number})
        if not doc:
            raise roles.RoleError("Could not add that number. Try again.", 500)
        if clean:
            first, _, last = clean.partition(" ")
            await users.update_one({"_id": doc["_id"]}, {"$set": {"first_name": first, "last_name": last or None}})
    person = str(doc["_id"])
    sets = {"active": True, "role": roles.SALES, "phone": number, "changed_by": by, "changed_at": now, **({"name": clean} if clean else {}), **handles}
    await members.update_one({"_id": member_id(team_id, person)}, {
        "$set": sets, "$setOnInsert": {"team_id": team_id, "user_id": person, "added_by": by, "added_at": now}}, upsert=True)
    log.info("team %s: sales person %s added by %s", team_id, person, by)
    row = await members.find_one({"_id": member_id(team_id, person)})
    counts = await _hooks["open_leads"](db, team_id) if _hooks["open_leads"] else {}
    return _public(row, counts.get(person, 0))


async def set_active(db, team_id: str, user_id: str, active: bool, by: str, now: datetime) -> dict:
    """Switch one chair on or off. Off: their next request is refused, and the leads they worked here go back to the agent. Their
    account, their other chairs and their house role stay as they are."""
    members = db.get_collection(MEMBERS)
    row = await members.find_one({"_id": member_id(team_id, user_id)})
    if not row or row.get("team_id") != team_id:
        raise roles.RoleError("That person is not in your team", 404)
    again: dict = {}
    if active and not row.get("active"):
        rows = await members.find({"team_id": team_id}).to_list(MAX_ROWS + 1)
        if sum(1 for r in rows if r.get("active")) >= MAX_TEAM:
            raise roles.RoleError(f"A team can have {MAX_TEAM} people. Switch someone off first.", 409)
        again = _back_on(row, rows, now)
    upd = {"active": bool(active), **again, "changed_by": by, "changed_at": now}
    await members.update_one({"_id": row["_id"]}, {"$set": upd})
    if not active and _hooks["unassign"]:   # after the chair is off, so nothing is given to them in between
        await _hooks["unassign"](db, team_id, user_id, by, now)
    log.info("team %s: sales person %s switched %s by %s", team_id, user_id, "on" if active else "off", by)
    counts = await _hooks["open_leads"](db, team_id) if _hooks["open_leads"] else {}
    return _public({**row, **upd}, counts.get(user_id, 0))


async def needs_sign_in(db, user_id: str) -> bool:
    """Whether they still sign in for something: a chair in any team, a house role or a site of their own."""
    if await memberships(db, user_id):
        return True
    if await roles.stored_role(db, user_id) != roles.AGENT:
        return True
    return await db.get_collection("agent_public_profiles").find_one({"agent_id": user_id}) is not None
