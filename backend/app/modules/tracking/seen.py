"""When a buyer was last active, for their lead card and lead page (owner, 2026-12-19, on a card that said only "last word from you
1h ago": "Last seen. Is it important, can we show correct time, and may be active").

WhatsApp tells a business nothing about when someone was online, so this is only what Avasetu itself saw:
  wrote_at    their latest message to us on any channel (WhatsApp, Messenger, Instagram, the website chat)
  viewed_at   their latest moment on the site: a page or listing view by a browser that belongs to the lead, moved on by its
              "still reading" pings (last_seen)
  page        the page that view was of, as a person names it ('Alapshree Kothrud')
  active_now  that view was seen within ACTIVE_WINDOW: the same "here now" as Results' Right now (live.NOW_WINDOW)
Views from data centres and Meta's link checkers (visitor.fields marks them robot) and from Studio's own browsers (staff) never
count, as in live.py. Read only, from this module's own `events`; nothing here touches a phone number."""
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from . import contact as contactmod

VIEW_TYPES = ["page_view", "listing_view"]       # live.VIEW_TYPES (live imports service, so it cannot be imported here)
ACTIVE_WINDOW = timedelta(minutes=5)             # live.NOW_WINDOW: a test keeps the two the same
LOOKBACK = timedelta(days=90)                    # an older view is not "last active" news on a card
MAX_EVENTS = 20000                               # newest first: a lead whose last view is older than this many is shown without one
FIXED = {"/": "Home page", "/projects": "All projects", "/localities": "Areas list", "/news": "News", "/builders": "Builders"}


def page_name(path: Optional[str]) -> Optional[str]:
    """'/pune/kothrud/alapshree-kothrud?src=x' -> 'Alapshree Kothrud'; None without a path."""
    if not path:
        return None
    p = path.split("?")[0].split("#")[0].rstrip("/") or "/"
    if p in FIXED:
        return FIXED[p]
    last = p.strip("/").split("/")[-1]
    return last.replace("-", " ").replace("_", " ").strip().title() or None


def _seen(e: dict) -> datetime:
    return e.get("last_seen") or e["ts"]


async def last_views(db, ids: List[str], now: datetime) -> Dict[str, dict]:
    """{lead id: its latest view by a person} for the given leads, in one read."""
    if not ids:
        return {}
    flt = {"contact_id": {"$in": list(ids)}, "type": {"$in": VIEW_TYPES}, "ts": {"$gte": now - LOOKBACK},
           "robot": {"$ne": True}, "staff": {"$ne": True}}
    found = await db.get_collection("events").find(flt, {"contact_id": 1, "ts": 1, "last_seen": 1, "path": 1}) \
        .sort("ts", -1).limit(MAX_EVENTS).to_list(MAX_EVENTS)
    out: Dict[str, dict] = {}
    for e in found:
        if e.get("robot") or e.get("staff"):
            continue
        best = out.get(e["contact_id"])
        if best is None or _seen(e) > _seen(best):
            out[e["contact_id"]] = e
    return out


# what a visitor did besides reading (live.ACTIONS, which cannot be imported here)
TAPS = ("whatsapp_click", "call_click", "share", "inquiry", "satellite_open", "streetview_open", "site_visit_tap", "chat_open")
MAX_OF_LEAD = 300


async def of_lead(db, contact_id: str, now: datetime) -> List[dict]:
    """What one lead did on the site, newest first: [{type, path, at, read_s}] for their page views and taps. Only browsers
    joined to the lead count, never robots or Studio's own."""
    if not contact_id:
        return []
    flt = {"contact_id": contact_id, "type": {"$in": [*VIEW_TYPES, *TAPS]}, "ts": {"$gte": now - LOOKBACK},
           "robot": {"$ne": True}, "staff": {"$ne": True}}
    found = await db.get_collection("events").find(flt, {"type": 1, "path": 1, "ts": 1, "last_seen": 1, "read_s": 1}) \
        .sort("ts", -1).limit(MAX_OF_LEAD).to_list(MAX_OF_LEAD)
    return [{"type": e["type"], "path": (e.get("path") or "/").split("?")[0].split("#")[0] or "/", "at": _seen(e),
             "read_s": e.get("read_s") or 0} for e in found]


def activity(convs: List[dict], view: Optional[dict], now: datetime) -> Optional[dict]:
    """What the buyer last did, or None when Avasetu never saw them write or read anything."""
    h = contactmod.heard(convs) or {}
    wrote, wrote_on = h.get("at"), h.get("channel")
    viewed = _seen(view) if view else None
    if not wrote and not viewed:
        return None
    return {"wrote_at": wrote, "wrote_on": wrote_on, "viewed_at": viewed, "page": page_name((view or {}).get("path")),
            "active_now": bool(viewed and now - viewed <= ACTIVE_WINDOW)}
