"""A WhatsApp lead joined to the site visit it came from (owner, 5 Dec 2026: "nowadays I am not seeing in visits if it became a
lead ... when the person clicks WhatsApp").

A visit is a lead's when its events carry the lead's id (contact_id), and only the enquiry form wrote that. Since project pages
went WhatsApp-first (2026-11-19), most buyers tap WhatsApp instead, and the lead WhatsApp makes knows only their number
(anon_ids "whatsapp:<wa id>"), so the visit before it stayed "Visitor 3".

The project page's WhatsApp button fills in "... (page <slug>)". When that message arrives, the browser that tapped WhatsApp on
that page in the TAP_WINDOW before it is the buyer's: its events get the lead's id and the lead keeps the browser's anon id, as a
form enquiry does. Only when exactly one browser (not a robot, not our own) tapped there in that time: two people on the same page
at once is a guess, and a wrong join would show one buyer another's visit, so then nothing is joined.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from app.core import paths

log = logging.getLogger(__name__)

TAP_WINDOW = timedelta(minutes=15)   # WhatsApp opens at once; a buyer may take a few minutes to press send
AFTER = timedelta(minutes=1)         # the tap event can land a moment after the message (the browser reports it as it leaves)


async def link_whatsapp_tap(db, agent_id: str, contact_id: str, slug: str, at: datetime) -> Optional[str]:
    """Join the one browser that tapped WhatsApp on the project's page just before `at` to the lead. -> its anon id, or None.
    The page is read from the tap's address in either form (`/pune/<place>/<slug>` since 4 Dec 2026, `/projects/<slug>` before),
    core/paths.project_slug."""
    if not slug:
        return None
    events = db.get_collection("events")
    taps = await events.find({"agent_id": agent_id, "type": "whatsapp_click", "ts": {"$gte": at - TAP_WINDOW, "$lte": at + AFTER}},
                             {"anon_id": 1, "path": 1, "robot": 1, "staff": 1}).to_list(200)
    page = slug
    anons = {t["anon_id"] for t in taps if t.get("anon_id") and not t.get("robot") and not t.get("staff")
             and paths.project_slug(t.get("path") or "") == slug}
    if len(anons) != 1:
        if len(anons) > 1:
            log.info("whatsapp tap: %d browsers tapped on %s, none joined to lead %s", len(anons), page, contact_id)
        return None
    anon = anons.pop()
    other = await db.get_collection("contacts").find_one({"agent_id": agent_id, "anon_ids": anon, "_id": {"$ne": contact_id}})
    if other:   # this browser is already another lead's (an enquiry from it before): leave both as they are
        return None
    await events.update_many({"agent_id": agent_id, "anon_id": anon, "contact_id": None}, {"$set": {"contact_id": contact_id}})
    await db.get_collection("contacts").update_one({"_id": contact_id}, {"$addToSet": {"anon_ids": anon}})
    return anon


VISITOR_WINDOW = timedelta(days=3)


async def link_visitor(db, contact_id: str, prefix: str, at: datetime) -> Optional[str]:
    """Join the browser whose visitor id starts with `prefix` (the site puts its first 12 characters in the WhatsApp message,
    "... v 3f9a0c11b2d4)") to the lead: its page views count for the lead, on the board and in Visits (6 Dec 2026: a buyer who
    asked about three projects from their pages showed 0 pages read). Only a browser seen in the last few days, and only one.
    -> its anon id, or None."""
    prefix = "".join(ch for ch in (prefix or "").lower() if ch in "0123456789abcdef")
    if len(prefix) < 8:
        return None
    events = db.get_collection("events")
    seen = await events.find({"anon_id": {"$regex": f"^{prefix}"}, "ts": {"$gte": at - VISITOR_WINDOW}},
                             {"anon_id": 1, "agent_id": 1, "robot": 1, "staff": 1}).to_list(500)
    anons = {e["anon_id"] for e in seen if e.get("anon_id") and not e.get("robot") and not e.get("staff")}
    if len(anons) != 1:
        return None
    anon = anons.pop()
    other = await db.get_collection("contacts").find_one({"anon_ids": anon, "_id": {"$ne": contact_id}})
    if other:   # this browser is already another lead's: leave both as they are
        return None
    await events.update_many({"anon_id": anon, "contact_id": None}, {"$set": {"contact_id": contact_id}})
    await db.get_collection("contacts").update_one({"_id": contact_id}, {"$addToSet": {"anon_ids": anon}})
    return anon
