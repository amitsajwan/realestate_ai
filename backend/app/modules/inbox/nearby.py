"""Projects near the one a buyer asked about, for the lead's page (docs/plan/agent-teams.md; Sharad, 22 Dec 2026: "show all
projects nearby 5 km range").

  GET /inbox/leads/{lead_id}/nearby?km=2|5    whoever can open the lead

Measured from the lead's project. When that has no checked position, from the middle of its area; when the lead names no project,
from the middle of the first area the buyer said they want. With neither there is nothing to measure from: `from` is null and the
lists are empty. The rows are areastats' (around.py); the middle of a place is the neighbourhood research's, set by wiring.py.
"""
import logging
from enum import IntEnum
from typing import Awaitable, Callable, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core import pune_places
from app.core.database import get_database
from app.modules.areastats import around
from app.modules.onboarding import roles
from app.modules.onboarding.seats import Seat, current_seat
from app.modules.tracking.due import for_account

from .service import lead_slug

log = logging.getLogger(__name__)

router = APIRouter()   # mounted at /inbox, beside the leads API
_centre: Optional[Callable[[object, str], Awaitable[Optional[Tuple[float, float]]]]] = None


class Within(IntEnum):
    TWO = 2
    FIVE = 5


def configure(centre: Callable[[object, str], Awaitable[Optional[Tuple[float, float]]]]) -> None:
    """`centre(db, place key)` -> (lat, lon) of the middle of a Pune place, or None."""
    global _centre
    _centre = centre


async def _middle(db, place: Optional[str]) -> Optional[Tuple[float, float]]:
    if not place or _centre is None:
        return None
    try:
        return await _centre(db, place)
    except Exception:   # no distances then: the place's projects are still listed
        log.exception("nearby: middle of %s failed", place)
        return None


async def lead_for(db, seat: Seat, lead_id: str) -> Optional[dict]:
    """The lead when this chair can open it: on its account, or passed on or watched by it (TrackingService.lead_detail); in a sales
    chair only one assigned to that person, and for root presales none an agent brought in themselves."""
    contacts = db.get_collection("contacts")
    if seat.only:
        return await contacts.find_one(for_account(seat.account, seat.only, lead_id))
    ours = {"$in": roles.desk_accounts(seat.account)}
    mine = [{"agent_id": ours}, {"passed_by": ours}, *([] if seat.house_only else [{"watched_by": seat.account}])]
    return await contacts.find_one({"_id": lead_id, "$or": mine})


async def for_lead(db, lead: dict, km: int, now=None) -> dict:
    out = {"km": km, "from": None, "items": [], "same_area": [], "total": 0}
    mine = await around.project(db, lead_slug(lead))
    at, place, skip = None, None, None
    if mine:
        at, place, skip = mine["at"], mine["place"], mine["id"]
        out["from"] = {"kind": "project", "name": mine["name"]}
        if at is None and (at := await _middle(db, place)) is not None:
            out["from"] = {"kind": "area", "name": mine["place_name"] or mine["name"]}
    else:
        wanted = (lead.get("requirement") or {}).get("localities") or []
        hit = next((h for h in (pune_places.in_search(x) for x in wanted if x) if h), None)
        if hit is None:
            return out
        place = hit[0].key
        at = await _middle(db, place)
        out["from"] = {"kind": "area", "name": hit[0].name}
    out["items"], out["same_area"] = await around.around(db, km, at, place, skip, now)
    out["total"] = len(out["items"]) + len(out["same_area"])
    return out


@router.get("/leads/{lead_id}/nearby")
async def nearby(lead_id: str, km: Within = Query(Within.FIVE), seat: Seat = Depends(current_seat)) -> dict:
    db = get_database()
    lead = await lead_for(db, seat, lead_id)
    if lead is None:
        raise HTTPException(404, "Lead not found")
    return await for_lead(db, lead, int(km))
