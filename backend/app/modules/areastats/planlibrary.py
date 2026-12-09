"""Project floor-plan library: keep discovered plans with provenance, and publish only owner-approved sources.

The enrichment crawler may retain third-party candidates for internal checking. Public pages and buyer materials use the
builder/brochure plans already checked by profile plus plans explicitly approved here.
"""
from datetime import datetime
from typing import Optional

from . import pages
from app.modules.newsroom.store import Store


def _primary(docs: list, doc: dict) -> dict:
    return next((d for d in docs if d.get("_id") == doc.get("cluster_primary")), doc)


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
    return out


async def decide(db, regno: str, path: str, approve: bool, user_id: str, now: datetime) -> None:
    store = Store(db)
    doc = await store.project(regno.strip().upper())
    if not doc:
        raise ValueError("Project not found")
    primary = doc if not doc.get("cluster_primary") else await store.project(doc["cluster_primary"]) or doc
    candidate = next((p for p in (primary.get("plan_sources") or {}).get("plans", []) if p.get("path") == path), None)
    if not candidate:
        raise ValueError("Floor plan candidate not found")
    # Portal copies stay private. Approval is limited to the builder's own site or the builder's brochure.
    if approve and candidate.get("source") not in ("builder", "brochure"):
        raise ValueError("Only a builder-site or builder-brochure plan can be approved for publication")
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
