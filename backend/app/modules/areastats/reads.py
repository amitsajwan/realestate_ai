"""The MahaRERA reading desk's daily list (docs/plan/maharera-photo-upkeep-2026-12-19.md, 1.3).

A person passes each MahaRERA captcha in their own browser; everything else is here: which registrations to read today and why, who
has taken which, what came of each, and when to stop asking about one. `landsheet.worklist` still decides what is worth reading;
this module only turns its answer into a fixed-size day, so the work is the same however long the list is.

Owns the collection `maharera_reads` (one document per registration while it is queued or recently done; _id = the registration
number; only this module writes it):
  why, project, place, url   what the list said, for the person at the browser
  day, queued_at, rank       the day it was queued, and its place in the list's own order
  claimed_by, claimed_at     who took it (a claim lapses after CLAIM_HOURS, so a closed tab does not hold a registration)
  result                     None (waiting), "saved", "refused", "skipped" or "stopped" (MAX_TRIES refusals in a row: a person looks)
  reason, tries, done_at     why it was refused or skipped; refusals in a row; when it was last settled

The list fills itself when someone asks for it (`today`), once a day's budget at a time: nothing here runs in the background and
nothing here opens a MahaRERA page. Off until MAHARERA_DESK=on.
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from . import config, landsheet

log = logging.getLogger(__name__)

COLLECTION = "maharera_reads"
MAX_TRIES = 3              # refusals in a row before a registration is left for a person to look at
CLAIM_HOURS = 2            # a claimed registration nobody saved goes back to the list after this
ASK_AT_A_TIME = 200        # the most one `worklist` call is asked for while filling


def _day(now: datetime) -> str:
    return now.date().isoformat()


async def _open(db) -> List[dict]:
    return [d async for d in db.get_collection(COLLECTION).find({"result": None})]


async def fill(db, now: datetime) -> int:
    """Top today's list up to the daily budget with what `worklist` says is next; returns how many were added. Registrations still
    waiting from an earlier day count towards the budget, so the list never grows past a day's reads. Does nothing with the desk off."""
    cfg = config.load()
    if not cfg.desk:
        return 0
    col = db.get_collection(COLLECTION)
    today = _day(now)
    waiting = await _open(db)
    done_today = await col.count_documents({"day": today, "result": {"$ne": None}})
    budget = cfg.reads_per_day - len(waiting) - done_today
    if budget <= 0:
        return 0
    held = {d["_id"] for d in waiting} | {d["_id"] async for d in col.find({"result": "stopped"})}
    held |= {d["_id"] async for d in col.find({"day": today})}   # one try a day: what was settled today waits for tomorrow
    listed = await landsheet.worklist(db, min(budget, ASK_AT_A_TIME), None, now, skip=held, cap=ASK_AT_A_TIME)
    added = 0
    for rank, item in enumerate(listed["next"][:budget]):
        old = await col.find_one({"_id": item["regno"]}) or {}
        await col.replace_one({"_id": item["regno"]}, {
            "_id": item["regno"], "why": item["why"], "project": item["project"], "place": item["place"], "url": item["url"],
            "day": today, "queued_at": now, "rank": rank, "claimed_by": None, "claimed_at": None, "result": None, "reason": None,
            "tries": old.get("tries", 0), "done_at": None}, upsert=True)
        added += 1
    log.info("maharera desk: %d queued for %s (%d waiting, %d settled today)", added, today, len(waiting), done_today)
    return added


async def claim(db, who: str, n: int, now: datetime) -> List[dict]:
    """Up to `n` waiting registrations for `who`, in the list's order, not held by someone else's live claim. Each is marked taken."""
    col = db.get_collection(COLLECTION)
    cutoff = now - timedelta(hours=CLAIM_HOURS)
    out: List[dict] = []
    for _ in range(max(0, min(int(n), 50))):
        got = await col.find_one_and_update(
            {"result": None, "$or": [{"claimed_at": None}, {"claimed_at": {"$lt": cutoff}}]},
            {"$set": {"claimed_by": who, "claimed_at": now}}, sort=[("day", 1), ("rank", 1)], return_document=True)
        if got is None:
            break
        out.append({k: got.get(k) for k in ("_id", "why", "project", "place", "url", "tries")} | {"regno": got["_id"]})
    return out


async def save_through(db, regno: str, text: str, by: str, now: datetime) -> dict:
    """`landsheet.save`, and the desk's record of how it went: saved, or refused with the reason (then SheetError is raised again).
    A registration that is not on the list is saved all the same: a person may read any page."""
    col = db.get_collection(COLLECTION)
    regno = (regno or "").strip().upper()
    try:
        sheet = await landsheet.save(db, regno, text, by, now)
    except landsheet.SheetError as e:
        doc = await col.find_one({"_id": regno})
        if doc is not None:
            tries = (doc.get("tries") or 0) + 1
            await col.update_one({"_id": regno}, {"$set": {"result": "stopped" if tries >= MAX_TRIES else "refused", "reason": str(e),
                                                           "tries": tries, "done_at": now, "claimed_at": None}})
        raise
    await col.update_one({"_id": regno}, {"$set": {"result": "saved", "reason": None, "tries": 0, "done_at": now, "claimed_at": None}})
    return sheet


async def skip(db, regno: str, reason: str, now: datetime) -> bool:
    """A tab whose land details did not show: settled for today (not a refusal), and it comes back on tomorrow's list."""
    res = await db.get_collection(COLLECTION).update_one(
        {"_id": (regno or "").strip().upper(), "result": None},
        {"$set": {"result": "skipped", "reason": reason or "land details did not load", "done_at": now, "claimed_at": None}})
    return bool(getattr(res, "matched_count", 1))


async def release(db, regno: str) -> None:
    """Put a registration a person gave up on (a stopped one they looked at) back on the list: its refusals start again."""
    await db.get_collection(COLLECTION).update_one({"_id": (regno or "").strip().upper()},
                                                   {"$set": {"result": None, "tries": 0, "reason": None, "claimed_at": None}})


async def today(db, now: datetime) -> dict:
    """The day's list as the desk shows it: counts and every item. Fills the list first (no-op with the desk off)."""
    cfg = config.load()
    await fill(db, now)
    col = db.get_collection(COLLECTION)
    day = _day(now)
    items = [d async for d in col.find({"$or": [{"day": day}, {"result": None}, {"result": "stopped"}]})]
    items.sort(key=lambda d: (d.get("day") or "", d.get("rank") or 0))
    count: Dict[str, int] = {}
    for d in items:
        key = d.get("result") or "waiting"
        count[key] = count.get(key, 0) + 1
    return {"desk": cfg.desk, "day": day, "budget": cfg.reads_per_day, "open_gap_s": cfg.open_gap_s,
            "waiting": count.get("waiting", 0), "saved": count.get("saved", 0), "refused": count.get("refused", 0),
            "skipped": count.get("skipped", 0), "stopped": count.get("stopped", 0),
            "items": [{"regno": d["_id"], **{k: d.get(k) for k in ("why", "project", "place", "url", "result", "reason", "tries",
                                                                  "claimed_by", "day")}} for d in items]}


async def summary(db, now: datetime) -> dict:
    """The numbers Studio's Health row reads: the day's progress, the last 3 days' saves and refusals (by the time each registration
    was last settled), what waits and for how long, and what is stopped."""
    cfg = config.load()
    col = db.get_collection(COLLECTION)
    since = now - timedelta(days=3)
    docs = [d async for d in col.find({})]

    def settled_since(d: dict, moment: datetime) -> bool:
        at = d.get("done_at")
        if not isinstance(at, datetime):
            return False
        return (at if at.tzinfo else at.replace(tzinfo=now.tzinfo)) >= moment

    waiting = [d for d in docs if d.get("result") is None]
    days = sorted(d["day"] for d in waiting if d.get("day"))
    oldest = (now.date() - datetime.fromisoformat(days[0]).date()).days if days else 0
    return {"on": cfg.desk, "budget": cfg.reads_per_day, "waiting": len(waiting), "oldest_waiting_days": oldest,
            "stopped": sum(1 for d in docs if d.get("result") == "stopped"),
            "saved_today": sum(1 for d in docs if d.get("result") == "saved" and settled_since(d, now.replace(hour=0, minute=0, second=0, microsecond=0))),
            "saved_3d": sum(1 for d in docs if d.get("result") == "saved" and settled_since(d, since)),
            "refused_3d": sum(1 for d in docs if d.get("result") in ("refused", "stopped") and settled_since(d, since))}
