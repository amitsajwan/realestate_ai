"""POST /join/otp/request -> /join/otp/verify -> /join/site: phone to live website.

Studio roles, mounted at /team (roles.py):
  GET /team/me      the chair in use (seats.py): its role, what it may open, and the chairs they can switch to
  GET /team/mine    (agent) their own sales people; POST adds one by {phone, name, areas}; PUT /team/mine/{user_id}/active {active}
  PUT /team/mine/{user_id}/areas (agent) {areas, open_too}: whose leads go to them by themselves; GET /team/places lists the areas
  GET /team         (admin) the owner and everyone with a role other than agent
  PUT /team/role    (admin) {phone, role}: give the Studio account on that number a role (admin | presales | sales | agent)
  POST /team/member (admin) {phone, name, role}: add someone to the team, with an account and sign-in made for them when they
                    have none (docs/plan/studio-roles.md). Returns their personal code once, in invite mode, to send them
  PUT /team/member/{user_id}/active (admin) {active}: switch a team member's Studio account on or off
"""
from datetime import datetime, timezone
import urllib.parse
from typing import Awaitable, Callable, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from fastapi_users.authentication import JWTStrategy

from app.core import brand, pune_places
from app.core.auth_backend import current_active_user
from app.core.config import settings
from app.core.database import get_database
from app.models.user import User

from . import roles, seats
from .invites import InviteService
from .otp import ConsoleOTPProvider, OTPError, OTPService
from .schemas import LoginResult, OTPRequest, OTPRequested, OTPVerify, SiteCreate, SiteResult, SiteUpdate
from .service import BeanieUserStore, OnboardingError, OnboardingService

router = APIRouter()
team_router = APIRouter()

_send_code: Optional[Callable[[str, str], Awaitable[None]]] = None


def configure(send_code: Optional[Callable[[str, str], Awaitable[None]]] = None) -> None:
    """The composition root (app/wiring.py) passes in how a login code reaches a phone: WhatsApp sits above this module."""
    global _send_code
    _send_code = send_code


def _agent_jwt() -> JWTStrategy:
    # Same secret/algorithm as the app-wide strategy, longer expiry: tokens validate everywhere
    # because expiry is read from the token's own `exp` claim.
    return JWTStrategy(secret=settings.jwt_secret_key, algorithm=settings.jwt_algorithm,
                       lifetime_seconds=settings.join_token_days * 86400)


def get_service() -> OnboardingService:
    db = get_database()
    if settings.join_mode == "invite":
        verifier = InviteService(db, settings.jwt_secret_key, send_code=_send_code)
    else:
        verifier = OTPService(db, ConsoleOTPProvider(), settings.jwt_secret_key)
    return OnboardingService(db, verifier, BeanieUserStore(), _agent_jwt().write_token, settings.public_site_url)


@router.post("/otp/request", response_model=OTPRequested)
async def request_otp(body: OTPRequest, svc: OnboardingService = Depends(get_service)):
    try:
        code = await svc.request_code(body.phone)
    except OTPError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    failed = bool(getattr(svc.otp, "send_failed", False))   # invites: WhatsApp refused the code (the screen says so)
    return OTPRequested(sent=not failed, dev_code=code if code and settings.environment == "development" else None,
                        mode="invite" if settings.join_mode == "invite" and not code else "otp")


@router.post("/otp/verify", response_model=LoginResult)
async def verify_otp(body: OTPVerify, svc: OnboardingService = Depends(get_service)):
    try:
        return await svc.verify_and_login(body.phone, body.code)
    except OTPError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@router.post("/site", response_model=SiteResult)
async def create_site(body: SiteCreate, user: User = Depends(current_active_user),
                      svc: OnboardingService = Depends(get_service)):
    return await svc.create_site(user, body)


@router.patch("/site")
async def update_site(body: SiteUpdate, user: User = Depends(current_active_user),
                      svc: OnboardingService = Depends(get_service)):
    try:
        return await svc.update_site(user, body)
    except OnboardingError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@router.get("/site")
async def get_site(user: User = Depends(current_active_user), svc: OnboardingService = Depends(get_service)):
    try:
        return await svc.get_site(user)
    except OnboardingError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


# ---- the team ---------------------------------------------------------------------------------------------------------------

class RoleIn(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    role: str = Field(..., min_length=1, max_length=16)


async def admin_only(user: User = Depends(current_active_user)) -> User:
    if roles.is_admin(user):
        return user
    raise HTTPException(403, "Only an admin can see or change the team")


@team_router.get("/me")
async def team_me(user: User = Depends(current_active_user), seat: seats.Seat = Depends(seats.current_seat)) -> dict:
    return await seats.me(get_database(), user, seat)


@team_router.get("")
async def team_list(user: User = Depends(admin_only)) -> dict:
    return {"items": await roles.team(get_database(), invite_mode=_invite_mode()), "roles": list(roles.ROLES)}


@team_router.put("/role")
async def team_set_role(body: RoleIn, user: User = Depends(admin_only)) -> dict:
    try:
        return await roles.set_role(get_database(), body.phone, body.role, str(user.id), datetime.now(timezone.utc))
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))


class MemberIn(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    name: str = Field("", max_length=60)
    role: str = Field(..., min_length=1, max_length=16)


class ActiveIn(BaseModel):
    active: bool


def _invite_mode() -> bool:
    return settings.join_mode == "invite"


async def _sign_in_access(db, row: dict) -> dict:
    """In invite mode a number signs in only with an invite: make sure an on member has one (a personal code, returned once with
    a WhatsApp message to send them), and take it back when they are switched off. Each sign-in still sends a one-time code on
    WhatsApp too, so the personal code is the fallback."""
    out = {"code": None, "whatsapp_message": None, "whatsapp_url": None}
    if not _invite_mode() or not row["phone"]:
        return out
    invites = InviteService(db, settings.jwt_secret_key)
    if not row["active"]:
        await invites.revoke(row["phone"])
        return out
    inv = await db.get_collection("invites").find_one({"_id": row["phone"]})
    if inv and not inv.get("revoked"):
        return out
    code = await invites.issue(row["phone"], f"team {row['role']}")
    first = (row["name"].split() or ["there"])[0]
    site = settings.public_site_url.rstrip("/")
    msg = (f"Hi {first}, you are on the {brand.NAME} team. Open {site}/join, enter {row['phone'][3:]} and your code {code} "
           f"(or the code we send on WhatsApp). Please don't share it.")
    return {"code": code, "whatsapp_message": msg,
            "whatsapp_url": f"https://wa.me/{row['phone'].lstrip('+')}?text={urllib.parse.quote(msg)}"}


@team_router.post("/member")
async def team_add_member(body: MemberIn, user: User = Depends(admin_only)) -> dict:
    db = get_database()
    try:
        row = await roles.add_member(db, body.phone, body.name, body.role, str(user.id), datetime.now(timezone.utc),
                                     BeanieUserStore().create)
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))
    access = await _sign_in_access(db, row)
    return {**row, "can_sign_in": True, **access}


@team_router.put("/member/{user_id}/active")
async def team_set_active(user_id: str, body: ActiveIn, user: User = Depends(admin_only)) -> dict:
    db = get_database()
    try:
        row = await roles.set_active(db, user_id, body.active, str(user.id), datetime.now(timezone.utc))
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))
    access = await _sign_in_access(db, row)
    return {**row, "can_sign_in": row["active"], **access}


# ---- an agent's own sales people (docs/plan/agent-teams.md) -----------------------------------------------------------------------

class TeamPersonIn(BaseModel):
    phone: str = Field(..., min_length=10, max_length=20)
    name: str = Field("", max_length=60)
    areas: Optional[List[str]] = Field(None, max_length=300)   # place keys; None leaves what they had


class AreasIn(BaseModel):
    areas: List[str] = Field(..., max_length=300)
    open_too: bool = False


async def _chair_access(db, seat: seats.Seat, row: dict) -> dict:
    """Sign-in for a sales person, in the shape of _sign_in_access. The answer is the same for every number, new or not, so it never
    tells the agent whether someone has an account. `code` is always null: a personal code signs in to the whole account, whatever
    it is given later, so it is not the agent's to hold. They sign in with the code WhatsApp sends to their own phone."""
    if _invite_mode():
        invites = InviteService(db, settings.jwt_secret_key)
        if row["active"]:
            await invites.let_in_for_team(row["phone"])
        elif not await seats.needs_sign_in(db, row["user_id"]):
            await invites.end_for_team(row["phone"])
    out = {"code": None, "whatsapp_message": None, "whatsapp_url": None}
    if not row["active"]:
        return out
    team = (await seats.team_names(db, [seat.account])).get(seat.account) or "your agent"
    msg = (f"Hi, you can now work with {team} in {brand.NAME} Studio. Open {settings.public_site_url.rstrip('/')}/join and enter this "
           f"mobile number. We send you a code on WhatsApp to sign in.")
    return {**out, "whatsapp_message": msg, "whatsapp_url": f"https://wa.me/{row['phone'].lstrip('+')}?text={urllib.parse.quote(msg)}"}


@team_router.get("/mine")
async def my_team(seat: seats.Seat = Depends(seats.runs_team)) -> dict:
    return {"items": await seats.mine(get_database(), seat.account)}


@team_router.post("/mine")
async def my_team_add(body: TeamPersonIn, seat: seats.Seat = Depends(seats.runs_team)) -> dict:
    db = get_database()
    try:
        row = await seats.add(db, seat.account, body.phone, body.name, seat.person, datetime.utcnow(), BeanieUserStore().create, body.areas)
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))
    return {**row, "role": roles.SALES, "can_sign_in": True, **await _chair_access(db, seat, row)}


@team_router.get("/places")
async def places(seat: seats.Seat = Depends(seats.runs_team)) -> dict:
    """The places an agent picks from for a sales person's areas."""
    return {"items": [{"key": p.key, "name": p.name, "zone": p.zone} for p in pune_places.PLACES]}


@team_router.put("/mine/{user_id}/areas")
async def my_team_areas(user_id: str, body: AreasIn, seat: seats.Seat = Depends(seats.runs_team)) -> dict:
    try:
        return await seats.set_areas(get_database(), seat.account, user_id, body.areas, body.open_too, seat.person, datetime.utcnow())
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))


@team_router.put("/mine/{user_id}/active")
async def my_team_switch(user_id: str, body: ActiveIn, seat: seats.Seat = Depends(seats.runs_team)) -> dict:
    db = get_database()
    try:
        row = await seats.set_active(db, seat.account, user_id, body.active, seat.person, datetime.utcnow())
    except roles.RoleError as e:
        raise HTTPException(e.status_code, str(e))
    return {**row, "role": roles.SALES, "can_sign_in": row["active"], **await _chair_access(db, seat, row)}
