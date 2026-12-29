"""Owner-only Admin home endpoints, mounted at /admin (bearer auth).

Closed by default, like the concierge: only superusers and ids in CONCIERGE_OWNER_IDS get in (403 otherwise).
"""
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core import brand
from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.concierge import config as concierge_config
from app.modules.concierge.router import get_service as get_concierge, limiter
from app.modules.concierge.service import ConciergeError
from app.modules.onboarding import verification
from app.modules.areastats import planlibrary

from app.modules.whatsapp import health as wa_health
from app.platform import controls
from . import health, watch
from .service import AdminError, AdminService

router = APIRouter()
# no auth: GET /public/alive, for the outside check (.github/workflows/watchdog.yml). It names the failing rows' keys, nothing more
public_router = APIRouter()


@public_router.get("/alive")
async def alive() -> JSONResponse:
    """200 while the system watch runs and nothing that stops buyers is red; 503 otherwise, so a scheduled check fails and
    GitHub emails."""
    out = await watch.alive(get_database(), datetime.now(timezone.utc))
    return JSONResponse(out, status_code=200 if out["ok"] else 503, headers={"Cache-Control": "no-store"})


async def owner_only(user: User = Depends(current_active_user)) -> User:
    if roles.is_admin(user) or str(user.id) in concierge_config.owner_ids():
        return user
    raise HTTPException(403, f"Only the {brand.NAME} owner can open Admin")


def get_service() -> AdminService:
    return AdminService(get_database())


def get_ai_ping():
    return health.default_ai_ping


class ControlsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    posting_paused: Optional[bool] = None
    comments_paused: Optional[bool] = None
    news_paused: Optional[bool] = None
    whatsapp_ai_on: Optional[bool] = None


def _agent_view(a: dict) -> dict:
    keep = ("id", "name", "label", "slug", "mobile", "site_url", "progress", "listing_count", "consent_given", "last_activity", "checklist")
    return {k: a.get(k) for k in keep}


@router.get("/overview")
async def overview(user: User = Depends(owner_only), svc: AdminService = Depends(get_service), concierge=Depends(get_concierge),
                   ai_ping=Depends(get_ai_ping)) -> dict:
    ctl = await svc.controls()
    rows = await watch.health_rows(svc, ai_ping, ctl)
    return {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "counts": await svc.counts(),
        "waiting": await svc.waiting(),
        "invite_requests": await svc.invite_requests(),
        "agents": [_agent_view(a) for a in await concierge.list_agents()],
        "health": rows,
        "controls": ctl,
    }


@router.get("/controls")
async def get_controls(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    return await svc.controls()


@router.post("/controls")
async def set_controls(body: ControlsIn, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    limiter.check(str(user.id), "admin-controls", 30, 60.0)
    return await controls.set_controls(svc.db, body.model_dump(exclude_none=True), str(user.id), svc.now())


@router.get("/invite-requests")
async def invite_requests(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    return {"items": await svc.invite_requests()}


@router.get("/trial-signups")
async def trial_signups(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    return {"items": await svc.trial_signups()}


async def _run(coro):
    try:
        return await coro
    except (AdminError, ConciergeError) as e:
        raise HTTPException(e.status_code, getattr(e, "detail", None) or str(e))


@router.post("/invite-requests/{id}/invite")
async def invite(id: str, user: User = Depends(owner_only), svc: AdminService = Depends(get_service), concierge=Depends(get_concierge)) -> dict:
    limiter.check(str(user.id), "invite", 10, 3600.0)  # the same budget as Add agent
    return await _run(svc.invite(id, str(user.id), concierge))


@router.post("/invite-requests/{id}/dismiss")
async def dismiss(id: str, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    return await _run(svc.dismiss(id, str(user.id)))


# ---- hot projects banner on the public site (areastats/spotlight.py) ---------------------------------------------------------
from app.modules.areastats import spotlight  # noqa: E402


class SpotlightItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    slug: str
    area: Optional[str] = None
    note: Optional[str] = None
    until: Optional[str] = None


class SpotlightIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auto: bool = True
    items: list[SpotlightItemIn] = []


@router.get("/spotlight")
async def get_spotlight(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """The owner's picks, plus what the strip shows right now on pages with no area (to check the result)."""
    return {**await spotlight.get_config(svc.db), "preview": await spotlight.public(svc.db)}


@router.put("/spotlight")
async def put_spotlight(body: SpotlightIn, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    limiter.check(str(user.id), "admin-spotlight", 30, 60.0)
    try:
        cfg = await spotlight.set_config(svc.db, body.model_dump(), str(user.id), svc.now())
    except spotlight.SpotlightError as e:
        raise HTTPException(400, str(e))
    return {**cfg, "preview": await spotlight.public(svc.db)}


# ---- pins for the area maps waiting for the owner (areastats/mappins.py) ----------------------------------------------------
from app.modules.areastats import mappins  # noqa: E402


class MapPinDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool


class FloorPlanDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    regno: str = Field(min_length=8, max_length=20)
    path: str = Field(min_length=1, max_length=300)
    approve: bool


@router.get("/map-pins")
async def get_map_pins(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Pins the daily round was not sure of: the project, the Google place, why it is in doubt and a Google Maps link."""
    return {"items": await mappins.doubtful(svc.db)}


@router.post("/map-pins/{regno}")
async def decide_map_pin(regno: str, body: MapPinDecisionIn, user: User = Depends(owner_only),
                         svc: AdminService = Depends(get_service)) -> dict:
    """Approve (on the map at once) or reject (never offered again for this project; the next round looks for another place)."""
    limiter.check(str(user.id), "admin-map-pins", 60, 60.0)
    try:
        await mappins.decide(svc.db, regno, body.approve, str(user.id), svc.now())
    except mappins.PinError as e:
        raise HTTPException(404, str(e))
    return {"items": await mappins.doubtful(svc.db)}


@router.get("/floor-plans")
async def get_floor_plans(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Floor plans found during project enrichment, and those agents uploaded with their live listings, waiting for the owner to
    approve or reject."""
    return {"items": await planlibrary.pending(svc.db)}


@router.post("/floor-plans/decision")
async def decide_floor_plan(body: FloorPlanDecisionIn, user: User = Depends(owner_only),
                            svc: AdminService = Depends(get_service)) -> dict:
    limiter.check(str(user.id), "admin-floor-plans", 60, 60.0)
    try:
        await planlibrary.decide(svc.db, body.regno, body.path, body.approve, str(user.id), svc.now())
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"items": await planlibrary.pending(svc.db)}


# ---- on the ground: a person's dated note from the site (areastats/sitevisits.py) ----------------------------------------------
from datetime import date as _date  # noqa: E402

from app.modules.areastats import sitevisits  # noqa: E402
from app.modules.onboarding import roles  # noqa: E402


class SiteVisitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project: str = Field(min_length=3, max_length=300)     # MahaRERA number or the page's address
    visited_on: _date
    by: Optional[str] = Field(default=None, max_length=sitevisits.BY_MAX)
    text: str = Field(min_length=1, max_length=3000)


class SiteVisitOffIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project: str = Field(min_length=3, max_length=300)
    at: str = Field(min_length=10, max_length=40)


@router.get("/site-visits")
async def get_site_visits(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Every saved visit, newest first, for the owner's list in Studio."""
    return {"items": await sitevisits.recent(svc.db)}


@router.post("/site-visits")
async def add_site_visit(body: SiteVisitIn, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Save a note from the site; 422 with what to change when the rules refuse it (no model is asked)."""
    limiter.check(str(user.id), "admin-site-visits", 30, 60.0)
    try:
        await sitevisits.add(svc.db, body.project, body.text, body.visited_on, body.by, str(user.id), svc.now())
    except sitevisits.VisitError as e:
        raise HTTPException(422, str(e))
    return {"items": await sitevisits.recent(svc.db)}


@router.post("/site-visits/withdraw")
async def withdraw_site_visit(body: SiteVisitOffIn, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Take a visit off the page; it stays on the record, marked."""
    limiter.check(str(user.id), "admin-site-visits", 30, 60.0)
    try:
        await sitevisits.withdraw(svc.db, body.project, body.at, str(user.id), svc.now())
    except sitevisits.VisitError as e:
        raise HTTPException(404, str(e))
    return {"items": await sitevisits.recent(svc.db)}


# ---- MahaRERA check of agents (onboarding/verification.py; docs/plan/agent-network.md step 1) ------------------------------
class AgentCheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["pending", "verified", "rejected"]
    register_url: Optional[str] = Field(None, max_length=500)
    note: Optional[str] = Field(None, max_length=verification.MAX_NOTE)


@router.get("/agent-checks")
async def agent_checks(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """Every agent with their MahaRERA agent number and whether the owner has checked it on the register."""
    return {"items": await verification.checks(svc.db)}


@router.post("/agent-checks/{agent_id}")
async def set_agent_check(agent_id: str, body: AgentCheckIn, user: User = Depends(owner_only),
                          svc: AdminService = Depends(get_service)) -> dict:
    """Verified (with the register page), rejected (with a note), or back to pending."""
    try:
        return await verification.set_status(svc.db, str(user.id), agent_id, body.status, body.register_url, body.note, svc.now())
    except verification.VerificationError as e:
        raise HTTPException(e.status_code, str(e))


class BalanceIn(BaseModel):
    inr: float = Field(..., ge=0, le=1_000_000)


@router.get("/whatsapp-balance")
async def whatsapp_balance(user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """The WhatsApp prepaid balance as last typed in, the paid messages since and the last 24 hours' failures (whatsapp/health.py)."""
    return await wa_health.status(svc.db, datetime.utcnow())


@router.post("/whatsapp-balance")
async def set_whatsapp_balance(body: BalanceIn, user: User = Depends(owner_only), svc: AdminService = Depends(get_service)) -> dict:
    """The owner types the balance from Meta Billing (Meta has no API that reads a WhatsApp prepaid balance)."""
    return await wa_health.record_balance(svc.db, body.inr, str(user.id), datetime.utcnow())
