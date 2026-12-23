"""Prices a project's pages show, read from the web (owner 2026-10-20: "enrichment by our agent/crawler"; Upper Kharadi first).

One more step of the project-page enrichment (areastats.enrich), after the web facts and the profile, on the same pages (each
fetched once per round): the builder's own site first, then the property sites that rank for the project. Unlike the profile
it is read for finished projects too (their last homes are still sold).

For one project (a tower group is read once, on its primary record):
1. only the lines of a page with a price on them (Rs / lakh / crore) go to the model (the critical one: Gemini first); a page
   with none costs no call.
2. the model returns [{size, from_inr, to_inr, from_quote, to_quote}]: what that page asks for THIS project, per home size
   ('3 BHK Luxe' is a 3 BHK). Kept only when each quote is a line of the page, the low price is an amount CODE reads from
   from_quote and the high one from to_quote ("1.25 Cr" -> 12500000): the model never supplies a number. A size row's lines
   must name that size and no line may name several ("30 L - 49 L Dec 2019 1, 1.5, 2 BHK" is a list of other projects), and a
   size priced under PLAUSIBLE of the page's own overall price is dropped (another project's line). When the line states the
   home's size in sq ft, the price per sq ft must be inside RATE_PER_SQFT (a misread unit, a whole building's price); `public`
   runs the same check on stored rows, so a price read before it goes from the pages at once.
3. published per size when the builder's site states it; or two sites or more give prices within AGREE of each other, taxes
   counted alike (the lowest of the prices the most sites agree on); or one site gives it and another site's price for the
   project stands behind it (`_covers`: its overall range, or a neighbouring size in the right order; never the project's
   "starting from" price or a smaller home's behind a bigger home). Those sites are the sources. Never a price from the model's own knowledge.
Sites price a project, not one MahaRERA registration of it, so pages are matched on the whole project's name (pages.family_name:
"Pristine O2 World" for "Pristine O2 World Part 3", whose exact name no page prints: 2026-11-02, 9 of 20 unpriced Upper Kharadi
projects were losing most of their pages that way). The shorter name matches more, so a page must then also name the builder or
the place. Only prices read this way: web facts and pictures keep the exact name (a picture of another phase is a wrong picture).
Stored on the register record as `prices` = {at, rows: [{bhk, from_inr, to_inr, official, sources: [{site, url, official,
quote}]}], read: [{site, url, ok, why}], seen: [{bhk, from_inr, to_inr, site, url, quote}]} (`seen`: every reading that
passed the checks, agreed or not, for the rounded price idea in areastats.priceidea). Each size's price is also kept, dated, in `price_history` ([{at, bhk, from_inr, to_inr,
official, sites}]) when it is new or differs from that size's last reading: `prices` is replaced every round and the sites
show only today's price, so this is the only record of how a project's prices moved (docs/plan/seo-system.md 8b). A round that finds nothing keeps the last rows while they are under KEEP_DAYS old:
prices change, an old one goes. `public` is what the pages show (with `sqft`, the size the lowest price is for, when its
line states it, and `per_sqft`, that price over that size); `price_from` the lowest, for the area lists.
"""
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from typing import Any, Dict, List, Optional

from app.modules.listings import homes as listing_homes, projectlive
from app.modules.newsroom.store import Store
from app.platform.text import money

from app.core import definitions
from . import pagefacts, pages, priceidea, webfacts, websearch

log = logging.getLogger(__name__)

MAX_PAGES = 4
PAGE_CHARS = 4000                     # price lines are short: what one model call reads
AGREE = 0.15                          # two sites' prices within 15% of each other agree
PLAUSIBLE = 0.7                       # a size priced under 70% of the page's own overall price is another project's
KEEP_DAYS = definitions.PRICE_FRESH_DAYS
PRICE_HISTORY = 400                   # dated price readings kept per project (one per size per change)
MIN_INR, MAX_INR = 1_000_000, 500_000_000   # 10 lakh .. 50 crore: outside is a misread (a booking amount, a per-sq.ft rate)
# a price is checked against the size its own line states (owner 2026-10-24: "correct prices"): a 750 sq ft 2 BHK read at
# ₹9.6 Cr is a misread unit or another project's line. Wide on purpose: sites mix carpet and saleable area, and Pune runs from
# about ₹4,000 a sq ft at the edges to ₹30,000 in the costliest streets.
RATE_PER_SQFT = (2_500, 40_000)
AREA_SQFT = (200, 10_000)             # a home's size; outside is a plot, a township's acreage or a misread
SIZES = ("1 RK", "1 BHK", "1.5 BHK", "2 BHK", "2.5 BHK", "3 BHK", "3.5 BHK", "4 BHK", "4.5 BHK", "5 BHK", "Plot", "All homes")

AMOUNT = re.compile(r"(?:₹|rs\.?|inr)?\s*(\d{1,3}(?:,\d{2,3})+|\d+(?:\.\d+)?)\s*(crores?|cr\.?|lakhs?|lacs?|lac|l\b|l\*)?", re.I)
PRICE_LINE = re.compile(r"(?:₹|\brs\.?\s*\d|\binr\s*\d|\d\s*(?:crores?|cr\b|lakhs?|lacs?|l\b|l\*))", re.I)
PER_UNIT = re.compile(r"/\s*sq|per\s*sq|psf|/\s*month|per\s*month", re.I)
# a price line that says the taxes are in it: "84.05 Lacs All In", "₹1.2 Cr (all-inclusive)", "incl. of taxes" (owner
# 2026-11-30: House Deal's and several sites' prices are all-inclusive; the page added GST and stamp duty a second time)
ALL_IN = re.compile(r"\ball[\s-]*in(?:c\.?|cl\.?|clusive)?(?![a-z])|\binc(?:l|lusive)?\.?\s+of\s+(?:all\s+)?taxes", re.I)
# sites whose every price is all-inclusive, whatever its line says: housiey.com ("All Inc. Price (Inc. of Taxes & Charges)") and
# beyondwalls.com ("Total Price = Agreement Price + SDR + GST"). Ritzz City showed "Total Price: ₹39.83 L" from the second with GST
# and stamp duty added again (2026-12-01): the line never says "all in".
ALL_IN_SITES = ("housiey.com", "beyondwalls.com")


def is_all_in(quote: str, site: Optional[str] = None, price: Optional[int] = None, sqft: Optional[int] = None) -> bool:
    """A price that already holds GST, stamp duty and registration: its line says so, or its site always quotes that way and
    the price is not a bare rate times the size (`base_price`: such a site's "total" is then only the agreement price)."""
    if ALL_IN.search(quote or ""):
        return True
    return any((site or "").endswith(s) for s in ALL_IN_SITES) and not base_price(price, sqft)


# a price that is exactly a round rate times the home's size is the agreement price alone: GST at 5% and stamp duty at 7% never
# leave a whole rate. Namrata Vasudha (2026-12-18): beyondwalls.com's "Total Price" for a 343 sq ft 1 BHK was ₹17.15 Lakh,
# 343 x ₹5,000, and the page and the chat called it all-inclusive; the builder lists ₹33.88 Lakh all-inclusive for its 1 BHK.
BASE_RATE_STEP = 50


def base_price(price: Optional[int], sqft: Optional[int]) -> bool:
    """`price` is a whole rate a sq ft, in steps of BASE_RATE_STEP, times `sqft`: an agreement price with no taxes in it."""
    if not price or not sqft:
        return False
    rate, rest = divmod(int(price), int(sqft))
    return rest == 0 and rate % BASE_RATE_STEP == 0


NOT_PRICE = re.compile(r"\b(emi|booking|token|down\s*payment|rent(?:al)?|offer|discount|cashback|stamp\s*duty|gst)\b", re.I)
AREA = re.compile(r"(?<![\d,.])(\d{1,2},\d{3}|\d{3,5})(?:\.\d+)?\s*(?:(?:-|–|to)\s*(\d{1,2},\d{3}|\d{3,5})(?:\.\d+)?\s*)?"
                  r"(?:sq\.?\s*\.?\s*f(?:ee)?t\b\.?|sqft\b|sft\b|square\s*f(?:ee|oo)t\b)", re.I)
SIZE_IN = re.compile(r"((?:\d(?:\.5)?\s*(?:,|/|&|and|or)\s*)*\d(?:\.5)?)\s*(bhk|rk)\b", re.I)

SYSTEM = ("You read the lines of one web page that mention prices, for a housing project in Pune. Give the prices asked for "
          "THAT project only, one row per home size: size (one of " + ", ".join(SIZES) + "; a variant such as '3 BHK Luxe' is "
          "its size, '3 BHK'; 'All homes' for the project's overall price), the lowest price from_inr and the highest to_inr "
          "(null when the page gives only one), both in rupees, and for each the exact line of the page it is on, copied word "
          "for word: from_quote and to_quote (the same line when both are on it). Pages also list OTHER or similar projects, "
          "often one line each with a price, a possession date and several sizes ('30 L - 49 L Dec 2019 1, 1.5, 2 BHK'): "
          "leave those out. Leave out per-sq.ft rates, booking amounts, down payments, EMIs, rents and offers. Leave the list "
          'empty when the page gives no price for the project. Answer as JSON: {"prices": [{"size": "2 BHK", '
          '"from_inr": 9600000, "to_inr": 10200000, "from_quote": "...", "to_quote": "..."}]}')


def amounts(quote: str) -> List[int]:
    """The rupee amounts code reads from a sentence: "₹ 1.25 Cr - 1.6 Cr" -> [12500000, 16000000]; per-sq.ft rates are not."""
    out = []
    for m in AMOUNT.finditer(quote or ""):
        raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
        tail = quote[m.end():m.end() + 12]
        if PER_UNIT.match(tail.strip()) or re.match(r"\s*(?:/\s*sq|sq\.?\s*ft|sqft)", tail, re.I):
            continue
        try:
            n = float(raw)
        except ValueError:
            continue
        if unit.startswith("cr"):
            n *= 10_000_000
        elif unit.startswith("l"):
            n *= 100_000
        elif "," not in m.group(1) and not m.group(0).strip()[:1] in ("₹", "r", "R", "i", "I"):
            continue   # a bare number with no unit and no rupee sign is a size or a count, not a price
        if MIN_INR <= n <= MAX_INR:
            out.append(int(round(n)))
    return out


def _close(a: Optional[int], b: Optional[int]) -> bool:
    return a is not None and b is not None and abs(a - b) <= 0.005 * max(a, b)


def price_lines(text: str, limit: int = PAGE_CHARS) -> str:
    out, size = [], 0
    for ln in text.split("\n"):
        if len(ln) < 6 or len(ln) > 400 or not PRICE_LINE.search(ln):
            continue
        if size + len(ln) > limit:
            break
        out.append(ln)
        size += len(ln) + 1
    return "\n".join(out)


def size_of(v: Any) -> Optional[str]:
    """'2BHK', '3 BHK Luxe' -> '2 BHK', '3 BHK'; 'All homes', 'Plot', '1 RK'; None for anything else."""
    s = " ".join(str(v or "").split()).lower()
    for want in ("All homes", "Plot"):
        if s == want.lower():
            return want
    m = re.match(r"(\d(?:\.5)?)\s*(bhk|rk)\b", s)
    got = f"{m.group(1)} {m.group(2).upper()}" if m else None
    return got if got in SIZES else None


def sizes_named(quote: str) -> List[set]:
    """The sizes each size mention of a line names: '2BHK' -> [{'2 BHK'}], '1, 1.5, 2 BHK' -> [{'1 BHK', '1.5 BHK', '2 BHK'}]."""
    return [{f"{n} {m.group(2).upper()}" for n in re.findall(r"\d(?:\.5)?", m.group(1))} for m in SIZE_IN.finditer(quote or "")]


def _amount_in(want: Any, quote: str) -> Optional[int]:
    n = webfacts.number(want)
    return next((a for a in amounts(quote) if n is not None and _close(a, int(n))), None)


def row_ok(row: dict, page: str) -> Optional[dict]:
    """The row with code-read amounts, or None. Each quote is on the page; the low price is one code reads from from_quote,
    the high one from to_quote; a size row's lines name that size and no line names several (a list of other projects)."""
    size = size_of(row.get("size"))
    lo_q = " ".join(str(row.get("from_quote") or row.get("quote") or "").split())
    hi_q = " ".join(str(row.get("to_quote") or "").split()) or lo_q
    quotes = list(dict.fromkeys([lo_q, hi_q]))
    if size is None or any(NOT_PRICE.search(q) or not webfacts.on_page(q, page) for q in quotes):
        return None
    if size != "All homes":
        named = [m for q in quotes for m in sizes_named(q)]
        if not named or any(len(m) > 1 or size not in m for m in named):
            return None
    lo = _amount_in(row.get("from_inr"), lo_q)
    if lo is None:
        return None
    hi = _amount_in(row.get("to_inr"), hi_q) if row.get("to_inr") else None
    got = {"bhk": size, "from_inr": lo, "to_inr": hi if hi and hi > lo else None, "quote": " / ".join(quotes)[:300]}
    return got if rate_ok(got, " / ".join(quotes)) else None


def plausible(readings: List[dict]) -> List[dict]:
    """One page's rows without the sizes priced far under the page's own overall price (another project's line)."""
    overall = [r["from_inr"] for r in readings if r["bhk"] == "All homes"]
    if not overall:
        return readings
    floor = PLAUSIBLE * min(overall)
    return [r for r in readings if r["bhk"] == "All homes" or r["from_inr"] >= floor]


def areas_in(quote: str) -> List[int]:
    """The home sizes in sq ft a line states: '2 BHK 740 - 957 sq.ft ₹72 L' -> [740, 957]. A rate ('₹12,000 per sq ft',
    '₹9,500/sq ft') is not a size, and neither is a number outside AREA_SQFT."""
    out = []
    for m in AREA.finditer(quote or ""):
        if re.search(r"(?:₹|rs\.?|inr)\s*$", quote[max(0, m.start() - 5):m.start()], re.I):
            continue
        out += [int(g.replace(",", "")) for g in m.groups() if g and AREA_SQFT[0] <= int(g.replace(",", "")) <= AREA_SQFT[1]]
    return out


def rate_ok(row: dict, quote: str) -> bool:
    """A price fits the size its own line states: price / sq ft inside RATE_PER_SQFT. The smallest size goes with the lowest
    price and the largest with the highest. A line with no size, and a plot, are not checked (nothing to divide by)."""
    sizes = areas_in(quote)
    if not sizes or row.get("bhk") == "Plot":
        return True
    lo, hi = RATE_PER_SQFT
    pairs = [(row["from_inr"], min(sizes))] + ([(row["to_inr"], max(sizes))] if row.get("to_inr") else [])
    return all(lo <= price / sqft <= hi for price, sqft in pairs)


# what a home of this many bedrooms can measure, in sq ft: a line outside it is a tower's or a whole floor's area, or a misread
SIZE_RANGE = {1: (250, 1000), 2: (400, 1700), 3: (600, 3000), 4: (900, 7000), 5: (1200, 10000)}
SIZE_BHK = re.compile(r"(\d(?:\.5)?)\s*-?\s*bhk", re.I)
MAX_SIZE_TYPES = 4                    # a page sizing more kinds of home than this is about several projects


def area_kind(text: str) -> str:
    """Sites mix kinds of area, and saleable area runs 30-40% over carpet (owner 2026-11-03): a size never goes without its kind."""
    if re.search(r"carpet|rera area", text, re.I):
        return "carpet area"
    if re.search(r"saleable|sellable|built[- ]?up|super", text, re.I):
        return "saleable area"
    return "area kind not stated"


def sizes_on(text: str) -> Dict[str, dict]:
    """{"2 BHK": {low, high, kind, quote}} a page states, by code and no model: size tables hold no price, so the price lines
    alone found sizes for 5 of 40 projects where 32 had them on pages already read (2026-11-05). A line names one kind of home;
    its area may be on the next line, as table cells are. A page sizing many kinds of home is a list and gives nothing."""
    lines = [x.strip() for x in (text or "").split("\n") if x.strip()]
    found: Dict[str, dict] = {}
    for line, after in zip(lines, lines[1:] + [""]):
        types = set(SIZE_BHK.findall(line))
        if len(types) != 1:
            continue
        said = line if areas_in(line) else f"{line} {after}" if not SIZE_BHK.search(after) else line
        kind_of_home = types.pop()
        low_ok, high_ok = SIZE_RANGE.get(int(float(kind_of_home)), (0, 0))
        areas = [a for a in areas_in(said) if low_ok <= a <= high_ok]
        if areas and len(said) <= 200:
            key, was = f"{kind_of_home} BHK", found.get(f"{kind_of_home} BHK")
            low, high = (min(areas + [was["low"]]), max(areas + [was["high"]])) if was else (min(areas), max(areas))
            found[key] = {"low": low, "high": high, "kind": was["kind"] if was and was["kind"] != "area kind not stated" else area_kind(said), "quote": said}
    return {} if len(found) > MAX_SIZE_TYPES else found


def sqft_of(row: dict, quote: str) -> Optional[int]:
    """The size its lowest price is for, as the line states it (carpet or saleable: sites differ); None when not stated."""
    sizes = areas_in(quote)
    return min(sizes) if sizes and row.get("bhk") != "Plot" else None


async def read_prices(llm, src: dict, name: str, text: str) -> tuple:
    """(readings, why): [{bhk, from_inr, to_inr, quote, site, url, official}] that passed the checks."""
    part = price_lines(text)
    if not part:
        return [], "no prices on the page"
    try:
        out = await llm.json(SYSTEM, f"Project: {name}\nPage: {src['url']}\n\n{part}")
    except Exception as e:
        log.exception("prices: model call failed for %s", src["url"])
        return [], f"model call failed ({type(e).__name__})"
    if not isinstance(out, dict):
        return [], webfacts.NO_ANSWER
    readings, refused = [], 0
    for r in (out or {}).get("prices") or []:
        got = row_ok(r if isinstance(r, dict) else {}, text)
        if got is None:
            refused += 1
            continue
        readings.append({**got, "site": src["site"], "url": src["url"], "official": src["official"]})
    kept = plausible(readings)
    refused += len(readings) - len(kept)
    return kept, f"{len(kept)} prices" + (f", {refused} refused" if refused else "")


def _with_taxes(r: dict, key: str = "from_inr") -> int:
    """A reading's price on the all-inclusive footing: two sites are compared like for like. ₹80 L before taxes and ₹90 L all
    inclusive are one price, and ₹80 L all inclusive and ₹90 L before taxes are not (compared as printed until 2026-12-23)."""
    q = str(r.get("quote") or "")
    sqft = sqft_of(r, q)
    if is_all_in(q, r.get("site"), r["from_inr"], sqft):
        return r[key]
    return pagefacts.add_taxes(r[key], sqft if key == "from_inr" else None, r["bhk"] == "Plot")


def _near(a: int, b: int) -> bool:
    return abs(a - b) <= AGREE * max(a, b)


def _covers(other: dict, r: dict, smallest: Optional[str]) -> bool:
    """Another site's price for the project stands behind this size's price: its range takes it in (within AGREE), and it is not
    just another home's price. The project's "starting from" is its `smallest` home's, so for a bigger home the overall price must
    be a range that starts lower; and another size must be in order, a smaller home cheaper and a bigger one dearer. Before
    2026-12-23 one site's 1 BHK at ₹45 L stood behind another's 3 BHK at ₹45 L (the pattern on Ekaant, Ravet's page)."""
    start, price = _with_taxes(other), _with_taxes(r)
    top = _with_taxes(other, "to_inr") if other.get("to_inr") else start
    if not start * (1 - AGREE) <= price <= top * (1 + AGREE):
        return False
    if other["bhk"] == "All homes":
        return r["bhk"] in ("All homes", smallest) or (top > start and price > start)
    if "Plot" in (other["bhk"], r["bhk"]) or r["bhk"] == "All homes":
        return other["bhk"] == r["bhk"] or r["bhk"] == "All homes"
    if other["bhk"] == r["bhk"]:
        return True
    return start < price if SIZES.index(other["bhk"]) < SIZES.index(r["bhk"]) else start > price


def _agreeing(rs: List[dict]) -> List[dict]:
    """The readings of one size that the most sites agree on, one a site, the lowest price first; [] when no two sites agree. The
    first two that agreed were taken before 2026-12-23, so two old pages could outvote three with today's price."""
    best: List[dict] = []
    for a in rs:
        by_site: Dict[str, dict] = {}
        for b in rs:
            if _near(_with_taxes(a), _with_taxes(b)) and (b["site"] not in by_site or _with_taxes(b) < _with_taxes(by_site[b["site"]])):
                by_site[b["site"]] = b
        group = sorted(by_site.values(), key=_with_taxes)
        if len(group) > 1 and (len(group), -_with_taxes(group[0])) > (len(best), -_with_taxes(best[0]) if best else 0):
            best = group
    return best


def agree(readings: List[dict]) -> List[dict]:
    """One row per size: the builder's site's (its lowest, when it prices several kinds of that size); else the lowest of the
    prices the most sites agree on (`_agreeing`); else one site's, when another site's price for the project stands behind it
    (`_covers`). Every comparison is all inclusive (`_with_taxes`); the row keeps the price as its site printed it."""
    out = []
    smallest = next((s for s in SIZES if s not in ("Plot", "All homes") and any(r["bhk"] == s for r in readings)), None)
    for size in SIZES:
        rs = [r for r in readings if r["bhk"] == size]
        own = [r for r in rs if r["official"]]
        pick = backing = None
        if own:
            pick = min(own, key=_with_taxes)
            backing = [pick]
        elif _agreeing(rs):
            backing = _agreeing(rs)
            pick = backing[0]
        for a in rs if pick is None else []:
            b = next((b for b in readings if b["site"] != a["site"] and _covers(b, a, smallest)), None)
            if b:
                pick, backing = a, [a, b]
                break
        if pick is None:
            continue
        out.append({"bhk": size, "from_inr": pick["from_inr"], "to_inr": pick.get("to_inr"), "official": bool(own),
                    "sources": [{"site": r["site"], "url": r["url"], "official": r["official"], "quote": r["quote"]} for r in backing]})
    # 'All homes' only when no size has a price of its own
    sized = [r for r in out if r["bhk"] != "All homes"]
    return sized or out


def _model(llm):
    """The critical model (Gemini first, then every provider) for prices: a price is the fact a buyer acts on. The enrichment's
    budgeted client (areastats.budget) already sends prices to Gemini for the projects that matter and meters it: kept."""
    if getattr(llm, "budgeted", False):
        return llm
    try:
        from app.platform.llm import critical_llm
        return critical_llm() or llm
    except Exception:
        return llm


async def gather(store, doc: dict, llm, now: datetime, fetch: Optional[webfacts.Fetch] = None,
                 search: Optional[websearch.Search] = None, allow_search: bool = True) -> tuple:
    """(step, register fields) for areastats.enrich and areastats.pricing. allow_search=False: only stored Google results are
    used (the pricing round's daily search budget is spent)."""
    if doc.get("cluster_primary"):
        return {"ok": True, "at": now, "checked": "read on the group's primary record"}, {}
    if llm is None:
        return {"ok": False, "at": now, "checked": "no LLM key"}, {}
    llm = _model(llm)
    exact, name = pages.names(doc)[0], pages.family_name(doc)
    if search is None and allow_search:
        search = websearch.provider()
    results = await webfacts.results_for(store, doc, exact, search if allow_search else None, now, fetch or webfacts.read_page)
    sources = webfacts.sources_for(doc, results, name, limit=webfacts.MAX_TRIES)
    if not sources:
        return {"ok": False, "at": now, "checked": "no web results name the project"}, {}
    fetch = fetch or webfacts.read_page
    readings, read = [], []
    for src in sources:
        if sum(1 for r in read if r["why"] != "page not read") >= MAX_PAGES:
            break
        raw = await fetch(src["url"])
        if not raw:
            read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": False, "why": "page not read"})
            continue
        text = webfacts.page_text(raw)
        webfacts.confirm_own_site(doc, src, text)
        ok, not_ok = webfacts.about_whole_project(doc, name, text, src)
        if not ok:
            read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": False, "why": not_ok})
            continue
        got, why = await read_prices(llm, src, name, webfacts.page_text(raw, cells=True))
        readings += got
        read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": bool(got), "why": why})
    old = doc.get("prices") or {}
    # a site's price sheet read by code (areastats.sheets) stays while fresh: this round's agreed prices fill the other sizes
    rows = overlay(agree(readings), [r for r in old.get("rows") or [] if isinstance(r.get("sheet"), datetime) and fresh(r["sheet"], now)])
    rows = lay_checked(doc.get("_id"), rows, now)
    seen = [{k: r.get(k) for k in ("bhk", "from_inr", "to_inr", "site", "url", "quote")} for r in readings]
    others = webfacts.other_project_sites(read)   # another project's site: what it gave or stood behind before goes
    kept = webfacts.without_sites(old.get("rows"), others)
    if not rows and kept and _fresh(old.get("at"), now):
        rows, at = kept, old["at"]   # a site down for a day: keep the last good prices a while
        seen = seen or webfacts.without_sites(old.get("seen"), others)
    else:
        at = now
    checked = f"{len(rows)} prices from {sum(1 for r in read if r['ok'])} of {len(read)} sites" + webfacts.no_answer_note(read)
    fields = {"prices": {"at": at, "name": name, "rows": rows, "read": read, "seen": seen,
                         **({"far_off": old["far_off"]} if old.get("far_off") else {})}}   # matched by price: a new one is judged anew
    if at == now:   # read this round, not the last good prices kept while a site is down
        fields.update(history(doc, rows, now))
    return {"ok": bool(rows), "at": now, "checked": checked}, fields


# prices the owner checked on the builder's own site, for a project the reading got wrong and the builder's page cannot be read
# by code (a price table split over cells, a price behind a form). Each lays official rows over whatever the round or a price
# sheet found, until CHECKED_DAYS after its check: then it goes and the normal reading takes over again (Namrata Vasudha,
# 2026-12-18: a listing site's bare agreement price had stood as the all-inclusive price, at half the builder's).
CHECKED_FILE = Path(__file__).parent / "data" / "checked_prices.json"
CHECKED_DAYS = KEEP_DAYS


def _load_checked() -> Dict[str, dict]:
    try:
        return {c["regno"]: c for c in json.loads(CHECKED_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        log.exception("prices: checked price file unreadable")
        return {}


CHECKED = _load_checked()


def checked_rows(regno: Any, now: datetime, checked: Optional[Dict[str, dict]] = None) -> List[dict]:
    """The owner-checked rows for one record ([] when none or past CHECKED_DAYS): official and all inclusive, the builder's
    page as the source, stored like any other row."""
    c = (CHECKED if checked is None else checked).get(str(regno or ""))
    if not c:
        return []
    at = datetime.fromisoformat(c["checked_at"]).replace(tzinfo=timezone.utc)
    if _aware(now) - at >= timedelta(days=CHECKED_DAYS):
        return []
    site = re.sub(r"^www\.", "", re.sub(r"^https?://", "", c["url"]).split("/")[0])
    return [{"bhk": r["bhk"], "from_inr": r["from_inr"], "to_inr": r.get("to_inr"), "official": True, "all_in": True,
             "checked": c["checked_at"],
             "sources": [{"site": site, "url": c["url"], "official": True, "quote": r["quote"]}]} for r in c["rows"]]


def lay_checked(regno: Any, rows: List[dict], now: datetime, checked: Optional[Dict[str, dict]] = None) -> List[dict]:
    """`rows` with the owner-checked rows (`checked_rows`) in place of the same sizes'; unchanged when none."""
    mine = checked_rows(regno, now, checked)
    if not mine:
        return rows
    out = mine + [r for r in rows if r["bhk"] not in {m["bhk"] for m in mine}]
    out.sort(key=lambda r: SIZES.index(r["bhk"]) if r["bhk"] in SIZES else len(SIZES))
    sized = [r for r in out if r["bhk"] != "All homes"]
    return sized or out


def overlay(rows: List[dict], sheet_rows: List[dict]) -> List[dict]:
    """`rows` with a price sheet's rows (areastats.sheets) laid over them: the builder's own price for a size stays first, then
    the sheet's for each size it has, then what `rows` had for the sizes the sheet lacks. An overall ('All homes') price only
    when no size has one."""
    own = [r for r in rows if r.get("official")]
    out = own + [r for r in sheet_rows if r["bhk"] not in {o["bhk"] for o in own}]
    out += [r for r in rows if r["bhk"] not in {o["bhk"] for o in out}]
    out.sort(key=lambda r: SIZES.index(r["bhk"]) if r["bhk"] in SIZES else len(SIZES))
    sized = [r for r in out if r["bhk"] != "All homes"]
    return sized or out


def history(doc: dict, rows: List[dict], now: datetime) -> dict:
    """{"price_history": [...]} with a dated reading for each size whose price is new or changed since that size's last
    reading; {} when nothing changed. A reading is never removed except past PRICE_HISTORY, oldest first."""
    hist = list(doc.get("price_history") or [])
    last = {h.get("bhk"): h for h in hist if isinstance(h, dict)}
    new = []
    for r in rows:
        before = last.get(r["bhk"])
        if before and (before.get("from_inr"), before.get("to_inr"), before.get("official")) == \
                (r["from_inr"], r.get("to_inr"), r["official"]):
            continue
        new.append({"at": now, "bhk": r["bhk"], "from_inr": r["from_inr"], "to_inr": r.get("to_inr"), "official": r["official"],
                    "sites": [s["site"] for s in r.get("sources") or []]})
    return {"price_history": (hist + new)[-PRICE_HISTORY:]} if new else {}


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _fresh(at: Any, now: datetime) -> bool:
    return isinstance(at, datetime) and _aware(now) - _aware(at) < timedelta(days=KEEP_DAYS)


fresh = _fresh   # for areastats.sheets


def public(prices: Optional[dict], now: Optional[datetime] = None) -> Optional[dict]:
    """What a project page shows: each size's price with its sources (a link only to the builder's own site); None when none.
    A size one site alone priced that another site prices far apart, or that carries a smaller size's price (`disputes`), is not
    shown: the chat and the page would otherwise state it as the price (Namrata Vasudha, 2026-12-18; Ekaant, 2026-12-23)."""
    rows, _ = split(prices, now)
    if not rows:
        return None
    return {"read_at": prices["at"].date().isoformat(), "rows": rows}


def disputes(prices: Optional[dict], now: Optional[datetime] = None) -> List[dict]:
    """[{bhk, from_inr, other_low, other_high, sites}]: the sizes left off the page because other sites price them far apart,
    each with the price we had (all inclusive) and what the other sites ask (all inclusive); or because the price is a smaller
    size's, named in `same_as`, or far too low for the area, in `far_off` (the other prices are then None). For the chat, which says the team
    will confirm that size's price instead of quoting one, and for the owner's price check."""
    return split(prices, now)[1]


# one site's price for a size that another site's price for the same size is this far from (the higher over the lower, on the
# all-inclusive footing, by the rate a sq ft when both lines state the size) is not published: one of them is wrong or old
DISPUTE = 0.3


def split(prices: Optional[dict], now: Optional[datetime] = None) -> tuple:
    """(shown rows, disputed sizes): `public`'s rows, and the sizes held back from it (`disputes`). A row the builder's own site
    gave, or two sites agreeing, is never held back; a row one site alone gave is, when another site's reading of the same size
    (`seen`) is more than DISPUTE away. A size with a smaller size's very price is held back too, two sites or not (`_same_as`), and
    so is one marked far too low for its area (`far_off`, areastats.sheets.mark_far_off).
    The price sheets (areastats.sheets) publish one site's row without a second, so this is
    the check they did not have."""
    if not prices or not prices.get("rows") or not _fresh(prices.get("at"), now or datetime.now(timezone.utc)):
        return [], []
    # rows read before the size check are checked here too, on the line they were read from (no re-read needed)
    rows = [(r, _quote(r)) for r in prices["rows"]]
    far_off = {(f["bhk"], f["from_inr"]): f for f in prices.get("far_off") or []}
    shown, held = [], []
    for r, q in rows:
        if not rate_ok(r, q):
            continue
        row = _shown(r, q)
        off = far_off.get((r["bhk"], row["from_inr"]))
        if off and not r.get("official"):
            held.append({"bhk": r["bhk"], "from_inr": row["from_inr"], "other_low": None, "other_high": None, "far_off": off,
                         "sites": [s["site"] for s in r.get("sources") or []], "other_sites": []})
            continue
        same = _same_as(r, prices["rows"])
        if same:
            held.append({"bhk": r["bhk"], "from_inr": row["from_inr"], "other_low": None, "other_high": None, "same_as": same,
                         "sites": [s["site"] for s in r.get("sources") or []], "other_sites": []})
            continue
        other = _other_prices(r, row, prices.get("seen") or [])
        if other:
            low, high = min(x for x, _ in other), max(x for x, _ in other)
            held.append({"bhk": r["bhk"], "from_inr": row["from_inr"], "other_low": low, "other_high": high,
                         "sites": [s["site"] for s in r.get("sources") or []],
                         "other_sites": sorted({site for _, site in other if site})})
        else:
            shown.append(row)
    return shown, held


def _same_as(r: dict, rows: List[dict]) -> Optional[str]:
    """The smaller size whose starting price this size repeats to the rupee, or None. Sites print a project's one "starting from"
    price beside every size it has, so the figure is the smallest home's: Ekaant, Ravet showed its 1 BHK and its 3 BHK both at
    ₹45 L (2026-12-23), under every other 3 BHK in Ravet. The builder's own price stands, and so does one whose line states a
    larger home than the smaller size's line does."""
    if r.get("official") or r["bhk"] not in SIZES or r["bhk"] in ("Plot", "All homes"):
        return None
    sqft = sqft_of(r, _quote(r))
    for x in rows:
        if x["bhk"] not in SIZES[:SIZES.index(r["bhk"])] or x["from_inr"] != r["from_inr"]:
            continue
        theirs = sqft_of(x, _quote(x))
        if not (sqft and theirs and sqft > theirs):
            return x["bhk"]
    return None


def _other_prices(r: dict, row: dict, seen: List[dict]) -> List[tuple]:
    """[(price, site)]: other sites' all-inclusive prices for this size that are more than DISPUTE from `row`, with the site
    each came from; [] when the row stands (the builder's own, two sites behind it, or nothing far from it)."""
    sites = {s.get("site") for s in r.get("sources") or []}
    if r.get("official") or len(sites) > 1:
        return []
    far = []
    for x in seen:
        if x.get("bhk") != r["bhk"] or x.get("site") in sites or not x.get("from_inr"):
            continue
        q = str(x.get("quote") or "")
        if not rate_ok(x, q):
            continue
        sqft = sqft_of(x, q)
        theirs = x["from_inr"] if is_all_in(q, x.get("site"), x["from_inr"], sqft) else pagefacts.add_taxes(x["from_inr"], sqft)
        if sqft and row.get("sqft"):
            a, b = theirs / sqft, row["from_inr"] / row["sqft"]
        else:
            a, b = theirs, row["from_inr"]
        if max(a, b) > (1 + DISPUTE) * min(a, b):
            far.append((theirs, x.get("site")))
    return far


def _shown(r: dict, q: str) -> dict:
    """One published row, always on the all-inclusive footing (owner 2026-12-11: "all pages prices all inclusive"). A price the
    site quoted before taxes gets GST, stamp duty and registration added here (pagefacts.add_taxes), once, so the page, its
    lists, cards, chat and search answers all say the same figure; `quoted_inr` keeps what the site said, and the page states
    it. 364 rows of ~300 projects were quoted before taxes on 2026-12-11 (MagicBricks, Square Yards, NoBroker, builders' own
    sites), shown about 12% under their all-inclusive neighbours."""
    sqft = sqft_of(r, q)
    plot = r["bhk"] == "Plot"
    site = ((r.get("sources") or [{}])[0]).get("site")
    # a line that says so is all inclusive; a sheet's row or an all-inclusive site's is, unless its price is a bare rate times the
    # size (`base_price`): that is the agreement price, and the taxes go on it like any before-taxes quote
    included = bool(ALL_IN.search(q)) or (bool(r.get("all_in") or is_all_in(q, site)) and not base_price(r["from_inr"], sqft))
    lo, hi = r["from_inr"], r.get("to_inr")
    if not included:
        lo, hi = pagefacts.add_taxes(lo, sqft, plot), (pagefacts.add_taxes(hi, None, plot) if hi else hi)
    # the price sheets (areastats.sheets) list carpet areas; a web line says its kind or not
    kind = "carpet area" if r.get("sheet") else area_kind(q)
    return {"bhk": r["bhk"], "from_inr": lo, "to_inr": hi, "official": r.get("official", False), "all_in": True,
            **({} if included else {"quoted_inr": r["from_inr"], "quoted_to_inr": r.get("to_inr")}),
            "sqft": sqft, "area_kind": kind if sqft else None, "per_sqft": round(lo / sqft) if sqft else None,
            "sources": [{"site": s["site"], "url": s["url"] if s.get("official") else None} for s in r.get("sources") or []]}


def homes_only(shown: Optional[dict], floor: Optional[int]) -> Optional[dict]:
    """`public`'s rows without an overall ("All homes") price under `floor` (priceidea.overall_floor): it is not a home's price.
    None when no row is left; unchanged without a floor."""
    if not shown or not floor:
        return shown
    rows = [r for r in shown["rows"] if not (r["bhk"] == "All homes" and r["from_inr"] < floor)]
    return {**shown, "rows": rows} if rows else None


def _quote(row: dict) -> str:
    """The line the shown price was read from: the first source is the one picked (agree)."""
    sources = row.get("sources") or []
    return str(sources[0].get("quote") or "") if sources else ""


def ideas(prices: Optional[dict], now: Optional[datetime] = None) -> List[dict]:
    """[{bhk, from_inr, to_inr, all_in}] (all inclusive, as `public`): the sizes `public` does not show that one site priced (`seen`: every reading that passed the
    checks, kept since 2026-10-31), lowest price to highest over the sites. For areastats.priceidea, which only shows them
    rounded; [] when none or the reading is past KEEP_DAYS."""
    if not prices or not _fresh(prices.get("at"), now or datetime.now(timezone.utc)):
        return []
    rows, held = split(prices, now)
    shown = {r["bhk"] for r in rows}
    # a smaller size's price is not an idea of this size's either, nor a starting price for the area's bands (`_same_as`)
    repeated = {h["bhk"] for h in held if h.get("same_as") or h.get("far_off")}
    not_its_own = {(r["bhk"], r["from_inr"]) for r in prices.get("rows") or [] if r["bhk"] in repeated}
    per: dict = {}
    for r in prices.get("seen") or []:
        if r.get("bhk") in shown or r.get("bhk") in (None, "All homes", "Plot") or not r.get("from_inr"):
            continue
        if (r["bhk"], r["from_inr"]) in not_its_own or not rate_ok(r, str(r.get("quote") or "")):
            continue
        lo, hi = per.get(r["bhk"], (None, None))
        q = str(r.get("quote") or "")
        # each reading on the all-inclusive footing before the lowest and highest are taken, as `public` shows its rows
        low, top = r["from_inr"], r.get("to_inr") or r["from_inr"]
        if not is_all_in(q, r.get("site"), low, sqft_of(r, q)):
            low, top = pagefacts.add_taxes(low, sqft_of(r, q)), pagefacts.add_taxes(top)
        per[r["bhk"]] = (min(lo or low, low), max(hi or top, top))
    return [{"bhk": b, "from_inr": lo, "to_inr": hi if hi > lo else None, "all_in": True} for b, (lo, hi) in per.items()]


all_in = pagefacts.all_in   # the all-inclusive footing every price comparison uses


def starts(prices: Optional[dict], now: Optional[datetime] = None, on_all_in: bool = False) -> dict:
    """{bhk: starting price} for one project: the published price per size, else one site's (`ideas`). For the area's bands.
    `on_all_in`: every price on the all-inclusive footing (`all_in`), for bands shown to buyers."""
    out = {r["bhk"]: all_in(r["from_inr"], r["all_in"]) if on_all_in else r["from_inr"] for r in ideas(prices, now)}
    out.update({r["bhk"]: all_in(r["from_inr"], r["all_in"]) if on_all_in else r["from_inr"]
                for r in (public(prices, now) or {}).get("rows") or [] if r["bhk"] not in ("All homes", "Plot")})
    return out


def price_from(doc: dict, now: Optional[datetime] = None, floors: Optional[dict] = None) -> Optional[int]:
    """The lowest published price, for the area lists ("from ₹1.25 Cr"); None when there is none. With `floors`
    (overall_floors) an overall price under its area's floor is not a home's price and is left out."""
    shown = homes_only(public(doc.get("prices"), now), floor_for(doc, floors or {}))
    return min(r["from_inr"] for r in shown["rows"]) if shown else None


def overall_floors(docs: List[dict], now: Optional[datetime] = None) -> dict:
    """{(field, value): floor}: priceidea.overall_floor per area (pages._area_of: the Pune place, else the locality), from the
    usual starting price per size of the area's projects still being built, each project once. For lists that show many
    projects' prices at once; a project page works out its own area's floor."""
    today = (now or datetime.now(timezone.utc)).date()
    per: dict = {}
    for d in docs:
        if d.get("prices") and not d.get("cluster_primary") and not pages.is_old(d, today):
            field, _ = pages._area_of(d)
            if field:
                per.setdefault((field, d[field]), []).append(starts(d["prices"], now))
    return {k: f for k, v in per.items() if (f := priceidea.overall_floor(priceidea.area_bands(v)))}


def floor_for(doc: dict, floors: dict) -> Optional[int]:
    field, _ = pages._area_of(doc)
    return floors.get((field, doc.get(field))) if field else None


async def for_chat(db, slug: str, now: Optional[datetime] = None) -> Optional[dict]:
    """The prices a project page shows, for the website chat: {"lines": ["2 BHK from ₹97.5 Lakh", ...], "said": "checked on 27 Nov
    2026"}; None when the page shows none. The chat told a buyer "the prices are not listed here" beside a page that showed
    ₹97.5 L for a 2 BHK, right after they said "2 BHK, around 1 crore" (2026-11-18): the page's prices never reached it.
    The same rules as the page: an agent's price sheet leads, else the sites' rows that pass `public`, an overall price under the
    area's floor is not a home's, and offices or shops have no home prices."""
    now = now or datetime.now(timezone.utc)
    store = Store(db)
    doc = await store.projects.find_one({"page_slug": slug}) or await store.projects.find_one({"old_slugs": slug})
    if doc is None:
        return None
    group = [d async for d in store.projects.find({"cluster_id": doc["cluster_id"]})] if doc.get("cluster_id") else []
    regnos = list(dict.fromkeys(d.get("regno") or d["_id"] for d in [doc, *group]))
    live = await projectlive.live_for_projects(db, regnos)
    sheet = projectlive.best([x for r in regnos for x in live.get(r, [])])
    lines = _sheet_lines(sheet)
    if lines:
        # an all-inclusive sheet says so, or a buyer adds GST and stamp duty to it a second time
        return {"lines": lines, "said": "all-inclusive (GST, stamp duty and registration included), from the price sheet on this page"
                if sheet.get("price_all_in") else "from the price sheet on this page"}
    primary = next((d for d in group if d["_id"] == doc.get("cluster_primary")), doc)
    if not pages.homes(primary):
        return None
    shown = public(primary.get("prices"), now)
    if shown and any(r["bhk"] == "All homes" for r in shown["rows"]):   # the area's floor needs the register: only then
        shown = homes_only(shown, floor_for(primary, overall_floors(await store.shared_projects(), now)))
    if not shown:
        return None
    rows = [f"{'Homes' if r['bhk'] == 'All homes' else r['bhk']} "
            + (f"{money(r['from_inr'])} to {money(r['to_inr'])}" if r.get("to_inr") and r["to_inr"] > r["from_inr"] else f"from {money(r['from_inr'])}")
            for r in shown["rows"]]
    day = pages._long(shown["read_at"])
    official = any(r.get("official") for r in shown["rows"])
    said = f"as listed on the builder's site on {day}" if official else f"checked on {day}"
    # all-inclusive prices say so, or a buyer adds GST and stamp duty to them a second time; a price a site gave before taxes,
    # raised by them here, says it is our estimate (the chat called a bare rate times the size "all-inclusive", 2026-12-18)
    if any(r.get("quoted_inr") for r in shown["rows"]):
        said = f"all-inclusive with GST and stamp duty added by us to the sites' prices, {said}"
    elif all(r.get("all_in") for r in shown["rows"]):
        said = f"all-inclusive, {said}"
    # the sizes held back because sites price them far apart, or at a smaller size's price: the chat says the team confirms
    # them, never a figure
    out = [d for d in disputes(primary.get("prices"), now) if d["bhk"] != "All homes"]
    held = [d["bhk"] for d in out]
    for sizes, why in (([d["bhk"] for d in out if not d.get("same_as") and not d.get("far_off")], "sites list very different prices for the {}"),
                       ([d["bhk"] for d in out if d.get("same_as")], "sites give no separate price for the {}"),
                       ([d["bhk"] for d in out if d.get("far_off")], "the price sites give for the {} does not look right")):
        if sizes:
            said += f"; {why.format(', '.join(sizes))}, so the team will confirm {'that price' if len(sizes) == 1 else 'those prices'}"
    return {"lines": rows, "said": said, **({"disputed": held} if held else {})}


AUDIT_EXAMPLES = 15


def _source_kind(r: dict) -> str:
    """Where a stored row's price came from, for the owner's price check."""
    if r.get("checked"):
        return "checked by the owner on the builder's site"
    if r.get("official"):
        return "builder's own site"
    sites = list(dict.fromkeys(s.get("site") for s in r.get("sources") or []))
    if r.get("sheet"):
        return f"one listing site's price sheet ({sites[0] if sites else 'unknown'})"
    return "two sites agreeing" if len(sites) > 1 else "one site, another covering it"


def audit(docs: List[dict], now: datetime, path_of=None) -> dict:
    """The owner's price check over the project pages (docs): how many show a price; where each shown size's price came from;
    the pages that told an agreement price (a round rate times the size, `base_price`) as all inclusive before 2026-12-18; and
    the sizes held back because sites price them far apart or at a smaller size's price (`disputes`), with examples. Reads stored prices only: no page read,
    no model call. And the sizes still shown whose price looks wrong (`odd_list`): a bigger home cheaper than a smaller one, or a
    price far below the area's."""
    path_of = path_of or (lambda d: d.get("page_slug"))
    odd = odd_list(docs, now, path_of)
    priced = 0
    by_source: Dict[str, int] = {}
    bare, held_pages, held_rows = [], [], 0
    for d in docs:
        p = d.get("prices")
        if not d.get("page_slug") or (d.get("cluster_primary") and d["cluster_primary"] != d["_id"]) or not p:
            continue
        shown, held = split(p, now)
        if not shown and not held:
            continue
        priced += bool(shown)
        for r in p["rows"]:
            if not rate_ok(r, _quote(r)) or any(h["bhk"] == r["bhk"] for h in held):
                continue
            k = _source_kind(r)
            by_source[k] = by_source.get(k, 0) + 1
        said = [r for r in p["rows"] if not r.get("official") and (r.get("all_in") or is_all_in(_quote(r), ((r.get("sources") or [{}])[0]).get("site")))
                and not ALL_IN.search(_quote(r)) and base_price(r["from_inr"], sqft_of(r, _quote(r)))]
        name = d.get("name") or d["_id"]
        if said:
            bare.append({"name": name, "page": path_of(d), "sizes": [f"{r['bhk']} {money(r['from_inr'])}" for r in said],
                         "site": ((said[0].get("sources") or [{}])[0]).get("site")})
        if held:
            held_rows += len(held)
            held_pages.append({"name": name, "page": path_of(d), "sizes": [
                f"{h['bhk']}: we had {money(h['from_inr'])}, the same as the {h['same_as']}" if h.get("same_as") else
                f"{h['bhk']}: we had {money(h['from_inr'])}, the area's middle is {money(h['far_off']['middle_inr'])}" if h.get("far_off") else
                f"{h['bhk']}: we had {money(h['from_inr'])}, other sites {money(h['other_low'])}"
                + (f" to {money(h['other_high'])}" if h["other_high"] != h["other_low"] else "") for h in held]})
    return {"pages_with_prices": priced, "sizes_by_source": dict(sorted(by_source.items(), key=lambda kv: -kv[1])),
            "agreement_price_said_all_in": {"pages": len(bare), "examples": bare[:AUDIT_EXAMPLES]},
            "held_back_sites_disagree": {"pages": len(held_pages), "sizes": held_rows, "examples": held_pages[:AUDIT_EXAMPLES]},
            **{why: _odd_summary([o for o in odd if o["why"] == why]) for why in (CHEAPER_THAN_SMALLER, FAR_BELOW_AREA)}}


CHEAPER_THAN_SMALLER = "bigger_home_cheaper"
FAR_BELOW_AREA = "far_below_area"
LOW_SHARE = 0.6                       # a price (and its rate, when known) under this share of the area's middle is looked at
HIDE_SHARE = 0.5                      # and under this one, hidden


def _odd_summary(items: List[dict]) -> dict:
    return {"pages": len({i["page"] for i in items}), "sizes": len(items),
            "examples": [{"name": i["name"], "page": i["page"], "size": i["size"], "says": i["says"], "hidden": i["hide"]} for i in items[:AUDIT_EXAMPLES]]}


def odd_list(docs: List[dict], now: datetime, path_of=None) -> List[dict]:
    """Every price our pages show that looks wrong, one entry a size and reason, the worst first, for the owner to check (owner
    2026-12-23, after Ekaant, Ravet showed a 3 BHK at its 1 BHK's price, under all 102 others in Ravet). A low price can be right
    (PRK Miracle's 2 BHK is a small flat), so most are only listed. `hide` marks the hugely wrong ones, taken off the pages by
    areastats.sheets.mark_far_off (owner, the same day: "fix for projects that show totally incorrect"): under HIDE_SHARE of the
    area's middle price and, when both are known, of its rate too, never the builder's own price; and with one, the project's other
    listed low prices from the same site. Prices already hidden are judged and listed like the rest, so one comes back by itself.
    - CHEAPER_THAN_SMALLER: a size starts under a smaller size of the same project; the smaller one may be the wrong one.
    - FAR_BELOW_AREA: it starts under LOW_SHARE of the middle of the area's other projects still selling (priceidea.POSITION_MIN of
      them or more, each priced project once). When its carpet size is known and the area has a usual rate, its price per sq ft must
      be that far under too: a small flat is cheap for its size."""
    path_of = path_of or (lambda d: d.get("page_slug"))
    docs = [{**d, "prices": {k: v for k, v in d["prices"].items() if k != "far_off"}} for d in docs if d.get("prices")]
    mine = [d for d in docs if d.get("page_slug") and d.get("prices") and pages.homes(d)
            and not (d.get("cluster_primary") and d["cluster_primary"] != d["_id"])]
    shown = {d["_id"]: [r for r in split(d["prices"], now)[0] if r["bhk"] not in ("Plot", "All homes")] for d in mine}
    asked: Dict[tuple, List[tuple]] = {}   # (area, size) -> [(price family, starting price)]
    rates: Dict[tuple, List[tuple]] = {}   # (area, size) -> [(price family, price per sq ft of carpet)]
    for d in pages.one_price_each([d for d in mine if not pages.is_old(d, now.date())]):
        field, _ = pages._area_of(d)
        if not field:
            continue
        area, family = (field, d[field]), pages.price_family(d)
        for bhk, inr in starts(d["prices"], now, on_all_in=True).items():
            asked.setdefault((area, bhk), []).append((family, inr))
        for r in shown[d["_id"]]:
            if _carpet_rate(r):
                rates.setdefault((area, r["bhk"]), []).append((family, r["per_sqft"]))
    out = []
    for d in mine:
        rows, stored = shown[d["_id"]], {r["bhk"]: r for r in d["prices"]["rows"]}
        field, place = pages._area_of(d)
        family = pages.price_family(d)
        low: List[dict] = []
        for r in rows:
            size, price = r["bhk"], r["from_inr"]
            entry = {"name": d.get("name") or d["_id"], "regno": d["_id"], "page": path_of(d), "size": size, "price_inr": price,
                     "sqft": r.get("sqft"), "source": _source_kind(stored[size]), "hide": False}
            smaller = [x for x in rows if SIZES.index(x["bhk"]) < SIZES.index(size) and x["from_inr"] > price]
            if smaller:
                x = max(smaller, key=lambda x: x["from_inr"])
                out.append({**entry, "why": CHEAPER_THAN_SMALLER, "compared_inr": x["from_inr"], "compared_with": x["bhk"],
                            "compared_sqft": x.get("sqft"), "says": f"{size} {money(price)}, cheaper than the {x['bhk']} at {money(x['from_inr'])}"})
            key = ((field, d[field]), size) if field else None
            others = [v for f, v in asked.get(key, []) if f != family]
            if len(others) < priceidea.POSITION_MIN or price >= LOW_SHARE * median(others):
                continue
            usual = [v for f, v in rates.get(key, []) if f != family]
            rate = r["per_sqft"] / median(usual) if _carpet_rate(r) and len(usual) >= priceidea.SIZE_MIN else None
            if rate is not None and rate >= LOW_SHARE:
                continue
            middle = int(median(others))
            entry["hide"] = not r["official"] and price < HIDE_SHARE * middle and (rate is None or rate < HIDE_SHARE)
            low.append({**entry, "why": FAR_BELOW_AREA, "compared_inr": middle, "compared_with": place, "compared_projects": len(others),
                        "says": f"{size} {money(price)}, the middle of {len(others)} other projects in {place} is {money(middle)}"})
        bad = {_first_site(stored[o["size"]]) for o in low if o["hide"]}
        for o in low:
            o["hide"] = o["hide"] or (not stored[o["size"]].get("official") and _first_site(stored[o["size"]]) in bad)
        out += low
    return sorted(out, key=lambda o: o["price_inr"] / o["compared_inr"])


def _first_site(row: dict) -> Optional[str]:
    return ((row.get("sources") or [{}])[0]).get("site")


def _carpet_rate(r: dict) -> bool:
    return r.get("area_kind") == "carpet area" and bool(r.get("per_sqft"))


def held_list(docs: List[dict], now: datetime, path_of=None) -> List[dict]:
    """Every size held back because sites price it far apart, or at a smaller size's price (`same_as`) (`split`), one entry a size, for the owner's list (2026-12-18,
    "list of pages for which now price is removed"): the project, its page, the size, the price we had and its site, the other
    sites' prices and sites, and whether the page still shows any price. Same pages as `audit`."""
    path_of = path_of or (lambda d: d.get("page_slug"))
    out = []
    for d in docs:
        p = d.get("prices")
        if not d.get("page_slug") or (d.get("cluster_primary") and d["cluster_primary"] != d["_id"]) or not p:
            continue
        shown, held = split(p, now)
        for h in held:
            out.append({"name": d.get("name") or d["_id"], "regno": d["_id"], "page": path_of(d), "size": h["bhk"],
                        "our_price_inr": h["from_inr"], "our_sites": h["sites"], "other_low_inr": h["other_low"],
                        "other_high_inr": h["other_high"], "other_sites": h["other_sites"], "same_as": h.get("same_as"),
                        "area_middle_inr": (h.get("far_off") or {}).get("middle_inr"), "page_still_shows_a_price": bool(shown)})
    return out


def _sheet_lines(listing: Optional[dict]) -> List[str]:
    """["2 BHK from ₹97.5 Lakh", ...]: each size's lowest price on an agent's listing of the project; [] for a rent or no price."""
    if not listing or listing.get("transaction") == "rent":
        return []
    low: Dict[str, int] = {}
    for r in listing_homes.rows(listing):
        if r.get("price_inr") and r["label"] != "Home":
            low[r["label"]] = min(low.get(r["label"], r["price_inr"]), r["price_inr"])
    if low:
        return [f"{k} from {money(int(v))}" for k, v in low.items()]
    price = listing_homes.from_price(listing)
    return [f"Homes from {money(int(price))}"] if price else []
