"""The monthly Pune report (docs/plan/seo-system.md 8b, H4): what changed on MahaRERA in one month in the areas we cover.

Two things, both from our own dated readings, which MahaRERA itself does not keep: homes-booked counts that rose, and possession
dates a builder moved later. Code only, no model. The count of a month's rise is the last reading of the month less the last one
before it, over registrations of homes we had read before the month began; a count that started at 0 is left out, since a
registration reads 0 until its first quarterly filing. Builders file the count each quarter, so a rise seen in one month can hold
earlier bookings: the page says so."""
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.core import definitions, paths
from app.core.areas import AREAS

from .pagefacts import _when
from .pages import (EXTENSION_DATES_FROM, EXTENSION_MONTHS, EXTENSION_REGISTERED_BEFORE, _months_apart, card_name, completion_moves,
                    homes, mixed_use)
from .service import IST, SOURCE

FIRST_MONTH = "2026-12"      # the first whole month with dated readings to compare against
MIN_COMPARED = 50            # fewer registrations than this to compare is no report
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December")


def label(month: str) -> str:
    y, m = month.split("-")
    return f"{_MONTHS[int(m) - 1]} {y}"


def _bounds(month: str):
    y, m = (int(x) for x in month.split("-"))
    start = datetime(y, m, 1, tzinfo=IST)
    return start, datetime(y + (m == 12), m % 12 + 1, 1, tzinfo=IST)


def complete_months(today: date) -> List[str]:
    """Every whole month from FIRST_MONTH to the last one over, newest first."""
    out: List[str] = []
    y, m = today.year, today.month
    while True:
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        month = f"{y:04d}-{m:02d}"
        if month < FIRST_MONTH:
            return out
        out.append(month)


def _booked_rise(d: dict, start: datetime, end: datetime) -> Optional[int]:
    """Homes booked between the count as it stood when the month began and as it stood when it ended; None without a reading
    from before the month."""
    rows = sorted(((t, h["booked"]) for h in d.get("booked_history") or []
                   if isinstance(h, dict) and (t := _when(h.get("at"))) is not None and isinstance(h.get("booked"), int)),
                  key=lambda x: x[0])
    before = [b for t, b in rows if t < start]
    if not before or before[-1] <= 0:
        return None
    upto = [b for t, b in rows if t < end]
    return max(0, upto[-1] - before[-1])


def _months_between(a: str, b: str) -> int:
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def _like_the_order(d: dict, m: dict) -> bool:
    """The step has the shape of MahaRERA's 2026 extension. completion_moves lays only one such step on the order; the report
    names builders, so it counts none of that shape as theirs."""
    reg = str(d.get("registered_on") or "")[:10]
    return bool(reg) and reg < EXTENSION_REGISTERED_BEFORE and m["from"] >= EXTENSION_DATES_FROM \
        and _months_apart(m["from"], m["to"]) == EXTENSION_MONTHS


def _later_in(d: dict, month: str) -> Optional[dict]:
    """The builder's own move of the filed date that we saw in `month`, MahaRERA's blanket extension left out; None when the
    date did not move by definitions.MOVED_MIN_MONTHS."""
    seen = [m for m in completion_moves(d) if m["source"] == "read" and not m["blanket"]
            and str(m["seen_on"] or "").startswith(month) and not _like_the_order(d, m)]
    if not seen or _months_between(seen[0]["from"], seen[-1]["to"]) < definitions.MOVED_MIN_MONTHS:
        return None
    first, last = seen[0]["from"], seen[-1]["to"]
    return {"from": first, "to": last, "months": _months_between(first, last)}


def month_report(docs: List[dict], month: str, today: date) -> Optional[dict]:
    """The report for `month` ("2026-12"), or None for a month that is not over, is before our readings, or has too little to
    compare. A project in several registrations counts once: its homes booked are summed, and a date move names the one
    registration it was filed under."""
    if month not in complete_months(today):
        return None
    start, end = _bounds(month)
    projects: Dict[str, List[dict]] = {}
    for d in docs:
        projects.setdefault(d.get("cluster_primary") or d.get("regno") or d["_id"], []).append(d)
    areas = {a.key: {"key": a.key, "slug": a.slug, "name": a.name, "compared": 0, "booked": 0, "with_bookings": 0, "moved": 0} for a in AREAS}
    booked: List[dict] = []
    moves: List[dict] = []
    for key, members in projects.items():
        head = next((d for d in members if (d.get("regno") or d["_id"]) == key), members[0])
        row = areas.get(head.get("locality"))
        members = [d for d in members if homes(d)]
        if row is None or not members:
            continue
        named = {"name": card_name(head), "page": paths.project_path(head) if head.get("page_slug") else None,
                 "regno": head.get("regno") or head["_id"], "area": row["name"]}
        rises = [r for d in members if not mixed_use(d) and (r := _booked_rise(d, start, end)) is not None]
        if rises:
            row["compared"] += 1
            if sum(rises):
                row["booked"] += sum(rises)
                row["with_bookings"] += 1
                booked.append({**named, "homes": sum(rises), "registrations": len(members)})
        later = [(m, d) for d in members if (m := _later_in(d, month))]
        if later:
            m, d = max(later, key=lambda x: x[0]["months"])
            row["moved"] += 1
            moves.append({**named, "regno": d.get("regno") or d["_id"], "builder": str(d.get("promoter") or "").strip(), **m})
    compared = sum(a["compared"] for a in areas.values())
    if compared < MIN_COMPARED:
        return None
    booked.sort(key=lambda r: (-r["homes"], r["name"].lower()))
    moves.sort(key=lambda r: (-r["months"], r["name"].lower()))
    return {"month": month, "label": label(month), "source": SOURCE,
            "totals": {"compared": compared, "booked": sum(a["booked"] for a in areas.values()),
                       "with_bookings": len(booked), "moved": len(moves)},
            "areas": [a for a in areas.values() if a["compared"] or a["moved"]],
            "booked": booked, "moved": moves}   # every project: the page shows the first, the CSV all
