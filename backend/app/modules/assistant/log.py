"""The assistant's record (owned by this module): every call its key makes, the server operations it did, and the pages it put
on the owner's "Request indexing" list.

- assistant_actions: one row per act, with its arguments and the answer (both trimmed), and one row per read tool per hour
  with a count, so reads do not flood the log. Refused calls (401, 403, 429) are acts in the log too: a refusal is a sign the
  instructions and the allowlist disagree.
- assistant_ops: restarts and other server operations the assistant ran with the owner's gcloud, so the restart guards (one a
  service an hour, three a day) hold whichever device asks.
- assistant_index_asks: pages to ask Google for by hand in Search Console, at most ASK_PER_DAY a day.
"""
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, List, Optional

log = logging.getLogger(__name__)

ACTIONS = "assistant_actions"
OPS = "assistant_ops"
ASKS = "assistant_index_asks"
TRIM = 2000
ASK_PER_DAY = 10
RESTARTS_PER_HOUR = 1   # per service
RESTARTS_PER_DAY = 3    # in all
IST = timezone(timedelta(hours=5, minutes=30))


def trim(value: Any, n: int = TRIM) -> Optional[str]:
    if value is None:
        return None
    text = value if isinstance(value, str) else json.dumps(value, default=str, ensure_ascii=False)
    return text if len(text) <= n else text[:n] + "..."


def _day_start(now: datetime) -> datetime:
    """Midnight IST, the owner's day."""
    local = now.astimezone(IST)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


async def record(db, *, key: str, action: str, tier: str, method: str, path: str, status: int, now: datetime,
                 args: Optional[str] = None, answer: Optional[str] = None) -> None:
    coll = db.get_collection(ACTIONS)
    if tier == "read" and status < 400:
        hour = now.replace(minute=0, second=0, microsecond=0)
        await coll.update_one({"_id": f"{key}:{action}:{hour.isoformat()}"},
                              {"$set": {"key": key, "action": action, "tier": "read", "at": hour, "last_at": now,
                                        "path": path, "status": status},
                               "$inc": {"count": 1}}, upsert=True)
        return
    await coll.insert_one({"key": key, "action": action, "tier": tier, "method": method, "path": path, "status": status,
                           "at": now, "args": trim(args), "answer": trim(answer), "count": 1})


async def acts_today(db, key: str, now: datetime, actions: Optional[Iterable[str]] = None,
                     besides: Optional[Iterable[str]] = None) -> int:
    """Acts a key made today (IST), refusals and reads never counted. `actions`: only these; `besides`: all but these."""
    flt: dict = {"key": key, "tier": "act", "status": {"$lt": 400}, "at": {"$gte": _day_start(now)}}
    if actions is not None:
        flt["action"] = {"$in": sorted(actions)}
    elif besides is not None:
        flt["action"] = {"$nin": sorted(besides)}
    return await db.get_collection(ACTIONS).count_documents(flt)


async def recent(db, limit: int = 100, acts_only: bool = False, action: Optional[str] = None) -> List[dict]:
    flt: dict = {}
    if acts_only:
        flt["tier"] = "act"
    if action:
        flt["action"] = action
    rows = await db.get_collection(ACTIONS).find(flt).sort("at", -1).limit(max(1, min(limit, 500))).to_list(500)
    return [{**{k: v for k, v in r.items() if k != "_id"}, "id": str(r["_id"])} for r in rows]


async def summary(db, now: datetime) -> dict:
    """For Health and the morning line: the last call, acts today, refusals today."""
    coll = db.get_collection(ACTIONS)
    since = _day_start(now)
    last = await coll.find_one({}, sort=[("at", -1)])
    return {"last_at": (last or {}).get("last_at") or (last or {}).get("at"),
            "acts_today": await coll.count_documents({"tier": "act", "status": {"$lt": 400}, "at": {"$gte": since}}),
            "refused_today": await coll.count_documents({"status": {"$gte": 400}, "at": {"$gte": since}})}


# ---- server operations (restarts) ------------------------------------------------------------------------------------------------

class OpRefused(Exception):
    pass


async def ops_since(db, since: datetime) -> List[dict]:
    rows = await db.get_collection(OPS).find({"at": {"$gte": since}}).sort("at", -1).to_list(200)
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


async def restart_allowed(db, service: str, now: datetime) -> Optional[str]:
    """None when a restart of `service` is inside the guards now, else why not."""
    done = [r for r in await ops_since(db, now - timedelta(days=1)) if r.get("op") in ("restart", "cleanup") and r.get("phase") == "done"]
    if any(r.get("service") == service and r["at"] >= now - timedelta(hours=1) for r in done):
        return f"{service} was restarted or cleaned less than an hour ago"
    if len([r for r in done if r["at"] >= _day_start(now)]) >= RESTARTS_PER_DAY:
        return f"already {RESTARTS_PER_DAY} restarts today"
    return None


async def record_op(db, key: str, body: dict, now: datetime) -> dict:
    """A restart or a disk cleanup is recorded twice: phase `check` before (refused here when outside the guards) and `done` after, with the load
    before and after."""
    op, phase, service = str(body.get("op") or ""), str(body.get("phase") or ""), str(body.get("service") or "")
    # a cleanup (safe_cleanup: unused images and old system logs) counts against the same limits as a restart, as service "disk"
    if op not in ("restart", "cleanup") or phase not in ("check", "done", "failed") or not service or (op == "cleanup" and service != "disk"):
        raise OpRefused("op is restart (a service) or cleanup (service disk), phase is check, done or failed")
    if phase == "check":
        why = await restart_allowed(db, service, now)
        if why:
            raise OpRefused(why)
    row = {"op": op, "phase": phase, "service": service, "key": key, "at": now, "reason": trim(body.get("reason"), 500),
           "before": trim(body.get("before"), 1500), "after": trim(body.get("after"), 1500)}
    await db.get_collection(OPS).insert_one(dict(row))
    return row


# ---- the owner's "Request indexing" list -------------------------------------------------------------------------------------------

async def add_ask(db, key: str, url: str, reason: str, now: datetime) -> dict:
    coll = db.get_collection(ASKS)
    if await coll.find_one({"_id": url}):
        return {"url": url, "added": False, "why": "already on the list"}
    if await coll.count_documents({"at": {"$gte": _day_start(now)}}) >= ASK_PER_DAY:
        return {"url": url, "added": False, "why": f"the list takes {ASK_PER_DAY} pages a day"}
    await coll.insert_one({"_id": url, "url": url, "reason": trim(reason, 300), "key": key, "at": now, "done": False})
    return {"url": url, "added": True}


async def asks(db, limit: int = 50) -> List[dict]:
    rows = await db.get_collection(ASKS).find({}).sort("at", -1).limit(limit).to_list(limit)
    return [{k: v for k, v in r.items() if k != "_id"} for r in rows]


async def ask_done(db, url: str, now: datetime) -> dict:
    """The owner sent "Request indexing" for this page in Search Console: ticked off the list."""
    coll = db.get_collection(ASKS)
    if not await coll.find_one({"_id": url}):
        return {"url": url, "done": False, "why": "not on the list"}
    await coll.update_one({"_id": url}, {"$set": {"done": True, "done_at": now}})
    return {"url": url, "done": True}
