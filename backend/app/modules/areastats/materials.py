"""What we can send a buyer who asks for a project's price sheet, floor plans or brochure, read at the moment they ask (5 Dec 2026
review: about 12 buyers were told "Our team will send ... shortly", and 5 check-ins came back "No, nobody called").

`for_page(db, slug)` gathers, from what the server already keeps:
  plans      the plans the project page shows, the owner's first (pages.with_owner_plans; never a copy from another site or an AI
             picture, profile.public), as full addresses a WhatsApp image message can fetch
  brochure   the brochure PDF an agent uploaded with a live listing of the project (listing media of kind "document"), else our
             copy of the builder's brochure proved by its MahaRERA number (profile.brochure_file)
  prices     the page's own price lines (prices.for_chat: an agent's sheet first, else the checked rows), with how they were read
  page       the project page's address
  possession the MahaRERA completion dates the page says, for the whole project when it stands for several registrations
             (pages.project_scope): {first, last, registrations}, or None
  pin        where the project is ({lat, lon, name, address}), from a checked position only (areamap.resolve's order: a pin set
             by hand, the daily round's map pin, the project's own Google place); None when we have no checked position
None when the slug is not a page. The caller decides what to send; anything missing is a person's job (a follow-up with a due time).
One project record and its group are read, never the whole register: this runs inside a chat reply.
"""
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from app.core import brand, paths
from app.core.areas import BY_KEY
from app.modules.listings import projectlive
from app.modules.newsroom.store import Store

from . import areamap, enrich, pages, planlibrary, prices as project_prices, projectsheet
from .profile import public as profile_public

log = logging.getLogger(__name__)

MAX_PLANS = 4   # a WhatsApp chat is not a gallery: the page has the rest


def _absolute(url: str, site: str) -> str:
    return f"{site}{url}" if url.startswith("/") else url


async def _plans(db, primary: dict, shown: dict) -> List[dict]:
    return await pages.with_owner_plans(db, str(primary["_id"]), list(shown.get("plans") or []) + planlibrary.public(primary))


async def for_page(db, slug: str, now: Optional[datetime] = None, site: str = brand.SITE) -> Optional[dict]:
    """{name, slug, page, plans: [url], brochure: url|None, prices: [line], prices_said}; None when the slug is no project page."""
    store = Store(db)
    doc = await store.projects.find_one({"page_slug": slug}) or await store.projects.find_one({"old_slugs": slug})
    if doc is None or not pages.in_register(doc):
        return None
    group = [d async for d in store.projects.find({"cluster_id": doc["cluster_id"]})] if doc.get("cluster_id") else []
    primary = next((d for d in group if d["_id"] == doc.get("cluster_primary")), doc)
    shown = profile_public(primary.get("profile"), doc=primary) or {}
    plan_rows = await _plans(db, primary, shown)
    plans = [_absolute(p["url"], site) for p in plan_rows if p.get("url")][:MAX_PLANS]
    regnos = list(dict.fromkeys(d.get("regno") or d["_id"] for d in [doc, *group]))
    brochure = None
    live = await projectlive.live_for_projects(db, regnos)
    for listing in sorted((x for r in regnos for x in live.get(r, [])), key=projectlive.completeness, reverse=True):
        docs = sorted((m for m in listing.get("media") or [] if m.get("kind") == "document" and m.get("url")), key=lambda m: m.get("order", 0))
        if docs:
            brochure = _absolute(docs[0]["url"], site)
            break
    if not brochure and (shown.get("brochure") or {}).get("url"):   # the builder's own, verified: the buyer gave us their number
        brochure = _absolute(shown["brochure"]["url"], site)
    try:
        sheet = await project_prices.for_chat(db, doc["page_slug"], now)
    except Exception:   # the prices are a help: the plans still go
        log.exception("materials: prices not read for %s", slug)
        sheet = None
    # ours, from what the page says (projectsheet), drawn when the address is fetched; only with the builder's plans in it (owner
    # 2026-12-11: "without floor plans sheet makes no sense")
    sheet_url = f"{site}{projectsheet.ADDRESS.format(slug=doc['page_slug'])}" if plans and not brochure else None
    name = pages.names(primary)[0]
    return {"name": name, "slug": doc["page_slug"], "page": f"{site}{paths.project_path(doc)}",
            "plans": plans, "brochure": brochure, "sheet": sheet_url, "prices": list((sheet or {}).get("lines") or []), "prices_said": (sheet or {}).get("said") or "",
            "possession": possession(doc, group), "pin": pin_of(primary, name, doc), "use": pages.project_use(group or [doc])}


def possession(doc: dict, group: List[dict]) -> Optional[dict]:
    """{first, last, registrations}: the completion date(s) filed with MahaRERA, the whole project's for a page of several (rule 11)."""
    scope = pages.project_scope(doc, group) if group else None
    if scope:
        return {"first": scope["completion_first"], "last": scope["completion_last"], "registrations": scope["registrations"]} \
            if scope.get("completion_first") else None
    day = areamap._day(doc.get("completion_now"))
    return {"first": day, "last": day, "registrations": 1} if day else None


def pin_of(primary: dict, name: str, doc: dict) -> Optional[dict]:
    """Where the project is, from a checked position only; the area goes with it as the pin's address."""
    area = (BY_KEY.get(primary.get("locality") or "") or None)
    address = ", ".join(x for x in ((area.name if area else primary.get("pune_place_name")), "Pune") if x)
    for d in (primary, doc):
        hand = next((p for m in areamap.MAPS.values() for p in [areamap.hand_pinned(m, d)] if p), None)
        if hand is not None:
            return {"lat": hand.lat, "lon": hand.lon, "name": name, "address": address}
        mp = d.get("map_pin") or {}
        if mp.get("status") in ("auto", "approved") and mp.get("lat") is not None and mp.get("lon") is not None:
            return {"lat": float(mp["lat"]), "lon": float(mp["lon"]), "name": name, "address": address}
        g = areamap._google(d)
        if g is not None:
            return {"lat": g[0], "lon": g[1], "name": name, "address": address}
    return None


def missing(m: Optional[dict]) -> List[str]:
    """What a person still has to send: "floor plans" and/or "price sheet" (a brochure stands in for the plans)."""
    if not m:
        return ["floor plans", "price sheet"]
    return [w for w, have in (("floor plans", m["plans"] or m["brochure"]), ("price sheet", m["prices"])) if not have]


REQUEUE_AFTER = timedelta(days=1)   # a second ask the same day does not queue the project again


def _naive(t: datetime) -> datetime:
    return t.replace(tzinfo=None)


async def want(db, key: str, now: datetime) -> bool:
    """A buyer asked for a project's floor plans or brochure. When its page shows neither, the project is marked wanted
    (`brochure_wanted_at`, which makes profile.brochure_target search its builder's site whatever its price) and read again
    now. Owner 2026-12-11: of 35 buyers who asked, 1 was sent anything; the rest were promised a person who never came.
    `key` is a page slug or a MahaRERA number. True when the project was marked."""
    store = Store(db)
    doc = await store.projects.find_one({"$or": [{"page_slug": key}, {"old_slugs": key}, {"regno": key}, {"_id": key}]})
    if doc is None:
        return False
    primary = await store.projects.find_one({"_id": doc["cluster_primary"]}) if doc.get("cluster_primary") else None
    primary = primary or doc
    shown = profile_public(primary.get("profile"), doc=primary) or {}
    if shown.get("brochure") or await _plans(db, primary, shown):
        return False
    last = primary.get("brochure_wanted_at")
    await store.projects.update_one({"_id": primary["_id"]}, {"$set": {"brochure_wanted_at": now}})
    if not (isinstance(last, datetime) and _naive(now) - _naive(last) < REQUEUE_AFTER):
        await enrich.enrich_now(db, primary.get("regno") or primary["_id"], by="buyer_asked")
    log.info("materials: %s wanted (plans or brochure asked, none shown)", primary.get("regno") or primary["_id"])
    return True

