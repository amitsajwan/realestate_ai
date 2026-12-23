"""The photo scout's row on Studio's Health."""
from typing import Dict, List

from app.platform.components import Component, Round, loop_row

from .config import load
from .runner import INTERVAL_S

COMPONENTS = (
    Component("photo_scout", "Photo scout", "facts", loops=("area_photo_scout",)),
)


async def rows(r: Round) -> List[Dict]:
    x = loop_row("photo_scout", "Photo scout", r.beats.get("area_photo_scout"), float(INTERVAL_S) if load().enabled else None, r.now,
                 "Set AREA_PHOTO_SCOUT=true in the server settings", "no new Commons photos are suggested for the area guides")
    return [x] if x else []
