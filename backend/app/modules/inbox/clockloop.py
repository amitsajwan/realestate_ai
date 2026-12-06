"""The lead_clock loop (conversations worker): every lead's response clock, once a minute (desk.Desk.sync), so a hot lead's 5-minute
reminder comes within a minute of its time. LEAD_CLOCK=off stops it; shadow (the default) only writes what it would have done."""
import asyncio
import logging
from datetime import datetime

from app.core.database import get_database
from app.modules.concierge import config as concierge_config
from app.modules.whatsapp.router import build_service
from app.platform.heartbeats import heartbeat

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


async def loop() -> None:
    while True:
        if enabled():
            try:
                async with heartbeat(NAME, get_database):
                    out = await cycle(get_database(), datetime.utcnow())
                    if any(out.values()):
                        log.info("lead clock: %s", out)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("lead clock: cycle failed")
        await asyncio.sleep(INTERVAL_S)
