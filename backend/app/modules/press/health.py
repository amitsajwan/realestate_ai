"""The press drafts' row on Studio's Health."""
from datetime import datetime
from typing import Dict, List, Optional

from app.platform import heartbeats
from app.platform.components import BAD, OK, WARN, Component, Round, row

from .config import load
from .runner import INTERVAL_S
from .store import Store

COMPONENTS = (
    Component("press", "Press drafts", "content", needs=("ai",), loops=("press",)),
)


def press_row(enabled: bool, made_this_month: bool, beat: Optional[dict], interval_s: Optional[float], now: datetime,
              month: str) -> Dict:
    """Admin -> Health: whether this month's press story and pitch drafts were made (docs/plan/visibility-base.md
    "one data report a month, pitched to press"). The owner still sends every pitch by hand."""
    if not enabled:
        return row("press", "Press drafts", WARN, "Off: PRESS_AGENT is not set", "Set PRESS_AGENT=true to turn it on")
    if made_this_month:
        return row("press", "Press drafts", OK, f"This month's drafts are made ({month})")
    if interval_s is not None and heartbeats.stale(beat, interval_s, now):
        return row("press", "Press drafts", BAD, "Stopped: the press loop has not run",
                    "Restart the newsroom worker, then read its log: docker logs gcp-newsroom-1 | grep pipeline=press")
    return row("press", "Press drafts", WARN, f"Not made yet this month ({month}); it runs in the month's first week")


async def rows(r: Round) -> List[Dict]:
    on, month = load().enabled, r.now.strftime("%Y-%m")
    story = await Store(r.db).story(month) if on else None
    return [press_row(on, story is not None, r.beats.get("press") if on else None, INTERVAL_S if on else None, r.now, month)]
