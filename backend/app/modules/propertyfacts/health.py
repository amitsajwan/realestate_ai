"""The daily listing pick and the brochure items waiting for a person, on Studio's Health."""
from pathlib import Path
from typing import Dict, List

from app.platform.components import OK, TODO, WARN, Component, Round, row

from .brochure import Brochures

COMPONENTS = (
    Component("listing_daily", "Daily listing pick", "content", loops=("listing_daily",)),
    Component("brochure_checks", "Brochure checks", "facts", level=TODO),
)


def brochure_row(items: int, brochures: int, ticked: int = 0, dropped: int = 0) -> Dict:
    """A plan or a figure read from a brochure reaches its page only after a tick, so what waits is work nobody else will do.
    What the automatic check (brochure_autocheck) decided in the last day is said too, so a person knows to spot check it."""
    auto = f"; the automatic check ticked {ticked} and kept off {dropped} in the last day" if ticked or dropped else ""
    if not items:
        return row("brochure_checks", "Brochure checks", OK, f"Nothing from a brochure waits for a tick{auto}",
                   "Ask your assistant for the automatic check's decisions to spot check" if auto else "")
    return row("brochure_checks", "Brochure checks", WARN,
               f"{items} plans and facts from {brochures} brochures wait for a tick, so their pages do not show them{auto}",
               "Check them in Studio, or ask your assistant")


async def rows(r: Round) -> List[Dict]:
    kits = Brochures(r.db, Path("uploads"))
    return [brochure_row(*await kits.waiting_count(), *await kits.auto_counts())]
