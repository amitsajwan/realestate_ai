"""Owner-only project-photo MCP API. The assistant gate supplies its normal owner token and act-log around each call."""
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.models.user import User

from app.modules.projectphotos.plans import MAX_ROWS
from app.modules.projectphotos.service import ProjectPhotoError, label, list_photos, remove, reorder, replace_project, revert, set_main, upload
from .router import owner_only, caller

router = APIRouter(prefix="/project-photos", tags=["assistant-project-photos"])


def get_db():
    return get_database()


def _run(awaitable):
    async def checked():
        try:
            return await awaitable
        except ProjectPhotoError as e:
            raise HTTPException(400, str(e)) from e
    return checked()


class PlanFacts(BaseModel):
    """What a floor plan says about itself; projectphotos.service reads what is left out from the caption and checks the rest."""
    plan_type: Optional[Literal["unit", "typical_floor"]] = None
    unit_type: Optional[str] = Field(None, max_length=40)   # "2 BHK with study", as the builder names it
    tower: Optional[str] = Field(None, max_length=40)
    regno_part: Optional[str] = Field(None, max_length=40)   # the registration it belongs to, when the page stands for several
    size_sqft: Optional[float] = Field(None, ge=50, le=20000)
    rights: Optional[Literal["builder_permission", "own", "licensed"]] = None


class PhotoBody(PlanFacts):
    image_base64: Optional[str] = None
    image_url: Optional[str] = Field(None, max_length=2048)
    source: Literal["builder_site", "builder_maps_post", "own_photo"]
    source_url: Optional[str] = Field(None, max_length=2048)
    credit: str = Field(..., min_length=1, max_length=160)
    kind: Literal["render", "real", "floor_plan", "master_plan", "site_plan"]
    caption: str = Field("", max_length=200)
    taken_on: Optional[str] = Field(None, max_length=10)


class ReplaceBody(BaseModel):
    image_base64: Optional[str] = None
    image_url: Optional[str] = Field(None, max_length=2048)


class OrderBody(BaseModel):
    photo_ids: list[str] = Field(..., min_length=1, max_length=MAX_ROWS)


class LabelBody(PlanFacts):
    kind: Literal["render", "real", "floor_plan", "master_plan", "site_plan"]
    caption: str = Field("", max_length=200)
    taken_on: Optional[str] = Field(None, max_length=10)


@router.get("/{regno}")
async def photos_list(regno: str, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(list_photos(db, regno))


@router.post("/{regno}")
async def photo_upload(regno: str, body: PhotoBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(upload(db, regno, body.model_dump(), caller(request), datetime.now(timezone.utc)))


@router.post("/{regno}/order")
async def photo_order(regno: str, body: OrderBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(reorder(db, regno, body.photo_ids, caller(request), datetime.now(timezone.utc)))


@router.post("/{regno}/{photo_id}/main")
async def photo_set_main(regno: str, photo_id: str, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(set_main(db, regno, photo_id, caller(request), datetime.now(timezone.utc)))


@router.post("/{regno}/{photo_id}/label")
async def photo_label(regno: str, photo_id: str, body: LabelBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(label(db, regno, photo_id, body.model_dump(exclude_unset=True), caller(request), datetime.now(timezone.utc)))


@router.post("/{regno}/{photo_id}/replace")
async def photo_replace(regno: str, photo_id: str, body: ReplaceBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(replace_project(db, regno, photo_id, body.model_dump(), caller(request), datetime.now(timezone.utc)))


@router.post("/{regno}/{photo_id}/remove")
async def photo_remove(regno: str, photo_id: str, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(remove(db, regno, photo_id, caller(request), datetime.now(timezone.utc)))


@router.post("/revert/{change_id}")
async def photo_revert(change_id: str, request: Request, user: User = Depends(owner_only), db=Depends(get_db)):
    return await _run(revert(db, change_id, caller(request), datetime.now(timezone.utc)))
