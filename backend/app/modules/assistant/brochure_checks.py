"""The owner's check of what brochures put on project pages (owner, 2026-12-25: "what if agent don't tick. Agent will not see all
the listings"; "Ok so you also take the power").

A brochure's plans, renders, carpet areas, amenities and specifications reach a project page only once ticked
(areastats.profile.brochure_pictures and brochure_facts). An agent ticks on their own listing; the owner, in Studio, and the
owner's assistant, after looking at the page against the PDF, can tick any pending item of a verified kit here. Every tick is a
change in the brochure check ledger (propertyfacts.brochure, `brochure_check_changes`) with a change_id, and `undo` puts the
item back as it was. A tick needs a note of what the page prints, so the ledger says why it went on.
"""
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.modules.propertyfacts import BrochureError, Brochures
from app.modules.propertyfacts.brochure import default_brochures

from .router import caller, owner_only

log = logging.getLogger(__name__)

router = APIRouter(prefix="/brochure-checks", tags=["assistant-brochure-checks"])


def get_brochures() -> Brochures:
    return default_brochures()


class CheckBody(BaseModel):
    item: Literal["image", "fact"]
    id: str = Field(..., min_length=1, max_length=40)
    state: Literal["confirmed", "dropped", "pending"]
    note: str = Field("", max_length=600)   # what the page prints: needed for a tick


def _fail(e: BrochureError) -> HTTPException:
    return HTTPException(e.status_code, e.detail)


@router.get("")
async def brochure_checks(limit: int = Query(100, ge=1, le=300), user=Depends(owner_only),
                          kits: Brochures = Depends(get_brochures)) -> dict:
    """Every page item of a verified brochure still waiting for a tick, newest brochure first, with the page it is on and, for
    a builder-site brochure, the PDF's address to check it against."""
    items = await kits.waiting(limit)
    return {"items": items, "count": len(items)}


@router.get("/auto")
async def brochure_checks_auto(hours: int = Query(24, ge=1, le=24 * 14), limit: int = Query(100, ge=1, le=300),
                               user=Depends(owner_only), kits: Brochures = Depends(get_brochures)) -> dict:
    """What the automatic check (propertyfacts.brochure_autocheck) ticked and kept off in the last `hours`, newest first, each
    with its page, reason and change_id: the spot check of 2026-12-29 ("a few ticks a day come to you"). Undo any with
    brochure_check_undo."""
    items = await kits.recent_checks(hours=hours, limit=limit)
    return {"items": items, "count": len(items)}


@router.get("/{kit_id}/images/{image_id}.jpg")
async def brochure_check_image(kit_id: str, image_id: str, user=Depends(owner_only),
                               kits: Brochures = Depends(get_brochures)) -> FileResponse:
    try:
        return FileResponse(await kits.owner_image(kit_id, image_id), media_type="image/jpeg")
    except BrochureError as e:
        raise _fail(e)


@router.post("/{kit_id}")
async def brochure_check(kit_id: str, body: CheckBody, request: Request, user=Depends(owner_only),
                         kits: Brochures = Depends(get_brochures)) -> dict:
    if body.state == "confirmed" and len(body.note.strip()) < 3:
        raise HTTPException(400, "Say in the note what the page prints (the plan's heading, the carpet area as printed): "
                                 "check it against the brochure first.")
    try:
        out = await kits.check(kit_id, body.item, body.id, body.state, caller(request), body.note.strip())
    except BrochureError as e:
        raise _fail(e)
    log.info("assistant: %s set brochure %s %s %s to %s", caller(request), kit_id, body.item, body.id, body.state)
    return out


@router.post("/undo/{change_id}")
async def brochure_check_undo(change_id: str, request: Request, user=Depends(owner_only),
                              kits: Brochures = Depends(get_brochures)) -> dict:
    try:
        return await kits.undo_check(change_id, caller(request))
    except BrochureError as e:
        raise _fail(e)
