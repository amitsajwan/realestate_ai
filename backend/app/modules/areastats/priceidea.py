"""A price idea: rounded price bands in our own words, where no exact price can be published (owner 2026-10-31: "price idea from
their site also, not exact numbers"; Upper Kharadi and Wagholi first).

areastats.prices publishes an exact asked price only when the builder's site gives it or two sites agree. Most projects have
one site's price for a size, or none (2026-10-31: 37 of 264 Wagholi records and 5 of 20 in Upper Kharadi showed a price). Two
bands fill that gap, worked out by code, never copied:
- the project's: a size that one site prices (the reading passed every check in areastats.prices), widened and rounded out to
  STEPS, so it reads "about ₹2.3 - 2.6 Cr", never the site's figure. Shown only when it sits inside SANE of the area's band.
- the area's: per home size, the middle half (Q1 to Q3) of every priced project's starting price in the place, published or
  one site's, rounded the same way; MIN_PROJECTS or the size is left out (a few projects are not an area).
Neither goes into the hero price, the JSON-LD offers or the compare list: those keep the exact, checked prices only.
"""
import math
from statistics import median, quantiles
from typing import Dict, Iterable, List, Optional, Tuple

from .text import home_sizes

MIN_PROJECTS = 3                       # projects with a price for a size before the area has a band for it
SANE = (0.5, 2.0)                      # a project's band starts within half to twice the area's middle, or it is a misread
WIDEN = (0.97, 1.08)                   # one price is a floor: the band runs a little under it and further over
ORDER = ("1 RK", "1 BHK", "1.5 BHK", "2 BHK", "2.5 BHK", "3 BHK", "3.5 BHK", "4 BHK", "4.5 BHK", "5 BHK")


def step(inr: float) -> int:
    """How coarse a band is: ₹5 lakh under ₹1 Cr, ₹10 lakh under ₹3 Cr, ₹25 lakh above."""
    return 500_000 if inr < 10_000_000 else 1_000_000 if inr < 30_000_000 else 2_500_000


def band(lo: int, hi: Optional[int] = None) -> Tuple[int, int]:
    """(low, high) rounded out to `step`: 2,34,00,000 alone -> (2.2 Cr, 2.6 Cr); a range keeps its ends, rounded out."""
    top = max(hi or 0, lo * WIDEN[1])
    low = math.floor(lo * WIDEN[0] / step(lo)) * step(lo)
    high = math.ceil(top / step(top)) * step(top)
    return low, max(high, low + step(low))


def _sort(rows: List[dict]) -> List[dict]:
    return sorted(rows, key=lambda r: ORDER.index(r["bhk"]) if r["bhk"] in ORDER else len(ORDER))


def area_bands(starts: Iterable[Dict[str, int]]) -> List[dict]:
    """[{bhk, low, high, middle, projects}] from each project's {bhk: starting price}; sizes with under MIN_PROJECTS left out."""
    per: Dict[str, List[int]] = {}
    for s in starts:
        for bhk, inr in (s or {}).items():
            if bhk in ORDER and inr:
                per.setdefault(bhk, []).append(int(inr))
    out = []
    for bhk, vals in per.items():
        if len(vals) < MIN_PROJECTS:
            continue
        q1, _, q3 = quantiles(sorted(vals), n=4, method="inclusive")
        low, high = band(int(q1), int(q3))
        out.append({"bhk": bhk, "low": low, "high": high, "middle": int(median(vals)), "projects": len(vals)})
    return _sort(out)


OVERALL_FLOOR = 0.7   # the same share prices.PLAUSIBLE allows a size under its page's overall price


def overall_floor(area: List[dict]) -> Optional[int]:
    """The least a project's overall ("All homes") starting price can be and still be a home's: OVERALL_FLOOR of the low end of
    the area's cheapest size band (area_bands). A price with no size gets no size or rate check, so a studio's, an office's or a
    booking amount read as "onwards" passed as the project's homes. None without bands: nothing to judge by."""
    lows = [a["low"] for a in area if a.get("low")]
    return int(OVERALL_FLOOR * min(lows)) if lows else None


def sane(lo: int, area: Optional[dict]) -> bool:
    """A project's one-site price fits its area's band for the size (no band yet: kept, the checks in prices already ran)."""
    if not area:
        return True
    return SANE[0] * area["middle"] <= lo <= SANE[1] * area["middle"]


def project_bands(ideas: List[dict], area: List[dict]) -> List[dict]:
    """[{bhk, low, high}] for the sizes one site prices (prices.ideas), each checked against the area's band for that size."""
    by = {a["bhk"]: a for a in area}
    out = []
    for r in ideas:
        if not sane(r["from_inr"], by.get(r["bhk"])):
            continue
        low, high = band(r["from_inr"], r.get("to_inr"))
        out.append({"bhk": r["bhk"], "low": low, "high": high})
    return _sort(out)


def sizes_said(record: Optional[dict]) -> set:
    """Every home size the record's readings name, as numbers: the sizes bullets and the sentences behind them, the home sizes
    and the prices seen. Sites disagree on these, so they only tell whether smaller homes are said to exist, never which."""
    rec = record or {}
    texts = [str(x.get("bhk") or "") for x in (rec.get("home_sizes") or []) + ((rec.get("prices") or {}).get("seen") or [])]
    for h in (rec.get("profile") or {}).get("highlights") or []:
        if h.get("topic") == "homes":
            texts += [str(h.get("text") or "")] + [str(x.get("quote") or "") for x in h.get("sources") or []]
    return {float(n) for t in texts for n in home_sizes(t)}


def larger_only(rows: List[dict], said: Iterable[float]) -> bool:
    """The guide prices only the bigger homes: a site names a size below the smallest it prices. Vraja Vilas Tower's one price,
    "7.53 Cr Onwards 4 BHK", stood alone in its guide while sites list 1 to 3 BHK homes too, and read as the project's price
    (2026-12-04)."""
    priced = [float(n) for r in rows for n in sorted(home_sizes(str(r.get("bhk") or "")))[:1]]
    return bool(priced) and any(n < min(priced) for n in said)


def view(ideas: List[dict], area: List[dict], place: Optional[str], read_at: Optional[str], said: Iterable[float] = ()) -> Optional[dict]:
    """What a project page shows under its prices: {place, read_at, rows, area, larger_only}; None when there is neither band."""
    rows = project_bands(ideas, area)
    if not rows and not area:
        return None
    return {"place": place, "read_at": read_at if rows else None, "rows": rows, "larger_only": larger_only(rows, said),
            "area": [{k: a[k] for k in ("bhk", "low", "high", "projects")} for a in area]}

# ---- where this project's starting price sits in its area, and what explains it (owner 2026-12-11) ---------------------------
# PRK Miracle's 2 BHK started at ₹32 L under Moshi's "about ₹40 - 65 L" band, and the page left the buyer to guess whether the price
# was wrong. It was right (four sites agree): the flat is a small one, 535 sq ft carpet. Only facts we can show explain a gap: the
# flat's carpet area and its price per sq ft of carpet, each against the area's own median for the size. Saleable areas run 30-40%
# over carpet, so only carpet sizes are compared. Anything else (floor, view, the builder's name) is not on the record and is never
# offered as a reason.
POSITION_MIN = 8          # projects priced for the size before a price is placed among them
SIZE_MIN = 5              # carpet sizes (and rates) for the size before the area has a usual one
SIZE_GAP = 0.10           # a flat this much smaller or larger than the usual is a reason
RATE_GAP = 0.08           # a rate this much under or over the usual is a reason


def _carpet(row: dict) -> bool:
    return row.get("area_kind") == "carpet area" and bool(row.get("sqft"))


def position(own: List[dict], starts: List[Dict[str, int]], peers: List[List[dict]]) -> List[dict]:
    """Each of this project's published sizes whose starting price lies outside the area's middle half: [{bhk, from_inr, side,
    lower, higher, of, sqft, usual_sqft, per_sqft, usual_per_sqft, why}]. `own`: the page's price rows (prices.public, all
    inclusive); `starts`: each other selling project's {bhk: starting price}, all inclusive (prices.starts, the bands' own input);
    `peers`: each such project's published rows, for carpet sizes and rates. `side` is "below" or "above"; `why` lists the reasons
    that point the same way as the gap ("smaller", "lower_rate"; "larger", "higher_rate"), empty when neither size nor rate
    explains it. Sizes the area prices for fewer than POSITION_MIN projects are left out."""
    out = []
    for r in own:
        bhk, price = r.get("bhk"), r.get("from_inr")
        if bhk not in ORDER or not price:
            continue
        vals = sorted(s[bhk] for s in starts if s.get(bhk))
        if len(vals) < POSITION_MIN:
            continue
        q1, _, q3 = quantiles(vals, n=4, method="inclusive")
        side = "below" if price < q1 else "above" if price > q3 else None
        if side is None:
            continue
        rows = [x for p in peers for x in p if x.get("bhk") == bhk and _carpet(x)]
        usual_sqft = int(median(x["sqft"] for x in rows)) if len(rows) >= SIZE_MIN else None
        rates = [x["per_sqft"] for x in rows if x.get("per_sqft")]
        usual_rate = int(median(rates)) if len(rates) >= SIZE_MIN else None
        sqft = r.get("sqft") if _carpet(r) else None
        rate = r.get("per_sqft") if _carpet(r) else None
        why = []
        if sqft and usual_sqft:
            if side == "below" and sqft < usual_sqft * (1 - SIZE_GAP):
                why.append("smaller")
            elif side == "above" and sqft > usual_sqft * (1 + SIZE_GAP):
                why.append("larger")
        if rate and usual_rate:
            if side == "below" and rate < usual_rate * (1 - RATE_GAP):
                why.append("lower_rate")
            elif side == "above" and rate > usual_rate * (1 + RATE_GAP):
                why.append("higher_rate")
        out.append({"bhk": bhk, "from_inr": price, "side": side, "lower": sum(1 for v in vals if v < price),
                    "higher": sum(1 for v in vals if v > price), "of": len(vals), "sqft": sqft, "usual_sqft": usual_sqft,
                    "per_sqft": rate, "usual_per_sqft": usual_rate, "why": why})
    return _sort(out)
