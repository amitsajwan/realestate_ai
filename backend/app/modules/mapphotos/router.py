"""Google Maps photo routes. `public_router` is mounted at /public (no auth), `router` at /map-photos (bearer auth, the owner).

  GET  /public/map-photos/shown?regno=..&regno=..    whether the page offers its "photos from Google Maps" button (no Google call)
  GET  /public/map-photos?regno=..&session=..&start= the next photos for a visitor's tap (service.MapPhotos.photos)
  GET  /map-photos?q=                                 the switches kept (the owner's and the automatic ones), pins matching q with
                                                      whether each shows photos, and today's photos against the cap
  GET  /map-photos/{regno}/preview                    the photos the page would show, for the owner to look at first
  PUT  /map-photos/{regno}                            {on, force}: the owner's on or off, which then stays; `force` shows a place
                                                      Google calls an office anyway

Who is the owner: superusers, and the operator console's check passed in by app/wiring.py, as for area photos; this module sits
below the console and does not import it. The kept pins come in the same way (`find_places`, `place_of`): propertyfacts sits
above us. A project with a found pin shows photos unless the owner turns it off (service.py)."""
import logging
from typing import Any, Callable, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict

from app.core.auth_backend import current_active_user
from app.core.config import settings
from app.core.database import get_database
from app.models.user import User

from .service import DAY_PHOTOS, SESSION_PHOTOS, MapPhotoError, MapPhotos, _no_place, view

log = logging.getLogger(__name__)

router = APIRouter()
public_router = APIRouter()


async def _no_places(db, q: str, limit: int) -> List[dict]:
    return []


_hooks: Dict[str, Any] = {"is_operator": lambda user: False, "find_places": _no_places, "place_of": _no_place}


def configure(is_operator: Optional[Callable[[User], bool]] = None, find_places: Optional[Callable] = None,
              place_of: Optional[Callable] = None) -> None:
    if is_operator is not None:
        _hooks["is_operator"] = is_operator
    if find_places is not None:
        _hooks["find_places"] = find_places
    if place_of is not None:
        _hooks["place_of"] = place_of


async def owner_only(user: User = Depends(current_active_user)) -> User:
    if getattr(user, "is_superuser", False) or _hooks["is_operator"](user):
        return user
    raise HTTPException(403, "Only the owner can turn Google Maps photos on or off")


def get_service() -> MapPhotos:
    return MapPhotos(get_database(), settings.google_maps_api_key, place_of=_hooks["place_of"])


def client_ip(request: Request) -> str:
    """The visitor's address: Caddy puts it first in X-Forwarded-For."""
    fwd = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    return fwd or (request.client.host if request.client else "?")


@public_router.get("/map-photos/shown")
async def public_shown(request: Request, response: Response, regno: List[str] = Query(default=[]),
                       svc: MapPhotos = Depends(get_service)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return await svc.shown(regno, request.headers.get("user-agent"))


@public_router.get("/map-photos")
async def public_photos(request: Request, response: Response, session: str, regno: List[str] = Query(default=[]),
                        start: int = 0, svc: MapPhotos = Depends(get_service)) -> dict:
    # Google's picture addresses are short-lived and this visit's own: never kept by a cache on the way
    response.headers["Cache-Control"] = "no-store"
    return await svc.photos(regno, session, client_ip(request), request.headers.get("user-agent"), start)


@router.get("")
async def owner_list(q: str = "", user: User = Depends(owner_only), svc: MapPhotos = Depends(get_service)) -> dict:
    decided = [view(d) for d in await svc.decided()]
    found = await _hooks["find_places"](get_database(), q.strip()[:80], 30) if q.strip() else []
    kept = await svc.status_of([f["regno"] for f in found])
    # a pin nobody decided yet shows photos: on, automatic, its office check still to come on the first tap
    found = [view(kept[f["regno"]]) if f["regno"] in kept else {**f, "on": True, "auto": True, "why": "", "at": None,
                                                                 "maps_url": f"https://www.google.com/maps/place/?q=place_id:{f['place_id']}"}
             for f in found]
    return {"decided": decided, "found": found, "today": await svc.today(), "day_cap": DAY_PHOTOS, "session_cap": SESSION_PHOTOS}


async def _place(regno: str, needed: bool = True) -> Optional[dict]:
    found = [f for f in await _hooks["find_places"](get_database(), regno, 5) if f.get("regno") == regno]
    if not found and needed:
        raise HTTPException(404, "This project has no Google Maps pin to show photos from")
    return found[0] if found else None


@router.get("/{regno}/preview")
async def owner_preview(regno: str, user: User = Depends(owner_only), svc: MapPhotos = Depends(get_service)) -> dict:
    place = await _place(regno)
    try:
        return {"place": place, "photos": await svc.preview(regno, place["place_id"])}
    except MapPhotoError as e:
        raise HTTPException(e.status_code, str(e))


class SwitchIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool
    force: bool = False


@router.put("/{regno}")
async def owner_set(regno: str, body: SwitchIn, user: User = Depends(owner_only), svc: MapPhotos = Depends(get_service)) -> dict:
    place = await _place(regno, needed=body.on)
    try:
        return view(await svc.set(regno, body.on, place, str(user.id), force=body.force))
    except MapPhotoError as e:
        raise HTTPException(e.status_code, str(e))
