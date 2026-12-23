"""Owner endpoints of the newsroom. `router` is mounted by the integrator at /newsroom (bearer auth, like engage)."""
from app.core import brand
import inspect
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.platform.text import PHONE
from app.modules.interest.service import clicks_by_ref
from app.modules.onboarding import roles

from . import codec, places, preview, public, topic_finder, trackers
from . import presentation as pr
from .config import load
from .store import Store

router = APIRouter()


class ApproveBody(BaseModel):
    text: Optional[str] = None
    when: Optional[datetime] = None


class RejectBody(BaseModel):
    reason: Optional[str] = None


class TrackerStatusBody(BaseModel):
    status: str
    date: str
    stage: Optional[int] = None
    sources: List[str] = []


class CorrectionBody(BaseModel):
    text: str


class HideBody(BaseModel):
    hidden: bool = True


class NewTrackerBody(BaseModel):
    """The owner's edits to a topic finder draft; anything left out keeps the draft's."""
    name: Optional[str] = None
    status: Optional[str] = None
    date: Optional[str] = None
    stage: Optional[int] = None
    stages: Optional[List[str]] = None
    kind: Optional[str] = None
    places: List[str] = []
    means: Optional[str] = None
    summary: Optional[str] = None


async def owner_only(user: User = Depends(current_active_user)) -> User:
    """Approving posts the Page's name: only superusers or ids in NEWSROOM_OWNER_IDS may review."""
    if roles.is_admin(user) or str(user.id) in load().owner_ids:
        return user
    raise HTTPException(403, f"Only the {brand.NAME} owner can use the newsroom")


def get_store() -> Store:
    return Store(get_database())


def get_checker() -> Optional[Callable]:
    """The check stage, or None while stages/check.py is not available."""
    try:
        from .stages.check import check
        return check
    except ImportError:
        return None


def _utc(dt: Optional[datetime]) -> Optional[datetime]:
    return dt if dt is None or dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _view(doc: dict, now: datetime) -> dict:
    raw, rel = doc.get("raw") or {}, doc.get("relevance") or {}
    born = _utc(raw.get("published_at") or raw.get("fetched_at"))
    return {"id": doc["_id"], "title": raw.get("title"), "pillar": rel.get("pillar"), "areas": rel.get("areas", []),
            "draft": doc.get("draft"), "facts": doc.get("facts"), "check": doc.get("check"),
            "sources": [{"name": raw.get("source"), "url": raw.get("url")}],
            "age_days": max(0, (now - born).days) if born else None}


MAX_LAZY_CARDS = 5  # cards drawn on demand per request for items queued before cards existed


async def _ensure_card(store: Store, doc: dict) -> dict:
    """The item with its card; a missing one is drawn now (best effort: no card just means no preview)."""
    if doc.get("card") or not doc.get("draft"):
        return doc
    try:
        from .adapters import card_stage
        card = await card_stage(doc)
        await store.update(doc["_id"], card=card)
        return {**doc, "card": card}
    except Exception:
        return doc


@router.get("/queue")
async def queue(limit: int = 50, user: User = Depends(owner_only), store: Store = Depends(get_store),
                checker: Optional[Callable] = Depends(get_checker)) -> List[dict]:
    now = datetime.now(timezone.utc)
    out = []
    for n, d in enumerate(await store.queue(max(1, min(limit, 100)))):
        if n < MAX_LAZY_CARDS:
            d = await _ensure_card(store, d)
        out.append({**_view(d, now), **await preview.build(d, checker)})
    return out


# The owner's lists besides the queue. 'scheduled' includes approved items: they wait for their time (or the next run) to go out.
LISTS = {"scheduled": ("approved", "scheduled"), "published": ("published",), "rejected": ("rejected",)}
DEFAULT_REJECT_NOTE = "rejected by owner"


def _iso(d) -> Optional[str]:
    return _utc(d).isoformat() if isinstance(d, datetime) else (str(d) if d else None)


def _last_note(doc: dict, status: str) -> Optional[str]:
    for h in reversed(doc.get("history") or []):
        if h.get("status") == status:
            return h.get("note") or None
    return None


def _listed(doc: dict, now: datetime) -> dict:
    """One row of a list: what it is, where it went (each channel's permalink and our public news page), when, and why not."""
    from . import public
    base = _view(doc, now)
    pub = doc.get("publish") or {}
    status = doc.get("status")
    reason = _last_note(doc, "rejected") if status == "rejected" else None
    return {"id": base["id"], "title": base["title"], "pillar": base["pillar"], "areas": base["areas"], "age_days": base["age_days"],
            "check": doc.get("check"), "status": status,
            "scheduled_for": _iso(pub.get("scheduled_for")), "published_at": _iso(doc.get("published_at")),
            "updated_at": _iso(doc.get("updated_at")),
            "permalinks": {p["channel"]: p["url"] for p in public._permalinks(doc)},
            "news_url": f"{brand.site()}/news/{public.slug(doc)}" if public._is_public(doc) else None,
            "reason": None if reason == DEFAULT_REJECT_NOTE else reason}


@router.get("/items")
async def list_items(status: str, limit: int = 50, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> List[dict]:
    """Scheduled (approved and waiting, or scheduled), published or rejected items, most recently changed first."""
    if status not in LISTS:
        raise HTTPException(422, f"status must be one of {', '.join(LISTS)}")
    now = datetime.now(timezone.utc)
    return [_listed(d, now) for d in await store.by_status(list(LISTS[status]), max(1, min(limit, 200)))]


class PreviewBody(BaseModel):
    text: Optional[str] = None


@router.post("/items/{id}/preview")
async def preview_item(id: str, body: PreviewBody, user: User = Depends(owner_only), store: Store = Depends(get_store),
                       checker: Optional[Callable] = Depends(get_checker)) -> dict:
    """The final captions (and their check results) for the draft, or for edited text, without saving anything."""
    doc = await _pending(store, id)
    if body.text and body.text.strip():
        doc = {**doc, "draft": {**doc["draft"], "text": body.text.strip()}}
    return await preview.build(doc, checker)


@router.get("/status")
async def status(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    run = await store.get_run()
    kept = await store.kept_since(store.clock() - timedelta(days=7))
    hits = await clicks_by_ref(store.db, [pr.hub_ref(d["_id"]) for d in kept])   # the links in our posts and on the hub
    week = places.by_zone(kept, public.PUBLIC_STATES, {d["_id"]: hits.get(pr.hub_ref(d["_id"]), 0) for d in kept})
    return {"enabled": load().enabled, "counts": await store.counts(), "last_run_at": run.get("last_run_at"), "last_error": run.get("last_error"),
            "zones_7d": week}


async def _pending(store: Store, id: str) -> dict:
    doc = await store.get(id)
    if not doc:
        raise HTTPException(404, "Item not found")
    if doc.get("status") != "pending_review":
        raise HTTPException(409, f"Item is {doc.get('status')}, not pending review")
    return doc


@router.post("/items/{id}/approve")
async def approve(id: str, body: ApproveBody, user: User = Depends(owner_only), store: Store = Depends(get_store),
                  checker: Optional[Callable] = Depends(get_checker)) -> dict:
    doc = await _pending(store, id)
    now = datetime.now(timezone.utc)
    when = _utc(body.when)
    if when is not None and when <= now:
        raise HTTPException(422, "Scheduled time must be in the future")
    fields = {}
    edited = bool(body.text and body.text.strip() and body.text.strip() != (doc.get("draft") or {}).get("text"))
    if edited:
        new_draft = replace(codec.draft(doc), text=body.text.strip())
        fields["draft"] = codec.to_doc(new_draft)
        if checker is not None:
            res = checker(new_draft, codec.facts(doc), codec.evidence(doc))
            res = await res if inspect.isawaitable(res) else res
            if not res.ok:
                raise HTTPException(422, {"message": "Edited text did not pass the checks", "problems": res.problems})
            fields["check"] = codec.to_doc(res)
    fields["review"] = {"by": str(user.id), "at": now, "edits": edited}
    fields["publish"] = {"platform_id": None, "scheduled_for": when}
    await store.move(id, "approved", "approved by owner" + (" (edited)" if edited else ""), **fields)
    return {"id": id, "status": "approved", "edited": edited}


CORRECTION_MAX = 600
IST = timezone(timedelta(hours=5, minutes=30))


@router.post("/items/{id}/corrections")
async def add_correction(id: str, body: CorrectionBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """The owner's correction to a public story (its stored id or its public address): dated, shown on the story and in the
    site's corrections log (GET /public/news/corrections). The story's text is not changed here; the correction says what was wrong."""
    doc = await store.get(id) or await public.find(store, id)
    if not doc:
        raise HTTPException(404, "Item not found")
    if doc.get("status") not in public.PUBLIC_STATES:
        raise HTTPException(409, f"Item is {doc.get('status')}: only a public story takes a correction")
    text = " ".join((body.text or "").split())
    if len(text) < 10 or len(text) > CORRECTION_MAX:
        raise HTTPException(422, f"A correction is 10 to {CORRECTION_MAX} characters")
    if PHONE.search(text):
        raise HTTPException(422, "No phone numbers in a correction")
    now = datetime.now(timezone.utc)
    correction = {"date": now.astimezone(IST).date().isoformat(), "text": text, "at": now, "by": str(user.id)}
    await store.add_correction(doc["_id"], correction)
    return {"id": doc["_id"], "slug": public.slug(doc), "corrections": public.corrections({"corrections": (doc.get("corrections") or []) + [correction]})}


@router.post("/items/{id}/reject")
async def reject(id: str, body: Optional[RejectBody] = None, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    await _pending(store, id)
    reason = ((body.reason if body else None) or "").strip()[:300]
    await store.move(id, "rejected", reason or DEFAULT_REJECT_NOTE,
                     review={"by": str(user.id), "at": datetime.now(timezone.utc), "edits": False})
    return {"id": id, "status": "rejected"}


def _tracker(slug: str) -> dict:
    defn = trackers.get(slug)
    if defn is None:
        raise HTTPException(404, "No such tracker")
    return defn


@router.get("/trackers")
async def tracker_list(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> List[dict]:
    """Every tracker with its current status, the reports attached to it and how many came in since the status was checked."""
    return await trackers.studio_views(store)


@router.get("/trackers/candidates")
async def tracker_candidates(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> List[dict]:
    """The topic finder's "new tracker?" items this week: subjects with several reports that no tracker follows, each with a
    draft definition (topic_finder.py)."""
    return await topic_finder.candidates(store)


@router.post("/trackers/candidates/{key}/add")
async def tracker_candidate_add(key: str, body: NewTrackerBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Add a draft as a tracker (saved in Mongo beside the files): its page is live at once, with the reports it matches."""
    now = datetime.now(timezone.utc)
    try:
        slug = await topic_finder.add(store, key, body.model_dump(exclude_none=True), now)
    except trackers.StatusError as e:
        raise HTTPException(422, str(e))
    return trackers.studio_view(trackers.get(slug), await store.tracker_state(slug), await store.tracker_reports(slug))


@router.post("/trackers/candidates/{key}/dismiss")
async def tracker_candidate_dismiss(key: str, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Not a tracker: the subject is not suggested again."""
    if not await topic_finder.dismiss(store, key):
        raise HTTPException(404, "That suggestion is gone")
    return {"key": key, "dismissed": True}


@router.post("/trackers/{slug}/status")
async def tracker_status(slug: str, body: TrackerStatusBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """The owner's new status line: it becomes the tracker's status on the public page at once (the site caches a minute)."""
    await trackers.refresh(store)
    defn = _tracker(slug)
    now = datetime.now(timezone.utc)
    try:
        row = trackers.check_update(defn, body.status, body.stage, body.date, now)
    except trackers.StatusError as e:
        raise HTTPException(422, str(e))
    names = [n for n in dict.fromkeys(" ".join(x.split())[:60] for x in body.sources) if n][:8]
    await store.add_tracker_update(slug, {**row, "sources": names, "at": now, "by": str(user.id)})
    return trackers.studio_view(defn, await store.tracker_state(slug), await store.tracker_reports(slug))


@router.post("/trackers/{slug}/checked")
async def tracker_checked(slug: str, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """The owner read the new reports and the status still holds: they stop counting as new."""
    await trackers.refresh(store)
    defn = _tracker(slug)
    await store.set_tracker_checked(slug, datetime.now(timezone.utc))
    return trackers.studio_view(defn, await store.tracker_state(slug), await store.tracker_reports(slug))


@router.post("/trackers/{slug}/reports/{item_id}/hide")
async def tracker_hide(slug: str, item_id: str, body: HideBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Take a wrongly matched report off the tracker's page (or put it back)."""
    await trackers.refresh(store)
    defn = _tracker(slug)
    if not await store.hide_tracker_report(slug, item_id, body.hidden):
        raise HTTPException(404, "That report is not on this tracker")
    return trackers.studio_view(defn, await store.tracker_state(slug), await store.tracker_reports(slug))


@router.post("/maharera-roundup")
async def maharera_roundup(user: User = Depends(owner_only), store: Store = Depends(get_store),
                           checker: Optional[Callable] = Depends(get_checker)) -> dict:
    """'New on MahaRERA' for the last 30 days: one click makes the carousel and the post, queued for review like any item.
    While one is still waiting for review, that one is returned instead of a second."""
    from . import roundup
    from .adapters import card_stage
    try:
        out = await roundup.build(store, datetime.now(timezone.utc), checker, card_stage)
    except roundup.NothingToPost as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    doc = out["doc"]
    return {"id": doc["_id"], "created": out["created"], "projects": len((doc.get("facts") or {}).get("facts") or [])}


@router.get("/project-enrichment")
async def project_enrichment(status: Optional[str] = None, limit: int = 300, view: Optional[str] = None,
                             user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Our project pages and what their enrichment found and checked (areastats.enrich): counts ok / partial / failed /
    waiting, and the projects, optionally one status's. view=prices: the price check instead (where the prices our pages show
    came from, agreement prices once told as all inclusive, sizes held back because sites disagree, shown prices that look
    wrong); view=prices_held: every size held back, with both sides' prices and sites; view=prices_odd: every shown price that
    looks wrong (a bigger home cheaper than a smaller one, or far below the area)."""
    from app.modules.areastats import enrich
    if view == "prices":
        return await enrich.price_audit(store)
    if view == "prices_held":
        return await enrich.held_prices(store)
    if view == "prices_odd":
        return await enrich.odd_prices(store)
    if view:
        raise HTTPException(422, "view is prices, prices_held or prices_odd")
    if status and status not in enrich.STATUSES:
        raise HTTPException(422, "status is one of " + ", ".join(enrich.STATUSES))
    return await enrich.status_list(store, status, max(1, min(limit, 2000)))


# ---- Insights (docs/plan/insights-and-seo.md O1 O2 O6): what we collect, for the owner -------------------------------------------

@router.get("/insights/hot")
async def insights_hot(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Hot projects: score, reasons, marketer sites, last and next page refresh."""
    from app.modules.areastats import owner
    return await owner.hot(store, datetime.now(timezone.utc))


@router.post("/insights/hot/{regno}/refresh")
async def insights_refresh(regno: str, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Rewrite this project's page from fresh facts now (the enrichment loop takes urgent requests first)."""
    from app.modules.areastats import enrich
    if not await enrich.enrich_now(store.db, regno, by="owner"):
        raise HTTPException(404, "The register does not have this project")
    return {"regno": regno.upper(), "queued": True}


@router.get("/insights/found")
async def insights_found(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """MahaRERA numbers seen in Google results that the register lacks, with what the lookup did."""
    from app.modules.areastats import owner
    return await owner.found(store)


class RevertBody(BaseModel):
    path: str


@router.get("/insights/rankings")
async def insights_rankings(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """The rank loop (docs/plan/rank-loop.md R9): this week's numbers, the page doctor's fixes and results, target searches with
    who ranks above us, our pages competing for one search, and searches with no page."""
    from app.modules.seo import report
    return await report.rankings(store, datetime.now(timezone.utc))


@router.post("/insights/rankings/revert")
async def insights_rankings_revert(body: RevertBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Undo the page doctor's title and description changes on one page."""
    from app.modules.seo import doctor
    return {"path": body.path, "reverted": await doctor.revert(store, body.path)}


@router.get("/insights/audit")
async def insights_audit(fresh: bool = False, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Every page Google knows of ours with its clicks, rank, index state, top search and one action (seo.pageaudit); the last
    day's audit unless `fresh`."""
    from app.modules.seo import pageaudit
    return await pageaudit.view(store, datetime.now(timezone.utc), fresh=fresh)


class PageStatusBody(BaseModel):
    key: str
    status: str


@router.get("/insights/pages")
async def insights_pages(user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Area list pages the site grew from searches (docs/plan/area-intent-pages.md 11.7): live, waiting and why, unknown words
    and data gaps."""
    from app.modules.seo import grow
    return await grow.owner_view(store)


@router.post("/insights/pages/status")
async def insights_page_status(body: PageStatusBody, user: User = Depends(owner_only), store: Store = Depends(get_store)) -> dict:
    """Hold a page (noindex now), never make it again, or put it back live."""
    from app.modules.seo import grow
    if not await grow.set_status(store, body.key, body.status):
        raise HTTPException(422, "Unknown page, or status is not one of live, held, never")
    return {"key": body.key, "status": body.status}
