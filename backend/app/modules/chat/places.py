"""The place in a buyer's answer to "which area?", and the areas to offer them (2026-12-05 review).

Answers were saved word for word as the buyer's area ("Kamshey Na Plots", "I Think This Is A Wrong Number Sorry", "Haa"), and the
finder then found nothing there. An answer is now read against Pune's places (app/core/pune_places: every place a MahaRERA project
is filed under, with their other spellings), allowing for the way people spell by ear: "Kamshey" is Kamshet, "Vagholi" Wagholi.
An answer that names no place is not kept: the question is asked again.

The quick replies for the area question are the area of the page or project they came from and its neighbours (the places listed
next to it in its zone), not always our three east Pune areas: a buyer from a Kamshet project page was offered Kharadi, Upper
Kharadi and Wagholi."""
import re
from difflib import SequenceMatcher
from typing import List, Optional

from app.core import areas as covered
from app.core import pune_places

OTHER = "Other"
ANYWHERE = re.compile(r"^\W*(somewhere else|some ?where else|elsewhere|other|others|any|anywhere|any where|any area|anywhere in pune|"
                      r"all pune|all of pune|pune|whole pune|kahi bhi|kahin bhi|kuthehi|कहीं भी|कुठेही)\W*$", re.I)
CLOSE = 0.8          # how alike an answer's word and a place's name must be spelt
MARGIN = 0.05        # ... and ahead of the next place, or we do not guess
DEFAULT_OPTIONS = ["Kharadi", "Upper Kharadi", "Wagholi"]
SOMEWHERE_ELSE = "Somewhere else"


def _names():
    for p in pune_places.PLACES:
        for al in (p.name.lower(),) + p.aliases:
            yield p, re.sub(r"[^a-z]", "", al)
    for a in covered.AREAS:   # our covered areas' own spellings (Hinjewadi, Lohgaon)
        place = pune_places.BY_KEY.get(a.key)
        if place:
            for al in a.aliases:
                yield place, re.sub(r"[^a-z]", "", al)


NAMES = [(p, n) for p, n in _names() if len(n) >= 4]


def _near(text: str) -> Optional[pune_places.Place]:
    """The place a run of one to three words is spelt like, when one place clearly leads."""
    words = re.findall(r"[a-z]+", (text or "").lower())
    best = {}
    for n in (1, 2, 3):
        for i in range(len(words) - n + 1):
            joined = "".join(words[i:i + n])
            if len(joined) < 5:
                continue
            for p, name in NAMES:
                if abs(len(name) - len(joined)) > 3:
                    continue
                r = SequenceMatcher(None, joined, name).ratio()
                if r >= CLOSE and r > best.get(p.key, (0, None))[0]:
                    best[p.key] = (r, p)
    if not best:
        return None
    ranked = sorted(best.values(), key=lambda x: -x[0])
    if len(ranked) > 1 and ranked[0][0] - ranked[1][0] < MARGIN:
        return None
    return ranked[0][1]


def area_in_reply(text: str) -> Optional[str]:
    """The place an answer names, as we name it ("Kamshet"); OTHER for "somewhere else" or "anywhere in Pune"; None when it names
    no place we know, which is then never stored."""
    t = (text or "").strip()
    if not t:
        return None
    if ANYWHERE.match(t):
        return OTHER
    found = pune_places.in_search(t)
    if found:
        return found[0].name
    near = _near(t)
    return near.name if near else None


def place_named(name: Optional[str]) -> Optional[pune_places.Place]:
    """The Place for an area name we stored ("Kamshet", "Upper Kharadi"), else None."""
    low = (name or "").strip().lower()
    if not low or low == OTHER.lower():
        return None
    return next((p for p in pune_places.PLACES if p.name.lower() == low or low in p.aliases), None)


BIG_TALUKAS = ("haveli", "pune city", "pune", "na")   # the city's own talukas say nothing about being near


def _talukas(place: pune_places.Place) -> set:
    return {t.lower() for t in (pune_places.TALUKA_BY_PIN.get(pin) for pin in place.pincodes) if t and t.lower() not in BIG_TALUKAS}


def neighbours(name: Optional[str], n: int = 2) -> List[str]:
    """Up to n places near this one, nearest first: those in the same outer taluka (Kamshet: Lonavala, Talegaon in Maval), then the
    places listed next to it in its zone (the list keeps neighbours together)."""
    place = place_named(name)
    if place is None:
        return []
    order = {p.key: i for i, p in enumerate(pune_places.PLACES)}
    mine = _talukas(place)
    ranked = sorted((p for p in pune_places.PLACES if p is not place and (p.zone == place.zone or mine & _talukas(p))),
                    key=lambda p: (not (mine & _talukas(p)), p.zone != place.zone, abs(order[p.key] - order[place.key])))
    return [p.name for p in ranked[:n]]


def area_options(hint: Optional[str]) -> List[str]:
    """The quick replies for "which area?": the area they came from and its neighbours, else our default areas; then Somewhere else."""
    place = place_named(hint)
    if place is None:
        return DEFAULT_OPTIONS + [SOMEWHERE_ELSE]
    return [place.name] + neighbours(place.name) + [SOMEWHERE_ELSE]
