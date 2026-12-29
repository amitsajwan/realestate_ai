"""The project page a lead is about, as Studio's Leads show it: its name, its full address, and its price range (owner,
2026-12-05: "in leads always show the full project url"; "if the project has the price, put the same on the lead header, the
range, expected ... even if we don't get it from the buyer").

The price is the one the project page shows, in the same order of trust (prices.for_chat, which the WhatsApp bot quotes):
  - sheet: an agent's live listing of the project (its price sheet), which the page leads with; 15 Dec 2026, a lead's header said
    "Expected ₹1.02 Cr (2 BHK)" from the sites while the bot had told the buyer the page's "2 BHK from ₹97 Lakh";
  - checked: the published asked prices (prices.public: the builder's site, or two sites agreeing), lowest to highest;
  - idea: where none is published, the rounded band one site's price gives (priceidea.band), as the page's "price idea" says it.
None when the page shows neither. Per size too, so a lead who asked for a 2 BHK reads the 2 BHK range.
"""
from datetime import datetime
from typing import Dict, Iterable, List, Optional

from app.core import brand, paths
from app.core.areas import BY_KEY
from app.modules.listings import homes as listing_homes, projectlive
from app.modules.newsroom.store import Store

from . import pages, priceidea, prices

FIELDS = {"regno": 1, "cluster_id": 1, "name": 1, "promoter": 1, "group_name": 1, "marketed_name_override": 1, "page_slug": 1, "old_slugs": 1, "pune_place": 1,
          "pune_place_name": 1, "locality": 1, "prices": 1, "project_type": 1, "building_totals": 1, "home_sizes": 1}


def sheet_range(listing: Optional[dict]) -> Optional[dict]:
    """{kind: "checked", low, high, rows} from an agent's live listing of the project, as the page's price sheet shows it; None for a
    rent or a listing without prices."""
    if not listing or listing.get("transaction") == "rent":
        return None
    by: Dict[str, List[int]] = {}
    for r in listing_homes.rows(listing):
        if r.get("price_inr") and r["label"] != "Home":
            by.setdefault(r["label"], []).append(int(r["price_inr"]))
    if not by:
        return None
    sized = [{"bhk": k, "low": min(v), "high": max(v)} for k, v in by.items()]
    return {"kind": "checked", "low": min(r["low"] for r in sized), "high": max(r["high"] for r in sized), "rows": sized}


def price_range(doc: dict, now: Optional[datetime] = None, sheet: Optional[dict] = None) -> Optional[dict]:
    """{kind: checked | idea, low, high, rows: [{bhk, low, high}]} of a project's prices, or None. `sheet`: the project's best live
    listing (projectlive.best), whose prices lead as they do on the page."""
    from_sheet = sheet_range(sheet)
    if from_sheet:
        return from_sheet
    shown = prices.public(doc.get("prices"), now)
    rows = [r for r in (shown or {}).get("rows") or [] if r.get("bhk") != "Plot"]
    if rows:
        sized = [{"bhk": r["bhk"], "low": r["from_inr"], "high": r.get("to_inr") or r["from_inr"]} for r in rows]
        return {"kind": "checked", "low": min(r["low"] for r in sized), "high": max(r["high"] for r in sized),
                "rows": [r for r in sized if r["bhk"] != "All homes"]}
    ideas = prices.ideas(doc.get("prices"), now)
    if not ideas:
        return None
    sized = [{"bhk": r["bhk"], **dict(zip(("low", "high"), priceidea.band(r["from_inr"], r.get("to_inr"))))} for r in ideas]
    return {"kind": "idea", "low": min(r["low"] for r in sized), "high": max(r["high"] for r in sized), "rows": sized}


async def page_links(db, slugs: Iterable[Optional[str]], now: Optional[datetime] = None) -> Dict[str, dict]:
    """{slug: {name, url, price}} for project page slugs (a renamed page's old slug too), in one read. Unknown slugs are left out."""
    want: List[str] = [s for s in dict.fromkeys(slugs) if s]
    if not want:
        return {}
    out: Dict[str, dict] = {}
    store = Store(db)
    docs = [d async for d in store.projects.find({"$or": [{"page_slug": {"$in": want}}, {"old_slugs": {"$in": want}}]}, FIELDS)]
    # the registrations of each project's cluster: an agent's sheet on any of them is the page's (prices.for_chat)
    clusters = [d["cluster_id"] for d in docs if d.get("cluster_id")]
    members: Dict[str, List[str]] = {}
    parts: Dict[str, List[dict]] = {}
    if clusters:
        async for m in store.projects.find({"cluster_id": {"$in": clusters}}, {**FIELDS, "regno": 1, "cluster_id": 1}):
            members.setdefault(m["cluster_id"], []).append(m.get("regno") or m["_id"])
            parts.setdefault(m["cluster_id"], []).append(m)
    regnos_of = {d["_id"]: list(dict.fromkeys([d.get("regno") or d["_id"], *members.get(d.get("cluster_id") or "", [])])) for d in docs}
    live = await projectlive.live_for_projects(db, [r for rs in regnos_of.values() for r in rs])
    for doc in docs:
        sheet = projectlive.best([x for r in regnos_of[doc["_id"]] for x in live.get(r, [])])
        area = BY_KEY.get(doc.get("locality") or "")
        use = pages.project_use(parts.get(doc.get("cluster_id") or "") or [doc])
        # the published figures are homes' prices: never put beside a lead on shops and offices
        price = sheet_range(sheet) if use == pages.COMMERCIAL else price_range(doc, now, sheet)
        link = {"name": pages.names(doc)[0], "url": brand.site() + paths.project_path(doc), "price": price, "use": use,
                "area": area.name if area else (doc.get("pune_place_name") or None)}
        for s in [doc.get("page_slug"), *(doc.get("old_slugs") or [])]:
            if s in want:
                out.setdefault(s, link)
    return out
