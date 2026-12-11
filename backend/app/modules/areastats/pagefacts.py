"""Figures a project page shows beside the MahaRERA record (docs/plan/project-page-v2.md, "Contract between the backend view and
the page"): the area's ₹ per sq ft, homes booked lately, straight-line distance to work hubs, whether a web count is the whole
project's or this registration's, and the sizes a compared project is priced for.

Code only, from what areastats.pages already loaded for the request: no reads of its own, no model. Each answers None (or [])
when the facts are not there, and the page then shows nothing.
"""
import math
from datetime import date, datetime, timedelta, timezone
from statistics import median
from typing import Any, Iterable, List, Optional

from app.core.work_hubs import HUBS

AREA_RATE_MIN = 3        # other projects with a priced size before an area's rate is stated
SALES_WINDOW_DAYS = 90   # the oldest booking reading this far before the latest is the start
SALES_MIN_DAYS = 14      # two readings closer than this say too little about pace
COMMUTE_KM = 25          # hubs farther than this are not anyone's daily commute
COMMUTE_MAX = 4
# web facts that count something MahaRERA also counts for a registration, and the MahaRERA figure (pages.details) they meet
COUNTS = {"towers": "towers", "homes_total": "units_total"}
# a site's "highest floors" this far under MahaRERA's tallest filed tower is another building or a misreading, not the habitable
# floors a builder counts where MahaRERA files sanctioned ones (Neco Park Central: 18 habitable); Godrej Ivara's "up to 30 floors"
# beside 43 filed was shown until 2026-11-13
FLOORS_LOW = 0.8


TAXES = 0.12         # GST 5% (a home being built) + stamp duty 7%: what a before-taxes price lacks against an all-inclusive one
ALL_IN_RATE = 1 + TAXES   # a before-taxes rate on the all-inclusive footing; registration is too small per sq ft
# the rates the law fixes, as frontend lib/site/allin.ts states them (the page works the split back out with the same ones)
GST_BUILDING = 0.05
GST_AFFORDABLE = 0.01          # a home up to ₹45 L and 90 sq m carpet (Pune is outside the six metro cities)
AFFORDABLE_MAX_INR = 4_500_000
AFFORDABLE_MAX_SQFT = 968
STAMP_DUTY = 0.07              # inside PMC and PCMC: 5% duty, 1% local body tax, 1% metro cess
REGISTRATION = 0.01
REGISTRATION_CAP = 30_000


def add_taxes(base: int, sqft: Optional[int] = None, plot: bool = False) -> int:
    """A before-taxes price with GST, stamp duty and registration added, at the rates the law fixes: GST 1% for an affordable
    home (up to ₹45 L with a known size up to 90 sq m), else 5%; none on a plot, which is land. A home past its completion date
    may owe no GST once the builder has the occupancy certificate, which no record here says, so it is counted: the page's
    "all in" never comes out lower than what a buyer pays. frontend lib/site/allin.ts insideAllIn works the same split back out."""
    if plot:
        gst = 0.0
    elif base <= AFFORDABLE_MAX_INR and sqft and 0 < sqft <= AFFORDABLE_MAX_SQFT:
        gst = GST_AFFORDABLE
    else:
        gst = GST_BUILDING
    return int(round(base * (1 + gst + STAMP_DUTY) + min(REGISTRATION * base, REGISTRATION_CAP)))


def all_in(inr: int, included: bool, sqft: Optional[int] = None) -> int:
    """A price on the all-inclusive footing: as it is when the site says so, else with the taxes added (`add_taxes`). Anything
    that compares projects by price uses this one footing: since 2026-11-30 most read prices are all-inclusive, and a
    before-taxes price beside them looked 12% cheaper than it is."""
    return inr if included else add_taxes(inr, sqft)


def rate_of(shown: Optional[dict]) -> Optional[float]:
    """One project's ₹ per sq ft, all inclusive: the median of its published sizes that state one (prices.public rows'
    per_sqft), a before-taxes rate raised by the taxes, so an area's rate sets projects side by side on one footing."""
    rates = [r["per_sqft"] * (1 if r.get("all_in") else ALL_IN_RATE) for r in (shown or {}).get("rows") or [] if r.get("per_sqft")]
    return median(rates) if rates else None


def area_rate(place: Optional[str], others: Iterable[Optional[dict]]) -> Optional[dict]:
    """{place, per_sqft, projects}: the median of the other projects' own rates, so a project with many sizes counts once;
    None under AREA_RATE_MIN projects with a rate (too few to call it the area's)."""
    rates = [r for r in (rate_of(s) for s in others) if r is not None]
    if not place or len(rates) < AREA_RATE_MIN:
        return None
    return {"place": place, "per_sqft": int(round(median(rates))), "projects": len(rates)}


def _when(v: Any) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    return None


def sales(doc: dict) -> Optional[dict]:
    """{booked, days, since}: homes booked between the oldest `booked_history` reading within SALES_WINDOW_DAYS of the latest
    and the latest (areastats.refresh keeps a dated reading each time the count changes). None without two readings at least
    SALES_MIN_DAYS apart, or when the count did not go up (cancellations, a corrected record)."""
    hist = sorted(((t, h["booked"]) for h in doc.get("booked_history") or []
                   if isinstance(h, dict) and (t := _when(h.get("at"))) is not None
                   and isinstance(h.get("booked"), int) and not isinstance(h.get("booked"), bool)), key=lambda x: x[0])
    if len(hist) < 2:
        return None
    last_at, last = hist[-1]
    base = next(((t, b) for t, b in hist
                 if last_at - timedelta(days=SALES_WINDOW_DAYS) <= t <= last_at - timedelta(days=SALES_MIN_DAYS)), None)
    if base is None or last - base[1] <= 0:
        return None
    return {"booked": last - base[1], "days": (last_at - base[0]).days, "since": base[0].date().isoformat()}


def sales_of(docs: List[dict]) -> Optional[dict]:
    """sales() for a project in several registrations: homes booked lately summed over the registrations that have them, over
    the longest window among them (each registration keeps its own dated readings). None when none went up."""
    each = [s for d in docs if (s := sales(d))]
    if not each:
        return None
    # each count rose inside its own window, so the sum rose inside the span from the earliest start to the latest end
    starts = [date.fromisoformat(s["since"]) for s in each]
    end = max(st + timedelta(days=s["days"]) for st, s in zip(starts, each))
    return {"booked": sum(s["booked"] for s in each), "days": (end - min(starts)).days, "since": min(starts).isoformat()}


READINGS_SHOWN = 12   # booking readings a page shows: a year at one change a month


def booked_readings(doc: dict) -> List[dict]:
    """[{on, booked}]: the dated homes-booked counts we read from MahaRERA (`booked_history`), oldest first, one per day (the
    day's last), the latest READINGS_SHOWN. [] with fewer than two days: one reading is not a history. MahaRERA shows only
    today's count, so these readings are ours alone (docs/plan/seo-system.md 8b, H1)."""
    by_day = {}
    for h in doc.get("booked_history") or []:
        t = _when(h.get("at")) if isinstance(h, dict) else None
        if t is not None and isinstance(h.get("booked"), int) and not isinstance(h.get("booked"), bool):
            by_day[t.date().isoformat()] = (t, h["booked"])
    rows = [{"on": day, "booked": b} for day, (_, b) in sorted(by_day.items())]
    return rows[-READINGS_SHOWN:] if len(rows) >= 2 else []


def booked_dated(doc: dict) -> Optional[dict]:
    """{on, changed}: the day the homes-booked count we show was last new in our reads of MahaRERA. `changed` False when it has
    not moved since our first read, so `on` is that read and the count may be older still. MahaRERA's count is the builder's
    own, filed each quarter, so a count read today can be months old (owner 2026-12-11: "maharera records are mostly month
    old"); the page dates it instead of letting our read date stand for it. None before any reading."""
    rows = [(t, h["booked"]) for h in doc.get("booked_history") or [] if isinstance(h, dict)
            for t in [_when(h.get("at"))] if t is not None and isinstance(h.get("booked"), int) and not isinstance(h.get("booked"), bool)]
    if not rows:
        return None
    return {"on": rows[-1][0].date().isoformat(), "changed": len({b for _, b in rows}) > 1}


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def commute(position: Optional[dict]) -> List[dict]:
    """[{name, km}]: straight-line km to the work hubs (app.core.work_hubs) within COMMUTE_KM, nearest first, at most
    COMMUTE_MAX; [] without a checked position (pages.view's `map`): a guessed position would give wrong distances."""
    if not position or position.get("lat") is None or position.get("lon") is None:
        return []
    got = sorted((km_between(position["lat"], position["lon"], h.lat, h.lon), h.name) for h in HUBS)
    return [{"name": name, "km": round(km, 1)} for km, name in got if km <= COMMUTE_KM][:COMMUTE_MAX]


def with_scope(web: Optional[dict], details: dict) -> Optional[dict]:
    """The shown web facts, each with `scope`: a count larger than this registration's MahaRERA count is the whole marketed
    project's ("project": five towers on the builder's site, two in Park Eden Phase I's registration); an equal one is the
    registration's; anything else (a smaller count, no MahaRERA count, not a count) None."""
    if not web:
        return web
    out = []
    for f in web.get("facts") or []:
        scope = None
        ours, theirs = details.get(COUNTS.get(f.get("key"), "")), f.get("value")
        if isinstance(ours, (int, float)) and ours > 0 and isinstance(theirs, (int, float)) and not isinstance(theirs, bool):
            scope = "project" if theirs > ours else "registration" if theirs == ours else None
        out.append({**f, "scope": scope})
    return {**web, "facts": out}


def filed_floors(docs: Iterable[dict]) -> Optional[int]:
    """The tallest tower MahaRERA files over these registrations (the page's and its towers'), or None when none files floors."""
    floors = [b["floors"] for d in docs for b in d.get("buildings") or []
              if isinstance(b, dict) and isinstance(b.get("floors"), int) and not isinstance(b.get("floors"), bool) and b["floors"] > 0]
    return max(floors) if floors else None


def against_register(web: Optional[dict], tallest: Optional[int]) -> Optional[dict]:
    """The shown web facts without the ones MahaRERA's filed buildings prove wrong: a highest floor count above the tallest filed
    tower, or under FLOORS_LOW of it. Google's raters mark a page down for a fact a reader can check and find false, and a
    "Gathered and checked" badge over one says the checking failed. The record keeps every reading."""
    if not web or not tallest:
        return web
    def wrong(f: dict) -> bool:
        v = f.get("value")
        if f.get("key") != "floors" or not isinstance(v, (int, float)) or isinstance(v, bool):
            return False
        return v > tallest or v < FLOORS_LOW * tallest
    facts = [f for f in web.get("facts") or [] if not wrong(f)]
    return {**web, "facts": facts} if facts else None


def sizes_label(shown: Optional[dict]) -> Optional[str]:
    """"2, 3 BHK" from a project's published price rows (prices.public); None when only an overall ("All homes") price or a
    plot is published. Kept in the order prices.SIZES gives (smallest first)."""
    nums, rk = [], False
    for r in (shown or {}).get("rows") or []:
        bhk = str(r.get("bhk") or "")
        if bhk == "1 RK":
            rk = True
        elif bhk.endswith(" BHK"):
            nums.append(bhk[:-4])
    if not nums:
        return "1 RK" if rk else None
    return ("1 RK, " if rk else "") + ", ".join(dict.fromkeys(nums)) + " BHK"


def price_from(shown: Optional[dict]) -> Optional[int]:
    rows = (shown or {}).get("rows") or []
    return min(r["from_inr"] for r in rows) if rows else None


def card_price(shown: Optional[dict]) -> dict:
    """A list card's price fields from a project's published rows: {price_from, price_all_in, price_cmp}. `price_from` is the
    lowest price as quoted (what the card shows), `price_all_in` whether that price is all-inclusive, `price_cmp` the lowest on
    the all-inclusive footing (what "starts ₹20 L lower" compares, 2026-11-30); None for each when there is no price."""
    rows = (shown or {}).get("rows") or []
    if not rows:
        return {"price_from": None, "price_all_in": None, "price_cmp": None}
    low = min(rows, key=lambda r: r["from_inr"])
    return {"price_from": low["from_inr"], "price_all_in": bool(low.get("all_in")),
            "price_cmp": min(all_in(r["from_inr"], bool(r.get("all_in"))) for r in rows)}
