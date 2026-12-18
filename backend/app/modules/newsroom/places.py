"""Where a story is: the Pune places (app/core/pune_places.py) it is about, the one answer every reader of a story uses (the public
API, cards, captions, hashtags, the writer). Pure, no I/O.

The newsroom began with three east Pune areas and grew to the eight of app/core/areas.py, while the site came to cover every place
in Pune (2026-10-04). A story about Talegaon or Chakan was kept as a "Pune story" with no area, and the site then filled the gap
with Kharadi: "Colosseum: 959 homes in Talegaon" asked "Looking in Kharadi?" (owner, 2026-12-18). A story's `relevance.areas` now
holds pune_places keys, which include all eight of our areas' keys, so older items read the same way.

`keys` is decided on each read, so stories stored before this are placed too: the stored areas, else the place line of a story
from our own records ("Place: Talegaon, Pune."), else the places its headline names. A weekly digest is about all of Pune.
"""
import re
from typing import Dict, List, Optional, Tuple

from app.core import pune_places

MIN_NAME = 5   # whole names this long or longer, as the filter reads them: "Camp" or "Aundh" in passing is not a place line

# every name and spelling a place goes by, longest first, so "Upper Kharadi" is read before "Kharadi"
_NAMES: List[Tuple[str, str]] = sorted(
    {(n, p.key) for p in pune_places.PLACES for n in (p.name.lower(),) + p.aliases if len(n) >= MIN_NAME},
    key=lambda x: -len(x[0]))
_NAME_RE: List[Tuple["re.Pattern[str]", str]] = [
    (re.compile(r"(?<![a-z0-9])" + r"[\s-]+".join(re.escape(w) for w in n.split()) + r"(?![a-z0-9])"), k) for n, k in _NAMES]
_PLACE_LINE = re.compile(r"^\s*Place:\s*(.+?)(?:,\s*Pune)?\.?\s*$", re.I)


def known(key: str) -> bool:
    return key in pune_places.BY_KEY


def named_in(text: str) -> List[str]:
    """The places `text` names as whole words, in the order they appear; a longer name wins over one inside it ("Upper Kharadi"
    is Upper Kharadi, not also Kharadi)."""
    low, taken, found = (text or "").lower(), [], []
    for rx, key in _NAME_RE:
        for m in rx.finditer(low):
            if any(a <= m.start() and m.end() <= b for a, b in taken):
                continue
            taken.append((m.start(), m.end()))
            found.append((m.start(), key))
    return list(dict.fromkeys(k for _, k in sorted(found)))


def _by_name(name: str) -> Optional[str]:
    n = (name or "").strip().lower()
    for p in pune_places.PLACES:
        if n == p.name.lower() or n in p.aliases:
            return p.key
    return None


def _place_lines(doc: dict) -> List[str]:
    out = []
    for f in (doc.get("facts") or {}).get("facts") or []:
        m = _PLACE_LINE.match(str((f or {}).get("text") or ""))
        key = _by_name(m.group(1)) if m else None
        if key:
            out.append(key)
    return list(dict.fromkeys(out))


def keys(doc: dict) -> List[str]:
    """The story's places as pune_places keys, most specific first; [] when it is about Pune as a whole."""
    weekly = (doc.get("draft") or {}).get("format") == "digest" and not (doc.get("digest") or {}).get("kind")
    if weekly or (doc.get("relevance") or {}).get("pillar") == "digest":
        return []   # the weekly digest covers Pune; stored ones said "kharadi, wagholi" whatever was inside. A roundup keeps its own
    stored = [a for a in dict.fromkeys((doc.get("relevance") or {}).get("areas") or []) if known(a)]
    if stored:
        return stored
    lines = _place_lines(doc)
    if lines:
        return lines
    d = doc.get("draft") or {}
    return named_in(d.get("title") or (doc.get("raw") or {}).get("title") or "")


def entry(key: str) -> Dict[str, str]:
    p = pune_places.BY_KEY[key]
    return {"key": p.key, "slug": p.slug, "name": p.name, "zone": p.zone}


def names(doc: dict) -> List[str]:
    return [pune_places.BY_KEY[k].name for k in keys(doc)]


def name_of(key: str) -> str:
    return pune_places.BY_KEY[key].name if known(key) else ""


def hashtag(key: str) -> str:
    """'#UpperKharadi', '#Talegaon': the place's name, its words joined."""
    words = re.findall(r"[A-Za-z0-9]+", name_of(key))
    return "#" + "".join(w[:1].upper() + w[1:] for w in words) if words else ""


ZONES: Tuple[str, ...] = tuple(dict.fromkeys(p.zone for p in pune_places.PLACES))


def by_zone(docs: List[dict], public_states: Tuple[str, ...] = ("approved", "scheduled", "published"),
            clicks: Optional[Dict[str, int]] = None) -> Dict[str, object]:
    """The stories the filter kept, counted by the zones their places are in (a story in two places of one zone counts once there),
    and how many of them went public; stories about Pune as a whole under `no_place`. Every zone is listed, so one at zero shows
    (docs/plan/newsroom-pune-wide.md, step 8: no zone should sit at zero for two weeks running). With `clicks` ({story id:
    clicks on its links}), each row also adds up its stories' clicks."""
    blank = {"kept": 0, "public": 0, **({"clicks": 0} if clicks is not None else {})}
    zones = {z: dict(blank) for z in ZONES}
    none = dict(blank)
    for d in docs:
        shown = 1 if d.get("status") in public_states else 0
        hit = {pune_places.BY_KEY[k].zone for k in keys(d)}
        for z in hit or [None]:
            row = zones[z] if z else none
            row["kept"] += 1
            row["public"] += shown
            if clicks is not None:
                row["clicks"] += clicks.get(str(d.get("_id")), 0)
    return {"zones": zones, "no_place": none}


def zone_of(doc: dict) -> Optional[str]:
    """The zone of the story's first (most specific) place; None for a story about Pune as a whole."""
    ks = keys(doc)
    return pune_places.BY_KEY[ks[0]].zone if ks else None


def fair_order(queue: List[dict], recent: List[dict]) -> List[dict]:
    """The stories waiting to be posted, the zone posted least in `recent` first (docs/plan/newsroom-pune-wide.md step 7): a busy
    week in east Pune does not push out Hinjawadi's one story. Stories about Pune as a whole count as one zone of their own. Ties
    keep the queue's order, and nothing waits for a zone that has no story: it is an order, not a quota."""
    posted: Dict[Optional[str], int] = {}
    for d in recent:
        z = zone_of(d)
        posted[z] = posted.get(z, 0) + 1
    ranked = sorted(enumerate(queue), key=lambda t: (posted.get(zone_of(t[1]), 0), t[0]))
    return [d for _, d in ranked]
