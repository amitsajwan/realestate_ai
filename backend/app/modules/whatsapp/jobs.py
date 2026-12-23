"""Durable intake queue for WhatsApp, Messenger and Instagram webhook payloads, and the loop that answers them.

A message is not answered as it comes: it is put with what the buyer wrote just before (turns.py) and the reply is worked on once they
have been quiet for the wait (30 seconds). STOP and reactions are handled at once."""
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta
from typing import Callable, Optional

from pymongo.errors import DuplicateKeyError

from app.core.database import get_database
from app.platform.heartbeats import heartbeat

from . import turns

COLLECTION = "conversation_webhook_jobs"
POLL_SECONDS = 1.0
HEARTBEAT_INTERVAL_S = 30.0
STALE_AFTER = timedelta(minutes=10)
MAX_ATTEMPTS = 3

log = logging.getLogger(__name__)


def payload_id(channel: str, payload: dict) -> str:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(f"{channel}\n{body}".encode()).hexdigest()


async def enqueue(db, channel: str, payload: dict, now: Callable[[], datetime] = datetime.utcnow) -> bool:
    doc = {
        "_id": payload_id(channel, payload),
        "channel": channel,
        "payload": payload,
        "status": "queued",
        "attempts": 0,
        "created_at": now(),
    }
    try:
        await db.get_collection(COLLECTION).insert_one(doc)
        return True
    except DuplicateKeyError:
        return False


def message_count(channel: str, payload: dict) -> int:
    if channel == "whatsapp":
        return sum(
            len(((change or {}).get("value") or {}).get("messages") or [])
            for entry in payload.get("entry") or []
            for change in (entry or {}).get("changes") or []
            if (change or {}).get("field") == "messages"
        )
    return sum(
        1
        for entry in payload.get("entry") or []
        for event in (entry or {}).get("messaging") or []
        if (event or {}).get("message") or (event or {}).get("postback")
    )


def _whatsapp_service(factory=None):
    from . import config, router

    return (factory or router.build_service)(config.load())


def _dm_service(factory=None):
    from . import dm_config, dm_router

    return (factory or dm_router.build_service)(dm_config.load())


async def _take_in(service, channel: str, args: tuple, now: datetime) -> None:
    """One buyer message (`args`: what the service's claim and handle take): put with its turn, or handled now when it cannot wait."""
    if not service.cfg.reply_wait_s or service.at_once(*args):
        if await service.claim(*args):
            await service.handle(*args)
        return
    if not await service.unanswered(*args):   # Meta sent it again after we answered, our own account, or no id
        return
    mid, key, at, payload = service.for_turn(*args)
    # parked before it is stored: a stop between the two leaves a message this job, run again, still sees as unanswered
    await turns.park(service.db, channel, key, mid, payload, at or now, service.cfg.reply_wait_s, now)
    await service.claim(*args)


async def _process_whatsapp(payload: dict, factory, now: datetime) -> None:
    service = _whatsapp_service(factory)
    for entry in payload.get("entry") or []:
        for change in (entry or {}).get("changes") or []:
            if (change or {}).get("field") != "messages":
                continue
            value = change.get("value") or {}
            for status in value.get("statuses") or []:
                await service.status_update(status)
            for message in value.get("messages") or []:
                await _take_in(service, "whatsapp", (message, value), now)


async def _process_dm(payload: dict, factory, now: datetime) -> None:
    from .dms import parse, platform_of

    platform = platform_of(payload.get("object"))
    if not platform:
        return
    service = _dm_service(factory)
    for entry in payload.get("entry") or []:
        for event in (entry or {}).get("messaging") or []:
            message = parse(event or {})
            if message["kind"] == "echo":
                await service.echo(platform, message)
            elif message["kind"] == "referral":
                await service.remember_referral(platform, message)
            else:
                await _take_in(service, "dm", (platform, message), now)


async def process_payload(channel: str, payload: dict, whatsapp_factory=None, dm_factory=None, now: Optional[datetime] = None) -> None:
    now = now or datetime.utcnow()
    if channel == "whatsapp":
        await _process_whatsapp(payload, whatsapp_factory, now)
    elif channel == "dm":
        await _process_dm(payload, dm_factory, now)
    else:
        raise ValueError(f"unknown webhook channel: {channel}")


async def answer_due(db, whatsapp_factory=None, dm_factory=None, now: Callable[[], datetime] = datetime.utcnow) -> bool:
    """Answer the one chat that has been quiet long enough and waited longest. False when nobody is due."""
    doc = await turns.take_due(db, now())
    if doc is None:
        return False
    try:
        service = _whatsapp_service(whatsapp_factory) if doc["channel"] == "whatsapp" else _dm_service(dm_factory)
        await service.handle_turn(doc["items"])
    except asyncio.CancelledError:   # a deploy: the next worker answers it at once, not after STALE_AFTER
        await turns.put_back(db, doc, now(), "the worker stopped")
        raise
    except Exception as exc:
        await turns.put_back(db, doc, now(), f"{type(exc).__name__}: {exc}")
        log.exception("conversation turn failed")
        return True
    await turns.answered(db, doc)
    return True


async def requeue_stale(db, now: datetime) -> None:
    await db.get_collection(COLLECTION).update_many(
        {"status": "processing", "started_at": {"$lt": now - STALE_AFTER}},
        {"$set": {"status": "queued"}},
    )


async def run_once(db, whatsapp_factory=None, dm_factory=None,
                   now: Callable[[], datetime] = datetime.utcnow) -> bool:
    jobs = db.get_collection(COLLECTION)
    current = now()
    await requeue_stale(db, current)
    doc = await jobs.find_one({"status": "queued"}, sort=[("created_at", 1)])
    if not doc:   # every message in is put with its turn first, so a turn is answered with all that was written
        return await answer_due(db, whatsapp_factory, dm_factory, now)
    claimed = await jobs.update_one(
        {"_id": doc["_id"], "status": "queued"},
        {"$set": {"status": "processing", "started_at": current}, "$inc": {"attempts": 1}},
    )
    if not claimed.modified_count:
        return True
    try:
        await process_payload(doc["channel"], doc["payload"], whatsapp_factory, dm_factory, now())
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        attempts = int(doc.get("attempts") or 0) + 1
        status = "failed" if attempts >= MAX_ATTEMPTS else "queued"
        await jobs.update_one(
            {"_id": doc["_id"], "status": "processing"},
            {"$set": {"status": status, "finished_at": now(), "error": f"{type(exc).__name__}: {exc}"[:300]}},
        )
        log.exception("conversation webhook job failed")
        return True
    await jobs.update_one(
        {"_id": doc["_id"], "status": "processing"},
        {"$set": {"status": "done", "finished_at": now()}},
    )
    return True


async def loop() -> None:
    log.info("conversation webhook queue: loop started")
    while True:
        try:
            async with heartbeat("inbound_messages", get_database, every_s=HEARTBEAT_INTERVAL_S):
                worked = await run_once(get_database())
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("conversation webhook queue cycle failed")
            worked = False
        if not worked:
            await asyncio.sleep(POLL_SECONDS)
