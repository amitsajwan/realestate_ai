"""Listing routes. `router` is mounted at /listings (bearer auth), `public_router` at /public (no auth).

Route shapes: POST "" , GET "", GET "/accounts", GET/PATCH/DELETE "/{listing_id}", POST "/{listing_id}/publish|status|confirm-available",
GET "/{listing_id}/ask-ai", POST "/{listing_id}/ask-ai/check".
None can shadow the ai_listing module's POST /listings/ai/draft (two segments, last is "draft"),
so mount order does not matter.

Whose listings a signed-in person works is in access.py: their own, the house's for presales and sales, and any agent's for
presales (`?agent=` on the list and on adding).
"""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.onboarding import roles

from . import access, askai
from .schemas import (Listing, ListingCreate, ListingPage, ListingUpdate, PublicListing,
                      PublicListingPage, Status, StatusChange)
from .service import ListingError, ListingService

router = APIRouter()
public_router = APIRouter()


def get_service() -> ListingService:
    return ListingService(get_database())


def _http(e: ListingError) -> HTTPException:
    return HTTPException(status_code=e.status_code, detail=e.detail)


@router.post("", response_model=Listing, status_code=201)
async def create_listing(body: ListingCreate, agent: Optional[str] = Query(None, max_length=64),
                         user: User = Depends(current_active_user), svc: ListingService = Depends(get_service)):
    """`agent`: whose page it goes on, for someone who may add for any agent."""
    return await svc.create(await access.chosen_account(svc.db, user, agent), body)


@router.get("", response_model=ListingPage)
async def list_my_listings(status: Optional[Status] = None, limit: int = Query(50, ge=1, le=200),
                           agent: Optional[str] = Query(None, max_length=64),
                           user: User = Depends(current_active_user), svc: ListingService = Depends(get_service)):
    return {"items": await svc.list_mine(await access.chosen_account(svc.db, user, agent), status, limit)}


@router.get("/accounts")
async def listing_accounts(user: User = Depends(current_active_user), svc: ListingService = Depends(get_service)):
    """Whose listings this person may open and add, the house first; only for someone who may work any agent's."""
    if not roles.can(user, "all_listings"):
        raise HTTPException(status_code=403, detail="Your role can't work another agent's listings.")
    return {"house": roles.listings_account(user), "items": await access.accounts(svc.db, user)}


async def _holder(user: User, listing_id: str, svc: ListingService) -> str:
    return await access.account_for(svc.listings, user, listing_id)


@router.get("/{listing_id}", response_model=Listing)
async def get_listing(listing_id: str, user: User = Depends(current_active_user),
                      svc: ListingService = Depends(get_service)):
    try:
        return await svc.get_mine(await _holder(user, listing_id, svc), listing_id)
    except ListingError as e:
        raise _http(e)


@router.patch("/{listing_id}", response_model=Listing)
async def update_listing(listing_id: str, body: ListingUpdate, user: User = Depends(current_active_user),
                         svc: ListingService = Depends(get_service)):
    try:
        return await svc.patch(await _holder(user, listing_id, svc), listing_id, body)
    except ListingError as e:
        raise _http(e)


@router.delete("/{listing_id}", status_code=204)
async def delete_listing(listing_id: str, user: User = Depends(current_active_user),
                         svc: ListingService = Depends(get_service)):
    if not roles.can(user, "remove_listings"):
        raise HTTPException(status_code=403, detail="Your role can't delete a listing. Mark it sold or paused, or ask the owner.")
    try:
        await svc.delete(roles.listings_account(user), listing_id)
    except ListingError as e:
        raise _http(e)
    return Response(status_code=204)


async def _ask_ai_context(listing_id: str, user: User, svc: ListingService):
    try:
        doc = await svc._mine(await _holder(user, listing_id, svc), listing_id)
    except ListingError as e:
        raise _http(e)
    return doc, await askai.gather(svc.db, doc)


@router.get("/{listing_id}/ask-ai")
async def ask_ai_prompts(listing_id: str, lang: Literal["en", "mr", "hi"] = "en", user: User = Depends(current_active_user),
                         svc: ListingService = Depends(get_service)):
    """Ready prompts for the agent's own ChatGPT, Gemini or Claude, built from what we know of this listing."""
    doc, (sheet, web) = await _ask_ai_context(listing_id, user, svc)
    return {"prompts": askai.prompts(doc, sheet, web, lang)}


class AskAiAnswer(BaseModel):
    text: str = Field(..., min_length=1, max_length=20000)


@router.post("/{listing_id}/ask-ai/check")
async def ask_ai_check(listing_id: str, body: AskAiAnswer, user: User = Depends(current_active_user),
                       svc: ListingService = Depends(get_service)):
    """A pasted AI answer in parts (fact lines, headline, captions, picture plan, reel, still missing), numbers checked."""
    doc, (sheet, web) = await _ask_ai_context(listing_id, user, svc)
    return askai.read_answer(body.text, askai.known(doc, sheet, web))


@router.post("/{listing_id}/publish", response_model=Listing)
async def publish_listing(listing_id: str, user: User = Depends(current_active_user),
                          svc: ListingService = Depends(get_service)):
    try:
        return await svc.publish(await _holder(user, listing_id, svc), listing_id)
    except ListingError as e:
        raise _http(e)


@router.post("/{listing_id}/confirm-available", response_model=Listing)
async def confirm_listing_available(listing_id: str, user: User = Depends(current_active_user),
                                    svc: ListingService = Depends(get_service)):
    try:
        return await svc.confirm_available(await _holder(user, listing_id, svc), listing_id)
    except ListingError as e:
        raise _http(e)


@router.post("/{listing_id}/status", response_model=Listing)
async def change_listing_status(listing_id: str, body: StatusChange, user: User = Depends(current_active_user),
                                svc: ListingService = Depends(get_service)):
    try:
        return await svc.change_status(await _holder(user, listing_id, svc), listing_id, body.status)
    except ListingError as e:
        raise _http(e)


@public_router.get("/agents/{slug}/listings", response_model=PublicListingPage)
async def public_agent_listings(slug: str, limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0),
                                svc: ListingService = Depends(get_service)):
    try:
        items, total = await svc.public_list(slug, limit, offset)
    except ListingError as e:
        raise _http(e)
    return {"items": items, "total": total}


@public_router.get("/localities/{locality}/listings", response_model=PublicListingPage)
async def public_locality_listings(locality: str, limit: int = Query(12, ge=1, le=50), svc: ListingService = Depends(get_service)):
    items, total = await svc.public_by_locality(locality, limit)
    return {"items": items, "total": total}


@public_router.get("/sitemap/listings")
async def sitemap_listings(svc: ListingService = Depends(get_service)):
    """Indexable listing pages, for the website's sitemap.xml."""
    return {"items": await svc.sitemap_entries()}


@public_router.get("/listings/{listing_id}", response_model=PublicListing)
async def public_listing(listing_id: str, svc: ListingService = Depends(get_service)):
    try:
        return await svc.public_get(listing_id)
    except ListingError as e:
        raise _http(e)
