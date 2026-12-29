"""Project cards for the chat when none of the agent's own listings fits (owner, 2026-10-20, a real chat: the bot said 'no homes in Kharadi'
while our site has 132 active Kharadi project pages).

Two sources, in this order:
  agent_projects   projects an agent brought with their own price sheet: a size that fits the BHK and budget shows its price
  the register     our MahaRERA project pages in the buyer's area (active, homes still open, not finished long ago, never lapsed,
                   in abeyance or deregistered): those that fit their size and budget on a published price first, then those on
                   MahaRERA's time (date not passed, not moved 2 years later), then the owner's banner picks, then the hottest.
                   Same rule as the home plan: a published price for that size above the budget, or a sheet with only other sizes,
                   leaves the project out. A project with no published price stays, with no price and no claim that it fits.

Never on a card: a MHADA project. The bot stays silent on MHADA (owner, 2026-10-20), and the hottest project in Kharadi on 2026-11-06 was one.

A card has the listing card's shape (chat.service.card) plus kind "project", so the website widget and WhatsApp's card_lines draw it
unchanged; `locality` carries the area and the filed completion month, which the widget shows under the title.
"""
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from app.core import areas as area_registry
from app.core import pune_places
from app.modules.areastats import hot, hubs, pages, prices, spotlight
from app.modules.areastats.areamap import card_pictures
from app.platform.text import money
from app.core import paths

log = logging.getLogger(__name__)

MAX_CARDS = 3
BUDGET_SLACK = 1.1   # a home up to 10% over the stated top is still worth showing
MHADA = re.compile(r"\bmhada\b", re.I)
PUBLISHED = "the asking price published online"


@dataclass(frozen=True)
class Where:
    """The buyer's area as the register files it: one of our 8 areas (`locality`), else any Pune place (`pune_place`). A real chat
    (2026-11-30) asked for 2 BHK in Ravet at 50-80 lakh and was told we had nothing, with 39 priced Ravet pages that fit."""
    key: str
    name: str
    field: str   # the project field that carries `key`

    def holds(self, locality: str) -> bool:
        """Whether a free-text locality (an agent project's) names this place."""
        if self.field == "locality":
            found = area_registry.named_in(locality or "")
            return bool(found) and found[0].key == self.key
        hit = pune_places.in_search(locality or "")
        return bool(hit) and hit[0].key == self.key


def _area(req: dict) -> Optional[Where]:
    for name in req.get("localities") or []:
        found = area_registry.named_in(name) or ((area_registry.get(name),) if area_registry.get(name) else ())
        if found:
            return Where(found[0].key, found[0].name, "locality")
    for name in req.get("localities") or []:
        place = pune_places.BY_KEY.get((name or "").strip().lower().replace(" ", "_").replace("-", "_")) or             (pune_places.in_search(name or "") or (None,))[0]
        if place:
            return Where(place.key, place.name, "pune_place")
    return None


def _month(day: Optional[str]) -> Optional[str]:
    if not day:
        return None
    y, m = day[:4], int(day[5:7])
    return f"{pages._MONTHS[m - 1]} {y}"


def _fits(conf: dict, req: dict) -> bool:
    bhk, hi, lo = req.get("bhk"), req.get("budget_max_inr"), req.get("budget_min_inr")
    if bhk and conf.get("bhk") and abs(float(conf["bhk"]) - float(bhk)) > 0.5:
        return False
    price = conf.get("price_inr")
    if hi and isinstance(price, int) and price > hi * BUDGET_SLACK:
        return False
    if lo and isinstance(price, int) and price < lo * 0.7:
        return False
    return True


async def _agent_project_cards(db, area: Where, req: dict) -> List[dict]:
    out = []
    for p in await db.get_collection("agent_projects").find({}).to_list(200):
        if not area.holds(p.get("locality") or ""):
            continue
        fit = [c for c in p.get("configurations") or [] if _fits(c, req)]
        if not fit or not p.get("rera_no"):
            continue
        page = await pages.page_for(db, p["rera_no"])
        if not page or pages.status_flag(await pages.Store(db).project(p["rera_no"].strip().upper()) or {}):
            continue   # lapsed, in abeyance or deregistered on MahaRERA: never suggested, whoever brought it
        best = min(fit, key=lambda c: c.get("price_inr") or 10 ** 12)
        price = best.get("price_inr")
        when = _month(f"{p['possession_target']}-01") if (p.get("possession_target") or "")[:7].count("-") == 1 else None
        out.append({"id": f"project-{p['rera_no']}", "kind": "project", "title": (p.get("name") or "Project")[:90],
                    "locality": " · ".join(x for x in (area.name, f"possession {when}" if when else None) if x),
                    "bhk": best.get("bhk"), "carpet_sqft": best.get("carpet_sqft"),
                    "price_text": money(price) if isinstance(price, int) else None, "price_inr": price if isinstance(price, int) else None,
                    "sample": False, "url": page["path"], "image_url": None, "priced": isinstance(price, int)})
    return out


LATE_MONTHS = 24   # a builder who moved the filed completion date two years or more later is shown after those on time


def _sound(d: dict, now: datetime) -> bool:
    """Shown ahead of the rest: on MahaRERA's time so far, its filed date not yet passed and not moved two years or more later
    (18 Dec 2026 review: the chat ranked only by fit, banner and heat, so a long-late project could lead)."""
    later = pages.months_later(d)
    return not pages.completion_passed(d, now.date()) and not (later is not None and later >= LATE_MONTHS)


def _wants_shop(req: dict) -> bool:
    return req.get("unit_kind") in ("shop", "office", "commercial")


def _sells(d: dict, req: dict) -> bool:
    """A shop or office buyer sees projects with shops or offices; anyone else never a project with no home in it (96 Arrcade).
    What the filing does not say counts as homes, as it did."""
    return pages.use(d) in (pages.COMMERCIAL, pages.MIXED) if _wants_shop(req) else pages.homes(d)


def _price(d: dict, req: dict, floors: dict, now: datetime) -> Tuple[bool, Optional[int]]:
    """(may it be shown to this buyer, the price to show), from the prices the project page publishes."""
    if _wants_shop(req):
        return True, None   # the published figures are homes' prices: a shop or office is never quoted one
    rows = (prices.homes_only(prices.public(d.get("prices"), now), prices.floor_for(d, floors)) or {}).get("rows") or []
    if not rows:
        return True, None
    bhk, hi = req.get("bhk"), req.get("budget_max_inr")
    if bhk:
        rows = [r for r in rows if r["bhk"] == prices.size_of(f"{float(bhk):g} BHK")]
        if not rows:
            return False, None
    low = min(r["from_inr"] for r in rows)
    return not (hi and low > hi * BUDGET_SLACK), low


def _open(d: dict) -> bool:
    left = pages.open_homes(d)
    return left is None or left >= pages.OPEN_MIN


def _picture(d: dict) -> Optional[str]:
    """Its first picture a card may show, else the builder's logo (areamap.card_pictures: never one copied from another site)."""
    pic = card_pictures(d)
    return next((p["url"] for p in pic["photos"]), None) or (pic.get("logo") or {}).get("url")


async def _register_cards(db, area: Where, req: dict, skip: set, now: datetime) -> List[dict]:
    every = await pages.Store(db).shared_projects()   # through areastats: chat may not import newsroom (.importlinter)
    served = {d["_id"] for d in every if pages.can_host(d)}
    docs = [d for d in every if d.get(area.field) == area.key and pages.can_host(d) and d.get("cluster_primary") not in served
            and not pages.is_old(d) and not pages.status_flag(d) and _sells(d, req) and (_open(d) or _wants_shop(req)) and (d.get("regno") or d["_id"]) not in skip
            and not any(MHADA.search(n or "") for n in (d.get("name"), pages.names(d)[0]))]
    floors = prices.overall_floors(docs, now)
    # the owner's picks lead only for a buyer who has said nothing: a banner note is no fit for a size or budget
    picked = {it["slug"]: it.get("note") for it in (await spotlight.get_config(db))["items"]} if not (req.get("bhk") or req.get("budget_max_inr")) else {}
    live = await spotlight.picked_slugs(db, now) if picked else set()
    found = []
    for d in docs:
        ok, price = _price(d, req, floors, now)
        if ok:
            found.append((d, price))
    wanted = bool(req.get("bhk") or req.get("budget_max_inr"))
    found.sort(key=lambda x: (bool(wanted and x[1]), _sound(x[0], now), x[0].get("page_slug") in live, x[0].get("hot_score") or 0,
                              pages._count(x[0].get("units_total")) or 0), reverse=True)
    out = []
    for d, price in found[:MAX_CARDS]:
        when = _month(pages._day(d.get("completion_now")))
        note = picked.get(d.get("page_slug")) if d.get("page_slug") in live else None
        fact = {"fact": note, "source": "our team"} if note else hubs.fact_line(d, now)
        out.append({"id": f"project-{d.get('regno') or d['_id']}", "kind": "project", "title": pages.names(d)[0][:90],
                    "locality": " · ".join(x for x in (area.name, f"MahaRERA completion {when}" if when else None) if x),
                    "bhk": None, "carpet_sqft": None, "price_text": f"from {money(price)}" if price else None, "price_inr": price,
                    "price_note": PUBLISHED if price else None, "sample": False, "url": paths.project_path(d), "image_url": _picture(d),
                    "priced": bool(price), "hot": (d.get("hot_score") or 0) >= hot.HOT_MIN or d.get("page_slug") in live, **fact})
    return out


async def places_with_pages(db) -> set:
    """Keys of the Pune places whose page (/projects/area/<slug>) exists: those our register files at least one project under.
    11 of the 91 places outside our 8 areas had none on 2026-11-30 (Yerwada, Kesnand, NIBM...), and their page is a 404."""
    try:
        return {d["pune_place"] for d in await pages.Store(db).shared_projects() if d.get("pune_place") and pages.can_host(d)}
    except Exception as e:   # a link is a help, never a reason to drop the buyer's message
        log.info("places with pages failed: %s", type(e).__name__)
        return set()


async def project_cards(db, req: dict, now: Optional[datetime] = None) -> List[dict]:
    """Up to three project cards in the buyer's area, priced agent projects that fit first; [] without a known area or on any failure."""
    if req.get("transaction") == "rent":
        return []
    area = _area(req)
    if area is None:
        return []
    try:
        cards = [] if _wants_shop(req) else await _agent_project_cards(db, area, req)   # an agent project lists homes by BHK
        if len(cards) < MAX_CARDS:
            cards += await _register_cards(db, area, req, {c["id"].removeprefix("project-") for c in cards}, now or datetime.now(timezone.utc))
        return cards[:MAX_CARDS]
    except Exception as e:   # cards are a help, never a reason to drop the buyer's message
        log.info("project cards failed: %s", type(e).__name__)
        return []
