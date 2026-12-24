"""The lead_clock loop (conversations worker): every lead's response clock, once a minute (desk.Desk.sync), so a hot lead's 5-minute
reminder comes within a minute of its time. LEAD_CLOCK=off stops it; shadow (the default) only writes what it would have done.

The same minute rings the follow-up reminders people set (reminders.py), whatever LEAD_CLOCK says: the loop always runs, and a
failure in one never stops the other. The heartbeat says failed when either did."""
import asyncio
import logging
from datetime import datetime
from typing import Any, Callable, List

from app.core.database import get_database
from app.modules.concierge import config as concierge_config
from app.modules.tracking.service import TrackingService
from app.modules.whatsapp.router import build_service
from app.platform.heartbeats import heartbeat

from . import reminders
from .config import load
from .desk import CLOCK_INTERVAL_S, Desk
from .followups import _owner
from .service import InboxService

log = logging.getLogger(__name__)

NAME = "lead_clock"
INTERVAL_S = CLOCK_INTERVAL_S


def enabled() -> bool:
    return load().running


def desk_for(db, now: datetime) -> Desk:
    owners = concierge_config.owner_ids()
    inbox = InboxService(db, build_service(db=db), now=lambda: now)
    return Desk(db, inbox, _owner() or (sorted(owners)[0] if owners else ""), owners, now=lambda: now)


async def cycle(db, now: datetime) -> dict:
    return await desk_for(db, now).sync()


async def one_pass(get_db: Callable[[], Any], now: datetime) -> List[str]:
    """The reminders, the leads that go to a sales person by area, then the clock when it is on. -> what failed, in words, for the heartbeat."""
    failed: List[str] = []
    try:
        out = await reminders.ring_due(get_db(), now)
        if any(out.values()):
            log.info("follow-up reminders: %s", out)
        if out["failed"]:
            failed.append(f"follow-up reminders: {out['failed']} not sent")
    except Exception as e:
        log.exception("follow-up reminders: pass failed")
        failed.append(f"follow-up reminders: {type(e).__name__}: {e}")
    try:   # before the clock, so it runs for the sales person and not for their agent
        n = await TrackingService(get_db(), now=lambda: now).assign_by_area()
        if n:
            log.info("leads given to sales people by area: %s", n)
    except Exception as e:
        log.exception("giving leads by area failed")
        failed.append(f"leads by area: {type(e).__name__}: {e}")
    if enabled():
        try:
            out = await cycle(get_db(), now)
            if any(out.values()):
                log.info("lead clock: %s", out)
        except Exception as e:
            log.exception("lead clock: cycle failed")
            failed.append(f"lead clock: {type(e).__name__}: {e}")
    return failed


async def loop() -> None:
    while True:
        async with heartbeat(NAME, get_database) as hb:
            failed = await one_pass(get_database, datetime.utcnow())
            if failed:
                hb.failed("; ".join(failed))
        await asyncio.sleep(INTERVAL_S)
