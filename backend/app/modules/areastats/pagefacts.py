"""Figures a project page shows beside the MahaRERA record (docs/plan/project-page-v2.md, "Contract between the backend view and
the page"): the area's ₹ per sq ft, homes booked lately, straight-line distance to work hubs, whether a web count is the whole
project's or this registration's, and the sizes a compared project is priced for.

Code only, from what areastats.pages already loaded for the request: no reads of its own, no model. Each answers None (or [])
when the facts are not there, and the page then shows nothing.
"""
import math
from datetime import date, datetime, timedelta, timezone
from statistics import median, quantiles
from typing import Any, Dict, Iterable, List, Optional

from app.core.work_hubs import HUBS

AREA_RATE_MIN = 3        # other projects with a priced size before an area's rate is stated
PLACE_RATE_MIN = 5       # projects with a carpet-area price before a place page states the place's rate (a median of 5 still
                         # moves little when one project is misread; 3 is enough beside a project, not as the place's own figure)
SIZE_RATE_MIN = 3        # projects with a carpet-area price of one size before that size's rate is stated
RATE_FENCE = 1.5         # Tukey's fences: a rate this many interquartile ranges outside the middle half is named, not hidden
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


def before_taxes(inr: int, sqft: Optional[int] = None) -> int:
    """`add_taxes` worked backwards: the price before GST, stamp duty and registration of an all-inclusive one. Each branch of
    add_taxes (GST 1% or 5%; registration 1% or the ₹30,000 cap) is solved for the base, and the one whose base falls in that
    branch is the answer, so before_taxes(add_taxes(p)) == p to the rupee's rounding."""
    for gst in (GST_AFFORDABLE, GST_BUILDING):
        affordable = gst == GST_AFFORDABLE
        for capped in (False, True):
            base = (inr - REGISTRATION_CAP) / (1 + gst + STAMP_DUTY) if capped else inr / (1 + gst + STAMP_DUTY + REGISTRATION)
            if capped != (REGISTRATION * base > REGISTRATION_CAP):
                continue
            if affordable != (base <= AFFORDABLE_MAX_INR and bool(sqft) and 0 < (sqft or 0) <= AFFORDABLE_MAX_SQFT):
                continue
            return int(round(base))
    return int(round(inr / ALL_IN_RATE))


NOT_HOMES = ("All homes", "Plot")


def carpet_sizes(shown: Optional[dict]) -> List[dict]:
    """A project's published sizes whose price comes with its carpet area (prices.public rows): [{bhk, sqft, from_inr,
    per_sqft, before_taxes}], all inclusive, and before taxes for set-beside portals' asking rates. A size priced on saleable
    or built-up area, or without its kind, is left out: saleable runs 30-40% over carpet, so mixing them says nothing."""
    out = []
    for r in (shown or {}).get("rows") or []:
        if r.get("bhk") in NOT_HOMES or r.get("area_kind") != "carpet area" or not r.get("sqft") or not r.get("from_inr"):
            continue
        sqft, inr = int(r["sqft"]), int(r["from_inr"])
        out.append({"bhk": r["bhk"], "sqft": sqft, "from_inr": inr, "per_sqft": int(round(inr / sqft)),
                    "before_taxes": int(round(before_taxes(inr, sqft) / sqft))})
    return out


def _spread(values: List[float]) -> dict:
    """{median, q1, q3, low, high}: the middle half by quartiles (inclusive method: a quartile lies between two of the values,
    never outside them), and the lowest and highest."""
    v = sorted(values)
    q1, _, q3 = quantiles(v, n=4, method="inclusive") if len(v) > 1 else (v[0], v[0], v[0])
    return {"median": int(round(median(v))), "q1": int(round(q1)), "q3": int(round(q3)), "low": int(round(v[0])), "high": int(round(v[-1]))}


def place_rate(projects: Iterable[tuple]) -> dict:
    """A place's ₹ per sq ft of carpet area, from (name, slug, prices.public) of each project being sold, each project once.

    1. Each project's rate is the median of its sizes' rates (starting price over the carpet area that price is for), so a
       project with four sizes counts as much as one with one.
    2. The place's rate is the median of the projects' rates; the middle half (first to third quartile) is the spread a buyer
       should expect, and a project outside Tukey's fences (RATE_FENCE interquartile ranges past the middle half) is named
       as unusual. Nothing is dropped: the median does not need it, and a hidden project would be a hidden fact.
    3. The same by size, where SIZE_RATE_MIN projects price that size on carpet area.
    4. Everything is also worked out before taxes (`before_taxes`), the footing portals and builders quote per sq ft on.

    `per_sqft` is None under PLACE_RATE_MIN projects; the coverage (how many priced projects gave a carpet area, how many only a
    saleable or unstated one) and each project's own figures are returned either way, so the page can show its working."""
    used: List[dict] = []
    priced = other_kind = no_size = 0
    for name, slug, shown in projects:
        rows = [r for r in (shown or {}).get("rows") or [] if r.get("bhk") not in NOT_HOMES]
        if not rows:
            continue
        priced += 1
        sizes = carpet_sizes(shown)
        if not sizes:
            if any(r.get("sqft") for r in rows):
                other_kind += 1
            else:
                no_size += 1
            continue
        used.append({"name": name, "slug": slug, "read_at": (shown or {}).get("read_at"), "sizes": sizes,
                     "per_sqft": int(round(median(x["per_sqft"] for x in sizes))),
                     "before_taxes": int(round(median(x["before_taxes"] for x in sizes)))})
    used.sort(key=lambda u: u["per_sqft"])
    out: Dict[str, Any] = {"per_sqft": None, "before_taxes": None, "q1": None, "q3": None, "low": None, "high": None,
                           "projects": len(used), "priced": priced, "other_kind": other_kind, "no_size": no_size,
                           "min_projects": PLACE_RATE_MIN, "sizes": [], "used": used, "unusual": [],
                           "read_from": min((u["read_at"] for u in used if u["read_at"]), default=None),
                           "read_to": max((u["read_at"] for u in used if u["read_at"]), default=None)}
    if len(used) < PLACE_RATE_MIN:
        return out
    a = _spread([u["per_sqft"] for u in used])
    b = _spread([u["before_taxes"] for u in used])
    iqr = a["q3"] - a["q1"]
    out.update({"per_sqft": a["median"], "q1": a["q1"], "q3": a["q3"], "low": a["low"], "high": a["high"],
                "before_taxes": b["median"], "before_q1": b["q1"], "before_q3": b["q3"],
                "unusual": [u["slug"] for u in used if u["per_sqft"] < a["q1"] - RATE_FENCE * iqr or u["per_sqft"] > a["q3"] + RATE_FENCE * iqr]})
    by: Dict[str, List[dict]] = {}
    for u in used:
        for bhk in {x["bhk"] for x in u["sizes"]}:
            mine = [x for x in u["sizes"] if x["bhk"] == bhk]
            by.setdefault(bhk, []).append({"per_sqft": median(x["per_sqft"] for x in mine), "before_taxes": median(x["before_taxes"] for x in mine)})
    for bhk in sorted(by, key=_bhk_order):
        if len(by[bhk]) >= SIZE_RATE_MIN:
            s1 = _spread([x["per_sqft"] for x in by[bhk]])
            out["sizes"].append({"bhk": bhk, "projects": len(by[bhk]), "per_sqft": s1["median"], "low": s1["low"], "high": s1["high"],
                                 "before_taxes": _spread([x["before_taxes"] for x in by[bhk]])["median"]})
    return out


def _bhk_order(bhk: str) -> float:
    try:
        return float(bhk.split()[0])
    except (ValueError, IndexError):
        return 99.0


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
    SALES_MIN_DAYS apart, or when the count did not go up (cancellations, a corrected record). A reading of 0 is never the start:
    a registration reads 0 before its first quarterly filing, so a jump from it is the count catching up, not homes booked lately
    (a page said "411 booked in the last 60 days" of a project with 411 booked in all, 2026-12-17)."""
    hist = sorted(((t, h["booked"]) for h in doc.get("booked_history") or []
                   if isinstance(h, dict) and (t := _when(h.get("at"))) is not None
                   and isinstance(h.get("booked"), int) and not isinstance(h.get("booked"), bool)), key=lambda x: x[0])
    if len(hist) < 2:
        return None
    last_at, last = hist[-1]
    base = next(((t, b) for t, b in hist
                 if b > 0 and last_at - timedelta(days=SALES_WINDOW_DAYS) <= t <= last_at - timedelta(days=SALES_MIN_DAYS)), None)
    if base is None or last - base[1] <= 0 or last - base[1] == last:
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
