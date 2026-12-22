"""The projects around a point: what a person with a buyer on the phone can offer nearby (docs/plan/agent-teams.md, "Nearby
projects"; inbox/nearby.py). One row per project page, for the whole project (project_scope), sold-out ones marked and last,
finished ones left out.

A distance is said only from a checked position on both sides (`position`): a record placed at its area's centre would read as
"0.0 km away". Those are listed by name for the same place instead. Read from the shared register load; what is the same for every
request is worked out once per load, and agents' prices come in one read.
"""
from datetime import date, datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.core import brand, paths
from app.core.areas import BY_KEY
from app.modules.newsroom.store import Store
from app.platform.text import price_label

from . import pagefacts, pages, prices
from .enrich import km_between
from .hubs import _primaries, link_name
from .service import _day

Point = Tuple[float, float]


def position(d: dict) -> Optional[Point]:
    """(lat, lon) measured on the project itself, or None (pages.checked_pin). Stricter than the places step alone, which an
    area's or a pincode's centre also passes: 28 of Upper Kharadi's 39 records sat on one centre point (areamap.py)."""
    return pages.checked_pin(d)


def place_of(d: dict) -> Optional[str]:
    """The key of the Pune place a project is in, else of our area; the two lists share their keys."""
    return d.get("pune_place") or d.get("locality")


def place_name(d: dict) -> Optional[str]:
    return d.get("pune_place_name") or (BY_KEY[d["locality"]].name if d.get("locality") in BY_KEY else None)


def _by_slug(docs: List[dict]) -> Dict[str, dict]:
    out: Dict[str, dict] = {}
    for d in docs:
        for s in d.get("old_slugs") or []:
            out.setdefault(s, d)
    out.update({d["page_slug"]: d for d in docs if d.get("page_slug")})   # a live address wins over an old one
    return out


async def project(db, slug: Optional[str]) -> Optional[dict]:
    """{id, name, place, place_name, at} of the project an address names (an old one, or a tower's, too), as its page has it."""
    if not slug:
        return None
    docs = await Store(db).shared_projects()
    d = pages.per_load(docs, ("around_slugs",), lambda: _by_slug(docs)).get(slug)
    if d is None or not pages.in_register(d):
        return None
    d = pages.primary_of(d, docs, pages.load_index(docs))
    return {"id": d["_id"], "name": link_name(d), "place": place_of(d), "place_name": place_name(d), "at": position(d)}


def _current(docs: List[dict], today: date) -> List[tuple]:
    """(record, position, place) of every project page not finished."""
    ix = pages.load_index(docs)
    return [(d, position(d), place_of(d)) for d in _primaries(docs)
            if not pages.project_old(d, pages.project_scope(d, docs, ix) if d.get("cluster_id") else None, today)]


def _possession(first: Optional[str], last: Optional[str]) -> Optional[str]:
    """"Dec 2027", or "Dec 2027 to Apr 2029" for a project whose parts are filed for different months."""
    said = [f"{pages._MONTHS[int(x[5:7]) - 1]} {x[:4]}" for x in (first, last) if x]
    return " to ".join(dict.fromkeys(said)) or None


async def _rows(db, found: List[tuple], docs: List[dict], now: Optional[datetime]) -> List[dict]:
    ix = pages.load_index(docs)
    floors = pages.per_load(docs, ("floors", now), lambda: prices.overall_floors(docs, now))
    out = []
    for d, km in found:
        # offices and plots have no home sizes, and a price read under their project's name is its homes'
        shown = prices.homes_only(prices.public(d.get("prices"), now), prices.floor_for(d, floors)) if pages.homes(d) else None
        counts = pages.card_counts(d, pages.project_scope(d, docs, ix))
        out.append({"slug": d["page_slug"], "name": link_name(d), "url": brand.site() + paths.project_path(d), "area": place_name(d),
                    "km": None if km is None else round(km, 1), "bhk": pagefacts.sizes_label(shown), **pagefacts.card_price(shown),
                    "possession": _possession(counts.get("completion_now") or _day(d.get("completion_now")), counts.get("possession_to")),
                    "sold_out": bool(counts["sold_out"] if "sold_out" in counts else pages.sold_out(d))})
    home = [(r, d) for r, (d, _) in zip(out, found) if pages.homes(d)]
    await pages.agent_prices(db, [r for r, _ in home], [d for _, d in home], ix)   # an agent's sheet leads, as on every card
    for r in out:
        low = r["price_from"]   # kept with what it holds (price_all_in): a public card says both
        r.pop("price_cmp")
        r["price_label"] = f"from {price_label(low)}" if low else None
    return out


async def around(db, km: float, at: Optional[Point] = None, place: Optional[str] = None, leave_out: Optional[str] = None,
                 now: Optional[datetime] = None, beyond: Optional[float] = None) -> Tuple[List[dict], List[dict]]:
    """(projects within `km` of `at`, nearest first; projects of the same `place` with no distance to say, by name), sold-out ones
    last in both. Without `at` every project of the place is in the second list. `leave_out`: the record id of a project whose own
    registrations are not listed; `beyond`: only those farther than this many km. `now` dates the prices, in tests; the clock otherwise."""
    docs = await Store(db).shared_projects()
    ix = pages.load_index(docs)
    today = (now or datetime.now(timezone.utc)).date()
    mine = ix.by_id.get(leave_out or "") or {}
    near, same = [], []
    for d, pin, where in pages.per_load(docs, ("around_current", today), lambda: _current(docs, today)):
        if d["_id"] == leave_out or (mine.get("cluster_id") and d.get("cluster_id") == mine["cluster_id"]):
            continue
        if at is not None and pin is not None:
            far = km_between(at, pin)
            if far <= km and (beyond is None or far > beyond):
                near.append((d, far))
        elif place and where == place:
            same.append((d, None))
    near.sort(key=lambda x: x[1])
    items, same_area = await _rows(db, near, docs, now), await _rows(db, same, docs, now)
    return sorted(items, key=lambda r: r["sold_out"]), sorted(same_area, key=lambda r: (r["sold_out"], r["name"].lower()))


HERE = 12    # rows the project page carries; the rest come when a buyer asks for them
STEP = 24    # and at most this many at a time: a project in Kharadi has more than 150 within 5 km
CLOSE, FAR = 2, 5


def _once(rows: List[dict], said: set) -> List[dict]:
    """Rows whose name is not already said: two records of one project ("Lodha Camelot") are not joined in the register yet."""
    out = []
    for r in rows:
        name = r["name"].strip().lower()
        if name not in said:
            said.add(name)
            out.append({k: v for k, v in r.items() if k not in ("url", "price_label")})   # the site has its own address and wording
    return out


async def near_page(db, slug: str, km: int = CLOSE, skip: int = 0, most: int = STEP, now: Optional[datetime] = None) -> Optional[dict]:
    """{km, total, count, sold_out, items} for a project's public page (owner, 22 Dec 2026: "use location and get 5 km 2 km
    suggestions in webpage also"): `total` projects are within `km` of it by straight line. The 2 km list holds them all; the 5 km
    list the ones 2 to 5 km away, as the nearer ones are the 2 km list's (the first rows of both were the same, so 5 km looked as
    if nothing had changed). `count` is the list's length, `sold_out` whether it has any (they come last), `items` a part of it.
    None when the project has no checked position: its page then keeps the list by area name, with no distance said."""
    mine = await project(db, slug)
    if mine is None or mine["at"] is None:
        return None
    said = {mine["name"].strip().lower()}
    rows = _once((await around(db, CLOSE, mine["at"], None, mine["id"], now))[0], said)
    total = len(rows)
    if km > CLOSE:
        rows = _once((await around(db, km, mine["at"], None, mine["id"], now, beyond=CLOSE))[0], said)
        total += len(rows)
    return {"km": int(km), "total": total, "count": len(rows), "sold_out": any(r["sold_out"] for r in rows), "items": rows[skip:skip + most]}


async def for_page(db, slug: str, now: Optional[datetime] = None) -> Optional[dict]:
    """The list a project page opens with: 2 km, else 5 km when nothing is that near, else None (no empty section on a page)."""
    for km in (CLOSE, FAR):
        out = await near_page(db, slug, km, 0, HERE, now)
        if out is None or out["count"]:
            return out
    return None
