"""How it compares: a project set beside the other projects in its area, one measure at a time (owner, 2026-12-16).

The rule is fixed and the same for every project, the ones we sell included. The project and its peers are sorted on the
measure and split into five equal groups: the top fifth gets five stars, the bottom fifth one. Projects tied on the figure share
the better place. With fewer than COMPARE_MIN peers that have the figure there are no stars, only the figure: never 0 stars.
There is no overall star, and nothing for price, build quality, legal title or water: we hold no record of those we can check.

Pure: the measures are worked out in pages (where months_later, booked and project_scope live); this module only places them.
The text a page says beside the stars carries the meaning (better_than, same_as), so nothing here is a rating or a review.
"""
from typing import Dict, List, Optional

from app.core import definitions

# key -> (label, rule, better)
RULES: Dict[str, tuple] = {
    "open_space": ("Open space a home", "open_space_per_home", "higher"),
    "room": ("Homes an acre", "homes_per_acre", "lower"),
    "date_kept": ("Possession date kept", "months_moved", "lower"),
    "selling_pace": ("Selling pace", "booked_share_per_year", "higher"),
    "builder_record": ("Builder's record", "builder_kept_share", "higher"),
}
ORDER = ("open_space", "room", "date_kept", "selling_pace", "builder_record")


def stars_for(mine: float, peers: List[float], higher_better: bool) -> Optional[int]:
    """1 to 5 by the project's fifth among itself and its peers; ties take the better place. None with fewer than COMPARE_MIN
    peers. stars = ceil(5 * at_least / n), where at_least counts the projects (itself included) no better than it."""
    if len(peers) < definitions.COMPARE_MIN:
        return None
    sign = 1 if higher_better else -1
    me = sign * mine
    pool = [sign * x for x in peers] + [me]
    at_least = sum(1 for x in pool if x <= me)
    return -(-5 * at_least // len(pool))


def row(key: str, mine: Optional[float], peers: List[float], value_text: Optional[str], reason: Optional[str] = None,
        area_median_text: Optional[str] = None, figure_text: Optional[str] = None) -> dict:
    """One CompareStar (frontend/lib/site/register.ts). `mine` None: no figure, `reason` says why. `peers`: the other projects'
    figures (this one left out), already rounded to what the page shows, so a tie on the page is a tie here."""
    label, rule, better = RULES[key]
    higher = better == "higher"
    # a figure that is not compared (too new, too few of the builder's projects) is still said, with no stars: the figure always
    # shows, the stars only when the comparison is fair
    out = {"key": key, "label": label, "stars": None, "value": mine,
           "value_text": value_text if mine is not None else figure_text,
           "rule": rule, "better": better, "peers": len(peers), "better_than": 0, "same_as": 0, "area_median_text": None,
           "reason": reason if mine is None else None}
    if mine is None:
        return out
    out["better_than"] = sum(1 for x in peers if (x < mine if higher else x > mine))
    out["same_as"] = sum(1 for x in peers if x == mine)
    out["stars"] = stars_for(mine, peers, higher)
    if out["stars"] is None:
        out["reason"] = "few_projects"
    else:
        out["area_median_text"] = area_median_text
    return out


def block(place: str, field: str, area_key: str, scope: Optional[dict], regno: Optional[str], read_on: str,
          rows: List[dict]) -> dict:
    """CompareStars: the five rows in ORDER with what they were compared among."""
    by_key = {r["key"]: r for r in rows}
    return {"place": place, "field": field, "area_key": area_key, "scope": "project" if scope else "registration",
            "regno": None if scope else regno, "min_peers": definitions.COMPARE_MIN, "read_on": read_on,
            "rows": [by_key[k] for k in ORDER if k in by_key]}
