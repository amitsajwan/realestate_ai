"""Project floor-plan library: keep discovered plans with provenance, and publish only owner-approved sources.

The enrichment crawler may retain third-party candidates for internal checking. Public pages and buyer materials use the
builder/brochure plans already checked by profile plus plans explicitly approved here.

An agent's floor plans wait here too: the ones uploaded with a live listing of the project (listing `floor_plans`, read through
listings.projectlive), source "agent". Before 2026-12-21 a plan image an agent had could only go in as a photo, and showed in
the page's gallery; the owner approves each one, as the agent's label of what it draws is not checked.
"""
from datetime import datetime
from typing import List, Optional

from . import pages
from app.modules.listings import projectlive
from app.modules.newsroom.store import Store

PUBLISHABLE = ("builder", "brochure", "agent")


def _primary(docs: list, doc: dict) -> dict:
    return next((d for d in docs if d.get("_id") == doc.get("cluster_primary")), doc)


async def _primary_of(store: Store, regno: str) -> Optional[dict]:
    doc = await store.project((regno or "").strip().upper())
    if not doc:
        return None
    return doc if not doc.get("cluster_primary") else await store.project(doc["cluster_primary"]) or doc


async def _group_regnos(store: Store, primary: dict) -> List[str]:
    """The primary record's number and its towers' (records grouped under it): a listing may be filed on any of them."""
    members = await store.projects.find({"cluster_primary": primary["_id"]}).to_list(200)
    return list(dict.fromkeys([str(primary["_id"]), *(str(m["_id"]) for m in members)]))


async def _agent_name(db, agent_id: str) -> str:
    profile = await db.get_collection("agent_public_profiles").find_one({"agent_id": agent_id}) or {}
    return ((profile.get("branding_data") or {}).get("business_name") or profile.get("agent_name") or "").strip() or "An agent"


def _plan_alt(label: str) -> str:
    """"2 BHK" -> "2 BHK floor plan"; a label that already names the plan ("Master plan") as it is."""
    label = (label or "").strip()
    if not label:
        return "Floor plan"
    return label if "plan" in label.lower() else f"{label} floor plan"


async def _agent_candidates(db, listings: List[dict]) -> List[dict]:
    """The agent's plans of these live listings, as plan-library candidates."""
    out = []
    names: dict = {}
    for listing in listings:
        aid = str(listing.get("agent_id") or "")
        if aid not in names:
            names[aid] = await _agent_name(db, aid)
        at = listing.get("updated_at")
        for p in projectlive.floor_plans(listing):
            out.append({"path": p["path"], "alt": _plan_alt(p["label"]), "site": names[aid], "page_url": None, "source": "agent",
                        "listing_id": str(listing["_id"]), "agent_id": aid,
                        "found_at": at.date().isoformat() if isinstance(at, datetime) else None})
    return out


async def pending(db, limit: int = 100) -> list:
    store = Store(db)
    out = []
    async for doc in store.projects.find({"plan_sources.plans.0": {"$exists": True}}).limit(limit):
        primary = doc if not doc.get("cluster_primary") else await store.project(doc["cluster_primary"]) or doc
        approved = {p.get("path") for p in (primary.get("approved_plan_sources") or {}).get("plans", [])}
        rejected = set((primary.get("rejected_plan_sources") or []))
        for p in (primary.get("plan_sources") or {}).get("plans", []):
            if not p.get("path") or p["path"] in approved or p["path"] in rejected:
                continue
            out.append({"regno": str(primary.get("regno") or primary["_id"]), "name": pages.names(primary)[0],
                        "path": p["path"], "url": "/uploads/" + p["path"], "label": p.get("alt") or "Floor plan",
                        "site": p.get("site"), "source_url": p.get("page_url"), "source": p.get("source"),
                        "found_at": (primary.get("plan_sources") or {}).get("at")})
    seen = {(x["regno"], x["path"]) for x in out}
    primaries: dict = {}
    for listing in await projectlive.with_floor_plans(db):
        regno = str(listing["rera_no"]).strip().upper()
        if regno not in primaries:
            primaries[regno] = await _primary_of(store, regno)
        primary = primaries[regno]
        if not primary:
            continue
        approved = {p.get("path") for p in (primary.get("approved_plan_sources") or {}).get("plans", [])}
        rejected = set(primary.get("rejected_plan_sources") or [])
        key = str(primary.get("regno") or primary["_id"])
        for c in await _agent_candidates(db, [listing]):
            if c["path"] in approved or c["path"] in rejected or (key, c["path"]) in seen:
                continue
            seen.add((key, c["path"]))
            out.append({"regno": key, "name": pages.names(primary)[0], "path": c["path"], "url": "/uploads/" + c["path"],
                        "label": c["alt"], "site": c["site"], "source_url": None, "source": "agent",
                        "listing_id": c["listing_id"], "found_at": c["found_at"]})
    return out


async def decide(db, regno: str, path: str, approve: bool, user_id: str, now: datetime) -> None:
    store = Store(db)
    primary = await _primary_of(store, regno)
    if not primary:
        raise ValueError("Project not found")
    candidate = next((p for p in (primary.get("plan_sources") or {}).get("plans", []) if p.get("path") == path), None)
    if candidate is None:   # an agent's plan, uploaded with a live listing of this project or one of its towers
        listings = await projectlive.with_floor_plans(db, await _group_regnos(store, primary))
        candidate = next((c for c in await _agent_candidates(db, listings) if c["path"] == path), None)
        if candidate is not None:
            candidate.pop("found_at", None)
    if not candidate:
        raise ValueError("Floor plan candidate not found")
    # Portal copies stay private. Approval is limited to the builder's own site, the builder's brochure, or a plan an agent
    # selling the project uploaded with its listing.
    if approve and candidate.get("source") not in PUBLISHABLE:
        raise ValueError("Only a builder-site, builder-brochure or agent's plan can be approved for publication")
    plans = list((primary.get("approved_plan_sources") or {}).get("plans") or [])
    rejected = list(primary.get("rejected_plan_sources") or [])
    if approve:
        if all(p.get("path") != path for p in plans):
            plans.append({**candidate, "approved_at": now, "approved_by": user_id})
        rejected = [p for p in rejected if p != path]
    else:
        plans = [p for p in plans if p.get("path") != path]
        if path not in rejected:
            rejected.append(path)
    await store.projects.update_one({"_id": primary["_id"]}, {"$set": {
        "approved_plan_sources": {"plans": plans, "updated_at": now}, "rejected_plan_sources": rejected,
        "updated_at": now,
    }})


def public(doc: Optional[dict]) -> list:
    if not doc:
        return []
    items = (doc.get("approved_plan_sources") or {}).get("plans") or []
    return [{"url": "/uploads/" + p["path"], "alt": p.get("alt") or "Floor plan", "label": p.get("alt") or "Floor plan", "site": p.get("site"),
             "source_url": p.get("page_url"), "page_url": p.get("page_url"), "source": p.get("source"),
             "found_at": ((doc.get("plan_sources") or {}).get("at").date().isoformat()
                          if isinstance((doc.get("plan_sources") or {}).get("at"), datetime) else None)}
            for p in items if p.get("path")]
