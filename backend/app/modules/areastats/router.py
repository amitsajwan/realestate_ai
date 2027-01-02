"""`GET /public/areas/{slug}/stats` (mounted at /api/v1/public, no auth): one area's MahaRERA facts for its locality page.

404 for an area we do not cover. Short public caching: the numbers change a few times a day at most."""
import logging
from datetime import datetime
from enum import IntEnum
from typing import Any, Callable, Dict

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.newsroom.store import Store

from .pages import cluster_stamps, cluster_updated, date_moves
from .report_month import complete_months, month_report
from .service import CACHE_SECONDS, IST, SOURCE, all_area_stats, area_stats

log = logging.getLogger(__name__)

public_router = APIRouter()
router = APIRouter()   # Studio: mounted at /area-pictures, owner-only (approve/refuse the AI judge's picks)


def get_db():
    return get_database()


@public_router.get("/areas/stats")
async def public_all_area_stats(response: Response, db=Depends(get_db)) -> dict:
    """Every area we cover, in menu order: the Pune MahaRERA tracker page (frontend/app/pune-maharera-tracker)."""
    areas = await all_area_stats(db)
    # each area's possession dates that moved, for the tracker's report (pages.date_moves), from the shared load public pages read
    docs = await Store(db).shared_projects()
    today = datetime.now(IST).date()
    for a in areas:
        a["date_moves"] = date_moves([d for d in docs if d.get("locality") == a["area"]["key"]], today)
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return {"as_of": max((a["as_of"] for a in areas), default=None), "areas": areas, "source": SOURCE}


@public_router.get("/areas/monthly-report")
async def public_monthly_reports(response: Response, db=Depends(get_db)) -> dict:
    """The months the monthly report exists for, newest first (report_month)."""
    docs = await Store(db).shared_projects()
    today = datetime.now(IST).date()
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return {"months": [m for m in complete_months(today) if month_report(docs, m, today)]}


@public_router.get("/areas/monthly-report/{month}")
async def public_monthly_report(month: str, response: Response, db=Depends(get_db)) -> dict:
    """One month's homes booked and possession dates moved: the page /pune-maharera-tracker/<month> and its CSV."""
    docs = await Store(db).shared_projects()
    out = month_report(docs, month, datetime.now(IST).date())
    if out is None:
        raise HTTPException(status_code=404, detail="No report for this month")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


@public_router.get("/areas/{slug}/stats")
async def public_area_stats(slug: str, response: Response, db=Depends(get_db)) -> dict:
    out = await area_stats(db, slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


# ---- our own project pages (docs/plan/project-pages.md) -------------------------------------------------------------------
from typing import Optional  # noqa: E402

from . import around, pages  # noqa: E402


@public_router.get("/register/projects/{slug}")
async def public_project_page(slug: str, response: Response, db=Depends(get_db)) -> dict:
    out = await pages.project_page(db, slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Unknown project")
    try:
        out["nearby"] = await around.for_page(db, slug)
    except Exception:   # the page without its nearby list, never no page
        log.exception("nearby list for %s failed", slug)
        out["nearby"] = None
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


class Within(IntEnum):
    TWO = 2
    FIVE = 5


@public_router.get("/register/projects/{slug}/nearby")
async def public_project_nearby(slug: str, response: Response, km: Within = Within.FIVE, skip: int = Query(0, ge=0, le=5000),
                                db=Depends(get_db)) -> dict:
    """The projects near this one, a part at a time (around.near_page): the page asks when a buyer taps 5 km or "Show more"."""
    out = await around.near_page(db, slug, int(km), skip)
    if out is None:
        raise HTTPException(status_code=404, detail="No checked position for this project")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


@public_router.get("/register/addresses")
async def public_project_addresses(response: Response, db=Depends(get_db)) -> dict:
    """{slug: "/pune/<place>/<slug>"} for every project page with a place, old slugs included (pages.addresses): the site's proxy
    reads it every few minutes to move old addresses to new ones."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return {"addresses": pages.addresses(await Store(db).shared_projects())}


@public_router.get("/register/by-regno/{regno}")
async def public_project_by_regno(regno: str, db=Depends(get_db)) -> dict:
    out = await pages.page_for(db, regno)
    if out is None:
        raise HTTPException(status_code=404, detail="Not in the register")
    return {k: out[k] for k in ("slug", "path", "indexable")}


@public_router.get("/register/web-facts/{regno}")
async def public_web_facts(regno: str, response: Response, db=Depends(get_db)) -> dict:
    """What the builder's site and the sites ranking for the project say, checked (areastats.webfacts): for agent-listed pages."""
    out = await pages.web_facts_for(db, regno)
    if out is None:
        raise HTTPException(status_code=404, detail="No web facts")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


@public_router.get("/register/profile/{regno}")
async def public_profile(regno: str, response: Response, db=Depends(get_db)) -> dict:
    """Highlights, the builder's pictures and floor plans (areastats.profile): for agent-listed pages."""
    out = await pages.profile_for(db, regno)
    if out is None:
        raise HTTPException(status_code=404, detail="No profile")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


from fastapi.responses import FileResponse  # noqa: E402

from . import projectsheet  # noqa: E402


@public_router.get("/register/sheet/{slug}.pdf")
async def public_sheet(slug: str, db=Depends(get_db)) -> FileResponse:
    """Our project sheet (areastats.projectsheet): the page linked to it only after the floor plans form, so search stays out."""
    path = await projectsheet.build(db, slug)
    if path is None:
        raise HTTPException(status_code=404, detail="No sheet")
    return FileResponse(path, media_type="application/pdf", filename=f"{slug}-avasetu-project-sheet.pdf",
                        headers={"Cache-Control": "public, max-age=3600", "X-Robots-Tag": "noindex"})


@public_router.get("/register/projects")
async def public_project_list(response: Response, area: Optional[str] = None, all: bool = False, limit: int = 2000,
                              place: Optional[str] = None, db=Depends(get_db)) -> list:
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await pages.listing(db, area=area, only_indexable=not all, limit=max(1, min(limit, 20000)), place=place))


@public_router.get("/register/search")
async def public_project_search(response: Response, q: str = "", limit: int = 20, db=Depends(get_db)) -> list:
    """Projects by what a buyer typed: {slug, name, marketed_name, regno, promoter, area, place_name, completion_now, units_total,
    units_booked, checked, checks_total, active, months_later}, best match first."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await pages.search(db, q, limit=max(1, min(limit, 50))))


@public_router.get("/register/from-space")
async def public_from_space(response: Response, db=Depends(get_db)) -> list:
    """Every project page showing its site from space: the video sitemap and the hub page read it (pages.from_space)."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await pages.from_space(db))


@public_router.get("/register/places")
async def public_places(response: Response, db=Depends(get_db)) -> list:
    """Every Pune place with projects in the register: {key, slug, name, zone, projects, indexable}, in zone order."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.places(db)


# ---- internal links and builder pages (docs/plan/rank-loop.md R5, R6) -------------------------------------------------------
from . import areamap, hubs, landmarks  # noqa: E402


@public_router.get("/register/active")
async def public_active(response: Response, area: Optional[str] = None, place: Optional[str] = None, limit: int = hubs.ACTIVE,
                        db=Depends(get_db)) -> list:
    """"Most active projects" for an area (key or slug) or a Pune place: [{slug, name, fact, source}]; never a score."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await hubs.active(db, area=area, place=place, limit=max(1, min(limit, 20))))


@public_router.get("/register/map")
async def public_area_map(area: str, response: Response, db=Depends(get_db)) -> dict:
    """An area's most active projects on its street map (areamap.py): only checked positions, homes only. 404: no map yet."""
    out = await areamap.public(db, area)
    if out is None:
        raise HTTPException(status_code=404, detail="No map for this area")
    # the landmarks and metro stations inside the map's frame, drawn as small icons apart from the numbered pins
    out["landmarks"] = landmarks.on_map(tuple(out["box"]))
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


@public_router.get("/areas/{slug}/landmarks")
async def public_area_landmarks(slug: str, response: Response) -> dict:
    """"Landmarks near <area>": the nearest metro stations and the places buyers know, with straight-line distances from the
    middle of the area (landmarks.py). 404 for an area we do not cover. Hand-checked data, so it can be cached as long as the
    other public answers."""
    out = landmarks.public(slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


from . import compare  # noqa: E402


@public_router.get("/areas/compare")
async def public_area_pairs(response: Response, db=Depends(get_db)) -> list:
    """Every neighbouring-area comparison and its data date for the public sitemap."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    stats = await all_area_stats(db)
    dates = {x["area"]["key"]: x["as_of"] for x in stats if x.get("area") and x.get("as_of")}
    docs = await Store(db).shared_projects()
    stamps = cluster_stamps(docs)
    for doc in docs:
        area = doc.get("locality")
        changed = cluster_updated(doc, docs, stamps) if area else None
        if changed and (area not in dates or changed > dates[area]):
            dates[area] = changed
    return compare.listing(dates)


@public_router.get("/areas/compare/{pair}")
async def public_area_compare(pair: str, response: Response, db=Depends(get_db)) -> dict:
    """Two neighbouring areas side by side ("kharadi-vs-wagholi"): MahaRERA counts, possession dates moved, distances to the same
    places. 404 for any other pair or the other order; `canonical` in the 404 says which address the site should send it to."""
    found = compare.find(pair)
    if found is None:
        raise HTTPException(status_code=404, detail={"error": "Unknown pair", "canonical": compare.canonical(pair)})
    a, b = found
    stats = {x.key: await area_stats(db, x.key) for x in found}
    docs = await Store(db).shared_projects()
    today = datetime.now(IST).date()
    moves = {x.key: date_moves([d for d in docs if d.get("locality") == x.key], today) for x in found}
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return compare.compare(a, b, stats, moves)


from . import areaspace  # noqa: E402


@public_router.get("/areas/from-space")
async def public_areas_from_space(response: Response, db=Depends(get_db)) -> list:
    """Every area showing its ground from space, in menu order: the from-space hub and the video sitemap (areaspace.every)."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await areaspace.every(db)


@public_router.get("/areas/{slug}/from-space")
async def public_area_from_space(slug: str, response: Response, db=Depends(get_db)) -> dict:
    """The area from space, month by month (areaspace.public_view): its guide's section and its watch page. 404 for an area
    we do not cover or one with nothing to show yet."""
    out = await areaspace.one(db, slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Nothing from space for this area")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


@public_router.get("/register/near/{area_slug}/{slug}")
async def public_near_guide(area_slug: str, slug: str, response: Response, db=Depends(get_db)) -> list:
    """Project pages near a neighbourhood guide: [{slug, name, km, fact, source}], nearest first."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await hubs.near_projects(db, area_slug, slug))


@public_router.get("/register/near-reference/{slug}")
async def public_near_reference(slug: str, response: Response, db=Depends(get_db)) -> list:
    """Project pages near a tracker's reference places (ring road villages, Line 3's open stations, the airport site):
    [{slug, path, name, km, near, fact, source}], nearest first; [] for a tracker with none."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await hubs.near_reference(db, slug))


@public_router.get("/builders")
async def public_builders(response: Response, all: bool = False, db=Depends(get_db)) -> list:
    """Builders with a page: [{slug, name, projects, indexable, page_updated}] (the sitemap, the builders index)."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await hubs.builders(db, only_indexable=not all)


@public_router.get("/builders/{slug}")
async def public_builder(slug: str, response: Response, db=Depends(get_db)) -> dict:
    out = await hubs.builder_page(db, slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Unknown builder")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, out)


# ---- the hot projects banner on every public page (spotlight.py) -------------------------------------------------------------
from . import spotlight  # noqa: E402


@public_router.get("/register/spotlight")
async def public_spotlight(response: Response, area: Optional[str] = None, db=Depends(get_db)) -> list:
    """The banner for a page (on an area's pages, that area first): [{slug, name, area, area_slug, note, fact, source, picked}]."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await pages.with_paths(db, await spotlight.public(db, area=area))


# ---- an upcoming project MahaRERA has not registered yet (upcoming.py): its own noindex page --------------------------------------
from . import upcoming  # noqa: E402


@public_router.get("/register/upcoming")
async def public_upcoming_list(response: Response, db=Depends(get_db)) -> list:
    """The coming-soon band and /projects/upcoming: builder, place and home types of each live project, nothing more."""
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return await upcoming.briefs(db)


@public_router.get("/register/upcoming/{slug}")
async def public_upcoming(slug: str, response: Response, db=Depends(get_db)) -> dict:
    """An upcoming project's page: facts with their sources, no prices, and its builder's registered projects; 404 unless it is live."""
    u = await upcoming.get(db, slug)
    if not u:
        raise HTTPException(status_code=404, detail="Upcoming project not found")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return {**u, "builder_projects": await upcoming.builder_projects(db, u)}


# ---- the area from above (pictures.py), the owner's first-pair review and the public then-and-now pair ---------------------
from app.core.areas import get as areas_get  # noqa: E402
from app.modules.onboarding import roles  # noqa: E402

from . import pictures  # noqa: E402

_hooks: Dict[str, Any] = {"is_operator": lambda user: False}


def configure(is_operator: Callable[[User], bool]) -> None:
    _hooks["is_operator"] = is_operator


def is_admin(user: User) -> bool:
    return roles.is_admin(user) or bool(_hooks["is_operator"](user))


async def owner_only(user: User = Depends(current_active_user)) -> User:
    if is_admin(user):
        return user
    raise HTTPException(403, "Only the owner can approve or refuse an area picture")


def get_pictures() -> pictures.AreaPictures:
    return pictures.AreaPictures(get_database())


class DecideIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    live: bool


@public_router.get("/areas/{slug}/pictures")
async def public_area_pictures(slug: str, response: Response, svc: pictures.AreaPictures = Depends(get_pictures)) -> dict:
    """The area's live then-and-now pair (or more): {area, pictures: [{year, captured_on, src, width, height, credit}]}."""
    out = await svc.public(slug)
    if out is None:
        raise HTTPException(status_code=404, detail="Unknown area")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


@router.get("")
async def list_pictures(area: str, user: User = Depends(owner_only), svc: pictures.AreaPictures = Depends(get_pictures)) -> dict:
    a = areas_get(area)
    if a is None:
        raise HTTPException(404, "Unknown area")
    docs = await svc.list_area(a.key)
    return {"area": {"key": a.key, "name": a.name, "slug": a.slug}, "trusted": await svc.trusted(),
            "items": [pictures.studio_view(d) for d in docs]}


@router.post("/{pid}/decide")
async def decide_picture(pid: str, body: DecideIn, user: User = Depends(owner_only),
                         svc: pictures.AreaPictures = Depends(get_pictures)) -> dict:
    try:
        d = await svc.decide(pid, body.live, str(user.id))
    except ValueError as e:
        raise HTTPException(404, str(e))
    return pictures.studio_view(d)
