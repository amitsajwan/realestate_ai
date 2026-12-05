"""Similar projects with homes left, for the page of a project that is nearly sold out (docs/plan/project-page-leads.md, change 1).

Buyers who search a sold-out project's name want a home in that area, not that project: VJ IndiLife Wakad, 470 of 475 booked,
was our most-searched project page (1,290 impressions in 28 days, 2026-12-05) and its main button still offered its price sheet.
Its page now leads with three projects nearby that still sell, picked here from cards the page already builds.

Pure functions over card rows: project_page (pages.py) builds the rows from the shared load and calls `pick`.
"""
from typing import Iterable, List, Optional, Set

from app.core import pune_places

NEARLY_SOLD = 0.9   # this share of homes booked shows the block (same line as pages.NEARLY_SOLD)
CARDS = 3
PRICE_BAND = 0.3    # a price within this share of the page's own counts as "a similar price"
NEAR_PLACES = 3     # neighbouring places read when the project's own area has fewer than CARDS


def share(units_total: Optional[int], units_booked: Optional[int]) -> Optional[float]:
    """Homes booked as a share of the homes counted; None when either count is missing."""
    if not units_total or units_booked is None:
        return None
    return min(1.0, units_booked / units_total)


def shows(units_total: Optional[int], units_booked: Optional[int], sold_out: bool = False) -> bool:
    """The block shows when every home is booked or at least NEARLY_SOLD of them are."""
    s = share(units_total, units_booked)
    return sold_out or (s is not None and s >= NEARLY_SOLD)


def _sizes(bhk: Optional[str]) -> Set[str]:
    """{"2", "3"} from "2, 3 BHK" (pagefacts.sizes_label), "RK" for a 1 RK."""
    if not bhk:
        return set()
    return {"RK" if x.strip() == "1 RK" else x.strip() for x in bhk.replace(" BHK", "").split(",") if x.strip()}


def _months(day: Optional[str]) -> Optional[int]:
    return int(day[:4]) * 12 + int(day[5:7]) if day and len(day) >= 7 else None


def pick(me: dict, cards: Iterable[dict], n: int = CARDS) -> List[dict]:
    """Up to n cards, best first. A card must not be NEARLY_SOLD; among the rest the order is: the page's own area before a
    neighbouring one (`near`), the same flat sizes, a price within PRICE_BAND of the page's own, then the possession date nearest
    the page's. A card whose bookings are not reported can still be picked: it is not known to be sold."""
    mine, low, when = _sizes(me.get("bhk")), me.get("price_cmp"), _months(me.get("completion_now"))

    def key(c: dict):
        sizes = _sizes(c.get("bhk"))
        same = bool(mine and sizes and mine & sizes)
        near_price = bool(low and c.get("price_cmp") and abs(c["price_cmp"] - low) <= PRICE_BAND * low)
        theirs = _months(c.get("completion_now"))
        gap = abs(theirs - when) if theirs is not None and when is not None else 10_000
        return (bool(c.get("near")), not same, not near_price, gap, c.get("name") or "")

    open_ = [c for c in cards if (share(c.get("units_total"), c.get("units_booked")) or 0.0) < NEARLY_SOLD and not c.get("sold_out")]
    return sorted(open_, key=key)[:n]


def near_places(key: Optional[str], n: int = NEAR_PLACES) -> List[str]:
    """The keys of up to n Pune places next to this one in its zone's list (the list keeps neighbours together), nearest first."""
    place = pune_places.BY_KEY.get(key or "")
    if place is None:
        return []
    order = {p.key: i for i, p in enumerate(pune_places.PLACES)}
    same_zone = [p for p in pune_places.PLACES if p.zone == place.zone and p is not place]
    return [p.key for p in sorted(same_zone, key=lambda p: abs(order[p.key] - order[place.key]))[:n]]
