"""What a buyer is worth to us, for who is called first (owner, 2026-12-29: "below 20 lakh, we dont need to entertain much.. high
value clients needs preference").

The value is the price of the home they want: the budget they stated, else the middle of the price range of the project they asked
about. A buyer under LIGHT_BELOW by their OWN budget is `light`: never hot, no urgent alerts, below everyone else. A budget nobody
has told us never makes a lead light (137 of 157 leads had none that day), and neither does a cheap project: they may want another.

How serious they are is a separate question, still answered by scoring.py; the behaviour score tried beside it that day, and why it
does not run yet, is in docs/plan/buyer-priority.md.
"""
from typing import Optional

LAKH, CRORE = 100_000, 10_000_000
LIGHT_BELOW = 20 * LAKH
HIGH_FROM = CRORE


def _said(lead: dict) -> Optional[int]:
    req = lead.get("requirement") or {}
    v = req.get("budget_max_inr") or req.get("budget_min_inr")
    return int(v) if v else None


def is_light(lead: dict) -> bool:
    req, said = lead.get("requirement") or {}, _said(lead)
    # a monthly rent, or a floor with no ceiling ("above 15 lakh"), is not a small purchase budget
    return said is not None and bool(req.get("budget_max_inr")) and 500_000 <= said < LIGHT_BELOW


def value_of(lead: dict, price: Optional[dict] = None) -> Optional[int]:
    """`price`: the project's {low, high} (areastats.leadlinks.price_range)."""
    said = _said(lead)
    if said:
        return said
    return int((price["low"] + (price.get("high") or price["low"])) / 2) if price and price.get("low") else None


def rank(lead: dict, price: Optional[dict] = None) -> int:
    """0 high value, 1 everyone else (an unknown budget too), 2 light: what a list sorts by before its own order."""
    if is_light(lead):
        return 2
    return 0 if (value_of(lead, price) or 0) >= HIGH_FROM else 1
