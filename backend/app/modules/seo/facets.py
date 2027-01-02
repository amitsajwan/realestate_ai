"""Area list pages as facets (docs/plan/area-intent-pages.md section 11): one page per search intent per Pune place, drawn from
the MahaRERA register by code, so a new page costs no code and a new search can never make a second copy of one.

A facet is {place, intent, filters}:
- place:   a Pune place key from the register (`pune_place`, app/core/pune_places.py), e.g. "kharadi";
- intent:  "new-launches" (registered in the last LAUNCH_DAYS), "top" (homes booked lately), "ready-to-move" (filed completion
           date passed in the last READY_DAYS), or "all" (every project still being built);
- filters: {"bhk": 2} (home size: projects with a published price for that size, areastats.prices), {"possession": 2027}
           (filed completion year) and/or {"builder": "<builder slug>"}; or, alone on "all", {"budget": "under-50-lakh"}
           (projects with a size whose published starting price is inside one of BUDGETS).
Its URL is `/pune/<place slug>/<intent>[/<n>-bhk][/possession-<year>][/by-<builder slug>]` (core/paths.py; before 2026-12-04
`/projects/area/...`, which answers 308); "all" has no segment of its own (`/pune/kharadi/possession-2027`, `/pune/lohegaon/2-bhk`,
`/pune/wagholi/under-50-lakh`). `key` is the one canonical id; `parse` turns any segment order into it.

`view(db, place_slug, segments)` gives everything a page shows: the ranked rows with one sourced reason each, the answer
paragraph written from the numbers, what changed in the last CHANGES_DAYS, the month the data last changed and page_updated.
Every number comes from MahaRERA's records with the date we read them; no score is ever shown.
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from app.core import pune_places
from app.core.areas import AREAS
from app.modules.areastats import brands, hot, pagefacts, priceidea, prices
from app.modules.areastats import cardphotos, landview
from app.modules.areastats.areamap import _photo, card_pictures
from app.modules.areastats.hubs import _primaries, link_name
from app.modules.areastats.pages import (OPEN_MIN, _long, booked, builder_key, buyable, card_counts, cluster_stamps, compare_stars,
                                         cluster_updated, completion_passed, delivery, family_name, home_count, homes, indexable, is_old,
                                         booked_homes, keep_first, load_index, mark_seller_prices, mixed_use, months_later, one_price_each, open_homes, price_family, project_scope, searchable, shown_sizes,
                                         with_seller_prices)
from app.modules.areastats.pages import members as page_records
from app.modules.areastats.service import _count, _day
from app.modules.areastats.text import builder_slug
from app.modules.newsroom.store import Store
from app.core import paths
from app.core import definitions
from app.platform.text import share_pct

INTENTS = ("new-launches", "top", "ready-to-move", "all")
LAUNCH_DAYS = hot.LAUNCH_DAYS        # 365: "new launch" = registered with MahaRERA in the last year
READY_DAYS = definitions.READY_DAYS                 # filed completion date passed in the last three years
MIN_PROJECTS = 3                     # fewer is a thin page: noindex, not in the sitemap (decision 4)
MIN_LISTED = 5                       # projects a list needs to be asked into search (2026-12-24: 898 pages waited "discovered, not
                                     # indexed" while lists of 3 and 4 projects took the crawler's reads)
MIN_PRICED = 2                       # projects with a price before a place page shows that size's price range
MAX_ROWS = 30
# A size or budget list sends every project it counts: at 30, Bavdhan's 3 BHK page said "49 projects" and showed 30, and some of
# the other 19 came back under "no checked 3 BHK price" (owner, 2026-12-28). The cap only guards the page's weight.
SIZE_ROWS = 150
# Size lists whose title and first lines lead with the checked price (ranked plan 2027-01-02, idea 2: pages ChatGPT and Google
# already send people to). COMPARED are as many similar lists left as they were, to set beside them over six weeks
# (docs/plan/area-intent-pages.md section 15). Add or move a path only between the two readings.
TUNED_MIN = 3   # priced projects before a tuned list speaks of a range and a middle price
SOON_DAYS = definitions.SOON_DAYS                      # filed completion within this: "possession soon"
CHANGES_DAYS = 31
CHANGES_SHOWN = 8
FIRST_YEAR, LAST_YEAR = 2024, 2035   # possession years a page can be about
BHKS = (1, 2, 3, 4)
SEED_BHKS = (1, 2, 3)                # every place's first size pages ("1/2/3 bhk flats in <place>" are the most searched)                  # home sizes a page can be about ("2 BHK" takes in "2.5 BHK", as the listing pages do)
# budget lists ("flats under 50 lakh in wagholi"): slug -> (label, lowest, highest) in rupees, the highest not included. The
# bands do not overlap, so two budget pages of a place never list the same price; a project with homes in two bands is on both.
LAKH, CRORE = 100_000, 10_000_000
BUDGETS: Dict[str, Tuple[str, int, int]] = {
    "under-50-lakh": ("under 50 lakh", 0, 50 * LAKH),
    "50-lakh-to-1-crore": ("50 lakh to 1 crore", 50 * LAKH, CRORE),
    "1-to-2-crore": ("1 to 2 crore", CRORE, 2 * CRORE),
    "above-2-crore": ("above 2 crore", 2 * CRORE, 10**12),
}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

# "new projects in kharadi" is the search; the list said only "new launch projects", so Google spread it over the place page
# and every list of the place, all at 20-50 (Search Console 2026-11-23). Owner: change it now, not after the title hold.
LABEL = {"new-launches": "New launch projects", "top": "Top projects", "ready-to-move": "Ready to move projects",
         "all": "Residential projects"}
# the area keys we market (app/core/areas.py) are Pune place keys too: their seeds come first
FOCUS = tuple(a.key for a in AREAS)


@dataclass(frozen=True)
class Facet:
    place: str                                   # pune place key
    intent: str = "all"
    possession: Optional[int] = None
    builder: Optional[str] = None                # builder slug (areastats.text.builder_slug)
    bhk: Optional[int] = None                    # home size, one of BHKS
    budget: Optional[str] = None                 # one of BUDGETS, only on "all" with no other filter

    @property
    def key(self) -> str:
        bits = [self.place, self.intent]
        if self.bhk:
            bits.append(f"bhk={self.bhk}")
        if self.possession:
            bits.append(f"possession={self.possession}")
        if self.builder:
            bits.append(f"builder={self.builder}")
        if self.budget:
            bits.append(f"budget={self.budget}")
        return "|".join(bits)

    @property
    def segments(self) -> List[str]:
        out = [] if self.intent == "all" else [self.intent]
        if self.bhk:
            out.append(f"{self.bhk}-bhk")
        if self.possession:
            out.append(f"possession-{self.possession}")
        if self.builder:
            out.append(f"by-{self.builder}")
        if self.budget:
            out.append(self.budget)
        return out

    @property
    def path(self) -> str:
        return paths.place_path(self.place, *self.segments)   # /pune/<place>/... (core/paths.py)

    @property
    def kind(self) -> str:
        """The facet's type for learning which types earn (11.6): "new-launches", "all+possession", "top+builder"..."""
        f = [k for k, v in (("bhk", self.bhk), ("possession", self.possession), ("builder", self.builder), ("budget", self.budget)) if v]
        return "+".join([self.intent, *f])

    @property
    def is_place_page(self) -> bool:
        """The plain place page (/projects/area/<place>), which exists already and is not a facet page."""
        return self.intent == "all" and not self.possession and not self.builder and not self.bhk and not self.budget

    def parent(self) -> "Facet":
        if self.budget:
            return Facet(self.place)
        if self.builder:
            return Facet(self.place, self.intent, self.possession, None, self.bhk)
        if self.possession:
            return Facet(self.place, self.intent, None, None, self.bhk)
        if self.bhk:
            return Facet(self.place, self.intent)
        return Facet(self.place)


def place_slug(key: str) -> str:
    return key.replace("_", "-")


def place_key(slug: str) -> str:
    return (slug or "").strip().lower().replace("-", "_")


def place_name(key: str, docs: Optional[List[dict]] = None) -> str:
    p = pune_places.BY_KEY.get(key)
    if p:
        return p.name
    for d in docs or []:
        if d.get("pune_place") == key and d.get("pune_place_name"):
            return d["pune_place_name"]
    return key.replace("_", " ").title()


_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,15}$")


def parse(place: str, segments: List[str]) -> Optional[Facet]:
    """The facet for URL segments in any order; None for a segment we do not know or a repeated one."""
    intent, possession, builder, bhk, budget = "all", None, None, None, None
    for s in segments:
        s = (s or "").strip().lower()
        if s in INTENTS and s != "all" and intent == "all":
            intent = s
        elif (m := re.fullmatch(r"(\d)-bhk", s)) and bhk is None and int(m.group(1)) in BHKS:
            bhk = int(m.group(1))
        elif (m := re.fullmatch(r"possession-(\d{4})", s)) and possession is None and FIRST_YEAR <= int(m.group(1)) <= LAST_YEAR:
            possession = int(m.group(1))
        elif s in BUDGETS and budget is None:
            budget = s
        elif s.startswith("by-") and builder is None and _SLUG.match(s[3:]):
            builder = s[3:]
        else:
            return None
    if budget and (intent != "all" or possession or builder or bhk):
        return None   # a budget list stands alone: "new launches under 50 lakh by X" is too thin to be a page
    return Facet(place_key(place), intent, possession, builder, bhk, budget)


def from_key(key: str) -> Optional[Facet]:
    bits = key.split("|")
    if len(bits) < 2 or bits[1] not in INTENTS:
        return None
    kw: dict = {}
    for b in bits[2:]:
        k, _, v = b.partition("=")
        if k == "possession" and v.isdigit():
            kw["possession"] = int(v)
        elif k == "builder" and v:
            kw["builder"] = v
        elif k == "bhk" and v.isdigit() and int(v) in BHKS:
            kw["bhk"] = int(v)
        elif k == "budget" and v in BUDGETS:
            kw["budget"] = v
        else:
            return None
    return Facet(bits[0], bits[1], **kw)


# ---- which projects a facet lists, in which order, and why --------------------------------------------------------------------

def _aware(d) -> Optional[datetime]:
    return hot._when(d)


def _year(day: Optional[str]) -> Optional[int]:
    return int(day[:4]) if day and day[:4].isdigit() else None


def _updated_at(day: Optional[str]) -> Optional[datetime]:
    """A page's last change (pages.cluster_updated, an ISO date or datetime) as a datetime; None when unreadable."""
    try:
        return datetime.fromisoformat(str(day)[:10]).replace(tzinfo=timezone.utc) if day else None
    except ValueError:
        return None


def _month(d: Optional[datetime]) -> Optional[str]:
    return f"{_MONTHS[d.month - 1]} {d.year}" if d else None


def _ready(d: dict, now: datetime) -> bool:
    day = _day(d.get("completion_now"))
    return bool(day) and completion_passed(d, now.date()) and day >= (now.date() - timedelta(days=READY_DAYS)).isoformat()


def _share(d: dict) -> Optional[float]:
    total, b = _count(d.get("units_total")), booked(d)
    return b / total if total and b is not None and total > 0 else None


_open = open_homes   # "top" and "ready-to-move" list only homes a buyer can still buy: OPEN_MIN or more (areastats.pages)

TOP_MIN_HOMES = 40     # a project (all its registrations) this small is not what a buyer means by "top projects": Wagholi's
                       # list was led by buildings of 20-odd homes 90% booked (2026-11-03)
PACE_MIN_MONTHS = 6    # a project registered more recently counts as this old, so a launch's first bookings do not read as the
                       # area's fastest seller
_MONTH_DAYS = 30.44


def pace(d: dict, now: datetime) -> Optional[float]:
    """Homes booked a month since registration, as MahaRERA shows the count: how fast it sells whatever its age, where the
    share booked only says how old it is (Kharadi's and Wagholi's lists were led by projects 88-97% booked, 2026-11-03). None
    without a registration day or a booking."""
    on, b = _aware(d.get("registered_on")), booked(d)
    if on is None or not b:
        return None
    return b / max((now - on).days / _MONTH_DAYS, PACE_MIN_MONTHS)


def _family(d: dict) -> tuple:
    """One project however many registrations it has: the builder and the whole project's name (pages.family_name, the rule
    prices are read by), so "Pristine O2 World Part 1" and "Part 2" are one row."""
    return builder_key(d) or str(d.get("promoter") or ""), family_name(d).lower()


def _date_note(d: dict) -> Optional[str]:
    m = months_later(d)
    if m is None:
        return None
    return "completion date not moved by the builder" if m == 0 else f"completion date moved {m} month{'s' if m > 1 else ''} later"


def _builder_note(d: dict, records: Dict[str, dict]) -> Optional[str]:
    r = records.get(builder_key(d) or "")
    if not r or not r["record_ok"]:
        return None
    kept = r["with_dates"] - r["moved_later"]
    return f"the builder kept the date on {kept} of {r['with_dates']} Pune projects"


def builder_records(docs: List[dict]) -> Dict[str, dict]:
    """{builder key: pages.delivery} over every record we hold, for the top list's rows."""
    by: Dict[str, List[dict]] = {}
    for d in docs:
        k = builder_key(d)
        if k:
            by.setdefault(k, []).append(d)
    return {k: delivery(v) for k, v in by.items()}


def _top(pool: List[dict], docs: List[dict], now: datetime, whole: Optional[List[dict]] = None) -> List[Tuple[tuple, dict, str]]:
    """The top list: one row per project, among projects a buyer can still buy (OPEN_MIN or more homes open, TOP_MIN_HOMES or
    more in the whole project), homes booked in the last 90 days first where two readings show it (hot.bookings), else homes
    booked a month since registration (`pace`). Each row says how fast it sells, what is left, whether its date moved and the
    builder's date record: facts no portal sets side by side.

    `whole` is every register record (the pages and the towers behind them). A row whose page stands for several MahaRERA
    registrations says the whole project (`_project_lead`): its record is one registration, and read alone it said "40 homes
    booked (8% of its 517 homes)" for a project of 973 (Gera Avive, 2026-12-11)."""
    whole = whole if whole is not None else docs
    ix = load_index(whole)
    size: Dict[tuple, int] = {}
    for d in pool:
        size[_family(d)] = size.get(_family(d), 0) + (_count(d.get("units_total")) or 0)
    records = builder_records(docs)
    rows = []
    for d in pool:
        scope = project_scope(d, whole, ix) if d.get("cluster_id") else None
        parts = ix.by_cluster.get(d["cluster_id"], []) if scope else []
        homes_all = max(size[_family(d)], scope["units_total"] or 0) if scope else size[_family(d)]
        # offices and shops are not listed, sold out ones are listed apart (sold_out), never ranked (owner 2026-10-26)
        if not buyable(d, now.date()) or homes_all < TOP_MIN_HOMES:
            continue
        got = _project_lead(d, scope, parts, now) if scope else _lead(d, now)
        if got is None:
            continue
        key, lead, left = got
        notes = [n for n in ((_dates_note(parts) if scope else _date_note(d)), _builder_note(d, records)) if n]
        rows.append((key, d, "; ".join([lead, *([left] if left else []), *notes])))
    rows.sort(key=lambda r: (r[0], link_name(r[1]).lower()))
    seen, out = set(), []
    for r in rows:
        fam = _family(r[1])
        if fam not in seen:
            seen.add(fam)
            out.append(r)
    return out


def _lead(d: dict, now: datetime) -> Optional[Tuple[tuple, str, str]]:
    """(sort key, how fast it sells, what is left) for a page that is one registration."""
    left = f"{_open(d)} of {_count(d.get('units_total'))} homes still open"
    sig, p = hot.bookings(d, now), pace(d, now)
    if sig:
        return (0, -sig["value"]), sig["evidence"], left
    if p is not None:
        since = _aware(d.get("registered_on"))
        return (1, -p), f"about {max(1, round(p))} homes booked a month since registration ({_month(since)})", left
    return None


def _project_lead(d: dict, scope: dict, parts: List[dict], now: datetime) -> Optional[Tuple[tuple, str, str]]:
    """_lead for a page that stands for several registrations: homes booked lately added up over them (each keeps its own dated
    readings, so the span runs from the earliest start to the latest reading, as pagefacts.sales_of), else the whole project's
    bookings a month since its first registration; what is left is the whole project's."""
    n = scope["registrations"]
    homes_of = scope["booked_of"] or scope["units_total"]
    left = (f"{scope['booked_of'] - scope['units_booked']} of {scope['booked_of']} homes still open"
            if scope["units_booked"] is not None and scope["booked_of"] else "")
    windows = [w for m in parts if (w := hot.booking_window(m, now))]
    if windows:
        sold = sum(w[0] for w in windows)
        share = f" ({share_pct(sold, homes_of)}% of its {homes_of} homes)" if homes_of else ""
        start, end = min(w[1] for w in windows), max(w[2] for w in windows)
        return ((0, -float(sold)), f"{sold} homes booked{share} across its {n} MahaRERA registrations between "
                f"{start.date().isoformat()} and {end.date().isoformat()}", left)
    ons = [on for m in parts if (on := _aware(m.get("registered_on")))]
    b = scope["units_booked"]
    if not ons or not b:
        return None
    first = min(ons)
    p = b / max((now - first).days / _MONTH_DAYS, PACE_MIN_MONTHS)
    return ((1, -p), f"about {max(1, round(p))} homes booked a month across its {n} MahaRERA registrations since the first "
            f"({_month(first)})", left)


def _dates_note(parts: List[dict]) -> Optional[str]:
    """_date_note for a project in several registrations: each has its own filed date, so a row says how many the builder moved."""
    known = [m for d in parts if (m := months_later(d)) is not None]
    if not known:
        return None
    moved = [m for m in known if m > 0]
    if not moved:
        return "completion dates not moved by the builder"
    return (f"the builder moved the completion date of {len(moved)} of its {len(parts)} registrations "
            f"(up to {max(moved)} month{'s' if max(moved) > 1 else ''} later)")


PICKS_MIN = 3   # different projects the picks must name: fewer is the cards again in a table, left out (a thin place shows none)


def builder_name(d: dict) -> Optional[str]:
    """The name buyers know the builder by: its brand (areastats.brands, "Godrej Properties" for Oxford Realty LLP), else the
    company MahaRERA files it under, else None."""
    b = brands.of(d)
    return b.name if b else (d.get("promoter") or None)


def picks(listed: List[Tuple[dict, str]], docs: List[dict], now: datetime) -> List[dict]:
    """The top list read by what a buyer needs, each pick one project and the fact that puts it there: selling fastest, the
    lowest checked price, the earliest filed possession, the most homes left, a builder that keeps its dates, the newest launch.
    Worked out from the same list on every build, so a pick changes when the records do; a need no project answers is left
    out, and with fewer than PICKS_MIN different projects named there is no table. [{need, slug, name, builder_name, fact}]"""
    if not listed:
        return []
    ds = [d for d, _ in listed]
    out: List[dict] = []

    def add(need: str, d: dict, fact: str) -> None:
        out.append({"need": need, "slug": d["page_slug"], "path": paths.project_path(d), "name": link_name(d), "builder_name": builder_name(d), "fact": fact})

    add("Selling fastest", listed[0][0], listed[0][1].split("; ")[0])
    priced = [(lp["from_inr"], lp["bhk"], i, d) for i, d in enumerate(ds) if (lp := lowest_price(d, now))]
    if priced:
        lo, b, _, d = min(priced, key=lambda x: x[:3])
        add("Lowest checked price", d, f"{b} BHK from {inr(lo)}")
    today = now.date().isoformat()
    soon = [(day, i, d) for i, d in enumerate(ds) if (day := _day(d.get("completion_now"))) and day >= today]
    if soon:
        day, _, d = min(soon, key=lambda x: x[:2])
        add("Earliest possession", d, f"possession filed for {_long(day)}")
    left = [(-o, i, d) for i, d in enumerate(ds) if (o := _open(d))]
    if left:
        o, _, d = min(left, key=lambda x: x[:2])
        add("Most homes to choose from", d, f"{-o:,} of {_count(d.get('units_total')):,} homes open")
    records = builder_records(docs)
    steady = []
    for i, d in enumerate(ds):
        r = records.get(builder_key(d) or "")
        if r and r["record_ok"] and months_later(d) == 0:
            kept = r["with_dates"] - r["moved_later"]
            steady.append((-kept / r["with_dates"], -r["with_dates"], i, d, kept, r["with_dates"]))
    if steady:
        *_, d, kept, n = min(steady, key=lambda x: x[:3])
        add("Builder that keeps its dates", d, f"date not moved; the builder kept the date on {kept} of {n} Pune projects")
    launched = [(-on.timestamp(), i, d, on) for i, d in enumerate(ds) if hot.launch(d, now) and (on := _aware(d.get("registered_on")))]
    if launched:
        *_, d, on = min(launched, key=lambda x: x[:2])
        of = home_count(d)
        add("Just launched", d, f"registered {_month(on)}" + (f", {booked_homes(d) or 0} of {of} homes booked" if of and not mixed_use(d) else ""))
    return out if len({p["slug"] for p in out}) >= PICKS_MIN else []


def sold_out(f: Facet, docs: List[dict], now: datetime) -> List[Tuple[dict, str]]:
    """The "top" list's other half: projects still being built or just finished with fewer than OPEN_MIN homes not booked,
    most booked first. Kept on the page (people search for them, and resale or a cancellation can still come up), never ranked."""
    pool = [d for d in docs if d.get("pune_place") == f.place and indexable(d) and homes(d) and not is_old(d, now.date())
            and (f.builder is None or builder_slug(d.get("promoter")) == f.builder)
            and (f.possession is None or _year(_day(d.get("completion_now"))) == f.possession)]
    rows = [(-(_share(d) or 0), -(booked(d) or 0), link_name(d).lower(), d) for d in pool
            if (left := _open(d)) is not None and left < OPEN_MIN and booked(d)]
    rows.sort(key=lambda r: r[:3])
    return [(d, f"{booked(d)} of {_count(d.get('units_total'))} homes booked"
                + (f", {_open(d)} still open" if _open(d) else "")) for *_, d in rows]


def stage(d: dict, now: datetime) -> str:
    """Where the project is, for the card's tag: "new-launch" (registered in the last year), "ready" (filed completion passed),
    "possession-soon" (filed completion within SOON_DAYS) or "under-construction"."""
    if hot.launch(d, now):
        return "new-launch"
    day = _day(d.get("completion_now"))
    if day and completion_passed(d, now.date()):
        return "ready"
    if day and day <= (now.date() + timedelta(days=SOON_DAYS)).isoformat():
        return "possession-soon"
    return "under-construction"


def lowest_price(d: dict, now: datetime) -> Optional[dict]:
    """The cheapest published starting price over all sizes, for a card: {bhk, from_inr, to_inr}; None without one."""
    got = [(sp["from_inr"], b, sp) for b in BHKS if (sp := size_price(d, b, now))]
    if not got:
        return None
    lo, b, sp = min(got, key=lambda x: x[:2])
    return {"bhk": b, "from_inr": lo, "to_inr": sp.get("to_inr")}


def size_prices(d: dict, now: datetime) -> List[dict]:
    """Every size's published starting price, smallest size first: [{bhk, from_inr, all_in, cmp_inr}]. Buyers compare price by
    size, and a portal's card shows one per size where ours showed only the cheapest (docs/plan/rival-housiey-ravet.md L5)."""
    return [{"bhk": b, "from_inr": sp["from_inr"], "all_in": sp["all_in"], "cmp_inr": sp["cmp_inr"]}
            for b in BHKS if (sp := size_price(d, b, now))]


def size_price(d: dict, bhk: int, now: datetime) -> Optional[dict]:
    """The project's published price for homes of that size ("2 BHK" and "2.5 BHK"), lowest first, or None:
    {from_inr, to_inr, official, sites, all_in, cmp_inr}. Only prices areastats.prices publishes (builder's site, two sites
    agreeing, or a site's price sheet). `all_in`: the lowest price as quoted includes GST, stamp duty and registration;
    `cmp_inr`: the lowest on the all-inclusive footing (prices.all_in), what lists rank and budgets filter on (2026-11-30)."""
    shown = prices.public(d.get("prices"), now)
    rows = [r for r in with_seller_prices((shown or {}).get("rows") or [], d)
            if r.get("bhk") in (f"{bhk} BHK", f"{bhk}.5 BHK") and r.get("from_inr")]
    if not rows:
        return None
    lo = min(rows, key=lambda r: r["from_inr"])
    tops = [r.get("to_inr") or r["from_inr"] for r in rows]
    return {"from_inr": lo["from_inr"], "to_inr": max(tops) if max(tops) > lo["from_inr"] else None,
            "official": bool(lo.get("official")), "sites": [s["site"] for s in lo.get("sources") or []],
            "all_in": bool(lo.get("all_in")), "cmp_inr": min(prices.all_in(r["from_inr"], bool(r.get("all_in"))) for r in rows),
            "seller": bool(lo.get("seller"))}


def inr(v: int) -> str:
    """₹ in the words buyers use: "₹78 lakh", "₹1.25 crore"."""
    if v >= 10_000_000:
        return f"₹{v / 10_000_000:.2f}".rstrip("0").rstrip(".") + " crore"
    return f"₹{v / 100_000:.1f}".rstrip("0").rstrip(".") + " lakh"


def _price_why(sp: dict, bhk: int) -> str:
    # no source on the card: which sites we read is said once under "How this list is made" (owner 2026-10-25: naming portals
    # on every row reads as if Avasetu only repeats them)
    rng = f"{inr(sp['from_inr'])} to {inr(sp['to_inr'])}" if sp.get("to_inr") else f"from {inr(sp['from_inr'])}"
    return f"{bhk} BHK {rng} {footing(sp)}"


def footing(sp: dict) -> str:
    """What a quoted price holds, said beside it on a list: a list sets all-inclusive and before-taxes prices side by side."""
    return "all in" if sp.get("all_in") else "+ taxes"


def members(f: Facet, docs: List[dict], now: datetime, whole: Optional[List[dict]] = None) -> List[Tuple[dict, str]]:
    """[(record, reason)] the facet lists, best first. Only pages search may list (indexable primaries). `whole`: every register
    record, the towers behind the pages too, so a top list row can say the whole project (_top)."""
    pool = [d for d in docs if d.get("pune_place") == f.place and indexable(d)]
    if f.budget:
        return _budget_members(f.budget, pool, now)
    if f.bhk:
        sized = {id(d): sp for d in pool if (sp := size_price(d, f.bhk, now))}
        pool = [d for d in pool if id(d) in sized]
        if f.intent == "all":
            # "2 bhk flats in <place>": every project still being sold with a 2 BHK price, cheapest first
            # cheapest first on the all-inclusive footing: a before-taxes price is not 12% cheaper than an all-in one
            rows = [((sized[id(d)]["cmp_inr"],), d, _price_why(sized[id(d)], f.bhk)) for d in pool
                    if not is_old(d, now.date()) and _open(d) != 0 and not (f.builder and builder_slug(d.get("promoter")) != f.builder)
                    and not (f.possession and _year(_day(d.get("completion_now"))) != f.possession)]
            rows.sort(key=lambda r: (r[0], keep_first(r[1]), link_name(r[1]).lower()))   # a priced project's best record first
            # sites price the whole project, so its phases read the same price: one row, the cheapest (the page says so)
            seen, out = set(), []
            for _, d, why in rows:
                key = price_family(d)   # one row per priced project: a sheet naming four registrations is one
                if key not in seen:
                    seen.add(key)
                    out.append((d, why))
            return out
        out = members(Facet(f.place, f.intent, f.possession, f.builder), pool, now, whole)
        return [(d, f"{_price_why(sized[id(d)], f.bhk)}; {why}") for d, why in out]
    if f.builder:
        pool = [d for d in pool if builder_slug(d.get("promoter")) == f.builder]
    if f.possession:
        pool = [d for d in pool if _year(_day(d.get("completion_now"))) == f.possession]
    if f.intent == "top":
        return [(d, why) for _, d, why in _top(pool, docs, now, whole)]
    rows: List[Tuple[tuple, dict, str]] = []
    for d in pool:
        if f.intent == "new-launches":
            sig = hot.launch(d, now)
            if sig:
                on = _aware(d.get("registered_on"))
                rows.append(((-(on.timestamp() if on else 0),), d, f"registered with MahaRERA on {_long(on.date().isoformat())}"))
        elif f.intent == "ready-to-move":
            # "move in now" only where homes are left to buy (owner 2026-10-26): OPEN_MIN or more not booked, not an unknown count
            if _ready(d, now) and homes(d) and (_open(d) or 0) >= OPEN_MIN:
                rows.append(((-(int(_day(d['completion_now']).replace('-', ''))),), d,
                             f"completion filed for {_long(_day(d['completion_now']))}, now passed, {_open(d)} of "
                             f"{_count(d['units_total'])} homes not booked"))
        else:
            if is_old(d, now.date()):
                continue
            day = _day(d.get("completion_now")) or "9999"
            moved = len(d.get("completion_history") or [])
            rows.append(((day,), d, f"completion filed for {_long(_day(d.get('completion_now')))}"
                         + (f", moved {moved} time{'s' if moved > 1 else ''}" if moved else "")))
    rows.sort(key=lambda r: (r[0], link_name(r[1]).lower()))
    return [(d, why) for _, d, why in rows]


def budget_sizes(d: dict, band: str, now: datetime) -> List[dict]:
    """The project's sizes whose starting price, all inclusive (what the buyer pays: prices.all_in), falls in the band:
    [{bhk, from_inr, all_in, cmp_inr}], smallest size first. A ₹95 L flat quoted before taxes is about ₹1.07 Cr all in, so it
    is not "under 1 crore"."""
    _, lo, hi = BUDGETS[band]
    return [s for s in size_prices(d, now) if lo <= s["cmp_inr"] < hi]


def _budget_members(band: str, pool: List[dict], now: datetime) -> List[Tuple[dict, str]]:
    """"Flats under 50 lakh in <place>": every project still being sold with a size priced in the band, cheapest first, one row
    per project family (sites price the whole project, as on the size lists). The reason names the sizes in the band."""
    rows = []
    for d in pool:
        if is_old(d, now.date()) or _open(d) == 0:
            continue
        got = budget_sizes(d, band, now)
        if got:
            rows.append((min(s["cmp_inr"] for s in got), d,
                         ", ".join(f"{s['bhk']} BHK from {inr(s['from_inr'])} {footing(s)}" for s in got)))
    rows.sort(key=lambda r: (r[0], keep_first(r[1]), link_name(r[1]).lower()))   # a priced project's best record first
    seen, out = set(), []
    for _, d, why in rows:
        key = price_family(d)   # one row per priced project: a sheet naming four registrations is one
        if key not in seen:
            seen.add(key)
            out.append((d, why))
    return out


def regnos(f: Facet, docs: List[dict], now: datetime) -> List[str]:
    return [d.get("regno") or d["_id"] for d, _ in members(f, docs, now)[:MAX_ROWS]]


# ---- what changed lately, and the month the data last changed ------------------------------------------------------------------

def changes(rows: List[dict], now: datetime) -> List[dict]:
    """Dated changes among the listed projects in the last CHANGES_DAYS: registrations, completion dates that moved, homes booked.
    [{at, text, slug, source}], newest first."""
    since, out = now - timedelta(days=CHANGES_DAYS), []
    for d in rows:
        name = link_name(d)
        on = _aware(d.get("registered_on"))
        if on and since <= on <= now:
            out.append({"at": on, "text": f"{name} was registered with MahaRERA", "slug": d["page_slug"]})
        for h in d.get("completion_history") or []:
            seen = _aware(h.get("seen_at"))
            if seen and seen >= since and h.get("to"):
                out.append({"at": seen, "slug": d["page_slug"], "path": paths.project_path(d),
                            "text": f"{name}'s filed completion date moved from {_long(_day(h.get('from'))) or 'an earlier date'} "
                                    f"to {_long(_day(h['to']))}"})
        hist = sorted(((t, h["booked"]) for h in d.get("booked_history") or []
                       if (t := _aware(h.get("at"))) and isinstance(h.get("booked"), int)), key=lambda x: x[0])
        before = [b for t, b in hist if t < since]
        inside = [(t, b) for t, b in hist if t >= since]
        if before and inside and inside[-1][1] > before[-1]:
            out.append({"at": inside[-1][0], "slug": d["page_slug"], "path": paths.project_path(d),
                        "text": f"{(more := inside[-1][1] - before[-1])} more {'unit' if mixed_use(d) else 'home'}{'s' if more != 1 else ''} booked at {name}"})
    out.sort(key=lambda c: c["at"], reverse=True)
    return [{**c, "at": c["at"].date().isoformat(), "source": "MahaRERA"} for c in out[:CHANGES_SHOWN]]


# ---- the page ----------------------------------------------------------------------------------------------------------------

def _row(d: dict, why: str, n: int, now: datetime, docs: Optional[List[dict]] = None) -> dict:
    """A card on a list. `docs` (every register record): when the card's page stands for several registrations, its homes and
    bookings are the whole project's (pages.project_scope), never its main registration's."""
    total = home_count(d)   # homes only: a building of 2 homes and 31 shops said "33 homes" (Raajwada, 2027-01-02)
    scope = project_scope(d, docs, load_index(docs)) if docs and d.get("cluster_id") else None
    return {"rank": n, "slug": d["page_slug"], "path": paths.project_path(d), "name": link_name(d), "legal_name": d.get("name", ""),
            "regno": d.get("regno") or d["_id"], "promoter": d.get("promoter") or None,
            "builder_name": builder_name(d),          # the brand buyers search; `promoter` is the company it is filed under
            "builder_slug": builder_key(d) or None,   # the brand page when there is one (areastats.brands)
            "registered_on": _day(d.get("registered_on")), "completion_now": _day(d.get("completion_now")),
            "completion_at_registration": _day(d.get("completion_at_registration")),
            "units_total": total, "units_booked": booked_homes(d), "units_open": _open(d), "reason": why, "source": "MahaRERA",
            # for the card: where it is, the cheapest published price and one picture (with where it came from); `photos` and
            # the stand-ins for a card with none (areastats.areamap.card_pictures)
            "stage": stage(d, now), "price": lowest_price(d, now), "sizes": size_prices(d, now), "photo": _photo([d]), **card_pictures(d),
            # last, so it wins: a card whose page stands for several registrations says the whole project (pages.card_counts)
            **(_whole_card(scope) if scope else {})}


def _whole_card(scope: dict) -> dict:
    out = card_counts({}, scope)
    out["units_open"] = scope["booked_of"] - scope["units_booked"] if scope["units_booked"] is not None else None
    # the date move and the registration day are one part's
    out["completion_at_registration"] = None
    return out


def _price_row(row: dict, d: dict, bhk: int, now: datetime) -> dict:
    sp = size_price(d, bhk, now) or {}
    return {**row, "price_from": sp.get("from_inr"), "price_to": sp.get("to_inr"), "price_all_in": sp.get("all_in"),
            "price_cmp": sp.get("cmp_inr"), "size_area": size_area(d, bhk, now)}


def size_area(d: dict, bhk: int, now: datetime) -> Optional[dict]:
    """The area of the project's homes of that size, for its card on a size list: {low, high, kind}, or None. From the home sizes
    the page itself may state, else the sizes its published price rows are for. Carpet and saleable areas are never one range
    (they differ by 30-40%): carpet when known, else the one kind there is. `kind` None: the source does not say which."""
    names = (f"{bhk} BHK", f"{bhk}.5 BHK")
    rows = [(x["low"], x["high"], x["kind"]) for x in shown_sizes(d.get("home_sizes")) if x.get("bhk") in names and x.get("low") and x.get("high")]
    if not rows:
        rows = [(r["sqft"], r["sqft"], r.get("area_kind")) for r in (prices.public(d.get("prices"), now) or {}).get("rows") or []
                if r.get("bhk") in names and r.get("sqft")]
    if not rows:
        return None
    named = [k for *_, k in rows if k and "not stated" not in k]
    kind = next((k for k in named if "carpet" in k), named[0] if named else None)
    mine = [r for r in rows if r[2] == kind] if kind else rows
    return {"low": min(r[0] for r in mine), "high": max(r[1] for r in mine), "kind": kind}


def possession_range(listed: List[Tuple[dict, str]], docs: List[dict]) -> Optional[dict]:
    """{from, to}: the earliest and latest completion dates filed by the listed projects, the whole list's and not only the rows a
    page has room for. A project of several registrations counts by its whole project's dates, as its card does."""
    days = []
    for d, _ in listed:
        scope = project_scope(d, docs, load_index(docs)) if d.get("cluster_id") else None
        mine = (scope["completion_first"], scope["completion_last"]) if scope else (_day(d.get("completion_now")),)
        days += [x for x in mine if x]
    return {"from": min(days), "to": max(days)} if days else None


def _budget_row(row: dict, d: dict, band: str, now: datetime) -> dict:
    """A budget list's card: its cheapest price in the band, and every size priced in it."""
    got = budget_sizes(d, band, now)
    low = min(got, key=lambda s: s["cmp_inr"]) if got else None
    return {**row, "price_from": low["from_inr"] if low else None, "price_to": None, "price_all_in": low["all_in"] if low else None,
            "budget_sizes": got}


def answer(f: Facet, place: str, rows: List[dict], as_of: str, count: Optional[int] = None, sold: int = 0,
           today: Optional[str] = None) -> str:
    """The 40-60 word answer at the top, written by code from the numbers (featured snippets and AI answers quote it). `today`
    (ISO): an "earliest" date is the earliest still ahead of it; a filed date that has passed is late, not early (2026-12-12)."""
    # the whole list's count, as the title says it: `rows` holds only the MAX_ROWS a page has room for (Wagholi's 2 BHK list
    # said "42 Projects" in its title and "30 projects" in its answer, 2026-12-12)
    n = count if count is not None else len(rows)
    who = f" by {rows[0]['promoter']}" if f.builder and rows and rows[0].get("promoter") else ""
    year = f" with completion filed for {f.possession}" if f.possession else ""
    if not rows:
        return f"As of {as_of}, no project in {place}{who}{year} matches this list in MahaRERA's records."
    first = rows[0]
    if f.budget:
        lows = [r["price_from"] for r in rows if r.get("price_from")]
        span = f" Starting prices run from {inr(min(lows))} to {inr(max(lows))}." if len(lows) > 1 else ""
        return (f"As of {as_of}, {n} project{'s' if n > 1 else ''} in {place} being built or recently finished have flats with a "
                f"published starting price {BUDGETS[f.budget][0]}. The lowest is {first['name']}: {first['reason']}.{span} "
                f"{definitions.PRICE_BASIS_NOTE}")
    if f.bhk:
        lows = [r["price_from"] for r in rows if r.get("price_from")]
        span = f" Prices start from {inr(min(lows))} to {inr(max(lows))} across them." if len(lows) > 1 else ""
        if f.intent == "all":
            return (f"As of {as_of}, {n} project{'s' if n > 1 else ''}{who} in {place}{year} being built or recently finished have "
                    f"{f.bhk} BHK flats with a published price. The lowest is {first['name']}: {first['reason']}.{span} Each one's "
                    f"possession date and homes booked are from MahaRERA.")
        base = answer(Facet(f.place, f.intent, f.possession, f.builder), place, rows, as_of, today=today)
        return f"{base} All {n} have {f.bhk} BHK flats with a published price.{span}"
    if f.intent == "new-launches":
        dates = sorted(r["completion_now"] for r in rows if r["completion_now"] and r["completion_now"] >= (today or ""))
        soon = f" The earliest filed completion date among them is {_long(dates[0])}." if dates else ""
        return (f"As of {as_of}, {n} project{'s' if n > 1 else ''}{who} in {place}{year} were registered with MahaRERA in the last "
                f"12 months. The newest is {first['name']} ({_long(first['registered_on'])}).{soon}")
    if f.intent == "top":
        gone = f" {sold} more are sold out or nearly (fewer than {OPEN_MIN} homes open)." if sold else ""
        return (f"As of {as_of}, {n} project{'s' if n > 1 else ''}{who} in {place}{year} still have {OPEN_MIN} or more homes open on "
                f"MahaRERA. {first['name']} sells fastest: {first['reason']}.{gone}")
    if f.intent == "ready-to-move":
        return (f"As of {as_of}, {n} project{'s' if n > 1 else ''}{who} in {place}{year} have passed the completion date filed with "
                f"MahaRERA in the last three years and still have {OPEN_MIN} or more homes not booked, the newest {first['name']} "
                f"({_long(first['completion_now'])}). Ask the builder for "
                f"the occupancy certificate (OC) before you book.")
    ahead = next((r for r in rows if r.get("completion_now") and r["completion_now"] >= (today or "")), None)
    soon = f" The earliest still ahead is {ahead['name']} ({_long(ahead['completion_now'])})." if ahead else ""
    return (f"As of {as_of}, {n} project{'s' if n > 1 else ''}{who} in {place} being built have completion filed with MahaRERA"
            f"{' for ' + str(f.possession) if f.possession else ''}.{soon}")


TOP_TEN_MIN = 3   # projects a top list needs before its title counts them ("Top 3 Projects"); fewer reads as no list at all


def title(f: Facet, place: str, n: int, month: Optional[str], builder_name: Optional[str] = None) -> str:
    """Search title, aiming at 60 characters: "New Launches in Kharadi, Pune: 15 on MahaRERA". The place's own page answers
    "new projects in <place>" (2026-12-24, one page per search), so this list says launches only."""
    what = {"new-launches": "New Launches", "top": "Top Projects", "ready-to-move": "Ready to Move Flats",
            "all": "Projects"}[f.intent]
    if f.bhk:
        # "2 bhk flats in lohegaon": the size and "flats" lead, as people search
        what = {"new-launches": f"New Launch {f.bhk} BHK Flats", "top": f"Top Projects with {f.bhk} BHK Flats",
                "ready-to-move": f"Ready to Move {f.bhk} BHK Flats", "all": f"{f.bhk} BHK Flats"}[f.intent]
    if f.possession and f.intent == "all" and not f.bhk:
        what = f"Projects with Possession {f.possession}"
    elif f.possession:
        what += f", Possession {f.possession}"
    if builder_name:
        what = f"{builder_name} {what}"
    if f.budget:
        what = f"Flats {BUDGETS[f.budget][0].title().replace(' To ', ' to ')}"
    when = f" ({month})" if month else ""
    tail = f"{n} Projects, Prices" if f.bhk or f.budget else f"{n} on MahaRERA"
    if f.intent == "ready-to-move":
        # what the list stands on is a filed date that passed, not an occupancy certificate, and the title says so (2027-01-02).
        # "Ready to Move Flats" stays: it is what people search
        tail = f"{n} Past Filed Date, Check OC"
        for t in (f"{what} in {place}, Pune{when}: {tail}", f"{what} in {place}{when}: {tail}", f"{what} in {place}, Pune: {tail}",
                  f"{what} in {place}: {tail}", f"{what} in {place}: Check OC"):
            if len(t) <= 62:
                return t
        return f"{what} in {place}"
    if f.intent == "top" and not (f.bhk or f.possession or builder_name) and n >= TOP_TEN_MIN:
        # people search "top 10 projects in kharadi" and click a dated, ranked list (a rival's "Ranked 2026 - Top 10 Picks" led
        # that search, 2026-11-03); the tail says how we rank ("most booked" is also searched), never "best", which is a claim
        # (pune-areas.md rules)
        what = f"Top {min(n, 10)} Projects"
        tail = "Most Booked"
        # the month before the tail: a dated list is what gets the click
        for t in (f"{what} in {place}, Pune{when}: {tail}", f"{what} in {place}, Pune{when}", f"{what} in {place}{when}"):
            if len(t) <= 62:
                return t
    for t in (f"{what} in {place}, Pune{when}: {tail}", f"{what} in {place}, Pune: {tail}", f"{what} in {place}, Pune{when}",
              f"{what} in {place}{when}", f"{what} in {place}"):
        if len(t) <= 62:
            return t
    return f"{what} in {place}"


def _capital(price: str) -> str:
    return price.replace(" lakh", " Lakh").replace(" crore", " Crore")


def tuned_title(f: Facet, place: str, n: int, lowest: int) -> str:
    """A tuned size list's title: the lowest price in it, which is what the search asks ("2 bhk in wagholi price"). No month:
    the page dates its prices in its first lines."""
    what, price = f"{f.bhk} BHK Flats in {place}", _capital(inr(lowest))
    for t in (f"{what}, Pune from {price}: {n} Projects", f"{what} from {price}: {n} Projects", f"{what}, Pune from {price}"):
        if len(t) <= 62:
            return t
    return f"{what} from {price}"


def tuned_answer(f: Facet, place: str, rows: List[dict]) -> str:
    """The price first: the range, the middle price and when the prices were checked. All on the all-inclusive footing
    (`price_cmp`), as the place page's price table states the same range."""
    priced = sorted((r for r in rows if r.get("price_cmp")), key=lambda r: r["price_cmp"])
    low, high, middle = priced[0]["price_cmp"], priced[-1]["price_cmp"], priced[(len(priced) - 1) // 2]["price_cmp"]
    days = sorted(r["price_checked"] for r in priced if r.get("price_checked"))
    when = ""
    if days:
        when = f" Prices checked {_long(days[0])}" + (f" to {_long(days[-1])}" if days[-1] != days[0] else "") + "."
    return (f"{f.bhk} BHK flats in new projects in {place}, Pune start from {inr(low)} to {inr(high)}, all inclusive. Half of "
            f"the {len(priced)} projects start at {inr(middle)} or less; the lowest is {priced[0]['name']}.{when} Possession "
            f"dates and homes booked are from MahaRERA.")


def h1(f: Facet, place: str, builder_name: Optional[str] = None) -> str:
    what = LABEL[f.intent]
    if f.bhk:
        what = {"new-launches": f"New launch {f.bhk} BHK flats", "top": f"Top projects with {f.bhk} BHK flats",
                "ready-to-move": f"Ready to move {f.bhk} BHK flats", "all": f"{f.bhk} BHK flats in new projects"}[f.intent]
    if f.possession and f.intent == "all" and not f.bhk:
        what = f"Projects with possession in {f.possession}"
    elif f.possession:
        what += f" with possession in {f.possession}"
    if builder_name:
        what = f"{builder_name}: {what[0].lower()}{what[1:]}"
    if f.budget:
        what = f"New projects with flats {BUDGETS[f.budget][0]}"
    # the heading says what has not been checked: MahaRERA shows a filed date, never the occupancy certificate (2027-01-02)
    unchecked = " (OC not checked)" if f.intent == "ready-to-move" else ""
    return f"{what} in {place}, Pune{unchecked}"


def in_search(listed: List[Tuple[dict, str]]) -> bool:
    """Asks Google to index the list: it has MIN_LISTED projects, and MIN_PROJECTS of them are pages in search themselves. A list of register-only
    pages is the same template filled with the same register fields, the kind of page that sank the site on 2026-10-26
    (seo-system.md section 11); it still shows every project to visitors."""
    return len(listed) >= MIN_LISTED and sum(1 for d, _ in listed if searchable(d)) >= MIN_PROJECTS


def beside_area(d: dict, docs: List[dict], ix, sheets: dict, today) -> dict:
    """A card's selling pace and its builder's record on filed dates, in the words the project page's "How it compares" uses;
    no stars on a list. {selling_pace, builder_record, pace_median}, each None where the page would have no figure."""
    scope = project_scope(d, docs, ix) if d.get("cluster_id") else None
    got = compare_stars(d, scope, docs, ix, sheets, today)
    rows = {r["key"]: r for r in (got or {}).get("rows") or []}
    pace, record = rows.get("selling_pace") or {}, rows.get("builder_record") or {}
    return {"selling_pace": pace.get("value_text") if pace.get("value") is not None else None,
            "builder_record": record.get("value_text"), "pace_median": pace.get("area_median_text")}


def rows_limit(f: Facet) -> int:
    return SIZE_ROWS if f.bhk or f.budget else MAX_ROWS


def glance(rows: List[dict]) -> dict:
    """A size or budget list in figures, over its rows: how the carpet areas run, the middle project's selling pace in the area,
    the years its projects are filed to complete (a project of several registrations by its latest) and what the land sheets
    read say of court cases. A part with nothing known is None or empty."""
    areas = [a for r in rows if (a := r.get("size_area")) and "carpet" in (a.get("kind") or "")]
    carpet = {"low": min(a["low"] for a in areas), "high": max(a["high"] for a in areas), "projects": len(areas)} if areas else None
    ends = [day for r in rows if (day := r.get("possession_to") or r.get("completion_now"))]
    years: Dict[int, int] = {}
    for day in ends:
        years[_year(day)] = years.get(_year(day), 0) + 1
    courts = [r["court"] for r in rows if r.get("court")]
    pace = next((r["pace_median"] for r in rows if r.get("pace_median")), None)
    return {"projects": len(rows), "carpet": carpet, "pace_median": pace,
            "possession": [{"year": y, "projects": years[y]} for y in sorted(years)],
            "court": {"read": len(courts), "listed": sum(1 for c in courts if c["listed"])} if courts else None}


def facet_view(f: Facet, docs: List[dict], now: datetime, stamps: Optional[dict] = None, sheets: Optional[dict] = None) -> dict:
    """Everything the page shows for a facet, from records already loaded (`docs`: every register record; `sheets`: MahaRERA's
    land sheets by registration, landview.all_sheets)."""
    prim = _primaries(docs)
    listed = members(f, prim, now, docs)
    limit = rows_limit(f)
    rows_docs = [d for d, _ in listed[:limit]]
    rows = [_row(d, why, i + 1, now, docs) for i, (d, why) in enumerate(listed[:limit])]
    gone = sold_out(f, prim, now) if f.intent == "top" and not f.bhk else []
    if f.bhk:
        rows = [_price_row(r, d, f.bhk, now) for r, d in zip(rows, rows_docs)]
    if f.budget:
        rows = [_budget_row(r, d, f.budget, now) for r, d in zip(rows, rows_docs)]
    ix = load_index(docs)
    rows = [{**r, **beside_area(d, docs, ix, sheets or {}, now.date())} for r, d in zip(rows, rows_docs)]
    if sheets:
        rows = [{**r, **landview.list_facts(page_records(d, docs, ix), sheets, r["regno"])} for r, d in zip(rows, rows_docs)]
    place = place_name(f.place, docs)
    as_of = _long(now.date().isoformat())
    changed = changes(rows_docs, now)
    stamps = stamps if stamps is not None else cluster_stamps(docs)
    updated = [u for u in (cluster_updated(d, docs, stamps) for d in rows_docs) if u]
    # the month in the title is the month the data last changed, never just today's month: a dated change on the list, else the
    # newest re-read that changed one of its projects' pages (before, a list with no dated change had no month at all)
    last_change = max((datetime.fromisoformat(c["at"]).replace(tzinfo=timezone.utc) for c in changed), default=None) \
        or _updated_at(max(updated) if updated else None)
    builder_name = next((r["promoter"] for r in rows if r.get("promoter")), None) if f.builder else None
    head = title(f, place, len(listed), _month(last_change), builder_name)
    said = answer(f, place, rows, as_of, len(listed), len(gone), today=now.date().isoformat())
    # every "N BHK flats in <place>" list leads with the price once enough of its projects have one
    plain_size = bool(f.bhk) and f.intent == "all" and not (f.possession or f.builder)
    tuned = plain_size and sum(1 for r in rows if r.get("price_cmp")) >= TUNED_MIN
    if tuned:
        # a seller's own price was not "checked" on a day: only a published one says when
        rows = [{**r, "price_checked": None if (size_price(d, f.bhk, now) or {}).get("seller")
                 else (prices.public(d.get("prices"), now) or {}).get("read_at")} for r, d in zip(rows, rows_docs)]
        head = tuned_title(f, place, len(listed), min(r["price_cmp"] for r in rows if r.get("price_cmp")))
        said = tuned_answer(f, place, rows)
    return {
        "key": f.key, "path": f.path, "place": {"key": f.place, "slug": place_slug(f.place), "name": place},
        "intent": f.intent, "possession": f.possession, "builder": f.builder, "builder_name": builder_name, "bhk": f.bhk,
        "budget": f.budget, "budget_label": BUDGETS[f.budget][0] if f.budget else None,
        "title": head, "h1": h1(f, place, builder_name), "tuned": tuned,
        "answer": said, "rows": rows, "count": len(listed), "changes": changed,
        "possession_range": possession_range(listed, docs) if f.bhk or f.budget else None,
        "glance": glance(rows) if (f.bhk or f.budget) and rows else None,
        "sold_out": [_row(d, why, 0, now, docs) for d, why in gone[:MAX_ROWS]], "sold_out_count": len(gone),
        "picks": picks(listed, prim, now) if f.intent == "top" and not f.bhk else [],
        "month": _month(last_change), "page_updated": max(updated) if updated else None,
        "indexable": in_search(listed), "as_of": now.date().isoformat(), "source": "MahaRERA public records",
    }


async def view(db, place: str, segments: List[str], now: Optional[datetime] = None) -> Optional[dict]:
    """The page for URL segments, or {"redirect_to": path} when they are in another order; None for an unknown facet."""
    f = parse(place, segments)
    if f is None or f.is_place_page:
        return None
    if f.segments != [s.strip().lower() for s in segments]:
        return {"redirect_to": f.path}
    now = now or datetime.now(timezone.utc)
    docs = await Store(db).shared_projects()
    if not any(d.get("pune_place") == f.place for d in docs):
        return None
    await mark_seller_prices(db, docs)
    out = facet_view(f, docs, now, sheets=await landview.all_sheets(db))
    # each card leads with its project page's picture: the owner's chosen photo, else the selling agent's (cardphotos)
    await cardphotos.lead_cards(db, out["rows"] + out["sold_out"])
    return out


# ---- the showcase on the buying-from-abroad page (owner 2027-01-02: "projects need to be of good builders, luxury. And let's not put
# the one for which we don't have details or photos. Also let's have new launches") ----------------------------------------------
LUXURY_BHK = 3                      # judged on the larger homes: a project's 1 and 2 BHK say nothing about its class
LUXURY_FROM_INR = 15_000_000        # Rs 1.5 crore, the line Anarock's reports draw for luxury
LUXURY_SHOWN = 12


def _luxury(d: dict, now: datetime) -> bool:
    """A new launch of homes from a builder on the major-builders list, with its filed details and a published price for a 3 BHK
    or bigger of LUXURY_FROM_INR or more (the cheapest of its larger sizes)."""
    if not (hot.launch(d, now) and brands.of(d) and homes(d) and indexable(d)) or _open(d) == 0:
        return False
    larger = [s["from_inr"] for s in size_prices(d, now) if s["bhk"] >= LUXURY_BHK]
    return bool(larger) and min(larger) >= LUXURY_FROM_INR


async def luxury_launches(db, now: Optional[datetime] = None) -> List[dict]:
    """Cards for every project of the district that passes `_luxury` and has a picture of its own to show, newest registration
    first. A card with only a map or a logo is left out; it comes in by itself once its pictures are added."""
    now = now or datetime.now(timezone.utc)
    docs = await Store(db).shared_projects()
    await mark_seller_prices(db, docs)
    picked = sorted((d for d in _primaries(docs) if _luxury(d, now)), key=lambda d: (_day(d.get("registered_on")) or "", link_name(d)),
                    reverse=True)
    rows = [_row(d, f"registered with MahaRERA on {_long(_day(d.get('registered_on')))}", 0, now, docs) for d in picked]
    # the owner's or the selling agent's pictures come first here too, and a picture the owner hid is gone (cardphotos)
    await cardphotos.lead_cards(db, rows)
    shown = [r for r in rows if r.get("photos") or r.get("photo")][:LUXURY_SHOWN]
    return [{**r, "rank": i} for i, r in enumerate(shown, 1)]


def place_prices(place: str, docs: List[dict], now: datetime) -> dict:
    """The place page's "Flat prices in <place>" table: per home size, how many projects being sold have a published price, the
    lowest and highest starting price, and the cheapest project. {as_of, sizes: [{bhk, projects, low, high, cheapest}], usual:
    [{bhk, low, high, projects}]} (`usual`: the rounded price idea, areastats.priceidea).
    Prices only as areastats.prices publishes them; MIN_PRICED projects or a size is left out (one project is not a price)."""
    # each project's price once: a sheet printing four registrations' numbers is one project (pages.one_price_each)
    prim = _primaries(docs)
    pool = one_price_each([d for d in prim if d.get("pune_place") == place and indexable(d) and not is_old(d, now.date())])
    sizes = []
    for b in BHKS:
        # the size's row counts what its link opens: the "<n> BHK flats in <place>" list's own members, cheapest first on the
        # all-inclusive footing (2026-11-30). Counted apart, the Wagholi table said 44 with 2 BHK flats and the list it linked
        # to said 42, because the table kept sold-out projects the list leaves out (2026-12-12)
        listed = members(Facet(place, "all", bhk=b), prim, now, docs)
        got = [(sp["cmp_inr"], link_name(d), d["page_slug"]) for d, _ in listed if (sp := size_price(d, b, now))]
        if len(got) >= MIN_PRICED:
            sizes.append({"bhk": b, "projects": len(got), "low": got[0][0], "high": max(g[0] for g in got),
                          "cheapest": {"name": got[0][1], "slug": got[0][2]}, "path": Facet(place, "all", bhk=b).path,
                          "key": Facet(place, "all", bhk=b).key})
    # the usual band per size (areastats.priceidea): published prices and the ones a single site gives, rounded, never exact
    usual = priceidea.area_bands(prices.starts(d.get("prices"), now, on_all_in=True) for d in pool)   # all inclusive, as the project pages
    # the place's ₹ per sq ft of carpet area, with its working (areastats.pagefacts.place_rate), from the same projects
    rate = pagefacts.place_rate((link_name(d), d.get("page_slug"), prices.public(d.get("prices"), now)) for d in pool)
    return {"place": place, "as_of": now.date().isoformat(), "sizes": sizes,
            "usual": [{k: u[k] for k in ("bhk", "low", "high", "projects")} for u in usual], "rate": rate}


async def prices_view(db, place: str, now: Optional[datetime] = None) -> dict:
    docs = await Store(db).shared_projects()
    await mark_seller_prices(db, docs)
    return place_prices(place_key(place), docs, now or datetime.now(timezone.utc))


def seeds(docs: List[dict]) -> List[Facet]:
    """The first facets for every place with an indexable project: focus areas first, then by how many projects a place has."""
    counts: Dict[str, int] = {}
    for d in docs:
        if d.get("pune_place") and d.get("page_slug") and indexable(d):
            counts[d["pune_place"]] = counts.get(d["pune_place"], 0) + 1
    order = sorted(counts, key=lambda k: (k not in FOCUS, FOCUS.index(k) if k in FOCUS else 0, -counts[k], k))
    # budget lists start in our focus areas only; elsewhere a budget page waits for people to search for it (seo.grow)
    return [Facet(k, i) for k in order for i in ("new-launches", "top", "ready-to-move")] + \
        [Facet(k, "all", bhk=b) for k in order for b in SEED_BHKS] + \
        [Facet(k, "all", budget=b) for k in order if k in FOCUS for b in BUDGETS]
