"""The project page a lead is about, as Studio's Leads show it: its name, its full address, and its price range (owner,
2026-12-05: "in leads always show the full project url"; "if the project has the price, put the same on the lead header, the
range, expected ... even if we don't get it from the buyer").

The price is the one the project page shows, in the same order of trust:
  - checked: the published asked prices (prices.public: the builder's site, or two sites agreeing), lowest to highest;
  - idea: where none is published, the rounded band one site's price gives (priceidea.band), as the page's "price idea" says it.
None when the page shows neither. Per size too, so a lead who asked for a 2 BHK reads the 2 BHK range.
"""
from datetime import datetime
from typing import Dict, Iterable, List, Optional

from app.core import brand, paths
from app.modules.newsroom.store import Store

from . import pages, priceidea, prices

FIELDS = {"name": 1, "promoter": 1, "group_name": 1, "marketed_name_override": 1, "page_slug": 1, "old_slugs": 1, "pune_place": 1,
          "locality": 1, "prices": 1}


def price_range(doc: dict, now: Optional[datetime] = None) -> Optional[dict]:
    """{kind: checked | idea, low, high, rows: [{bhk, low, high}]} of a project's prices, or None."""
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
    async for doc in Store(db).projects.find({"$or": [{"page_slug": {"$in": want}}, {"old_slugs": {"$in": want}}]}, FIELDS):
        link = {"name": pages.names(doc)[0], "url": brand.site() + paths.project_path(doc), "price": price_range(doc, now)}
        for s in [doc.get("page_slug"), *(doc.get("old_slugs") or [])]:
            if s in want:
                out.setdefault(s, link)
    return out
