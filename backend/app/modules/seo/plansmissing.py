"""Which project pages still have no floor plan or no photo, in the order our area pages show them (docs/plan/project-pages.md,
"Floor plans").

An area page's top list is what buyers open first, so its projects come first and the rest of the area follows by name. Buyers'
asks are shown on each row and do not move it (owner, 2026-12-25). Each row names the builder and the builder's site, so the
owner can ask a builder who already gave permission. Sits here because the order is the area pages' own (facets.members).
- missing(db, now, place)  the list, for one place or for our own areas
- week_line(found)         the weekly note's sentence (note.py)
- ranked(docs, now)        {registration: its place in that order}, for the daily plan finder (wired in wiring.py)
"""
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import urlparse

from app.core import paths
from app.modules.areastats import cardphotos, planlibrary
from app.modules.areastats.hubs import _primaries, link_name
from app.modules.areastats.pages import buyable, homes, indexable
from app.modules.areastats.profile import public as profile_public
from app.modules.newsroom.store import Store
from app.modules.projectphotos.service import hidden_urls, planned

from .facets import FOCUS, Facet, builder_name, members, place_key, place_name


def _area_order(place: str, prim: List[dict], docs: List[dict], now: datetime) -> List[dict]:
    """The place's projects a buyer can still buy a home in: its top list as the page ranks it, then the others by name."""
    top = [d for d, _ in members(Facet(place, "top"), prim, now, docs)]
    seen = {d["_id"] for d in top}
    rest = [d for d in prim if d.get("pune_place") == place and d["_id"] not in seen and indexable(d) and homes(d) and buyable(d, now.date())]
    return top + sorted(rest, key=lambda d: link_name(d).lower())


def _builder_site(doc: dict) -> Optional[str]:
    """The builder's own site for the project, where the reader found one; never a portal's."""
    for r in (doc.get("profile") or {}).get("read") or []:
        if r.get("official") and r.get("url"):
            return urlparse(r["url"]).netloc or None
    return None


async def missing(db, now: datetime, place: Optional[str] = None) -> dict:
    """{projects, no_plans, no_photos, rows: [{rank, place, name, regno, path, missing: [plans|photos], builder, builder_site,
    asked_on}]} for one place (key or slug), or for our own areas in their order."""
    docs = await Store(db).shared_projects()
    prim = _primaries(docs)
    listed = [(p, i, d) for p in ([place_key(place)] if place else FOCUS) for i, d in enumerate(_area_order(p, prim, docs, now), 1)]
    regnos = [str(d["_id"]) for _, _, d in listed]
    lead, hidden, plans = await cardphotos.lead_pictures(db, regnos), await hidden_urls(db, regnos), await planned(db, regnos)
    rows = []
    for p, rank, d in listed:
        key = str(d["_id"])
        shown, gone = profile_public(d.get("profile"), doc=d) or {}, hidden.get(key, set())
        left = lambda pics: any(x.get("url") not in gone for x in pics or [])   # noqa: E731
        lacks = [w for w, have in (("plans", key in plans or left(shown.get("plans")) or left(planlibrary.public(d))),
                                   ("photos", lead.get(key) or left(shown.get("photos")))) if not have]
        if lacks:
            asked = d.get("brochure_wanted_at")
            rows.append({"rank": rank, "place": place_name(p, docs), "name": link_name(d), "regno": d.get("regno") or key,
                         "path": paths.project_path(d), "missing": lacks, "builder": builder_name(d), "builder_site": _builder_site(d),
                         "asked_on": asked.date().isoformat() if isinstance(asked, datetime) else None,
                         "why": str((d.get("profile") or {}).get("pictures") or "")[:200] or None})
    return {"projects": len(listed), "no_plans": sum("plans" in r["missing"] for r in rows),
            "no_photos": sum("photos" in r["missing"] for r in rows), "rows": rows}


def week_line(found: dict) -> str:
    """"Floor plans: 212 of 340 projects in our areas have none, 40 have no photo. First to get: A (Baner), B (Kharadi)." """
    if not found["projects"]:
        return ""
    first = sorted((r for r in found["rows"] if "plans" in r["missing"]), key=lambda r: r["rank"])[:3]
    names = ", ".join(f"{r['name'][:40]} ({r['place']})" for r in first)
    return (f"Floor plans: {found['no_plans']:,} of {found['projects']:,} projects in our areas have none; {found['no_photos']:,} have no photo."
            + (f" First to get: {names}." if names else "") + " Ask for plans_missing.")


def ranked(docs: List[dict], now: datetime) -> Dict[str, int]:
    """{record id: its place in the area pages' order}, our areas first: the daily plan finder reads projects in it."""
    prim = _primaries(docs)
    out: Dict[str, int] = {}
    for rank_in_area in _rounds([_area_order(p, prim, docs, now) for p in FOCUS]):
        out.setdefault(str(rank_in_area["_id"]), len(out))
    return out


def _rounds(areas: List[List[dict]]) -> List[dict]:
    """Every area's first project, then every area's second: one long area must not hold the finder back from the others."""
    return [a[i] for i in range(max(map(len, areas), default=0)) for a in areas if i < len(a)]
