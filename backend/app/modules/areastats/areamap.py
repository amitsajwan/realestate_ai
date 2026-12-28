"""The map of an area's most active projects (docs/plan/area-maps.md): "Most active projects in Upper Kharadi" drawn on a street
map, for the area's buyer guide and its project list.

Only a project whose position was CHECKED is on the map: a pin is either one we checked by hand (`MAPS[...].pins`, each with how
we know) or the project's own Google Maps place found by enrichment (`geo.located_from == "google"` with the places check passed),
and it must fall inside the drawn box. A position from the locality's centre or a listing never makes a pin: 28 of Upper
Kharadi's 39 records sat on one centre point (2026-10-23), so they would all stack up. Projects sold under one name and registered
phase by phase (Pristine O2 World Part 1 to 4) are ONE pin, with their homes added up.

The order is "most active" as everywhere else (hubs.active: the page doctor's link slots, then hot score, then Google
impressions); homes only (commercial projects are left out). The street map itself is a picture drawn once from OpenStreetMap by
scripts/build_area_map.py into the site's public folder; `box` here is the frame it was drawn for, so a pin's x/y (0..1 of the
width/height) lands on the right street. Read-only.

- public(db, area, now): {area, area_slug, name, map, attribution, items: [...], left_out} or None for an area without a map.
"""
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.core.areas import BY_KEY
from app.modules.newsroom.store import Store
from app.modules.projectphotos.plans import is_photo
from app.core import paths
from app.platform.media import gone

from .cardphotos import CARD_PHOTOS
from .hubs import _primaries, _slot, link_name
from .pages import _served, booked, builder_logo, indexable, is_old, location_picture, shown_pictures, stage
from .prices import overall_floors, price_from
from .service import _count, _day

LIMIT = 10


@dataclass(frozen=True)
class Pin:
    name: str                      # the name the project is sold under (the map's label)
    lat: float
    lon: float
    regnos: Tuple[str, ...]        # the registrations it stands for (phases, towers)
    how: str                       # how the position was checked


@dataclass(frozen=True)
class AreaMap:
    key: str
    picture: str                   # the drawn street map under the site's public folder
    box: Tuple[float, float, float, float]   # south, west, north, east: the frame the picture was drawn for
    pins: Tuple[Pin, ...]


# Upper Kharadi's pins, checked by hand on 2026-10-23: Google Maps' place for the name each project is sold under, its address
# compared with the builder's or the listings'. A sales gallery is never a pin (Camelot's gallery is 500 m from the site).
_UK = "Google Maps place, address checked by hand 2026-10-23"
MAPS: Dict[str, AreaMap] = {
    "upper_kharadi": AreaMap(
        key="upper_kharadi", picture="/maps/upper-kharadi.svg", box=(18.532, 73.939, 18.588, 73.998),
        pins=(
            Pin("Lodha Camelot", 18.56756, 73.96828, ("PR1260002501386", "PR1260002501413", "PR1260002501399", "PR1260002501398",
                                                      "PR1260002501449"), _UK + ": 'Lodha Camelot, Wagholi'"),
            Pin("Lodha Giardino", 18.56257, 73.96682, ("P52100047587", "P52100048326", "P52100051552", "P52100050123", "P52100079422"),
                _UK + ": 'Lodha Giardino, Upper Kharadi Main Rd, opp. Podar International School'"),
            Pin("Godrej Ivara", 18.55081, 73.96890, ("PR1260002502426",), _UK + ": 'Godrej Ivara, Kharadi'"),
            Pin("My Home Upper Kharadi", 18.57810, 73.97176, ("P52100078796",), _UK + ": 'MY HOME Upper Kharadi, next to Decathlon'"),
            Pin("31 Palma Drive", 18.57742, 73.97370, ("PR1260002501224", "PR1261012601574"),
                _UK + ": '31 Palma Drive, next to Kumar Palladium Plaza'"),
            Pin("Yashwin Enchante", 18.57257, 73.97177, ("P52100046510", "P52100077455"), _UK + ": 'Yashwin Enchante, Wagholi'"),
            Pin("Pristine O2 World", 18.56062, 73.96404, ("P52100054937", "P52100066545", "P52100079026", "P52100079395"),
                _UK + ": 'Pristine O2 World, Upper Kharadi Main Rd, Ubale Nagar'"),
            Pin("Majestique Towers East", 18.55882, 73.95986,
                ("P52100015020", "P52100015183", "P52100028815", "P52100046709", "P52100053786", "P52100078306", "PR1260002600313",
                 "PR1260002503000"), _UK + ": 'Majestique Towers, Upper Kharadi Main Rd, Vitthal Nagar'"),
            Pin("Gera's Avive Towers", 18.54002, 73.98640, ("PR1261012500289",), _UK + ": \"Gera's Avive Towers, Kharadi Annex\""),
            Pin("Saina Serenity", 18.56778, 73.95501, ("P52100080905",), _UK + ": 'Saina Serenity, Upper Kharadi Main Rd'"),
        )),
    # boxes from where the area's projects with a checked Google place sit (5th to 95th percentile, 2026-10-23), made square;
    # their pins come from the daily round (mappins) and the owner's yes in Studio, none by hand yet
    "wagholi": AreaMap(key="wagholi", picture="/maps/wagholi.svg", box=(18.541, 73.952, 18.609, 74.024), pins=()),
    # Kharadi: re-centred on its boundary (app/core/area_bounds.py) once Viman Nagar and Wadgaon Sheri left it (2026-10-23)
    "kharadi": AreaMap(key="kharadi", picture="/maps/kharadi.svg", box=(18.5265, 73.922, 18.5755, 73.974), pins=()),
}

ATTRIBUTION = "Map data © OpenStreetMap contributors"
# pages.stage -> what the map says (by dates, never measured progress)
STAGES = {"new": "New launch", "early": "Being built", "mid": "Being built", "advanced": "Nearly ready",
          "passed": "Filed date passed"}


def area_of(area: Optional[str]) -> Optional[AreaMap]:
    a = BY_KEY.get(area or "") or next((x for x in BY_KEY.values() if x.slug == area), None)
    return MAPS.get(a.key) if a else None


def xy(m: AreaMap, lat: float, lon: float) -> Optional[Tuple[float, float]]:
    """Where a position falls on the picture, as fractions of its width and height; None outside the box."""
    s, w, n, e = m.box
    if not (s <= lat <= n and w <= lon <= e):
        return None
    return round((lon - w) / (e - w), 4), round((n - lat) / (n - s), 4)


def _google(d: dict) -> Optional[Tuple[float, float]]:
    g = d.get("geo") or {}
    checked = (((d.get("enrichment") or {}).get("steps") or {}).get("places") or {}).get("ok")
    if g.get("located_from") == "google" and checked and g.get("lat") is not None and g.get("lon") is not None:
        return float(g["lat"]), float(g["lon"])
    return None




def _photos(docs: List[dict], limit: int = CARD_PHOTOS) -> List[dict]:
    """The pictures a card may show, in the profile's order (the map's and the area lists', seo.facets): none copied from
    another site, none whose file is gone (Pavilion 2's card stepped through three empty frames, 2026-12-27)."""
    out: List[dict] = []
    for d in docs:
        for p in shown_pictures((d.get("profile") or {}).get("photos")):
            if p.get("path") and len(out) < limit and not gone("/uploads/" + p["path"]):
                out.append({"url": "/uploads/" + p["path"], "alt": p.get("alt") or "", "source": p.get("source") or "builder"})
    return out


def _photo(docs: List[dict]) -> Optional[dict]:
    """The first picture a card may show."""
    photos = _photos(docs, limit=1)
    return photos[0] if photos else None


def card_pictures(d: dict) -> dict:
    """What a project card draws in its picture slot: its pictures (a card with more than one steps through them), and for a
    card with none, the project page's stand-ins (owner 2026-11-01, "places where we don't have images"): the street map
    around its checked pin and the builder's logo (pages.location_picture, pages.builder_logo)."""
    return {"photos": _photos([d]), "location_picture": location_picture(d), "logo": builder_logo([d])}


def _young(d: dict, now: datetime) -> bool:
    """Registered within the last year: a 0 booked can be true, not just unreported."""
    reg = _day(d.get("registered_on"))
    return bool(reg) and (now.date() - date.fromisoformat(reg)).days <= 365


def _homes(d: dict) -> bool:
    return "commercial" not in str(d.get("project_type") or "").lower()


def ranked(docs: List[dict], key: str, now: datetime) -> List[dict]:
    """An area's live project pages (its own and its neighbours' near the boundary), homes only, most active first (as hubs.active: the page doctor's link slots, then hot score,
    then Google impressions). `docs` are page primaries."""
    live = [d for d in docs if (d.get("locality") == key or key in (d.get("also_areas") or [])) and indexable(d) and not is_old(d)
            and _homes(d)]   # also_areas: on or near this area's boundary, placed in the next one (areastats.placement)
    # the area's own projects first, its neighbours inside the boundary after them
    return sorted(live, key=lambda d: (d.get("locality") != key, not _slot(d, now), -(d.get("hot_score") or 0),
                                       -int(d.get("gsc_impressions") or 0), d.get("name", "")))


def hand_pinned(m: AreaMap, d: dict) -> Optional[Pin]:
    regno = d.get("regno") or d["_id"]
    return next((p for p in m.pins if regno in p.regnos), None)


def resolve(m: AreaMap, d: dict) -> Optional[Tuple[str, str, float, float]]:
    """(group key, name on the map, lat, lon) from a checked position, else None. Order: a pin checked by hand, the pin the
    daily round found by the name it is sold under (mappins: `auto`, or `approved` by the owner; never `doubtful`), the
    project's own Google place from enrichment. Phases on the same Google place share a key, so they are one pin."""
    pin = hand_pinned(m, d) or next((p for other in MAPS.values() for p in [hand_pinned(other, d)] if p), None)
    if pin is not None:   # a pin checked by hand on any area's map: Godrej Ivara's is in Upper Kharadi's list, on Kharadi's too
        return "hand:" + pin.name, pin.name, pin.lat, pin.lon
    mp = d.get("map_pin") or {}
    if mp.get("status") in ("auto", "approved") and mp.get("lat") is not None and mp.get("lon") is not None:
        return "place:" + str(mp.get("place_id")), mp.get("name") or link_name(d), float(mp["lat"]), float(mp["lon"])
    g = _google(d)
    if g is not None:
        return "geo:" + (d.get("regno") or d["_id"]), link_name(d), g[0], g[1]
    return None


async def public(db, area: Optional[str], now: Optional[datetime] = None, limit: int = LIMIT) -> Optional[dict]:
    m = area_of(area)
    if m is None:
        return None
    now = now or datetime.now(timezone.utc)
    every = await Store(db).shared_projects()
    by_regno = {d.get("regno") or d["_id"]: d for d in every if _served(d)}
    floors = overall_floors(every, now)   # an overall price under its area's floor is a studio's or an office's (prices.homes_only)
    towers: Dict[str, List[dict]] = {}
    for x in every:
        if x.get("cluster_primary"):
            towers.setdefault(x["cluster_primary"], []).append(x)
    groups: Dict[str, dict] = {}      # key -> {name, lat, lon, docs}, in most-active order of their first record
    left = 0
    for d in ranked(_primaries(every), m.key, now):
        got = resolve(m, d)
        if got is None or xy(m, got[2], got[3]) is None:
            left += 1
            continue
        # one pin per name, the one checked by hand first: Lodha's Towers 5/6/9 page is also called "Lodha Camelot" (kept apart by
        # the owner) and ranks above it
        same = next((k for k, x in groups.items() if k != got[0] and x["name"].lower() == got[1].lower()), None)
        if same is not None:
            if not (got[0].startswith("hand:") and not same.startswith("hand:")):
                continue
            groups = {(got[0] if k == same else k): ({"name": got[1], "lat": got[2], "lon": got[3], "docs": []} if k == same else x)
                      for k, x in groups.items()}   # takes the other's place in the order
        g = groups.setdefault(got[0], {"name": got[1], "lat": got[2], "lon": got[3], "docs": []})
        g["docs"].append(d)
    items: List[dict] = []
    for key, g in list(groups.items())[:limit]:
        d = g["docs"][0]
        pin = next((p for other in MAPS.values() for p in [hand_pinned(other, d)] if p), None)
        members = ([by_regno[r] for r in pin.regnos if r in by_regno] if pin else
                   [x for doc in g["docs"] for x in [doc, *towers.get(doc["_id"], [])]])
        group = [x for x in members if not is_old(x)] or [d]
        # only phases whose bookings MahaRERA really reports: Majestique Towers East Phase 3 (registered 2021, due Oct 2026) shows
        # 0 booked, i.e. none filed, and counting such phases read "21 of 1,184 booked" (2026-10-23). A 0 from a launch under a
        # year old can be true.
        known = [x for x in group if booked(x) is not None and _count(x.get("units_total")) and (booked(x) or _young(x, now))]
        total = sum(_count(x.get("units_total")) for x in known)
        sold = sum(booked(x) for x in known)
        prices = [p for p in (price_from(x, floors=floors) for x in group) if p]
        st = stage(d, now.date())
        at = xy(m, g["lat"], g["lon"])
        # the card links ONE phase's page (the most active), so it names that page and says how many phases its homes add up: a
        # card reading "21 of 384 booked" opened Phase 9's page, "0 of 192 booked" (2026-10-25)
        items.append({"n": len(items) + 1, "slug": d["page_slug"], "path": paths.project_path(d), "name": g["name"], "page_name": d.get("name") or link_name(d),
                      "phases": len(known), "builder": d.get("promoter") or None,
                      "regnos": [x.get("regno") or x["_id"] for x in group], "lat": g["lat"], "lon": g["lon"], "x": at[0], "y": at[1],
                      "stage": st, "stage_label": STAGES.get(st or "", "Being built"),
                      "booked": sold if total else None, "total": total or None,
                      "completion": _day(d.get("completion_now")), "price_from": min(prices) if prices else None,
                      "photo": _photo(group)})
    # Owner-managed pictures, when set, are the card's first image as on the project page; never a plan.
    photo_regnos = {str(r) for item in items for r in item.get("regnos", [])}
    if photo_regnos:
        manual = await db.get_collection("project_photos").find({"regno": {"$in": list(photo_regnos)}, "status": "live", "main": True}) \
            .to_list(len(photo_regnos))
        chosen = {d["regno"]: {"url": d["url"], "alt": d.get("caption") or "Project photo", "source": "manual",
                               "credit": d.get("credit")} for d in manual if d.get("url") and is_photo(d)}
        for item in items:
            image = next((chosen[str(r)] for r in item.get("regnos", []) if str(r) in chosen), None)
            if image:
                item["photo"] = image
    a = BY_KEY[m.key]
    return {"area": m.key, "area_slug": a.slug, "name": a.name, "map": m.picture, "box": list(m.box), "attribution": ATTRIBUTION,
            "items": items, "left_out": left}
