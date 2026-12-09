"""What we can send a buyer who asks for a project's price sheet, floor plans or brochure, read at the moment they ask (5 Dec 2026
review: about 12 buyers were told "Our team will send ... shortly", and 5 check-ins came back "No, nobody called").

`for_page(db, slug)` gathers, from what the server already keeps:
  plans      the floor plans the project page shows (areastats.profile: the builder's site and the brochure's pages; never a copy
             from another site or an AI picture, profile.public), as full addresses a WhatsApp image message can fetch
  brochure   the brochure PDF an agent uploaded with a live listing of the project (listing media of kind "document")
  prices     the page's own price lines (prices.for_chat: an agent's sheet first, else the checked rows), with how they were read
  page       the project page's address
None when the slug is not a page. The caller decides what to send; anything missing is a person's job (a follow-up with a due time).
One project record and its group are read, never the whole register: this runs inside a chat reply.
"""
import logging
from datetime import datetime
from typing import List, Optional

from app.core import brand, paths
from app.modules.listings import projectlive
from app.modules.newsroom.store import Store

from . import pages, planlibrary, prices as project_prices
from .profile import public as profile_public

log = logging.getLogger(__name__)

MAX_PLANS = 4   # a WhatsApp chat is not a gallery: the page has the rest


def _absolute(url: str, site: str) -> str:
    return f"{site}{url}" if url.startswith("/") else url


async def for_page(db, slug: str, now: Optional[datetime] = None, site: str = brand.SITE) -> Optional[dict]:
    """{name, slug, page, plans: [url], brochure: url|None, prices: [line], prices_said}; None when the slug is no project page."""
    store = Store(db)
    doc = await store.projects.find_one({"page_slug": slug}) or await store.projects.find_one({"old_slugs": slug})
    if doc is None or not pages.in_register(doc):
        return None
    group = [d async for d in store.projects.find({"cluster_id": doc["cluster_id"]})] if doc.get("cluster_id") else []
    primary = next((d for d in group if d["_id"] == doc.get("cluster_primary")), doc)
    shown = profile_public(primary.get("profile"), doc=primary) or {}
    approved = planlibrary.public(primary)
    plan_rows = list(shown.get("plans") or [])
    existing = {p.get("url") for p in plan_rows}
    plan_rows.extend(p for p in approved if p.get("url") not in existing)
    plans = [_absolute(p["url"], site) for p in plan_rows if p.get("url")][:MAX_PLANS]
    regnos = list(dict.fromkeys(d.get("regno") or d["_id"] for d in [doc, *group]))
    brochure = None
    live = await projectlive.live_for_projects(db, regnos)
    for listing in sorted((x for r in regnos for x in live.get(r, [])), key=projectlive.completeness, reverse=True):
        docs = sorted((m for m in listing.get("media") or [] if m.get("kind") == "document" and m.get("url")), key=lambda m: m.get("order", 0))
        if docs:
            brochure = _absolute(docs[0]["url"], site)
            break
    try:
        sheet = await project_prices.for_chat(db, doc["page_slug"], now)
    except Exception:   # the prices are a help: the plans still go
        log.exception("materials: prices not read for %s", slug)
        sheet = None
    return {"name": pages.names(primary)[0], "slug": doc["page_slug"], "page": f"{site}{paths.project_path(doc)}",
            "plans": plans, "brochure": brochure, "prices": list((sheet or {}).get("lines") or []), "prices_said": (sheet or {}).get("said") or ""}


def missing(m: Optional[dict]) -> List[str]:
    """What a person still has to send: "floor plans" and/or "price sheet" (a brochure stands in for the plans)."""
    if not m:
        return ["floor plans", "price sheet"]
    return [w for w, have in (("floor plans", m["plans"] or m["brochure"]), ("price sheet", m["prices"])) if not have]
