"""Our check on an outside report (`kind: "analysis"`): what our own records say about the place or the road it is about.

A report about a road, a metro line, a flyover or a Pune place (a tracker's rules match its headline, or it names a place) gets
`our_check`, worked out by code from the register and the neighbourhood research, never by a model:
- for each place (the tracker's `places`, else the places the headline names, else the item's areas; at most MAX_PLACES): the
  projects being built within RADIUS_KM of the place's centre (pinned ones only), their homes, the nearest three with their filed
  completion dates, and the 9 am drive times measured from the centre when the research has them;
- for each project the report names (by MahaRERA number, or linked by name in pipeline._link_projects): what its MahaRERA record
  says (homes, filed completion date) and whether the report's text carries the same figures.
The outlet stays the source of the report (the site keeps it as isBasedOn); `our_check` is ours, with its own sources and date.
Nothing found is no `our_check`: the item stays a plain report.
"""
import logging
import math
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from app.core import areas as core_areas
from app.core import pune_places
from app.core import paths

from . import original, register as reg_text, trackers
from .store import Store

log = logging.getLogger(__name__)

RADIUS_KM = 2.0
MAX_PLACES = 3
NEAREST = 3
DRIVE_ROWS = 3
PILLARS = ("infrastructure", "locality_life", "new_supply")   # rules, rates and the market are city-wide: no place to check
_PLACES = [(p, re.compile(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])"))
           for p in pune_places.PLACES for n in (p.name.lower(),) + tuple(p.aliases) if len(n) >= 5]


def km(a: Tuple[float, float], b: Tuple[float, float]) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def tracker_of(title: str) -> Optional[dict]:
    for slug, defn in trackers.definitions().items():
        try:
            if trackers.matches(defn, title):
                return {"slug": slug, "name": defn.get("name") or slug, "kind": defn.get("kind"), "places": trackers.place_slugs(defn)}
        except Exception:
            continue
    return None


def places_named(text: str) -> List[str]:
    """Page slugs of the Pune places a headline names, in the order named."""
    low = (text or "").lower()
    hits = []
    for p, rx in _PLACES:
        m = rx.search(low)
        if m and p.slug not in [s for s, _ in hits]:
            hits.append((p.slug, m.start()))
    return [s for s, _ in sorted(hits, key=lambda x: x[1])]


def places_for(doc: dict, tracker: Optional[dict]) -> List[str]:
    raw = doc.get("raw") or {}
    if tracker and tracker["places"]:
        return tracker["places"][:MAX_PLACES]
    named = places_named(raw.get("title", ""))
    if named:
        return named[:MAX_PLACES]
    out = []
    for a in (doc.get("relevance") or {}).get("areas") or []:
        p = pune_places.BY_KEY.get(a) or (pune_places.BY_SLUG.get(core_areas.BY_KEY[a].slug) if a in core_areas.BY_KEY else None)
        if p and p.slug not in out:
            out.append(p.slug)
    return out[:MAX_PLACES]


def nearby(docs: List[dict], centre: Tuple[float, float], reg: original.Register, today: str) -> dict:
    """Projects being built within RADIUS_KM of the centre: one row per page (group primaries), with the whole project's homes
    and dates when its page stands for several registrations (rule 11)."""
    rows = []
    for d in docs:
        if not d.get("page_slug") or d.get("cluster_primary") or not reg.homes(d):
            continue
        pin = reg.pin(d)
        if pin is None:
            continue
        dist = km(centre, pin)
        if dist > RADIUS_KM:
            continue
        scope = reg.scope(d, docs)
        last = (scope or {}).get("completion_last") if scope else original.day(d.get("completion_now"))
        if not last or last < today:
            continue
        homes = original.count((scope or {}).get("units_total")) if scope else original.count(d.get("units_total"))
        first = (scope or {}).get("completion_first") if scope else None
        rows.append({"name": reg.name(d), "slug": d["page_slug"], "path": paths.project_path(d), "km": round(dist, 1), "homes": homes or None,
                     "possession": first or last, "possession_to": last if first and first != last else None})
    rows.sort(key=lambda r: (r["km"], r["name"]))
    return {"projects": len(rows), "homes": sum(r["homes"] or 0 for r in rows), "nearest": rows[:NEAREST]}


def drive(view: Optional[dict]) -> Optional[dict]:
    com = ((view or {}).get("blocks") or {}).get("commute") or {}
    rows = [{"hub": r.get("hub"), "hub_slug": r.get("hub_slug"), "am": r.get("am"), "pm": r.get("pm"), "km": r.get("km")}
            for r in com.get("rows") or [] if r.get("hub") and r.get("am")][:DRIVE_ROWS]
    if not rows:
        return None
    return {"from": com.get("from") or "", "rows": rows, "updated": com.get("updated") or None}


def _numbers(text: str) -> set:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*", text or "")}


def record_check(d: dict, text: str, reg: original.Register) -> dict:
    """What one project's MahaRERA record says, and whether the report carries the same homes count and completion year."""
    homes, filed = original.count(d.get("units_total")), original.day(d.get("completion_now"))
    nums = _numbers(text)
    return {"regno": d["_id"], "name": reg.name(d), "slug": d.get("page_slug"),
            "path": paths.project_path(d) if d.get("page_slug") else None, "url": d.get("source_url") or None,
            "on_record": True, "homes": homes or None, "completion": filed,
            "report_matches": {"homes": (str(homes) in nums) if homes and re.search(r"\b(flats?|homes?|units?|apartments?)\b", text or "", re.I) else None,
                               "completion_year": (filed[:4] in nums) if filed else None},
            "status": d.get("maharera_status") or None}


def lines(out: dict) -> List[str]:
    """The check in sentences, written by code from the numbers above (for captions and readers of the JSON)."""
    said = []
    for p in out["places"]:
        if p["projects"]:
            said.append(f"{p['projects']} project{'s' if p['projects'] != 1 else ''} being built within {RADIUS_KM:g} km of the "
                        f"{p['name']} centre" + (f", {p['homes']:,} homes" if p["homes"] else "") + ", on our MahaRERA register.")
        if p["drive"]:
            r = p["drive"]["rows"][0]
            said.append(f"From the {p['name']} centre at 9 am, {r['hub']} is {r['am'][0]} to {r['am'][1]} minutes by car "
                        f"(Google, typical traffic).")
    for r in out["maharera"]:
        if not r["on_record"]:
            said.append(f"MahaRERA number {r['regno']} in the report is not on our register of Pune projects.")
            continue
        m = r["report_matches"]
        parts = []
        if m["homes"] is not None:
            parts.append(f"the homes count ({r['homes']}) {'matches' if m['homes'] else 'is not in the report'}")
        if m["completion_year"] is not None:
            parts.append(f"the filed completion year ({r['completion'][:4]}) {'matches' if m['completion_year'] else 'is not in the report'}")
        if parts:
            said.append(f"{r['name']} ({r['regno']}) on MahaRERA: " + "; ".join(parts) + ".")
    return said


async def build(store: Store, doc: dict, now: datetime, reg: original.Register, centre=None, area_view=None) -> Optional[dict]:
    """The item's `our_check`, or None when our records have nothing to add. `centre(db, place)` and `area_view(db, place)` are
    the neighbourhood module's reads (wiring.py); without them only the MahaRERA part is worked out."""
    raw = doc.get("raw") or {}
    if (raw.get("source") or "").strip().lower() == "maharera":
        return None
    title, text = raw.get("title", ""), f"{raw.get('title', '')}\n{raw.get('text', '')}"
    tracker = tracker_of(title)
    pillar = (doc.get("relevance") or {}).get("pillar")
    about_place = pillar in PILLARS or (tracker is not None and tracker.get("kind") == "project")
    docs = await store.shared_projects()
    today = original.today(now).isoformat()
    places = []
    for slug in (places_for(doc, tracker) if about_place else []):
        p = pune_places.BY_SLUG.get(slug)
        name = p.name if p else slug
        c = None
        if centre is not None:
            try:
                c = await centre(store.db, slug)
            except Exception:
                log.warning("newsroom our_check: centre of %s failed", slug, exc_info=True)
        near = nearby(docs, (float(c[0]), float(c[1])), reg, today) if c else {"projects": 0, "homes": 0, "nearest": []}
        view = None
        if area_view is not None:
            try:
                view = await area_view(store.db, slug)
            except Exception:
                log.warning("newsroom our_check: research of %s failed", slug, exc_info=True)
        dr = drive(view)
        if near["projects"] or dr:
            places.append({"place": slug, "name": name, "radius_km": RADIUS_KM, **near, "drive": dr})
    by_id: Dict[str, dict] = {d["_id"]: d for d in docs}
    named = list(reg_text.regnos_in(text))
    named += [p["_id"] for p in await store.projects_named_by(doc["_id"]) if p["_id"] not in named]
    records = [record_check(by_id[r], text, reg) if r in by_id else {"regno": r, "on_record": False} for r in named[:5]]
    if not places and not records:
        return None
    out = {"as_of": today, "tracker": {"slug": tracker["slug"], "name": tracker["name"]} if tracker else None,
           "places": places, "maharera": records,
           "sources": [{"name": "MahaRERA register", "url": None}]
           + ([{"name": "Google Routes, typical traffic", "url": None}] if any(p["drive"] for p in places) else [])}
    out["lines"] = lines(out)
    return out


def records_of(check: dict) -> List[dict]:
    """The MahaRERA records an analysis stands on, for the item's `records`."""
    return [{"kind": "maharera", "regno": r["regno"], "name": r.get("name") or r["regno"], "url": r.get("url"),
             # the page's final address (core/paths.py), never /projects/<slug>, which answers 308 to it
             "page": r.get("path") or (paths.project_path_for(r["slug"], None) if r.get("slug") else None)}
            for r in check.get("maharera") or [] if r.get("on_record")]
