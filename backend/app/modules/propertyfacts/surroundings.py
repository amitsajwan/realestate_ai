"""PF-4: what is near a place. Up to 3 nearest named places per category.

Google's own places lead (Places API (New), `Nearby` below) since 2026-10-14: they carry the project's pin as their
centre, and only open, well-known places are kept (ranked by Google's popularity, then nearest). OpenStreetMap fills the
categories Google did not answer: Overpass answers everything in one query but the public server is often busy (504) or
refuses us (406), so when it fails each category is asked of Nominatim instead (one request a second, bounded to the area). Distances are straight-line ("about 2.3 km away")
for now; road distance (OSRM) can replace `km` later without changing callers. OSM is sparse outside the city, so a
category with nothing found is noted rather than implied absent. To add a category, add one line to CATEGORIES.

`from_local` (our one-off Geofabrik copy) stays for the communities' area pages, which have no project pin to ask Google around."""
import asyncio
import gzip
import json
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .facts import Reading
from .place import NOMINATIM, GetJson

log = logging.getLogger(__name__)

OVERPASS = "https://overpass-api.de/api/interpreter"
# tried in order when OVERPASS refuses or times out (2026-10-13: overpass-api.de answers our server 406 whatever the agent)
OVERPASS_MIRRORS = ("https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.private.coffee/api/interpreter")
LOCAL_PLACES = Path(__file__).resolve().parent / "data" / "pune_places.json.gz"
LOCAL_BOX = (17.85, 19.40, 73.30, 75.20)   # south, north, west, east: where the copy covers a full 10 km radius
RADIUS_M = 10000
PER_CATEGORY = 3
NEARBY_SEARCH = "https://places.googleapis.com/v1/places:searchNearby"
TEXT_SEARCH = "https://places.googleapis.com/v1/places:searchText"
NEARBY_FIELDS = "places.displayName,places.location,places.googleMapsUri,places.businessStatus,places.userRatingCount"
# our category -> Google's place types (Table A). One call per category, ranked by Google's popularity: nearest-first had a
# small clinic and a closed school on a Camelot post. An unknown type ("clinic", "college") fails the whole call.
GOOGLE_TYPES: Dict[str, Tuple[str, ...]] = {
    "hospital": ("hospital",), "school": ("school", "primary_school", "secondary_school"), "college": ("university",),
    "railway": ("train_station",), "bus": ("bus_station",),
    "market": ("shopping_mall", "supermarket"),
    # a night out is part of "what is near" (owner, 2026-12-04: malls, movie theatres); its own row, not folded into Shopping
    "cinema": ("movie_theater",)}
WORK_QUERY = "IT park"   # "Near work" wants the places people drive to, not an OSM polygon named "CTR"
KNOWN_REVIEWS = 100      # a place with this many Google reviews is one buyers know; schools show none, so popularity alone ranks them
KEEP_COLLECTION = "nearby_places"   # Nearby's answers by position: a re-gathered project does not ask Google again
KEEP_DAYS = 30           # Google's terms keep positions for 30 days; the project's pin (pin.py) is re-read on the same clock
KNOWN_TOP = 6            # how many of Google's most popular open places compete on distance for the PER_CATEGORY slots

# key -> (label for posts, Overpass filters, Nominatim search phrase). Every place needs a name: an unnamed school cannot go on a card.
CATEGORIES: Dict[str, Tuple[str, Tuple[str, ...], str]] = {
    "hospital": ("Hospital", ('["amenity"~"^(hospital|clinic)$"]',), "hospital"),
    "school": ("School", ('["amenity"="school"]',), "school"),
    "college": ("College", ('["amenity"~"^(college|university)$"]',), "college"),
    "railway": ("Railway station", ('["railway"="station"]',), "railway station"),
    "bus": ("Bus stand", ('["amenity"="bus_station"]',), "bus station"),
    "industry": ("Industrial area", ('["landuse"="industrial"]',), "industrial"),
    "market": ("Shopping", ('["shop"~"^(mall|supermarket)$"]', '["amenity"="marketplace"]'), "supermarket"),
    "bank": ("Bank", ('["amenity"="bank"]',), "bank"),
    "cinema": ("Cinema", ('["amenity"="cinema"]',), "cinema"),
}
# Never on a nearby list, not even from facts gathered before 2026-11-28: listing places of worship beside a home says who is
# expected to live there (owner 2026-11-28, docs/plan/pune-intelligence.md). Readers drop these kinds with `shown`.
NEVER_SHOWN = frozenset({"temple", "place_of_worship", "church", "mosque", "gurudwara"})


def shown(key: str) -> bool:
    """Whether a nearby kind ("nearby.hospital" or "hospital") may be shown or posted."""
    return key.split(".", 1)[-1] not in NEVER_SHOWN


def query(lat: float, lon: float, radius_m: int = RADIUS_M) -> str:
    parts = [f'nwr(around:{radius_m},{lat},{lon}){f}["name"];' for _, fs, _ in CATEGORIES.values() for f in fs]
    return "[out:json][timeout:25];(" + "".join(parts) + ");out center tags;"


def km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def category(tags: Dict[str, str]) -> Optional[str]:
    a, shop = tags.get("amenity", ""), tags.get("shop", "")
    if a in ("hospital", "clinic"):
        return "hospital"
    if a == "school":
        return "school"
    if a in ("college", "university"):
        return "college"
    if tags.get("railway") == "station":
        return "railway"
    if a == "bus_station":
        return "bus"
    if tags.get("landuse") == "industrial":
        return "industry"
    if shop in ("mall", "supermarket") or a == "marketplace":
        return "market"
    if a == "bank":
        return "bank"
    if a == "cinema":
        return "cinema"
    return None


def _add(best: Dict[str, List[Dict[str, Any]]], cat: str, name: str, d: float, url: str) -> None:
    if not readable(name):   # a vowel-less abbreviation is not a name a buyer can read
        return
    items = best.setdefault(cat, [])
    if any(i["name"] == name for i in items):
        return
    items.append({"name": name, "km": round(d, 1), "url": url})
    items.sort(key=lambda i: i["km"])
    del items[PER_CATEGORY:]


def readable(name: str) -> bool:
    """OSM holds objects named by internal abbreviations with no vowels ("CTR", a works on Nagar Road) that read as
    rubbish on a card; EON, ISBT and NMMC pass (they carry a vowel), and so does anything longer or mixed-case."""
    return not (name and len(name) <= 4 and " " not in name and name.isupper() and not any(c in "AEIOU" for c in name))


def from_overpass(elements: List[Dict[str, Any]], lat: float, lon: float) -> Dict[str, List[Dict[str, Any]]]:
    best: Dict[str, List[Dict[str, Any]]] = {}
    for e in elements or []:
        tags = e.get("tags") or {}
        cat, name = category(tags), (tags.get("name:en") or tags.get("name") or "").strip()
        c = e.get("center") or e
        if cat and name and "lat" in c and "lon" in c:
            _add(best, cat, name, km(lat, lon, float(c["lat"]), float(c["lon"])),
                 f"https://www.openstreetmap.org/{e.get('type')}/{e.get('id')}")
    return best


def from_nominatim(cat: str, rows: Any, lat: float, lon: float, best: Dict[str, List[Dict[str, Any]]]) -> None:
    for r in rows if isinstance(rows, list) else []:
        name = (r.get("name") or "").strip()
        tags = {r.get("category", ""): r.get("type", "")}
        if not name or category(tags) != cat:
            continue
        try:
            d = km(lat, lon, float(r["lat"]), float(r["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        if d <= RADIUS_M / 1000:
            _add(best, cat, name, d, f"https://www.openstreetmap.org/{r.get('osm_type')}/{r.get('osm_id')}")


@lru_cache(maxsize=1)
def _local_rows() -> Tuple[Tuple[Any, ...], ...]:
    try:
        with gzip.open(LOCAL_PLACES, "rt", encoding="utf-8") as f:
            return tuple(tuple(r) for r in json.load(f))
    except (OSError, ValueError):
        return ()


def from_local(lat: float, lon: float) -> Optional[Dict[str, List[Dict[str, Any]]]]:
    """The nearest named places from our copy; None when the copy is missing or does not cover this place."""
    s, n, w, e = LOCAL_BOX
    rows = _local_rows()
    if not rows or not (s <= lat <= n and w <= lon <= e):
        return None
    best: Dict[str, List[Dict[str, Any]]] = {}
    dlat = RADIUS_M / 111000
    for cat, name, plat, plon, kind, oid in rows:
        if cat not in CATEGORIES:   # our copy still holds kinds we no longer show (NEVER_SHOWN)
            continue
        if abs(plat - lat) > dlat or abs(plon - lon) > dlat * 1.1:
            continue
        d = km(lat, lon, plat, plon)
        if d <= RADIUS_M / 1000:
            _add(best, cat, name, d, f"https://www.openstreetmap.org/{kind}/{oid}")
    return best


def _place(best: Dict[str, List[Dict[str, Any]]], lat: float, lon: float, p: dict, cat: str) -> None:
    """One Google place into its category; ignored when it has no name or is out of range."""
    name = ((p.get("displayName") or {}).get("text") or "").strip()
    loc = p.get("location") or {}
    if not name or not isinstance(loc.get("latitude"), (int, float)) or not isinstance(loc.get("longitude"), (int, float)):
        return
    d = km(lat, lon, loc["latitude"], loc["longitude"])
    if d <= RADIUS_M / 1000:
        _add(best, cat, name, d, p.get("googleMapsUri") or "https://maps.google.com/")


def known(places: List[dict]) -> List[dict]:
    """The places a buyer would know, in Google's popularity order: open ones only (a closed school went on a post), those
    with KNOWN_REVIEWS+ reviews when Google shows any that many, at most KNOWN_TOP."""
    open_ = [p for p in places if p.get("businessStatus") == "OPERATIONAL"]
    rated = [p for p in open_ if (p.get("userRatingCount") or 0) >= KNOWN_REVIEWS]
    return (rated or open_)[:KNOWN_TOP]


class Nearby:
    """Google's own places around a position (Places API (New)): for each category the best-known open places near the pin
    (searchNearby ranked by popularity), the nearest of those first; and, on a text search, the work places people drive
    to. Eight calls for a project, made together. `transport` is for tests. No key configured: nothing is asked and the
    caller falls back to OpenStreetMap.

    With a `db` the answer is kept in KEEP_COLLECTION for KEEP_DAYS under the position asked about (2026-11-20: every
    re-gather of a project made the eight calls again, and they were the larger part of the Places bill). Only a full answer
    is kept: when any call failed, the next gather asks again."""

    def __init__(self, key: Optional[str], timeout: float = 20.0, transport: Optional[httpx.AsyncBaseTransport] = None,
                 db: Any = None):
        self.key, self.timeout, self.transport = (key or "").strip(), timeout, transport
        self.col = db.get_collection(KEEP_COLLECTION) if db is not None else None

    async def _call(self, c: httpx.AsyncClient, url: str, body: dict) -> Optional[List[dict]]:
        headers = {"X-Goog-Api-Key": self.key, "X-Goog-FieldMask": NEARBY_FIELDS}
        try:
            r = await c.post(url, json=body, headers=headers)
        except httpx.HTTPError as e:
            log.warning("places nearby: %s", type(e).__name__)
            return None
        if r.status_code != 200:
            log.warning("places nearby: answered %s %s", r.status_code, r.text[:200])
            return None
        try:
            data = r.json()
        except ValueError:
            return None
        places = data.get("places", [])   # an empty area answers {} : asked and nothing there
        return places if isinstance(places, list) else None

    async def search(self, lat: float, lon: float, now: Optional[datetime] = None) -> Tuple[Dict[str, List[Dict[str, Any]]], bool]:
        """({category: [{name, km, url}]}, whether Google answered at all): the kept answer for this position when it is
        under KEEP_DAYS old, else Google's."""
        if not self.key:
            return {}, False
        now = _aware(now or datetime.now(timezone.utc))
        key = f"{lat:.6f},{lon:.6f}"
        if self.col is not None:
            kept = await self.col.find_one({"_id": key})
            if kept and isinstance(kept.get("at"), datetime) and now - _aware(kept["at"]) < timedelta(days=KEEP_DAYS):
                return kept.get("best") or {}, True
        best, complete, answered = await self._ask(lat, lon)
        if complete and self.col is not None:
            await self.col.update_one({"_id": key}, {"$set": {"best": best, "at": now}}, upsert=True)
        return best, answered

    async def _ask(self, lat: float, lon: float) -> Tuple[Dict[str, List[Dict[str, Any]]], bool, bool]:
        """(best places by category, whether every call answered, whether any did)."""
        circle = {"center": {"latitude": lat, "longitude": lon}, "radius": RADIUS_M}
        dlat, dlon = RADIUS_M / 111000, RADIUS_M / (111000 * math.cos(math.radians(lat)))
        box = {"rectangle": {"low": {"latitude": lat - dlat, "longitude": lon - dlon},
                             "high": {"latitude": lat + dlat, "longitude": lon + dlon}}}   # searchText restricts to boxes only
        asks = [(cat, NEARBY_SEARCH, {"locationRestriction": {"circle": circle}, "includedPrimaryTypes": list(types),
                                      "maxResultCount": 20, "rankPreference": "POPULARITY", "regionCode": "IN"})
                for cat, types in GOOGLE_TYPES.items()]
        asks.append(("industry", TEXT_SEARCH, {"textQuery": WORK_QUERY, "locationRestriction": box, "pageSize": 20,
                                               "regionCode": "IN"}))
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as c:
            got = await asyncio.gather(*(self._call(c, url, body) for _, url, body in asks))
        best: Dict[str, List[Dict[str, Any]]] = {}
        for (cat, _, _), places in zip(asks, got):
            for p in known(places or []):
                _place(best, lat, lon, p, cat)
        return best, all(g is not None for g in got), any(g is not None for g in got)


def _aware(t: datetime) -> datetime:
    """Mongo hands back naive UTC datetimes; compare them as UTC."""
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


async def around(get_json: GetJson, lat: float, lon: float, now=None,
                 nearby: Optional[Nearby] = None) -> Tuple[List[Reading], List[str]]:
    """(readings "nearby.<category>" = [{name, km}] from Google where it answered and from OSM for the rest, notes about
    categories with nothing found)."""
    best, checked = ({}, False)
    if nearby is not None:
        best, checked = await nearby.search(lat, lon, now)
    from_google = set(best)
    missing = [k for k in CATEGORIES if k not in best]
    if missing:
        osm: Dict[str, List[Dict[str, Any]]] = {}
        data = await get_json(OVERPASS, {"data": query(lat, lon)})
        if isinstance(data, dict) and isinstance(data.get("elements"), list):
            osm, checked = from_overpass(data["elements"], lat, lon), True
        else:
            d = RADIUS_M / 111000  # degrees of latitude in the radius; good enough for a search box
            for cat in missing:
                phrase = CATEGORIES[cat][2]
                rows = await get_json(NOMINATIM, {"q": phrase, "format": "jsonv2", "limit": 10, "bounded": 1,
                                                  "viewbox": f"{lon - d},{lat + d},{lon + d},{lat - d}"})
                checked = checked or isinstance(rows, list)
                from_nominatim(cat, rows, lat, lon, osm)
        best.update({k: osm[k] for k in missing if k in osm})
    best = {k: v for k, v in best.items() if shown(k)}
    rs = [Reading(f"nearby.{k}", [{"name": i["name"], "km": i["km"]} for i in v],
                  "google" if k in from_google else "osm", v[0]["url"], now) for k, v in best.items()]
    gone = [CATEGORIES[k][0].lower() for k in CATEGORIES if k not in best]
    if not checked:
        return rs, ["nearby places could not be checked right now (the map service did not answer)"]
    notes = [f"no named {', '.join(gone)} mapped within {RADIUS_M // 1000} km"] if gone else []
    return rs, notes


def label(key: str) -> str:
    return CATEGORIES.get(key.split(".", 1)[-1], (key, (), ""))[0]


# A map's name is not a card's name: "Maharashtra Industrial Development Corporation" is what buyers call "Ranjangaon MIDC".
_GENERIC_INDUSTRY = re.compile(r"(?i)^(maharashtra industrial development corporation|m\.?i\.?d\.?c\.?|(additional |new )?"
                               r"industrial (area|estate|zone|shade|shed)s?)$")
_BUS_NOISE = re.compile(r"(?i)\b(pmpml|pmpl|pampml|msrtc|kmt|private)\b")


def short_name(cat: str, name: str, town: str = "") -> str:
    """The name a buyer uses for a mapped place: an industrial estate is "<town> MIDC", a railway station "<name> station",
    a bus stand "<name> bus stand" / "<name> ST stand"; odd characters, alternative names (";") and brackets dropped.
    `town`: where the place is (the listing's locality: every place is within RADIUS_M of it), used when the map's name says
    nothing about where it is."""
    cat = cat.split(".", 1)[-1]
    n = (name or "").split(";")[0]
    n = re.sub(r"\([^)]*\)", " ", n)
    n = re.sub(r"[^\w .,&'/-]", " ", n)          # the replacement character, emoji, stray symbols
    n = re.sub(r"\s+", " ", n).strip(" ,-")
    if not n:
        return (name or "").strip()
    if cat == "industry":
        if _GENERIC_INDUSTRY.match(n):
            return f"{town} MIDC" if town else "MIDC"
        m = re.match(r"(?i)^m\.?i\.?d\.?c\.?\s+(.+)$", n)          # "MIDC Bhosari" -> "Bhosari MIDC"
        if m:
            return f"{m.group(1)} MIDC"
        m = re.match(r"(?i)^(.+?)\s+industrial area$", n)  # "Shikrapur-Sanaswadi Industrial Area" -> "... MIDC"
        if m and m.group(1).lower() not in ("additional", "new"):
            return f"{m.group(1)} MIDC"
        return n
    if cat == "railway":
        n = re.sub(r"(?i)\s*(railway station|railway stn|rly station|station)$", "", n).strip()
        return n if re.search(r"(?i)junction$", n) else f"{n} station"
    if cat == "bus":
        st = re.search(r"(?i)\bs\.?\s?t\.?\b", n)
        n = _BUS_NOISE.sub(" ", n)
        n = re.sub(r"(?i)\b(s\.?\s?t\.?|bus|stand|station|terminus|terminal|depot|stop|parking)\b", " ", n)
        n = re.sub(r"\s+", " ", n).strip(" ,-")
        if not n:
            return f"{town} bus stand" if town else (name or "").strip()
        return f"{n} ST stand" if st else f"{n} bus stand"
    return n
