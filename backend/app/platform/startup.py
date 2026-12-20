"""The pause a heavy background loop takes before its first cycle after the process starts.

A restart used to start every cache-building loop at once (the page rebuild's warm-up of every kept page, the chat's knowledge
index, the photo backfill) on a machine that was also getting its traffic back; avasetu.in did not load after the restart of
2026-12-20. These loops now wait `DELAY_S` after boot, then run as before, so the site's own requests come first. Only the first
cycle waits: the loop's usual interval is untouched. Tests patch `DELAY_S`.
"""
import asyncio
import logging

log = logging.getLogger(__name__)

DELAY_S = 15 * 60


async def after_boot(name: str) -> None:
    """Sleep out the boot pause for loop `name`. Cancellation passes through, so a stopping worker is not held up."""
    log.info("%s: first cycle in %d minutes (boot pause)", name, DELAY_S // 60)
    await asyncio.sleep(DELAY_S)
