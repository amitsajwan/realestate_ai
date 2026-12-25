"""The owner's brochure trial tools (avasetu-build-spec FLOOR_PLANS.md 7c; owner, 2026-12-25: "we said we will do using exposed
mcp tools"). The assistant finds a project's brochure PDFs, queues one for a test read, reads back what the reader took from
each page, and records its own eye-check verdict on a page. A test read is stored like any reading but never becomes a kit, so
nothing a read finds reaches a page by itself. The one way a brochure page gets there is brochure_plan (owner, 2026-12-25: "Build
the page cutter"): a page the reader labelled a floor plan, that the assistant checked by eye and marked right, cut from the very
file that was read and added as a floor plan through projectphotos' change ledger, so photo_revert undoes it.

Collection `assistant_brochure_verdicts` (written only here): one verdict a call, with who gave it and when.
"""
import base64
import logging
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.models.user import User
from app.modules.projectphotos.service import ProjectPhotoError, upload
from app.modules.propertyfacts import TrialError, plan_page, queue_trial, trial_results

from .router import caller, owner_only

log = logging.getLogger(__name__)

router = APIRouter(prefix="/brochures", tags=["assistant-brochures"])
VERDICTS = "assistant_brochure_verdicts"
MAX_VERDICTS = 200


def get_db():
    return get_database()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ReadBody(BaseModel):
    url: str = Field(..., min_length=12, max_length=2048)


class VerdictBody(BaseModel):
    page: int = Field(..., ge=1, le=500)
    verdict: Literal["right", "wrong", "unsure"]
    field: str = Field("", max_length=60)      # what was checked: kind, number, area, unit type, room sizes, picture
    note: str = Field("", max_length=600)
    url: str = Field("", max_length=2048)      # which trial PDF, when the project has more than one


class PlanBody(BaseModel):
    """One checked brochure page to add as a floor plan. What the plan shows is given as it is printed on the page."""
    url: str = Field(..., min_length=12, max_length=2048)
    page: int = Field(..., ge=1, le=500)
    caption: str = Field(..., min_length=12, max_length=200)
    plan_type: Optional[Literal["unit", "typical_floor"]] = None
    unit_type: Optional[str] = Field(None, max_length=40)
    tower: Optional[str] = Field(None, max_length=40)
    regno_part: Optional[str] = Field(None, max_length=40)
    size_sqft: Optional[float] = Field(None, ge=50, le=20000)
    credit: str = Field("Builder's brochure", min_length=1, max_length=160)


@router.get("/{regno}")
async def brochure_find(regno: str, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    """The PDFs the builder's own project page links (found by the project page's reading) and the trial reads so far. A wider
    search for a brochure on another host is the assistant's own: such a file counts only when it prints this project's
    MahaRERA number, which the read checks."""
    doc = await db.get_collection("projects").find_one({"$or": [{"_id": regno}, {"regno": regno}]},
                                                       {"name": 1, "regno": 1, "promoter": 1, "profile.brochure_links": 1})
    trials = await _trials(db, regno)
    return {"regno": regno, "found": bool(doc), "name": (doc or {}).get("name"), "builder": (doc or {}).get("promoter"),
            "builder_page_links": ((doc or {}).get("profile") or {}).get("brochure_links") or [],
            "trial_reads": [{k: r.get(k) for k in ("url", "status", "note")} for r in trials.get("reads") or []]}


@router.post("/{regno}/read")
async def brochure_read(regno: str, body: ReadBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    try:
        out = await queue_trial(db, regno, body.url, _now())
    except TrialError as e:
        raise HTTPException(400, str(e)) from e
    log.info("assistant: %s queued a trial read for %s", caller(request), regno)
    return {**out, "kept_off_pages": True}


@router.get("/{regno}/result")
async def brochure_result(regno: str, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    out = await _trials(db, regno)
    verdicts = await db.get_collection(VERDICTS).find({"regno": out["regno"]}, {"_id": 0}).sort("at", -1).limit(MAX_VERDICTS).to_list(MAX_VERDICTS)
    return {**out, "verdicts": verdicts}


@router.post("/{regno}/verdict")
async def brochure_verdict(regno: str, body: VerdictBody, request: Request, user: User = Depends(owner_only),
                           db=Depends(get_db)) -> dict:
    out = await _trials(db, regno)
    row = {"regno": out["regno"], **body.model_dump(), "by": caller(request), "at": _now()}
    await db.get_collection(VERDICTS).insert_one(dict(row))
    return {"saved": True, **{k: row[k] for k in ("regno", "page", "verdict", "field")}}


@router.post("/{regno}/plan")
async def brochure_plan(regno: str, body: PlanBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    """Put one page of a trial read on the project page as a floor plan. The page needs the assistant's own "right" verdict
    and no "wrong" one on its kind, and this project's MahaRERA number must be printed on the page: read by the reader, or
    quoted in a "right" verdict's note when the reader missed it (Vanaya's plan prints two phases' numbers in one box,
    2026-12-25). The picture is cut from the same file the read used, and the upload is the ordinary one, so the 16-plan
    cap, the daily caps and photo_revert all hold."""
    if not body.caption.lower().startswith("floor plan:"):
        raise HTTPException(400, "The caption starts with \"Floor plan:\" and names the home type as printed.")
    out = await _trials(db, regno)
    number = out["regno"]
    reads = out.get("reads") or []
    verdicts = await db.get_collection(VERDICTS).find({"regno": number, "page": body.page}).to_list(MAX_VERDICTS)
    mine = [v for v in verdicts if v.get("url") == body.url or (not v.get("url") and len(reads) == 1)]
    right = [v for v in mine if v.get("verdict") == "right"]
    if not right:
        raise HTTPException(400, f"Page {body.page} has no \"right\" verdict yet: check it against the PDF and record one first.")
    if any(v.get("verdict") == "wrong" and "kind" in str(v.get("field") or "").lower() for v in mine):
        raise HTTPException(400, f"Page {body.page} was marked wrong on its kind.")
    try:
        page = await plan_page(db, number, body.url, body.page)
    except TrialError as e:
        raise HTTPException(400, str(e)) from e
    if number not in page["numbers"] and not any(number in str(v.get("note") or "") for v in right):
        raise HTTPException(400, f"{number} is not shown as printed on this page: the reader did not find it and no \"right\" "
                                 "verdict on the page quotes it.")
    photo = {"image_base64": base64.b64encode(page["image"]).decode(), "source": "builder_site", "source_url": body.url,
             "credit": body.credit, "kind": "floor_plan", "caption": body.caption, "rights": "builder_permission",
             **body.model_dump(include={"plan_type", "unit_type", "tower", "regno_part", "size_sqft"}, exclude_none=True)}
    try:
        added = await upload(db, number, photo, caller(request), datetime.now(timezone.utc))
    except ProjectPhotoError as e:
        raise HTTPException(400, str(e)) from e
    log.info("assistant: %s put page %s of a brochure on %s as a floor plan", caller(request), body.page, number)
    return {**added, "from_page": body.page, "sha256": page["sha256"]}


async def _trials(db, regno: str) -> dict:
    try:
        return await trial_results(db, regno)
    except TrialError as e:
        raise HTTPException(400, str(e)) from e
