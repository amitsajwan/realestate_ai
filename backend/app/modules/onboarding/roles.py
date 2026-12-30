"""Studio roles: who signs in to Studio and what each one may do (docs/plan/studio-roles.md).

  admin     the owner and anyone the owner makes admin: everything, the team included
  presales  works every lead of the house: sees them all, answers buyers, assigns leads to agents and sales, adds and edits
            any agent's listings. No SEO, site, content, newsroom, press, money or settings
  sales     an in-house closer: the leads given to them, like an agent, and adds and edits the house's listings. No marketing
            screens
  agent     a partner agent (the default): their own leads and listings

The role is `users.studio_role`; a user without one is admin when they are a superuser or one of the owner ids, else agent, so
nothing changes for an account until the owner gives it a role. The owner ids and the house account (the account that holds the
leads nobody was given yet) come from above through `configure`, called by wiring.py.

Presales and an admin who is not the owner work on the house account: `desk_id` is the account a lead screen reads and writes,
so they see the owner's leads and act on them, while their own login and role decide what they may open. Listings have their own
rule (`listings_account`): presales and sales have no website of their own, so what they add is the house's.
"""
import logging
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, Iterable, List, Optional

from bson import ObjectId

from app.platform.text import normalize_indian_mobile

log = logging.getLogger(__name__)

ADMIN, PRESALES, SALES, AGENT = "admin", "presales", "sales", "agent"
ROLES = (ADMIN, PRESALES, SALES, AGENT)

# What each role may do. Every check in the code asks for a permission (`can(user, "see_numbers")`), never for a role's name, so a
# new role is one more row here and nothing else changes (owner, 18 Dec 2026: "think for future also, when we have more agents and
# roles"). The screens read this from /team/me; the server checks the same rules on its routes.
#   all_leads           every lead of the house, not only the ones given to them
#   assign_leads        pass leads to agents and sales
#   see_numbers         a buyer's number on every lead they can open, anytime. Without it, the number of a lead the house gave them
#                       stays hidden until someone with approve_numbers shows it to them (docs/plan/studio-numbers.md)
#   approve_numbers     show a hidden number to the person holding the lead, say no, or hide it again; read who saw which number
#   whatsapp_reply      write to a buyer in Studio inside WhatsApp's 24 hours, and in the website chat
#   whatsapp_templates  send our approved WhatsApp templates from Studio (the only messages WhatsApp allows after 24 hours)
#   listings            add and edit listings, with their photos, floor plans and brochure, and publish them (owner, 30 Dec 2026:
#                       "Give to sales and pre-sales add listing and related access by default")
#   all_listings        add and edit any agent's listings, not only one's own or the house's (owner, 30 Dec 2026: "Pre-sales can
#                       update and add any listings"); listings.access
#   remove_listings     delete a listing for good
PERMISSIONS = ("all_leads", "assign_leads", "see_numbers", "approve_numbers", "whatsapp_reply", "whatsapp_templates",
               "listings", "all_listings", "remove_listings", "marketing", "owner_screens", "team")
_LEAD_DESK = {"all_leads": True, "assign_leads": True, "see_numbers": True, "approve_numbers": True}
_WORKS_LEADS = {"whatsapp_reply": True, "whatsapp_templates": True}
CAN: Dict[str, Dict[str, bool]] = {
    ADMIN: {p: True for p in PERMISSIONS},
    PRESALES: {**dict.fromkeys(PERMISSIONS, False), **_LEAD_DESK, **_WORKS_LEADS, "listings": True, "all_listings": True},
    SALES: {**dict.fromkeys(PERMISSIONS, False), **_WORKS_LEADS, "listings": True},
    AGENT: {**dict.fromkeys(PERMISSIONS, False), **_WORKS_LEADS, "listings": True, "remove_listings": True, "marketing": True},
}
STAFF = (PRESALES, SALES)   # the house's own people: no website or listings of their own

_hooks: Dict[str, Callable[[], Any]] = {"owner_ids": lambda: (), "house_id": lambda: ""}


def configure(owner_ids: Optional[Callable[[], Iterable[str]]] = None, house_id: Optional[Callable[[], str]] = None) -> None:
    if owner_ids is not None:
        _hooks["owner_ids"] = owner_ids
    if house_id is not None:
        _hooks["house_id"] = house_id


def _uid(user: Any) -> str:
    return str(getattr(user, "id", "") or "")


def is_owner_account(user: Any) -> bool:
    """The owner's own login: a superuser or one of the owner ids. Its role can't be changed from Studio."""
    return bool(getattr(user, "is_superuser", False)) or _uid(user) in tuple(_hooks["owner_ids"]())


def role_of(user: Any) -> str:
    given = getattr(user, "studio_role", None)
    if given in ROLES:
        return ADMIN if is_owner_account(user) else given
    return ADMIN if is_owner_account(user) else AGENT


def is_admin(user: Any) -> bool:
    return role_of(user) == ADMIN


def can(user: Any, permission: str) -> bool:
    """Whether this person's role has the permission (PERMISSIONS). An unknown permission is no."""
    return bool(CAN[role_of(user)].get(permission, False))


def role_can(role: Optional[str], permission: str) -> bool:
    """The same for a role read from a stored user (`studio_role`), for a person who is not the one signed in."""
    return bool(CAN.get(role or AGENT, CAN[AGENT]).get(permission, False))


def manages_leads(user: Any) -> bool:
    """Admin and presales: every lead of the house, and passing them on."""
    return can(user, "assign_leads")


def desk_id(user: Any) -> str:
    """The account whose leads this user works on: the house's for presales and an admin who is not the owner, else their own.
    The owner's login keeps its own id, so the owner's screens read what they always read."""
    if is_owner_account(user) or not manages_leads(user):
        return _uid(user)
    return str(_hooks["house_id"]() or "") or _uid(user)


def listings_account(user: Any) -> str:
    """The account whose listings this person adds and edits: the house's for presales and sales, else their own (an admin keeps
    their own, as before). It follows the person's house role, not the chair they sit in."""
    if role_of(user) not in STAFF:
        return _uid(user)
    return str(_hooks["house_id"]() or "") or _uid(user)


def house_accounts() -> List[str]:
    """The accounts that hold and give out the house's leads: the house account and the owner's logins. A lead passed by one of
    them is the team's to decide about (who may see its number, tracking.numbers)."""
    return [x for x in dict.fromkeys([str(_hooks["house_id"]() or ""), *map(str, _hooks["owner_ids"]())]) if x]


def desk_accounts(account: str) -> List[str]:
    """Whose leads count as this account's own when the desk looks at everything it gave out: every house account for a house account
    (a lead passed by the owner's login is presales' to follow too), else the account alone."""
    house = house_accounts()
    return house if account in house else [account]


def me(user: Any) -> dict:
    role = role_of(user)
    return {"role": role, "can": dict(CAN[role]), "owner": is_owner_account(user)}


# ---- the team: users.studio_role, written only here (identity owns `users`) ---------------------------------------------------

class RoleError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _row(doc: dict, owners: Iterable[str]) -> dict:
    uid = str(doc["_id"])
    owner = bool(doc.get("is_superuser")) or uid in tuple(owners)
    name = " ".join(x for x in (doc.get("first_name"), doc.get("last_name")) if x) or doc.get("company") or ""
    return {"user_id": uid, "phone": doc.get("phone") or "", "name": name.strip(), "owner": owner,
            "role": ADMIN if owner else (doc.get("studio_role") if doc.get("studio_role") in ROLES else AGENT),
            "active": doc.get("is_active", True) is not False, "role_set_at": doc.get("studio_role_at")}


async def names(db, user_ids: Iterable[str]) -> Dict[str, str]:
    """{user id: the person's name} for Studio accounts, so what a presales or sales person did on a lead can say who did it
    (docs/plan/studio-crm.md step 6); they may have no agent page to take a name from. An account with no name is named by the
    last 4 digits of its number; an id that is no account is left out."""
    want = {str(i) for i in user_ids if i}
    if not want:
        return {}
    ids: list = []
    for i in want:
        try:
            ids.append(ObjectId(i))
        except Exception:
            ids.append(i)
    out = {}
    for d in await db.get_collection("users").find({"_id": {"$in": ids}}).to_list(len(ids) + 5):
        row = _row(d, ())
        out[row["user_id"]] = row["name"] or (f"…{row['phone'][-4:]}" if row["phone"] else "A team member")
    return out


async def stored_role(db, user_id: str) -> str:
    """The role of the Studio account with this id (an agent's `agent_id` is their account's id), for a person who is not the one
    signed in: a lead's holder when the lead is passed to them. An id that is no account is an agent."""
    try:
        key: Any = ObjectId(str(user_id))
    except Exception:
        key = str(user_id)
    doc = await db.get_collection("users").find_one({"_id": key}) or (
        await db.get_collection("users").find_one({"_id": str(user_id)}) if key != str(user_id) else None)
    return _row(doc, tuple(_hooks["owner_ids"]()))["role"] if doc else AGENT


async def team(db, invite_mode: bool = False) -> List[dict]:
    """The owner and everyone who was given a role other than agent; agents are the many, listed on Agents. `can_sign_in`: the
    account is on and, when sign-in needs an invite (`invite_mode`), its number has one that was not revoked."""
    owners = tuple(_hooks["owner_ids"]())
    ids = []
    for o in owners:
        try:
            ids.append(ObjectId(o))
        except Exception:
            ids.append(o)
    flt = {"$or": [{"studio_role": {"$in": [ADMIN, PRESALES, SALES]}}, {"is_superuser": True}, {"_id": {"$in": ids}}]}
    rows = [_row(d, owners) for d in await db.get_collection("users").find(flt).to_list(500)]
    invited = set()
    if invite_mode:
        phones = [r["phone"] for r in rows if r["phone"]]
        invited = {i["_id"] for i in await db.get_collection("invites").find(
            {"_id": {"$in": phones}, "revoked": {"$ne": True}}).to_list(len(phones) or 1)}
    for r in rows:
        r["can_sign_in"] = r["active"] and (r["owner"] or not invite_mode or r["phone"] in invited)
    order = {ADMIN: 0, PRESALES: 1, SALES: 2, AGENT: 3}
    return sorted(rows, key=lambda r: (order[r["role"]], r["name"].lower(), r["phone"]))


async def add_member(db, phone: str, name: str, role: str, by: str, now: datetime,
                     create_user: Callable[[str], Awaitable[Any]]) -> dict:
    """Add someone to the team by mobile number: their Studio account (made now when they have none, by `create_user`, so they
    need not sign up as an agent first), their name when the account has none, the role, and switched on. Signing in is the
    router's part (an invite in invite mode), since how a login code reaches a phone sits there."""
    if role not in ROLES:
        raise RoleError(f"Role must be one of {', '.join(ROLES)}")
    try:
        number = normalize_indian_mobile(phone)
    except ValueError as e:
        raise RoleError(str(e))
    users = db.get_collection("users")
    owners = tuple(_hooks["owner_ids"]())
    doc = await users.find_one({"phone": number})
    if doc and (bool(doc.get("is_superuser")) or str(doc["_id"]) in owners):
        raise RoleError("The owner's account is always admin", 409)
    created = doc is None
    if created:
        await create_user(number)
        doc = await users.find_one({"phone": number})
        if not doc:
            raise RoleError("Could not make a Studio account on that number. Try again.", 500)
    upd: Dict[str, Any] = {"studio_role": role, "studio_role_by": by, "studio_role_at": now, "is_active": True,
                           "active_by": by, "active_at": now}
    clean = " ".join((name or "").split())[:60]
    if clean and not (doc.get("first_name") or doc.get("last_name")):
        first, _, last = clean.partition(" ")
        upd.update(first_name=first, last_name=last or None)
    await users.update_one({"_id": doc["_id"]}, {"$set": upd})
    log.info("team member %s added as %s by %s (new account: %s)", doc["_id"], role, by, created)
    return {**_row({**doc, **upd}, owners), "created": created}


async def set_active(db, user_id: str, active: bool, by: str, now: datetime) -> dict:
    """Switch a team member's Studio account on or off. Off: every Studio screen refuses them (the login checks `is_active`) and
    they can't sign in again; their leads and what they did stay. The owner's account, and your own, can't be switched off."""
    users = db.get_collection("users")
    try:
        key: Any = ObjectId(user_id)
    except Exception:
        key = user_id
    doc = await users.find_one({"_id": key})
    owners = tuple(_hooks["owner_ids"]())
    if not doc or _row(doc, owners)["role"] == AGENT:
        raise RoleError("That person is not on the team", 404)
    if bool(doc.get("is_superuser")) or str(doc["_id"]) in owners:
        raise RoleError("The owner's account is always on", 409)
    if str(doc["_id"]) == str(by) and not active:
        raise RoleError("You can't switch off your own account", 409)
    upd = {"is_active": bool(active), "active_by": by, "active_at": now}
    await users.update_one({"_id": doc["_id"]}, {"$set": upd})
    log.info("studio account %s switched %s by %s", doc["_id"], "on" if active else "off", by)
    return _row({**doc, **upd}, owners)


async def sales_people(db, user_id: Optional[str] = None) -> List[dict]:
    """Our own sales people who are switched on, as team rows: whom the desk can give a lead without them having an agent page.
    `user_id`: only that one."""
    return [r for r in await team(db) if r["role"] == SALES and r["active"] and (user_id is None or r["user_id"] == user_id)]


async def with_permission(db, permission: str) -> List[str]:
    """The ids of the team accounts whose role has this permission (an agent's never does for the team's permissions), so an
    alert reaches each person who can act on it: who approves numbers, for one."""
    return [r["user_id"] for r in await team(db) if r["active"] and role_can(r["role"], permission)]


async def set_role(db, phone: str, role: str, by: str, now: datetime) -> dict:
    """Give the Studio account on this mobile number a role. They must have signed in to Studio once (an account exists)."""
    if role not in ROLES:
        raise RoleError(f"Role must be one of {', '.join(ROLES)}")
    try:
        number = normalize_indian_mobile(phone)
    except ValueError as e:
        raise RoleError(str(e))
    users = db.get_collection("users")
    doc = await users.find_one({"phone": number})
    if not doc:
        raise RoleError(f"No Studio account on {number} yet. Ask them to sign in at /join once, then give the role.", 404)
    owners = tuple(_hooks["owner_ids"]())
    if bool(doc.get("is_superuser")) or str(doc["_id"]) in owners:
        raise RoleError("The owner's account is always admin", 409)
    await users.update_one({"_id": doc["_id"]}, {"$set": {"studio_role": role, "studio_role_by": by, "studio_role_at": now}})
    log.info("studio role of %s set to %s by %s", doc["_id"], role, by)
    return _row({**doc, "studio_role": role, "studio_role_at": now}, owners)
