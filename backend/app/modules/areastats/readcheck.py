"""Whether a project's stored words (Avasetu's read, the points, the search line) still agree with the page they are printed on.

The read is written once from a fact sheet and kept until the sheet changes, while the figures round it are worked out on every
view. So it could say one registration's "466 of 648 homes" over a tile with the whole project's 672 of 1,076, set a Kharadi page
beside "similar Wagholi projects", or call sales "slower than nearby" above a comparison that puts the project level with the
middle one (the page review, 2026-12-22). A read that disagrees is left out until the writer has a new one; it is never edited.
"""
import re
from typing import Iterable, Optional, Tuple

from app.core.areas import BY_KEY

_COUNT = re.compile(r"(\d[\d,]*) of (?:its |the |all )?(\d[\d,]*) (?:homes|units|flats)\b", re.I)
_SHARE = re.compile(r"(?<!about )(?<!around )\b(\d{1,3})% (?:of (?:its |the )?(?:homes|units|flats) (?:are |were )?)?booked\b", re.I)
_SLOW = re.compile(r"\bslow(?:er|ly)?\b", re.I)
_FAST = re.compile(r"\b(?:fast(?:er)?|quick(?:er|ly)?)\b", re.I)


def _int(text: str) -> int:
    return int(text.replace(",", ""))


def _other_area(text: str, places: Iterable[Optional[str]]) -> bool:
    """The read compares with another area's projects. "Kharadi" on an Upper Kharadi page is the same neighbourhood, so a name
    inside the page's own name, or holding it, is not another area."""
    own = [p.lower() for p in places if p]
    if not own:
        return False
    for area in BY_KEY.values():
        name = area.name.lower()
        if any(name in p or p in name for p in own):
            continue
        if re.search(rf"\b{re.escape(name)}\s+projects\b", text, re.I):
            return True
    return False


def _against_pace(text: str, pace: Optional[dict]) -> bool:
    """The read's word on speed is the opposite of the page's own "Selling pace" row (areastats.stars.row), when that row compares."""
    if not pace or pace.get("stars") is None:
        return False
    better, same = pace.get("better_than") or 0, pace.get("same_as") or 0
    worse = (pace.get("peers") or 0) - better - same
    return bool(_SLOW.search(text) and better + same >= worse or _FAST.search(text) and better <= worse)


def agrees(text: str, *, counts: Iterable[Tuple[Optional[int], Optional[int]]], places: Iterable[Optional[str]], pace: Optional[dict]) -> bool:
    """`counts`: the (booked, of) pairs the page shows for the whole project; with none, a read may state none."""
    shown = {(b, t) for b, t in counts if b is not None and t}
    if any((_int(a), _int(b)) not in shown for a, b in _COUNT.findall(text)):
        return False
    shares = {round(100 * b / t) for b, t in shown}
    if any(int(x) not in shares for x in _SHARE.findall(text)):
        return False
    return not _other_area(text, places) and not _against_pace(text, pace)


_HOMES = re.compile(r"(?:\b(?:includes?|has|have|with|total of)\s+(?:about\s+)?(\d[\d,]*)\s+(?:homes|flats|units)\b"
                    r"|(?<!of )(?<!\d)(\d[\d,]*)\s+(?:homes|flats|units)\s+(?:across|in|on)\s+\d"
                    r"|\d of (?:its |the |all )?(\d[\d,]*)\s+(?:homes|flats|units)\s+(?:are |were )?booked\b"
                    r"|\bof (?:its |the |all )?(\d[\d,]*)\s+(?:homes|flats|units)\s+in (?:this|the) project\b)", re.I)


def another_home_count(text: Optional[str], totals: Iterable[Optional[int]]) -> bool:
    """Stored words that give the project a number of homes no registration of the page has: Palm Drive's point said "200 homes
    across 2 buildings" beside a record, a tile and a land sheet of 106. False when the page holds no count to compare with."""
    known = {t for t in totals if t}
    return bool(known) and any(_int(next(filter(None, found))) not in known for found in _HOMES.findall(text or ""))
