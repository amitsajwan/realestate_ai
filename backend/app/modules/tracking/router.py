"""Public tracking endpoints (used by agent websites) and the agent's lead inbox."""
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.onboarding import roles

from .live import build_lead_visits, build_live
from .origin import client_ip
from .schemas import DraftIn, EventIn, HandLeadIn, ImportIn, InquiryIn, LeadEdit, MergeIn, PingIn, StageUpdate
from .service import TrackingError, TrackingService

public_router = APIRouter()  # mounted at /t   (no auth: visitors are anonymous)
inbox_router = APIRouter()   # mounted at /inbox (agent auth)


def get_service() -> TrackingService:
    return TrackingService(get_database())


def _http(e: TrackingError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=str(e))


@public_router.post("/event", status_code=202)
async def track_event(body: EventIn, request: Request, user_agent: Optional[str] = Header(None),
                      svc: TrackingService = Depends(get_service)):
    try:
        return {"recorded": await svc.track_event(body, user_agent, client_ip(request))}
    except TrackingError as e:
        raise _http(e)


@public_router.post("/ping", status_code=202)
async def reading_ping(body: PingIn, user_agent: Optional[str] = Header(None), svc: TrackingService = Depends(get_service)):
    try:
        return {"recorded": await svc.ping(body, user_agent)}
    except TrackingError as e:
        raise _http(e)


@public_router.post("/inquiry")
async def submit_inquiry(body: InquiryIn, request: Request, user_agent: Optional[str] = Header(None),
                         svc: TrackingService = Depends(get_service)):
    try:
        return await svc.capture_inquiry(body, user_agent, client_ip(request))
    except TrackingError as e:
        raise _http(e)


@inbox_router.get("/leads")
async def list_leads(stage: Optional[str] = None, limit: int = Query(50, le=200), passed: bool = False,
                     user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """`passed`: also the buyers this desk gave to agents and sales, each with its `holder` (admin and presales only)."""
    return {"leads": await svc.list_leads(roles.desk_id(user), stage, limit, passed=passed and roles.manages_leads(user))}


@inbox_router.post("/leads")
async def add_lead(body: HandLeadIn, user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """Studio's Add buyer: a walk-in, a call or a referral. 200 with created false when the number is already a lead here."""
    return await svc.add_by_hand(roles.desk_id(user), str(user.id), body)


@inbox_router.post("/leads/import")
async def import_leads(body: ImportIn, user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """Studio's Import buyers: `save` false previews every row, `save` true adds the new ones (tracking.importing)."""
    return await svc.import_buyers(roles.desk_id(user), str(user.id), body)


@inbox_router.get("/pipeline")
async def pipeline_totals(passed: bool = False, user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """The pipeline board's totals per stage, over every lead (the board's cards come from /inbox/leads); `passed` as there."""
    return await svc.pipeline(roles.desk_id(user), passed=passed and roles.manages_leads(user))


@inbox_router.get("/leads/{lead_id}")
async def lead_detail(lead_id: str, user: User = Depends(current_active_user),
                      svc: TrackingService = Depends(get_service)):
    try:
        detail = await svc.lead_detail(roles.desk_id(user), lead_id, person=str(user.id))
        detail["visits"] = await build_lead_visits(svc, detail["id"])   # a merged-away id opens the lead it became
        return detail
    except TrackingError as e:
        raise _http(e)


@inbox_router.get("/origins")
async def lead_origins(days: int = Query(7, ge=1, le=90), user: User = Depends(current_active_user),
                       svc: TrackingService = Depends(get_service)):
    return await svc.origins(roles.desk_id(user), days)


@inbox_router.get("/today")
async def business_today(user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    return await svc.today(roles.desk_id(user))


@inbox_router.get("/live")
async def live_now(user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    return await build_live(svc, roles.desk_id(user))


@inbox_router.get("/performance")
async def performance(user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    return await svc.performance(roles.desk_id(user))


@inbox_router.get("/listings/{listing_id}/activity")
async def listing_activity(listing_id: str, limit: int = Query(50, ge=1, le=100),
                           user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    try:
        return await svc.listing_activity(roles.desk_id(user), listing_id, limit)
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/leads/{lead_id}/followup-draft")
async def followup_draft(lead_id: str, body: Optional[DraftIn] = None, user: User = Depends(current_active_user),
                         svc: TrackingService = Depends(get_service)):
    try:
        return await svc.followup_draft(roles.desk_id(user), lead_id, body)
    except TrackingError as e:
        raise _http(e)


@inbox_router.patch("/leads/{lead_id}/details")
async def edit_lead(lead_id: str, body: LeadEdit, user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """Studio's Edit buyer: name, numbers and what they want. `same_number` names the lead that already has a new number."""
    try:
        return await svc.edit_lead(roles.desk_id(user), lead_id, body, str(user.id))
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/leads/{lead_id}/merge")
async def merge_leads(lead_id: str, body: MergeIn, user: User = Depends(current_active_user), svc: TrackingService = Depends(get_service)):
    """Two leads that are the same buyer: `other_id` folds into this one and is removed (tracking.merging)."""
    try:
        return await svc.merge_leads(roles.desk_id(user), lead_id, body, str(user.id))
    except TrackingError as e:
        raise _http(e)


@inbox_router.patch("/leads/{lead_id}")
async def update_lead(lead_id: str, body: StageUpdate, user: User = Depends(current_active_user),
                      svc: TrackingService = Depends(get_service)):
    try:
        return await svc.update_stage(roles.desk_id(user), lead_id, body, by=str(user.id))
    except TrackingError as e:
        raise _http(e)
