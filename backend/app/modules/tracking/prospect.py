"""What a buyer is worth to us, for who is called first (owner, 2026-12-29: "below 20 lakh, we dont need to entertain much.. high
value clients needs preference").

The value is the price of the home they want: the budget they stated, else the middle of the price range of the project they asked
about, for the size they want when it is known (a 2 BHK buyer is not worth the 8 crore of the project's 4 BHK). A buyer under LIGHT_BELOW by their OWN budget is `light`: never hot, no urgent alerts, below everyone else. A budget nobody
has told us never makes a lead light (137 of 157 leads had none that day), and neither does a cheap project: they may want another.

How serious they are is a separate question, still answered by scoring.py; the behaviour score tried beside it that day, and why it
does not run yet, is in docs/plan/buyer-priority.md.
"""
import re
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


def _size(label) -> Optional[float]:
    m = re.match(r"\s*(\d+(?:\.\d+)?)", str(label or ""))
    return float(m.group(1)) if m else None


def _for_size(price: dict, bhk) -> Optional[dict]:
    """The part of the project's prices that says what a home of this size costs; None when only bigger homes have a price."""
    rows = [(s, r) for r in price.get("rows") or [] if (s := _size(r.get("bhk")))]
    want = _size(bhk)
    if not want or not rows:
        return price
    same = [r for s, r in rows if s == want]
    if same:
        return {"low": min(r["low"] for r in same), "high": max(r.get("high") or r["low"] for r in same)}
    below = [r for s, r in rows if s < want]   # a bigger home costs at least what the biggest priced one does
    return max(below, key=lambda r: r["low"]) if below else None


def value_of(lead: dict, price: Optional[dict] = None) -> Optional[int]:
    """`price`: the project's {low, high, rows} (areastats.leadlinks.price_range)."""
    said = _said(lead)
    if said:
        return said
    price = _for_size(price, (lead.get("requirement") or {}).get("bhk")) if price else None
    return int((price["low"] + (price.get("high") or price["low"])) / 2) if price and price.get("low") else None


def rank(lead: dict, price: Optional[dict] = None) -> int:
    """0 high value, 1 everyone else (an unknown budget too), 2 light: what a list sorts by before its own order."""
    if is_light(lead):
        return 2
    return 0 if (value_of(lead, price) or 0) >= HIGH_FROM else 1
