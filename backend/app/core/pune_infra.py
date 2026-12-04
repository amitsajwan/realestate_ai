"""Reference facts for the trackers of big Pune projects: the villages a road runs through, where an airport site is, a metro
line's stations. What buyers search beside the news ("pune ring road villages list", "purandar airport location map", "line 3
stations list", Google Trends 2026-12-04) and what a tracker can show with a map of its own and our projects near it.

Kept by hand in `data/infra/<tracker slug>.json`, one reviewed edit at a time, never written by code: each fact and each place
names its source (`sources[].id`), and the file says the day it was checked (`checked_on`). A place gets a position only when one
was checked (MSRDC's own coordinates, or the OpenStreetMap village inside the right taluka); a village we could not place is
listed without one, never pinned at a guess. Metro Line 3 comes from `pune_metro` (its stations, positions and statuses), so
there is one list of stations. Here in `core` so the newsroom (the tracker page) and areastats (projects near) both read it.
"""
import json
import logging
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from app.core import pune_metro

log = logging.getLogger(__name__)

DATA = Path(__file__).with_name("data") / "infra"
STALE_DAYS = 90          # older than this, the page still shows the facts with their date, and the check (`stale`) names it
KINDS = ("village", "end", "site", "station")
LINE_3 = "pune-metro-line-3"


class InfraError(ValueError):
    pass


def check(d: dict, today: Optional[date] = None) -> dict:
    """The file as it may go on a page, or InfraError: every fact and place has a known source, a position has both numbers
    and lies in Pune district, and the check date is a real day not in the future."""
    today = today or date.today()
    try:
        checked = date.fromisoformat(str(d.get("checked_on")))
    except ValueError:
        raise InfraError(f"{d.get('slug')}: checked_on is not a date")
    if checked > today:
        raise InfraError(f"{d.get('slug')}: checked_on {checked} is in the future")
    ids = {s.get("id") for s in d.get("sources") or []}
    if not ids or not all(s.get("name") and str(s.get("url", "")).startswith("http") for s in d["sources"]):
        raise InfraError(f"{d.get('slug')}: every source needs a name and a link")
    for f in d.get("facts") or []:
        if f.get("source") not in ids or not f.get("label") or not f.get("value"):
            raise InfraError(f"{d.get('slug')}: fact {f.get('label')!r} has no known source")
    for p in d.get("points") or []:
        if p.get("source") not in ids or p.get("kind") not in KINDS or not p.get("name"):
            raise InfraError(f"{d.get('slug')}: place {p.get('name')!r} has no known source or kind")
        has = [p.get("lat") is not None, p.get("lng") is not None]
        if any(has) and not all(has):
            raise InfraError(f"{d.get('slug')}: place {p['name']!r} has half a position")
        if all(has) and not (17.8 < float(p["lat"]) < 19.4 and 73.3 < float(p["lng"]) < 75.2):
            raise InfraError(f"{d.get('slug')}: place {p['name']!r} is outside Pune district")
    return d


@lru_cache(maxsize=1)
def _files() -> Dict[str, dict]:
    out = {}
    for path in sorted(DATA.glob("*.json")):
        try:
            d = check(json.loads(path.read_text(encoding="utf-8")))
            out[d["slug"]] = d
        except (ValueError, KeyError) as e:   # a bad edit hides that one section, never the tracker page
            log.warning("pune_infra: %s left out: %s", path.name, e)
    return out


def _line3() -> dict:
    stations = [s for s in pune_metro.STATIONS if s.line == "3"]
    open_n = sum(1 for s in stations if s.running)
    return {
        "slug": LINE_3, "checked_on": pune_metro.CHECKED_ON,
        "heading": "Metro Line 3 stations",
        "intro": f"Line 3 runs from Hinjawadi towards Shivajinagar. Our station list has {open_n} of its {len(stations)} stations open "
                 f"as of {pune_metro.CHECKED_ON}; the status above may be newer. Positions are the stations' OpenStreetMap points.",
        "sources": [{"id": "metro", "name": pune_metro.LINE_3, "url": "https://www.openstreetmap.org", "read_on": pune_metro.CHECKED_ON}],
        "facts": [{"label": "Stations", "value": f"{len(stations)}", "source": "metro"},
                  {"label": "Open in our list", "value": f"{open_n}", "source": "metro"}],
        "unit": "",
        "points": [{"name": s.name, "kind": "station", "status": "open" if s.running else "not open yet", "lat": s.lat, "lng": s.lon,
                    "source": "metro"} for s in stations],
    }


def get(slug: str) -> Optional[dict]:
    """A tracker's reference section, or None when it has none."""
    return _line3() if slug == LINE_3 else _files().get(slug)


def placed(d: dict) -> List[dict]:
    """The places with a checked position."""
    return [p for p in d.get("points") or [] if p.get("lat") is not None and p.get("lng") is not None]


def centre(d: dict) -> Optional[tuple]:
    """The middle of the places named in `centre_of` (an airport site), for distances; None when it has none."""
    names = set(d.get("centre_of") or [])
    pts = [p for p in placed(d) if p["name"] in names]
    if not pts:
        return None
    return (round(sum(p["lat"] for p in pts) / len(pts), 5), round(sum(p["lng"] for p in pts) / len(pts), 5))


def stale(d: dict, today: Optional[date] = None) -> bool:
    """True when the facts were last checked more than STALE_DAYS ago: the page shows their date, the owner gets the check."""
    return ((today or date.today()) - date.fromisoformat(d["checked_on"])).days > STALE_DAYS


def public(slug: str) -> Optional[dict]:
    """The section as the site shows it: heading, intro, facts with their source names, places (with a position or not), the
    sources and the check date."""
    d = get(slug)
    if d is None:
        return None
    names = {s["id"]: s["name"] for s in d["sources"]}
    c = centre(d)
    return {
        "heading": d["heading"], "intro": d["intro"], "checked_on": d["checked_on"], "unit": d.get("unit", ""),
        "facts": [{"label": f["label"], "value": f["value"], "source": names[f["source"]]} for f in d.get("facts") or []],
        "points": [{k: p[k] for k in ("name", "kind", "value", "status", "lat", "lng") if p.get(k) is not None} for p in d["points"]],
        "centre": {"lat": c[0], "lng": c[1]} if c else None,
        "sources": [{"name": s["name"], "url": s["url"], "read_on": s.get("read_on")} for s in d["sources"]],
    }
