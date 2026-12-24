"""A buyer is looking again: a warm or hot open lead who comes back to a project page after being away tells whoever works it, while
they are still reading (owner's team, 24 Dec 2026). At most once a day per buyer, silent at night, and never for a robot or our own
browsing. Studio already has many alerts, so a cold lead, or one still in the same visit, says nothing."""
import logging
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from app.core import paths

from . import numbers, scoring, seen
from .stages import is_closed

log = logging.getLogger(__name__)

KIND = "buyer_back"
AWAY = timedelta(hours=6)          # since their last view: less is the same look around
ONCE = timedelta(hours=24)
IST = timedelta(hours=5, minutes=30)
DAY_HOURS = range(9, 21)

Tell = Callable[..., Awaitable[object]]


def worth_telling(lead: dict, last_view: Optional[datetime], now: datetime) -> bool:
    told = lead.get("back_alerted_at")
    if is_closed(lead) or (told and now - told < ONCE):
        return False
    if now - max(t for t in (last_view, lead["created_at"]) if t) < AWAY:
        return False
    timeline = (lead.get("requirement") or {}).get("timeline")
    return scoring.temperature(scoring.score(lead.get("score_base", 0), lead["last_activity_at"], now, timeline)) != "cold"


async def check(db, lead: Optional[dict], path: Optional[str], now: datetime, tell: Optional[Tell]) -> bool:
    """Called before the view is stored, so `last_views` is their view before this one. -> whether someone was told."""
    if tell is None or not lead or not paths.project_slug((path or "").split("?")[0]):
        return False
    before = (await seen.last_views(db, [lead["_id"]], now)).get(lead["_id"])
    if not worth_telling(lead, before and (before.get("last_seen") or before["ts"]), now):
        return False
    # claimed first: two pages opened together tell once
    res = await db.get_collection("contacts").update_one(
        {"_id": lead["_id"], "back_alerted_at": lead.get("back_alerted_at")}, {"$set": {"back_alerted_at": now}})
    if not res.modified_count:
        return False
    who, text, ref = numbers.for_worker(lead, f"{lead.get('name') or 'A buyer'} is on the {seen.page_name(path)} page now. A good time to call.")
    if not who:
        return False
    await tell(db, who, KIND, text, {**ref, **({} if (now + IST).hour in DAY_HOURS else {"silent": True})}, now)
    return True
