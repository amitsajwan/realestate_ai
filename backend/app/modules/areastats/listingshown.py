"""Dates a project page when what it shows from an agent's listing changed: its prices, home types, payment plan, photos, videos
or the agent's note (propertyfacts.router.with_sheet), or which listing leads, or the last live listing went.

Listing edits never dated the page, so the page_rebuild loop kept the old copy until its nightly pass and an agent's new price
showed up to a day late (2026-12-21). Listings are written from several modules (the agent's own edits, the brochure read,
the marketing jobs), and not all of them move `updated_at`, so this does not watch edits: each rebuild round it works out what
every project's leading live listing puts on the page (`shown_key`) and, where that differs from what the record kept, sets
`listing_shown_at` (pages.page_updated reads it). A tower's stamp reaches its project's page through pages.cluster_stamps.

The first run only records the keys: dating every listed page at once would remake hundreds of pages as changed in one round.
"""
import hashlib
import json
import logging
from datetime import datetime
from typing import Dict, Optional

from app.modules.listings import pagenote, projectlive
from app.modules.newsroom.store import Store

log = logging.getLogger(__name__)

MARK = "listing_shown"
# what the page's offer is made of (propertyfacts.router._own_offer and with_sheet); a field it does not read is left out, so a
# change to the listing that the page does not show (selling points, the marketing note) does not date it
SHOWN_FIELDS = ("agent_id", "transaction", "property_type", "price_inr", "carpet_sqft", "bhk", "configurations", "payment_plan",
                "price_all_in", "media", "videos")


def shown_key(listing: Optional[dict]) -> Optional[str]:
    """A short fingerprint of what the listing puts on its project's page; None without a listing."""
    if not listing:
        return None
    shown = {k: listing.get(k) for k in SHOWN_FIELDS}
    shown["_id"] = str(listing.get("_id"))
    shown["note"] = pagenote.shown(listing)
    raw = json.dumps(shown, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


async def stamp(db, now: datetime) -> Dict[str, int]:
    """Date the records whose page now shows something else from listings. {"dated": n, "seen": n}."""
    store = Store(db)
    found = await db.get_collection("listings").find(
        {"rera_no": {"$nin": [None, ""]}, "status": {"$in": list(projectlive.LIVE_STATES)}}).to_list(5000)
    by_regno: Dict[str, list] = {}
    for x in found:
        by_regno.setdefault(str(x["rera_no"]), []).append(x)
    keys = {regno: shown_key(projectlive.best(xs)) for regno, xs in by_regno.items()}
    # records that showed a listing before: one whose last live listing went is a change too
    kept = await store.projects.find({"$or": [{"_id": {"$in": list(keys)}}, {"listing_shown_key": {"$nin": [None, ""]}}]},
                                     {"_id": 1, "listing_shown_key": 1}).to_list(10000)
    first = not (await store.get_mark(MARK)).get("ready")
    dated = 0
    for doc in kept:
        regno = doc["_id"]
        key = keys.get(regno)
        if key == doc.get("listing_shown_key"):
            continue
        if first:
            await store.set_project(regno, listing_shown_key=key)
        else:
            await store.set_project(regno, listing_shown_key=key, listing_shown_at=now)
            dated += 1
    if first:
        await store.set_mark(MARK, ready=True, at=now)
    if dated:
        log.info("listing_shown: %d project pages dated by a listing change", dated)
    return {"dated": dated, "seen": len(keys)}
