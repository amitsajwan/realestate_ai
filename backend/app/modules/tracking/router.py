"""Public tracking endpoints (used by agent websites) and the agent's lead inbox."""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.onboarding import roles
from app.modules.onboarding.seats import Seat, current_seat, runs_team, whole_desk

from . import columns
from .live import build_lead_visits, build_live
from .origin import client_ip
from .schemas import DraftIn, EventIn, HandLeadIn, ImportIn, InquiryIn, LeadEdit, MergeIn, PingIn, StageUpdate
from .service import MAX_LIST, TrackingError, TrackingService

public_router = APIRouter()  # mounted at /t   (no auth: visitors are anonymous)
inbox_router = APIRouter()   # mounted at /inbox (signed in; onboarding/seats.py says whose leads, and which of them)


def get_service() -> TrackingService:
    return TrackingService(get_database())


def _http(e: TrackingError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=str(e))


async def owner_desk(user: User = Depends(current_active_user), seat: Seat = Depends(whole_desk)) -> Seat:
    """Merging many leads at once, and undoing it, is the owner's or an admin's."""
    if not (roles.is_owner_account(user) or roles.is_admin(user)):
        raise HTTPException(403, "Only the owner can merge duplicate leads.")
    return seat


class MergeGroupIn(BaseModel):
    keep_id: str = Field(min_length=1, max_length=80)
    other_ids: List[str] = Field(min_length=1, max_length=20)


@inbox_router.get("/duplicates")
async def duplicate_leads(seat: Seat = Depends(owner_desk), svc: TrackingService = Depends(get_service)):
    """Leads that share a phone number, for the owner to merge; nothing changes by reading."""
    return await svc.duplicates(seat.account)


@inbox_router.post("/duplicates/merge")
async def merge_duplicates(body: MergeGroupIn, seat: Seat = Depends(owner_desk), svc: TrackingService = Depends(get_service)):
    try:
        return await svc.merge_duplicates(seat.account, body.keep_id, body.other_ids, seat.person)
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/duplicates/{removed_id}/undo")
async def undo_merge(removed_id: str, _: Seat = Depends(owner_desk), svc: TrackingService = Depends(get_service)):
    try:
        return await svc.unmerge(removed_id)
    except TrackingError as e:
        raise _http(e)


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
async def list_leads(stage: Optional[str] = None, limit: int = Query(50, le=MAX_LIST), passed: bool = False,
                     seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    """`passed`: also the buyers this desk gave to agents and sales, each with its `holder` (admin and presales only)."""
    return {"leads": await svc.list_leads(seat.account, stage, limit, passed=passed and seat.can("assign_leads"), only=seat.only)}


@inbox_router.post("/leads")
async def add_lead(body: HandLeadIn, seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    """Studio's Add buyer: a walk-in, a call or a referral. 200 with created false when the number is already a lead here."""
    try:
        return await svc.add_by_hand(seat.account, seat.person, body, only=seat.only)
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/leads/import")
async def import_leads(body: ImportIn, seat: Seat = Depends(whole_desk), svc: TrackingService = Depends(get_service)):
    """Studio's Import buyers: `save` false previews every row, `save` true adds the new ones (tracking.importing)."""
    return await svc.import_buyers(seat.account, seat.person, body)


@inbox_router.get("/pipeline")
async def pipeline_totals(passed: bool = False, seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    """The pipeline board's totals per stage, over every lead (the board's cards come from /inbox/leads); `passed` as there."""
    return await svc.pipeline(seat.account, passed=passed and seat.can("assign_leads"), only=seat.only)


@inbox_router.get("/pipeline/columns")
async def pipeline_columns(seat: Seat = Depends(current_seat)):
    """The board's columns, the same for everyone (columns.py)."""
    return {"columns": await columns.load(get_database())}


@inbox_router.put("/pipeline/columns")
async def save_pipeline_columns(body: columns.ColumnsIn, seat: Seat = Depends(whole_desk)):
    if seat.role != roles.ADMIN:
        raise HTTPException(403, "Only the admin sets the pipeline's columns.")
    return {"columns": await columns.save(get_database(), body, seat.person, datetime.utcnow())}


@inbox_router.get("/reach")
async def how_far_leads_got(days: int = Query(30, ge=7, le=365), passed: bool = False, seat: Seat = Depends(current_seat),
                            svc: TrackingService = Depends(get_service)):
    """Studio's Dashboard: steps, sources, visits that turned into bookings (reach.py); `passed` as in /inbox/pipeline."""
    return await svc.reach(seat.account, days, passed=passed and seat.can("assign_leads"), only=seat.only)


@inbox_router.get("/leads/{lead_id}")
async def lead_detail(lead_id: str, seat: Seat = Depends(current_seat),
                      svc: TrackingService = Depends(get_service)):
    try:
        detail = await svc.lead_detail(seat.account, lead_id, person=seat.person, only=seat.only, watched=not seat.house_only)
        detail["visits"] = await build_lead_visits(svc, detail["id"])   # a merged-away id opens the lead it became
        return detail
    except TrackingError as e:
        raise _http(e)


@inbox_router.get("/origins")
async def lead_origins(days: int = Query(7, ge=1, le=90), seat: Seat = Depends(whole_desk),
                       svc: TrackingService = Depends(get_service)):
    return await svc.origins(seat.account, days)


@inbox_router.get("/today")
async def business_today(seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    return await svc.today(seat.account, only=seat.only)


@inbox_router.get("/live")
async def live_now(seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    return await build_live(svc, seat.account, only=seat.only)


@inbox_router.get("/performance")
async def performance(seat: Seat = Depends(whole_desk), svc: TrackingService = Depends(get_service)):
    return await svc.performance(seat.account)


@inbox_router.get("/listings/{listing_id}/activity")
async def listing_activity(listing_id: str, limit: int = Query(50, ge=1, le=100),
                           seat: Seat = Depends(whole_desk), svc: TrackingService = Depends(get_service)):
    try:
        return await svc.listing_activity(seat.account, listing_id, limit)
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/leads/{lead_id}/followup-draft")
async def followup_draft(lead_id: str, body: Optional[DraftIn] = None, seat: Seat = Depends(current_seat),
                         svc: TrackingService = Depends(get_service)):
    try:
        return await svc.followup_draft(seat.account, lead_id, body, only=seat.only, passed=seat.can("assign_leads"))
    except TrackingError as e:
        raise _http(e)


@inbox_router.patch("/leads/{lead_id}/details")
async def edit_lead(lead_id: str, body: LeadEdit, seat: Seat = Depends(current_seat), svc: TrackingService = Depends(get_service)):
    """Studio's Edit buyer: name, numbers and what they want. `same_number` names the lead that already has a new number."""
    try:
        return await svc.edit_lead(seat.account, lead_id, body, seat.person, only=seat.only, passed=seat.can("assign_leads"))
    except TrackingError as e:
        raise _http(e)


@inbox_router.post("/leads/{lead_id}/merge")
async def merge_leads(lead_id: str, body: MergeIn, seat: Seat = Depends(whole_desk), svc: TrackingService = Depends(get_service)):
    """Two leads that are the same buyer: `other_id` folds into this one and is removed (tracking.merging)."""
    try:
        return await svc.merge_leads(seat.account, lead_id, body, seat.person)
    except TrackingError as e:
        raise _http(e)


@inbox_router.patch("/leads/{lead_id}")
async def update_lead(lead_id: str, body: StageUpdate, seat: Seat = Depends(current_seat),
                      svc: TrackingService = Depends(get_service)):
    try:
        return await svc.update_stage(seat.account, lead_id, body, by=seat.person, only=seat.only, passed=seat.can("assign_leads"))
    except TrackingError as e:
        raise _http(e)


class AssignIn(BaseModel):
    user_id: Optional[str] = None


class AssignManyIn(BaseModel):
    lead_ids: List[str] = Field(..., min_length=1, max_length=200)
    user_id: str = Field(..., min_length=1, max_length=64)


@inbox_router.post("/leads/assign")
async def assign_leads(body: AssignManyIn, seat: Seat = Depends(runs_team), svc: TrackingService = Depends(get_service)):
    """An agent gives several leads to one of their sales people (owner, 25 Dec 2026). -> {assigned, skipped}"""
    try:
        return await svc.assign_many(seat.account, body.lead_ids, body.user_id, seat.person)
    except TrackingError as e:
        raise _http(e)


class TeamNumberIn(BaseModel):
    show: bool


@inbox_router.put("/leads/{lead_id}/assign")
async def assign_lead(lead_id: str, body: AssignIn, seat: Seat = Depends(runs_team), svc: TrackingService = Depends(get_service)):
    """An agent gives the lead to one of their sales people, or takes it back with null (tracking.assigning)."""
    try:
        return await svc.assign(seat.account, lead_id, body.user_id, seat.person)
    except TrackingError as e:
        raise _http(e)


@inbox_router.put("/leads/{lead_id}/number/team")
async def number_for_team(lead_id: str, body: TeamNumberIn, seat: Seat = Depends(runs_team), svc: TrackingService = Depends(get_service)):
    """An agent shows the buyer's number to the sales person working the lead, or hides it from them (tracking.numbers)."""
    try:
        return await svc.show_number_to_team(seat.account, lead_id, body.show, seat.person)
    except TrackingError as e:
        raise _http(e)
