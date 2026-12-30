"""Property facts routes.

`public_router` (mounted at /api/v1/public, no auth): `GET /property-facts`, the verified facts we keep for a property, for its
listing page; by MahaRERA number, else by project + locality; 404 when we have none. `GET /property-facts/by-regno/{regno}`, the
same for a project's own page. `GET /project-videos`, the project pages with a kept listing video (mainvideo.py) or kept agent
videos (agentvideos.py), and
`GET /listing-video/{name}`, that video or its poster, with byte ranges.
`router` (mounted at /api/v1/listings, bearer auth, owner only): `POST /{listing_id}/campaign` starts marketing a listing
(step 1 facts and page, then step 2 posts; see jobs.py), `GET /{listing_id}/campaign` its latest run,
`POST /{listing_id}/campaign/calendar` sends its posts to the approval calendar (schedule.py),
`GET /{listing_id}/campaign/results` each post's calendar state with its clicks and interests (results.py),
`PATCH /{listing_id}/campaign/posts/{angle}` saves an edited caption, `POST .../posts/{angle}/redo` remakes it with a note,
`POST /{listing_id}/campaign/boost` records that the agent boosted the master boost pair (boost.py) with its daily spend and days,
`POST /{listing_id}/campaign/boost/remake` makes only the boost pair again (in the background).
`POST /{listing_id}/campaign/reels/{reel}/voice` asks for one reel's voice-over (voiceover.py: Hinglish, English or Marathi,
a female or male voice), the last step, made in the background; `reel` is an ad reel's angle or "video".
The builder's brochure (brochure.py), same auth, the agent's own listing only: `POST /{listing_id}/brochure` (multipart `file`)
reads it into a kit, `GET /{listing_id}/brochure` the kit (404 when none), `PATCH .../brochure/facts/{fact_id}` confirms, drops
or edits a fact, `POST .../brochure/registration` keeps the agent's "registered or exempt" answer, `GET .../pages/{n}.jpg` a
page's thumbnail, `PATCH .../brochure/images/{image_id}` uses or drops a plan, map or render kept from the brochure, and
`GET .../brochure/images/{image_id}.jpg` serves it."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.core.auth_backend import current_active_user
from app.core.config import settings
from app.core.database import get_database
from app.models.user import User
from app.modules.agentprojects.service import indexable
from app.modules.areastats.pages import page_for
from app.modules.listings import access, pagenote, projectlive
from app.modules.projectphotos.service import taken_for
from app.platform.media import display_url, small_url_of, upload_path

from . import agentvideos, brochure, brochure_once, jobs, mainvideo
from .public import view
from .store import FactsStore

CACHE_SECONDS = 600
public_router = APIRouter()
router = APIRouter()


def get_db():
    return get_database()




def listing_photos(media: list) -> list:
    """A listing's shown photos as our own /uploads paths with their size (the page's pictures need both), in the agent's order."""
    out = []
    for m in sorted((m for m in media if isinstance(m, dict) and (m.get("kind") or "image") == "image"),
                    key=lambda m: m.get("order") or 0):
        path = upload_path(display_url(m))
        if path:
            q = m.get("quality") or {}
            photo = {"url": path, "width": q.get("width"), "height": q.get("height")}
            small = small_url_of(path)
            if small:
                photo["small_url"] = small
            out.append(photo)
    return out


def listing_videos(videos: list, website: Optional[str]) -> list:
    """The listing's sample-flat videos on the agent's own website (agentvideos.website_videos); the page plays our kept copy
    of each (`agent_videos`) when there is one."""
    return agentvideos.website_videos(videos, website)


def _own_offer(listing: dict) -> Optional[dict]:
    """A live listing's offer before any facts were gathered for it: publishing puts the agent on the project's page at once, where it
    used to wait for a marketing run (2026-11-06). None when it has neither a price nor a size."""
    offer = {k: listing[k] for k in ("transaction", "property_type", "price_inr", "carpet_sqft", "bhk") if listing.get(k) is not None}
    if not (offer.get("price_inr") or offer.get("carpet_sqft")):
        return None
    at = listing.get("updated_at")
    return {**offer, "source": "the agent's listing", "read_at": at.date().isoformat() if hasattr(at, "date") else None}


async def with_sheet(db, out: Optional[dict], listing_id: Optional[str] = None, regno: str = "") -> Optional[dict]:
    """The page's offer with the live listing's price sheet and payment plan (homes.rows, homes.payment_plan): a project
    listed with seven home types showed only its first flat ("2 BHK, 730 sq ft, ₹1.2 Cr"; Godrej Ivara, 2026-10-20).
    `listing_id`: that listing's own sheet and photos (its page shows the full project page, 2026-10-30), when it is live and of
    this project; else the project's most complete live listing (listings.projectlive). `regno`: the project asked for, when no facts
    were gathered for it yet."""
    regno = ((out or {}).get("maharera") or {}).get("rera_no") or regno
    if not regno:
        return out
    from . import homes
    live = await projectlive.live_for_project(db, regno)
    listing = next((x for x in live if x["_id"] == listing_id), None) or projectlive.best(live)
    if not listing:
        return out
    if not (out or {}).get("offer"):
        own = _own_offer(listing)
        if own is None:
            return out
        out = {**(out or {}), "offer": own}
    table = homes.rows(listing) if listing.get("configurations") else []
    offer = dict(out["offer"])
    # who sells it and their pictures: the project page names the agent and shows the listing's photos first (owner 2026-10-30,
    # House Deal's projects). Never their number: our pages send every enquiry through our form and chat (owner 2026-10-31)
    profile = await db.get_collection("agent_public_profiles").find_one({"agent_id": listing.get("agent_id"), "is_public": True})
    if profile and indexable(profile):
        b = profile.get("branding_data") or {}
        offer["agent"] = {"slug": profile["slug"], "name": (b.get("business_name") or profile.get("agent_name") or "").strip(),
                          "listing_id": listing["_id"]}
        # the agent's own words for buyers, the sentences the copy guards let through, under their name (pagenote.py, 2026-12-21)
        note = pagenote.shown(listing)
        if note:
            offer["agent_note"] = note
        # once the owner manages the project's photos, the page shows the listing's from the photo tool, in the owner's order and
        # less the hidden ones, and not a second time from here (projectphotos.taken_urls; Birla EVAM's pool deck, 2026-12-18)
        taken = await taken_for(db, regno)
        offer["photos"] = [x for x in listing_photos(listing.get("media") or []) if x["url"] not in taken]
        offer["videos"] = listing_videos(listing.get("videos") or [], b.get("website"))
        own = await agentvideos.kept(db, Path(settings.upload_directory), listing["_id"])
        if own:   # the agent's videos as we keep them, played from our server (owner 2026-11-20, agentvideos.py)
            offer["agent_videos"] = [agentvideos.public(d) for d in own]
    if len(table) > 1:
        offer["homes"] = [{"bhk": r["bhk"], "label": r["label"], "carpet_sqft": r.get("carpet_sqft"), "price_inr": r.get("price_inr")}
                          for r in table]
        offer["price_inr"] = homes.from_price(listing) or offer.get("price_inr")
    if homes.payment_plan(listing):
        offer["payment_plan"] = homes.payment_plan(listing)
    # the agent's prices hold the taxes already: the page works them back out of the price instead of adding them on top
    if listing.get("price_all_in"):
        offer["all_in"] = True
    video = await main_video(db, listing["_id"])
    if video:
        offer["main_video"] = video
    return {**out, "offer": offer}


async def main_video(db, listing_id: str) -> Optional[dict]:
    """The listing's latest campaign video kept for its page (mainvideo.py), while the file is there."""
    runs = await db.get_collection(jobs.COLLECTION).find({"listing_id": listing_id, "main_video.file": {"$exists": True}}) \
        .sort("created_at", -1).limit(1).to_list(1)
    kept = (runs[0].get("main_video") if runs else None) or {}
    if not kept.get("file") or not mainvideo.path_of(Path(settings.upload_directory), kept["file"]):
        return None
    return mainvideo.public(kept)


def _naive(d) -> Optional[datetime]:
    """UTC without a zone, as Mongo hands dates back, so dates kept by either path compare."""
    if not isinstance(d, datetime):
        return None
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else d


async def project_videos(db) -> list:
    """Every project page with a kept video, the newest first: the listing's campaign video (`video`, mainvideo.py, or None)
    and the agent's own videos we keep (`agent_videos`, agentvideos.py). The watch pages and the video sitemap read this.
    One listing a page (a project listed twice shows its newest), only live listings, only pages that are in search."""
    uploads = Path(settings.upload_directory)
    found: dict = {}   # listing id -> {"video", "agent_videos", "at"}
    runs = await db.get_collection(jobs.COLLECTION).find({"main_video.file": {"$exists": True}}).sort("created_at", -1).to_list(2000)
    for run in runs:
        if run["listing_id"] in found or not mainvideo.path_of(uploads, run["main_video"]["file"]):
            continue
        found[run["listing_id"]] = {"video": mainvideo.public(run["main_video"]), "agent_videos": [],
                                    "at": _naive(run.get("created_at") or run["main_video"].get("kept_at"))}
    for doc in await agentvideos.kept(db, uploads):
        at = _naive(doc.get("kept_at"))
        entry = found.setdefault(doc["listing_id"], {"video": None, "agent_videos": [], "at": at})
        entry["agent_videos"].append(agentvideos.public(doc))
        if at and (entry["at"] is None or at > entry["at"]):
            entry["at"] = at
    out = []
    for lid, entry in sorted(found.items(), key=lambda kv: kv[1]["at"] or datetime.min, reverse=True):
        listing = await db.get_collection("listings").find_one({"_id": lid}) or {}
        if listing.get("status") not in jobs.MARKETABLE or listing.get("visibility", "public") != "public" or not listing.get("rera_no"):
            continue
        page = await page_for(db, str(listing["rera_no"]))
        if not page or not page.get("indexable") or any(o["slug"] == page["slug"] for o in out):
            continue
        out.append({"slug": page["slug"], "path": page.get("path"), "name": str(listing.get("project_name") or listing.get("title") or "").strip()[:120],
                    "video": entry["video"], "agent_videos": entry["agent_videos"]})
    return out


@public_router.get("/project-videos")
async def public_project_videos(response: Response, db=Depends(get_db)) -> dict:
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return {"items": await project_videos(db)}


@public_router.get("/listing-video/{name}")
async def listing_video(name: str, request: Request):
    """A listing's kept campaign video or its poster, with byte ranges (phone players ask for them). The names change with the
    file, so they are cached for a year."""
    path = mainvideo.path_of(Path(settings.upload_directory), name)
    if not path:
        raise HTTPException(status_code=404, detail="No such video")
    cache = {"Cache-Control": "public, max-age=31536000, immutable", "Accept-Ranges": "bytes"}
    if path.suffix == ".jpg":
        return FileResponse(path, media_type="image/jpeg", headers=cache)
    size = path.stat().st_size
    rng = mainvideo.byte_range(request.headers.get("range"), size)
    if rng is None:
        return FileResponse(path, media_type="video/mp4", headers=cache)
    start, end = rng
    return StreamingResponse(mainvideo.chunks(path, start, end), status_code=206, media_type="video/mp4",
                             headers={**cache, "Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(end - start + 1)})


@public_router.get("/property-facts")
async def public_property_facts(response: Response, rera: Optional[str] = None, project: Optional[str] = None,
                                locality: Optional[str] = None, listing: Optional[str] = None, db=Depends(get_db)) -> dict:
    out = await with_sheet(db, view(await FactsStore(db).find(rera or "", project or "", locality or "")), (listing or "")[:64] or None,
                           (rera or "").strip().upper())
    if out is None:
        raise HTTPException(status_code=404, detail="No facts kept for this property")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


@public_router.get("/property-facts/by-regno/{regno}")
async def public_property_facts_by_regno(regno: str, response: Response, db=Depends(get_db)) -> dict:
    """The usable facts we keep for a MahaRERA project, for its own page (/projects/<slug>): every fact a campaign post may
    use, each block with its source (docs/plan/project-pages.md). 404 when no campaign gathered facts for it."""
    number = regno.strip().upper()
    out = await with_sheet(db, view(await FactsStore(db).find(number)), regno=number)
    if out is None:
        raise HTTPException(status_code=404, detail="No facts kept for this project")
    response.headers["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
    return out


class EditIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caption: str


class VoiceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    language: Literal["hinglish", "en", "mr"] = "hinglish"
    gender: Literal["female", "male"] = "female"
    style: Literal["story", "facts"] = "story"


class RedoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = ""


class AnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str
    value: Any = None   # the chosen option's value, a typed MahaRERA number, or null for "not sure"


class BoostIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_spend_inr: int
    days: int


class StartIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    again: bool = False
    language: Literal["en", "mr", "hi"] = "en"   # the posts' language (cards and captions)
    pick: Optional[int] = Field(default=None, ge=1, le=5)   # the creative room's pitch the agent chose (Studio: "Use this pitch")


def get_runs() -> jobs.MarketingRuns:
    return jobs.default_runs()


def start_worker() -> None:
    jobs.ensure_worker()


@router.post("/{listing_id}/campaign", status_code=202)
async def start_marketing(listing_id: str, request: Request, body: Optional[StartIn] = None,
                          user: User = Depends(current_active_user), runs: jobs.MarketingRuns = Depends(get_runs),
                          _w: None = Depends(start_worker)) -> dict:
    try:
        b = body or StartIn()
        doc, created = await runs.create(str(user.id), listing_id, b.again or bool(b.pick), b.language, pick=b.pick)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url)), "created": created}


@router.get("/{listing_id}/campaign")
async def get_marketing_run(listing_id: str, request: Request, user: User = Depends(current_active_user),
                            runs: jobs.MarketingRuns = Depends(get_runs), _w: None = Depends(start_worker)) -> dict:
    try:
        doc = await runs.latest(str(user.id), listing_id)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.post("/{listing_id}/campaign/calendar")
async def send_to_calendar(listing_id: str, request: Request, user: User = Depends(current_active_user),
                           runs: jobs.MarketingRuns = Depends(get_runs)) -> dict:
    """The finished run's posts become planned rows in the approval calendar (one a day, Instagram and Facebook)."""
    try:
        doc = await runs.to_calendar(str(user.id), listing_id)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.get("/{listing_id}/campaign/results")
async def campaign_results(listing_id: str, user: User = Depends(current_active_user),
                           runs: jobs.MarketingRuns = Depends(get_runs), db=Depends(get_db)) -> dict:
    """Read only: each calendar row of the latest run (when, where, waiting/approved/posted) with its clicks and interests."""
    from .results import results
    try:
        doc = await runs.latest(str(user.id), listing_id)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    from .boost import results as boost_results
    items = await results(db, doc) if doc else []
    extra = await boost_results(db, doc, items, runs.now()) if doc else {
        "boost_results": {"clicks": 0, "interests": 0, "spend_inr": 0, "cost_per_enquiry": None}, "organic": {"clicks": 0, "interests": 0}}
    return {"items": items, **extra}


@router.post("/{listing_id}/campaign/boost")
async def mark_boosted(listing_id: str, body: BoostIn, request: Request, user: User = Depends(current_active_user),
                       runs: jobs.MarketingRuns = Depends(get_runs)) -> dict:
    """The agent boosted the pair on Meta: its daily spend and days are kept (state boosted) for the results."""
    try:
        doc = await runs.boost(str(user.id), listing_id, body.daily_spend_inr, body.days)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.post("/{listing_id}/campaign/boost/remake", status_code=202)
async def remake_boost(listing_id: str, request: Request, user: User = Depends(current_active_user),
                       runs: jobs.MarketingRuns = Depends(get_runs), _w: None = Depends(start_worker)) -> dict:
    """Make only the boost reel and carousel again; the worker does it (boost.state "making" until then)."""
    try:
        doc = await runs.remake_boost(str(user.id), listing_id)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.post("/{listing_id}/campaign/reels/remake", status_code=202)
async def remake_reels(listing_id: str, request: Request, body: Optional[RedoIn] = None,
                       user: User = Depends(current_active_user),
                       runs: jobs.MarketingRuns = Depends(get_runs), _w: None = Depends(start_worker)) -> dict:
    """Make only the ad reels again from the finished run's posts and pictures; the worker does it (reels_state "making").
    `note`: what to stress or change; the creative room meets again with it."""
    try:
        doc = await runs.remake_reels(str(user.id), listing_id, (body.note if body else "")[:1000])
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.post("/{listing_id}/campaign/reels/{reel}/voice", status_code=202)
async def voice_reel(listing_id: str, reel: str, body: VoiceIn, request: Request, user: User = Depends(current_active_user),
                     runs: jobs.MarketingRuns = Depends(get_runs), _w: None = Depends(start_worker)) -> dict:
    """Ask for one reel's voice-over; the worker makes it (the reel's voice_state "queued", "making", then "done"/"failed")."""
    try:
        doc = await runs.ask_voice(str(user.id), listing_id, reel, body.language, body.gender, body.style)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}


@router.patch("/{listing_id}/campaign/posts/{angle}")
async def edit_post(listing_id: str, angle: str, body: EditIn, request: Request, user: User = Depends(current_active_user),
                    runs: jobs.MarketingRuns = Depends(get_runs)) -> dict:
    """Save the agent's caption for one post; `problems` are the checks' warnings (the text is kept as written)."""
    try:
        doc, problems = await runs.edit_post(str(user.id), listing_id, angle, body.caption)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url)), "problems": problems, "synced": doc.get("synced", 0)}


@router.post("/{listing_id}/campaign/posts/{angle}/redo")
async def redo_post(listing_id: str, angle: str, body: RedoIn, request: Request, user: User = Depends(current_active_user),
                    runs: jobs.MarketingRuns = Depends(get_runs)) -> dict:
    """Make one post again with the agent's note, from the kept facts, under every check."""
    try:
        doc = await runs.redo_post(str(user.id), listing_id, angle, body.note)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url)), "synced": doc.get("synced", 0)}


@router.post("/{listing_id}/campaign/answer")
async def answer_question(listing_id: str, body: AnswerIn, request: Request, user: User = Depends(current_active_user),
                          runs: jobs.MarketingRuns = Depends(get_runs), _w: None = Depends(start_worker)) -> dict:
    """The agent's answer to one question the run asked (understand.py); the last answer lets the run make the posts."""
    try:
        doc = await runs.answer(str(user.id), listing_id, body.key, body.value)
    except jobs.RunError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"run": jobs.run_out(doc, str(request.base_url))}
# ---- the builder's brochure (brochure.py): read it, confirm its facts, answer the registration question ------------------
class FactStateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["confirmed", "dropped", "pending"]
    value: Any = None


class ImageStateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    state: Literal["confirmed", "dropped", "pending"]


class RegistrationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["registered", "exempt"]
    rera_no: Optional[str] = None


def get_brochures() -> brochure.Brochures:
    return brochure.default_brochures()


@router.get("/{listing_id}/brochure/reading")
async def brochure_reading(listing_id: str, user: User = Depends(current_active_user),
                           kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    """Where the one-time read of this listing's brochure has got to: {status: none, queued, reading, done, failed, dropped, note}."""
    try:
        await kits._listing(await access.account_for(kits.listings, user, listing_id), listing_id)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return await brochure_once.default_reads().status(listing_id) or {"status": "none", "note": None}


@router.post("/{listing_id}/brochure")
async def upload_brochure(listing_id: str, file: UploadFile = File(...), user: User = Depends(current_active_user),
                          kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    """Read the builder's brochure (PDF, up to 40 pages and 30 MB) into the listing's kit of facts to confirm."""
    data = await file.read(brochure.MAX_BYTES + 1)
    try:
        doc = await kits.upload(await access.account_for(kits.listings, user, listing_id), listing_id, file.filename or "brochure.pdf", data)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return brochure.kit_out(doc)


@router.get("/{listing_id}/brochure")
async def get_brochure(listing_id: str, user: User = Depends(current_active_user),
                       kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    try:
        return brochure.kit_out(await kits.get(await access.account_for(kits.listings, user, listing_id), listing_id))
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)


@router.patch("/{listing_id}/brochure/facts/{fact_id}")
async def set_brochure_fact(listing_id: str, fact_id: str, body: FactStateIn, user: User = Depends(current_active_user),
                            kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    """Confirm, drop or reopen one fact; a `value` replaces what was read (the page and quote stay, `edited` is set)."""
    try:
        doc = await kits.set_fact(await access.account_for(kits.listings, user, listing_id), listing_id, fact_id, body.state, body.value,
                                  has_value="value" in body.model_fields_set)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return brochure.kit_out(doc)


@router.post("/{listing_id}/brochure/registration")
async def answer_brochure_registration(listing_id: str, body: RegistrationIn, user: User = Depends(current_active_user),
                                       kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    """The agent's answer to "registered on MahaRERA, or exempt?", kept on the kit."""
    try:
        doc = await kits.answer_registration(await access.account_for(kits.listings, user, listing_id), listing_id, body.status, body.rera_no)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return brochure.kit_out(doc)


@router.patch("/{listing_id}/brochure/images/{image_id}")
async def set_brochure_image(listing_id: str, image_id: str, body: ImageStateIn, user: User = Depends(current_active_user),
                             kits: brochure.Brochures = Depends(get_brochures)) -> dict:
    """Use (confirmed) or don't use (dropped) a floor plan, master plan, map or render kept from the brochure."""
    try:
        doc = await kits.set_image(await access.account_for(kits.listings, user, listing_id), listing_id, image_id, body.state)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return brochure.kit_out(doc)


@router.get("/{listing_id}/brochure/images/{image_id}.jpg")
async def brochure_image(listing_id: str, image_id: str, user: User = Depends(current_active_user),
                         kits: brochure.Brochures = Depends(get_brochures)) -> FileResponse:
    """A plan, map or render from the brochure (IMAGE_LONG_SIDE px), for the confirm screen."""
    try:
        path = await kits.image_file(await access.account_for(kits.listings, user, listing_id), listing_id, image_id)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-cache"})


@router.get("/{listing_id}/brochure/pages/{n}.jpg")
async def brochure_page(listing_id: str, n: int, user: User = Depends(current_active_user),
                        kits: brochure.Brochures = Depends(get_brochures)) -> FileResponse:
    """A page's thumbnail (pages count from 1), for the confirm screen."""
    try:
        path = await kits.page_image(await access.account_for(kits.listings, user, listing_id), listing_id, n)
    except brochure.BrochureError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-cache"})
