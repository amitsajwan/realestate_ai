"""The owner's brochure trial tools (avasetu-build-spec FLOOR_PLANS.md 7c; owner, 2026-12-25: "we said we will do using exposed
mcp tools"). The assistant finds a project's brochure PDFs, queues one for a test read, reads back what the reader took from
each page, and records its own eye-check verdict on a page. A test read is stored like any reading but never becomes a kit, so
nothing here reaches a page: putting a verified plan on a page is a later tool, through the change ledger.

Collection `assistant_brochure_verdicts` (written only here): one verdict a call, with who gave it and when.
"""
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.models.user import User
from app.modules.propertyfacts import TrialError, queue_trial, trial_results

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


async def _trials(db, regno: str) -> dict:
    try:
        return await trial_results(db, regno)
    except TrialError as e:
        raise HTTPException(400, str(e)) from e
