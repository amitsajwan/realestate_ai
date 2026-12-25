"""The daily listing pick and the brochure items waiting for a person, on Studio's Health."""
from pathlib import Path
from typing import Dict, List

from app.platform.components import OK, TODO, WARN, Component, Round, row

from .brochure import Brochures

COMPONENTS = (
    Component("listing_daily", "Daily listing pick", "content", loops=("listing_daily",)),
    Component("brochure_checks", "Brochure checks", "facts", level=TODO),
)


def brochure_row(items: int, brochures: int) -> Dict:
    """A plan or a figure read from a brochure reaches its page only after a tick, so what waits is work nobody else will do."""
    if not items:
        return row("brochure_checks", "Brochure checks", OK, "Nothing from a brochure waits for a tick")
    return row("brochure_checks", "Brochure checks", WARN,
               f"{items} plans and facts from {brochures} brochures wait for a tick, so their pages do not show them",
               "Check them in Studio, or ask your assistant")


async def rows(r: Round) -> List[Dict]:
    return [brochure_row(*await Brochures(r.db, Path("uploads")).waiting_count())]
