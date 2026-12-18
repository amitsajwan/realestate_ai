"""Original reporting from our own records: which stories the register has today, and the facts each one stands on. Pure functions,
no I/O and no model; desk.py stores and writes them (docs/plan/news-strategy.md, "Original reporting").

Three kinds of story, each a dict the desk writes from (`story`):
- launch: a Pune registration of MIN_HOMES+ homes (the whole project's, when its page stands for several registrations) with a page
  of ours, registered with MahaRERA in the last LAUNCH_DAYS days. A MahaRERA record by itself is not news (owner, 2026-10-20), so a
  small one, one outside Pune, or one without a page is left out.
- delay: a registration whose filed completion date moved MOVED_MIN+ months later, seen in the last DELAY_DAYS days, not MahaRERA's
  own 2026 extension, still being built, DELAY_MIN_HOMES+ homes. GROUP_MIN or more in one place in one week are one story.
- week: the week's numbers, Monday morning: projects registered and homes by place, and filed dates moved, from the register.

The facts are "label: value" lines, so the check (stages/check.py) can hold every figure, date and name in the text to them, and the
fixed text (`paras`) is written by code from the same values: it is what goes out when the model's text fails the check. Wording is
careful by rule: a date move is "filed a later completion date with MahaRERA", never a delay that is anyone's fault, never a legal claim.
"""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core import brand, pune_places
from app.core import paths
from app.core import definitions

IST = timezone(timedelta(hours=5, minutes=30))
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]

MIN_HOMES = 50          # a launch buyers search for by name (areastats.launches.MIN_HOMES)
LAUNCH_DAYS = 3         # registered this recently: the register reads 29 of 32 such projects the day they register (2026-11-28)
DELAY_DAYS = 7          # a filed date moved and seen this recently
MOVED_MIN = definitions.MOVED_MIN_MONTHS           # months later that count as a moved date (areastats.pages.MOVED_MIN): smaller shifts are paperwork
DELAY_MIN_HOMES = 50    # homes in the registration whose date moved: 13 of 29 moves in Nov 2026 were registrations of 6 to 49 homes
GROUP_MIN = 3           # moves in one place in one week told as one story
WEEK_ROWS = 15          # places in the weekly table, most homes first
SOURCE = "MahaRERA"
NOT_NEWS = ("mhada",)   # MHADA is left out of the newsroom since 2026-10-20 (buyers' payment questions): a MHADA-scheme building too


def _sole_name(d: dict) -> str:
    return str(d.get("name") or d.get("_id") or "").strip()


def _pin(d: dict) -> Optional[Tuple[float, float]]:
    mp = d.get("map_pin") or {}
    if mp.get("status") in ("auto", "approved") and mp.get("lat") is not None and mp.get("lon") is not None:
        return float(mp["lat"]), float(mp["lon"])
    return None


def _moves(d: dict) -> List[dict]:
    out = []
    for h in d.get("completion_history") or []:
        a, b = day(h.get("from")), day(h.get("to"))
        seen = h.get("seen_at")
        if a and b and a != b:
            out.append({"seen_on": seen.date().isoformat() if isinstance(seen, datetime) else day(seen), "from": a, "to": b,
                        "blanket": False})
    return out


@dataclass
class Register:
    """How the register's records are read. The rules live in areastats (it sits above the newsroom), so app/wiring.py passes them
    in (`desk.configure`); the plain readings here are for tests and for a worker started without the wiring."""
    name: Callable[[dict], str] = _sole_name                                      # areastats.pages.card_name
    page: Callable[[dict, List[dict]], dict] = lambda d, docs: d                  # pages.primary_of: the page a registration is on
    scope: Callable[[dict, List[dict]], Optional[dict]] = lambda d, docs: None    # pages.project_scope: the whole project's counts
    homes: Callable[[dict], bool] = lambda d: "commercial" not in str(d.get("project_type") or "").lower()   # pages.homes
    moves: Callable[[dict], List[dict]] = _moves                                  # pages.completion_moves (blanket flagged)
    pin: Callable[[dict], Optional[Tuple[float, float]]] = _pin                   # pages.checked_pin
    brand: Callable[[dict], Optional[str]] = lambda d: None                       # areastats.brands: the brand's name


@dataclass
class Story:
    """One story to write. `facts` are the lines the check holds the text to; `paras` the fixed text; `keys` what it covers (never
    written twice)."""
    id: str
    kind: str                     # "launch" | "delay" | "delays" | "week"
    title: str
    facts: List[str]
    paras: List[str]
    check: str                    # the "What to check" line
    sources: List[Tuple[str, str]]  # (name, url): MahaRERA records and our pages
    link: str                     # our page the story points to
    pillar: str = "new_supply"
    areas: List[str] = field(default_factory=list)
    keys: List[str] = field(default_factory=list)
    regnos: List[str] = field(default_factory=list)
    homes: int = 0
    table: Optional[dict] = None
    records: List[dict] = field(default_factory=list)


def day(v: Any) -> Optional[str]:
    s = v.date().isoformat() if isinstance(v, datetime) else str(v or "")[:10]
    return s if len(s) == 10 and s[4] == "-" and s[7] == "-" and s[:4].isdigit() else None


def long(d: Optional[str]) -> str:
    """'2027-12-31' -> '31 December 2027'."""
    if not d:
        return ""
    y, m, dd = d.split("-")
    return f"{int(dd)} {MONTHS[int(m) - 1]} {y}"


def count(v: Any) -> int:
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def months_between(a: str, b: str) -> int:
    """Whole calendar months from one filed date to the next (31 Dec 2025 to 15 Sep 2027 is 20 and a half: 20)."""
    da, db = date.fromisoformat(a), date.fromisoformat(b)
    n = (db.year - da.year) * 12 + db.month - da.month
    last = (db.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return n - 1 if db.day < da.day and db != last else n


def today(now: datetime) -> date:
    return now.astimezone(IST).date()


def place_name(d: dict) -> str:
    return str(d.get("pune_place_name") or (pune_places.BY_KEY[d["pune_place"]].name if d.get("pune_place") in pune_places.BY_KEY
                                            else d.get("pune_place") or "")).strip()


def area_keys(d: dict) -> List[str]:
    """The record's place for the item's `relevance` (a pune_places key): its Pune place, else its locality. Only our eight areas
    were kept until 2026-12-18, so a Talegaon launch had none and the site showed Kharadi beside it."""
    return [k for k in (d.get("pune_place"), d.get("locality")) if k][:1]


def page_url(slug: str, doc: Optional[dict] = None) -> str:
    """The project page's full address, under its place when the record is given (core/paths.py)."""
    return brand.SITE + paths.project_path_for(slug, paths.project_place(doc or {}))


def _newsworthy(d: dict) -> bool:
    return not any(w in str(d.get("name") or "").lower() for w in NOT_NEWS)


def _record(d: dict, name: str, slug: Optional[str]) -> dict:
    return {"kind": "maharera", "regno": d["_id"], "name": name, "url": d.get("source_url") or None,
            "page": paths.project_path(d, slug) if slug else None}


def _and(xs: List[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


# --- launches -----------------------------------------------------------------------------------------------------------------

def launches(docs: List[dict], reg: Register, now: datetime, covered: set) -> List[Story]:
    """Launch stories the register has now, most homes first. `covered`: registration numbers a story already told."""
    since = (today(now) - timedelta(days=LAUNCH_DAYS)).isoformat()
    until = today(now).isoformat()
    out = []
    for d in docs:
        on = day(d.get("registered_on"))
        if not on or not since <= on <= until or not d.get("page_slug") or d.get("cluster_primary") or not d.get("pune_place"):
            continue
        if not reg.homes(d) or d.get("maharera_deregistered") or d.get("maharera_abeyance") or not _newsworthy(d):
            continue
        scope = reg.scope(d, docs)
        regnos = list((scope or {}).get("regnos") or [d["_id"]])
        if covered.intersection(regnos):
            continue
        homes = count((scope or {}).get("units_total")) if scope else count(d.get("units_total"))
        if homes < MIN_HOMES:
            continue
        out.append(launch_story(d, reg, scope, regnos, homes, on))
    return sorted(out, key=lambda s: (-s.homes, s.title))


def _buildings(d: dict) -> Tuple[int, int]:
    rows = [b for b in d.get("buildings") or [] if isinstance(b, dict)]
    floors = [b["floors"] for b in rows if isinstance(b.get("floors"), int) and not isinstance(b.get("floors"), bool) and b["floors"] > 0]
    return len(rows), max(floors) if floors else 0


def launch_story(d: dict, reg: Register, scope: Optional[dict], regnos: List[str], homes: int, on: str) -> Story:
    name, place, slug = reg.name(d), place_name(d), d["page_slug"]
    promoter, brand_name = str(d.get("promoter") or "").strip(), (reg.brand(d) or "").strip()
    towers, floors = _buildings(d)
    filed = (scope or {}).get("completion_last") if scope else day(d.get("completion_now"))
    first = (scope or {}).get("completion_first") if scope else None
    n_reg = len(regnos)
    # the first fact of 4+ words is the card's second line (presentation.support_line): the registration day
    facts = [f"Project: {name}.", f"Registered with MahaRERA on: {long(on)}.", f"MahaRERA registration number: {d['_id']}."]
    if _sole_name(d).lower() != name.lower():
        facts.append(f"Name on the MahaRERA record: {_sole_name(d)}.")
    if promoter:
        facts.append(f"Promoter on MahaRERA: {promoter}.")
    if brand_name and brand_name.lower() not in promoter.lower():
        facts.append(f"Brand: {brand_name}.")
    facts += [f"Place: {place}, Pune.", f"Homes: {homes}."]
    if n_reg > 1:
        facts.append(f"MahaRERA registrations in this project: {n_reg}.")
    if towers and n_reg == 1:
        facts.append(f"Buildings in this registration: {towers}.")
        if floors:
            facts.append(f"Most floors in one building: {floors} floors.")
    if filed:
        facts.append(f"Completion date filed with MahaRERA: {long(filed)}.")
    if first and first != filed:
        facts.append(f"Earliest completion date filed for a part of the project: {long(first)}.")
    who = brand_name if brand_name and brand_name.lower() not in name.lower() else promoter
    lead = (f"{who} has registered {name} in {place}, Pune with MahaRERA" if who else f"{name} in {place}, Pune has been registered with MahaRERA")
    lead += f" on {long(on)}: {homes} homes"
    if towers and n_reg == 1:
        lead += f" in {towers} building{'s' if towers != 1 else ''}" + (f", up to {floors} floors high" if floors else "")
    elif n_reg > 1:
        lead += f" over {n_reg} registrations"
    paras = [lead + "."]
    second = []
    if filed:
        second.append(f"The completion date filed with MahaRERA is {long(filed)}"
                      + (f"; the earliest part is due by {long(first)}" if first and first != filed else "") + ".")
    second.append(f"Its MahaRERA registration number is {d['_id']}" + (f", and the promoter on the record is {promoter}" if promoter and who != promoter else "") + ".")
    paras.append(" ".join(second))
    check = ("Open the MahaRERA record before a visit, and match the completion date and the number of homes with what the sales "
             "office tells you.")
    sources = [(SOURCE, d.get("source_url") or ""), (f"{brand.NAME} project page", page_url(slug, d))]
    title = f"{name}: {homes} homes in {place} registered with MahaRERA"
    table = {"title": "From the MahaRERA record", "columns": [{"key": "label", "label": "Fact"}, {"key": "value", "label": "Value"}],
             "rows": [{"label": "Registration number", "value": d["_id"]}, {"label": "Registered on", "value": long(on)},
                      {"label": "Place", "value": place}, {"label": "Homes", "value": homes}]
             + ([{"label": "Promoter", "value": promoter}] if promoter else [])
             + ([{"label": "Buildings", "value": towers}] if towers and n_reg == 1 else [])
             + ([{"label": "Completion date filed", "value": long(filed)}] if filed else [])}
    return Story(id=f"data-launch-{d['_id'].lower()}", kind="launch", title=title, facts=facts, paras=paras, check=check,
                 sources=sources, link=page_url(slug, d), areas=area_keys(d), keys=list(regnos), regnos=list(regnos), homes=homes,
                 table=table, records=[_record(d, name, slug)])


# --- filed completion dates moved -----------------------------------------------------------------------------------------------

def moved_dates(docs: List[dict], reg: Register, now: datetime, covered: set) -> List[dict]:
    """Filed completion dates moved later in the last DELAY_DAYS days, one row each: never MahaRERA's blanket extension, never a
    registration whose new date has passed, never one already told (`covered` holds "<regno>|<new date>")."""
    t = today(now)
    since = (t - timedelta(days=DELAY_DAYS)).isoformat()
    out = []
    for d in docs:
        if not d.get("pune_place") or not reg.homes(d) or count(d.get("units_total")) < DELAY_MIN_HOMES or not _newsworthy(d):
            continue
        for m in reg.moves(d):
            seen, a, b = m.get("seen_on") or "", day(m.get("from")), day(m.get("to"))
            if m.get("blanket") or not a or not b or b <= a or not since <= seen <= t.isoformat() or b < t.isoformat():
                continue
            key = f"{d['_id']}|{b}"
            months = months_between(a, b)
            if key in covered or months < MOVED_MIN:
                continue
            page = reg.page(d, docs)
            out.append({"key": key, "regno": d["_id"], "name": reg.name(page), "registration": _sole_name(d),
                        "place": d["pune_place"], "place_name": place_name(d), "from": a, "to": b, "months": months,
                        "homes": count(d.get("units_total")), "booked": d.get("units_booked"), "seen_on": seen,
                        "slug": page.get("page_slug"), "url": d.get("source_url") or "", "areas": area_keys(d), "doc": d})
    return sorted(out, key=lambda r: (-r["homes"], r["key"]))


def _booked(r: dict) -> Optional[int]:
    b = r.get("booked")
    return count(b) if b is not None and str(b).strip() != "" and count(b) <= r["homes"] else None


def _who(r: dict) -> str:
    """The registration, named as the record names it when that differs from the page (rule 11: one registration's figures)."""
    if r["registration"] and r["registration"].lower() != r["name"].lower():
        return f"{r['registration']}, a registration of {r['name']},"
    return r["name"]


def _move_facts(r: dict) -> List[str]:
    facts = [f"Project: {r['name']}.", f"Completion date filed now: {long(r['to'])}.", f"MahaRERA registration number: {r['regno']}."]
    if r["registration"].lower() != r["name"].lower():
        facts.append(f"Name on the MahaRERA record: {r['registration']}.")
    facts += [f"Place: {r['place_name']}, Pune.", f"Earlier completion date filed with MahaRERA: {long(r['from'])}.",
              f"Months later: {r['months']} months.",
              f"Homes in this registration: {r['homes']}."]
    if _booked(r) is not None:
        facts.append(f"Homes booked in this registration, as filed with MahaRERA: {_booked(r)}.")
    facts.append(f"Change seen in the MahaRERA record on: {long(r['seen_on'])}.")
    return facts


def _iso_week(d: str) -> Tuple[int, int]:
    y, w, _ = date.fromisoformat(d).isocalendar()
    return y, w


def delay_stories(rows: List[dict]) -> List[Story]:
    """One story per move, except GROUP_MIN or more in one place in one week: one story for that place and week."""
    groups: Dict[Tuple[str, int, int], List[dict]] = {}
    for r in rows:
        groups.setdefault((r["place"], *_iso_week(r["seen_on"])), []).append(r)
    out = []
    for (place, y, w), rs in groups.items():
        if len(rs) >= GROUP_MIN:
            out.append(group_story(rs, y, w))
        else:
            out += [delay_story(r) for r in rs]
    return sorted(out, key=lambda s: (-s.homes, s.id))


DELAY_CHECK = ("If you have booked here or are about to, ask the promoter in writing why the date moved, and read what your "
               "agreement says about the possession date.")


def delay_story(r: dict) -> Story:
    booked = _booked(r)
    paras = [f"The promoter of {_who(r)} in {r['place_name']}, Pune filed a later completion date with MahaRERA: {long(r['to'])}, "
             f"{r['months']} months after the date filed before, {long(r['from'])}.",
             f"This registration ({r['regno']}) has {r['homes']} homes"
             + (f", and {booked} of them are booked as filed with MahaRERA" if booked is not None else "") + ". "
             f"We saw the change when we read the MahaRERA record again on {long(r['seen_on'])}."]
    sources = [(SOURCE, r["url"])] + ([(f"{brand.NAME} project page", page_url(r["slug"], r["doc"]))] if r["slug"] else [])
    table = {"title": "Filed completion date", "columns": [{"key": "label", "label": "Fact"}, {"key": "value", "label": "Value"}],
             "rows": [{"label": "Registration number", "value": r["regno"]}, {"label": "Date filed before", "value": long(r["from"])},
                      {"label": "Date filed now", "value": long(r["to"])}, {"label": "Months later", "value": r["months"]},
                      {"label": "Homes in this registration", "value": r["homes"]}]
             + ([{"label": "Homes booked", "value": booked}] if booked is not None else [])}
    return Story(id=f"data-delay-{r['regno'].lower()}-{r['to']}", kind="delay",
                 title=f"{r['name']} files a completion date {r['months']} months later with MahaRERA",
                 facts=_move_facts(r), paras=paras, check=DELAY_CHECK, sources=sources,
                 link=page_url(r["slug"], r["doc"]) if r["slug"] else (r["url"] or brand.SITE + "/news"), areas=r["areas"], keys=[r["key"]],
                 regnos=[r["regno"]], homes=r["homes"], table=table, records=[_record(r["doc"], r["name"], r["slug"])])


def group_story(rs: List[dict], year: int, week: int) -> Story:
    rs = sorted(rs, key=lambda r: (-r["months"], r["name"].lower()))
    place = rs[0]["place_name"]
    homes = sum(r["homes"] for r in rs)
    facts = [f"Place: {place}, Pune.", f"Registrations whose filed completion date moved later this week: {len(rs)}.",
             f"Homes in those registrations: {homes}."]
    for r in rs:
        facts += _move_facts(r)
    lines = []
    for r in rs:
        booked = _booked(r)
        lines.append(f"{_who(r)} ({r['regno']}): from {long(r['from'])} to {long(r['to'])}, {r['months']} months later; "
                     f"{r['homes']} homes" + (f", {booked} booked" if booked is not None else "") + ".")
    paras = [f"The promoters of {len(rs)} registrations in {place}, Pune filed later completion dates with MahaRERA, "
             f"{homes} homes between them. We saw each change when we read the MahaRERA records again."] + lines
    sources = []
    for r in rs:
        sources.append((f"{SOURCE} {r['regno']}", r["url"]))
    table = {"title": f"Filed completion dates moved in {place}",
             "columns": [{"key": "name", "label": "Project"}, {"key": "regno", "label": "Registration"},
                         {"key": "from", "label": "Date filed before"}, {"key": "to", "label": "Date filed now"},
                         {"key": "months", "label": "Months later"}, {"key": "homes", "label": "Homes"},
                         {"key": "booked", "label": "Booked"}],
             "rows": [{"name": r["name"], "slug": r["slug"], "regno": r["regno"], "from": long(r["from"]), "to": long(r["to"]),
                       "months": r["months"], "homes": r["homes"], "booked": _booked(r)} for r in rs]}
    first = rs[0]
    return Story(id=f"data-delays-{first['place']}-{year}-w{week:02d}", kind="delays",
                 title=f"{len(rs)} projects in {place} file later completion dates with MahaRERA",
                 facts=facts, paras=paras, check=DELAY_CHECK, sources=sources,
                 link=f"{brand.SITE}{paths.place_path(pune_places.BY_KEY[first['place']].slug)}" if first["place"] in pune_places.BY_KEY else brand.SITE + "/news",
                 areas=list(dict.fromkeys(a for r in rs for a in r["areas"])), keys=[r["key"] for r in rs],
                 regnos=[r["regno"] for r in rs], homes=homes, table=table,
                 records=[_record(r["doc"], r["name"], r["slug"]) for r in rs])


# --- the week's numbers ---------------------------------------------------------------------------------------------------------

WEEK_FROM_HOUR = 7   # Monday from 07:00 IST


def week_due(now: datetime) -> bool:
    ist = now.astimezone(IST)
    return ist.weekday() == 0 and ist.hour >= WEEK_FROM_HOUR


def last_week(now: datetime) -> Tuple[date, date]:
    """Monday to Sunday of the week before this one (IST)."""
    t = today(now)
    start = t - timedelta(days=t.weekday() + 7)
    return start, start + timedelta(days=6)


def _short(d: date) -> str:
    return f"{d.day} {MONTHS[d.month - 1]}"


def week_numbers(docs: List[dict], reg: Register, now: datetime) -> Optional[dict]:
    """{start, end, rows: [{place, place_name, slug, projects, homes, moved}], projects, homes, moved}: projects registered last
    week (each project once: group primaries, with a page of ours) and filed dates moved last week (as `moved_dates`, any size)."""
    start, end = last_week(now)
    a, b = start.isoformat(), end.isoformat()
    by: Dict[str, dict] = {}

    def row(d: dict) -> dict:
        key = d["pune_place"]
        return by.setdefault(key, {"place": key, "place_name": place_name(d), "projects": 0, "homes": 0, "moved": 0,
                                   "slug": pune_places.BY_KEY[key].slug if key in pune_places.BY_KEY else None})
    for d in docs:
        if not d.get("pune_place") or not reg.homes(d):
            continue
        on = day(d.get("registered_on"))
        if on and a <= on <= b and d.get("page_slug") and not d.get("cluster_primary"):
            scope = reg.scope(d, docs)
            r = row(d)
            r["projects"] += 1
            r["homes"] += count((scope or {}).get("units_total")) if scope else count(d.get("units_total"))
        for m in reg.moves(d):
            seen, f, t = m.get("seen_on") or "", day(m.get("from")), day(m.get("to"))
            if not m.get("blanket") and f and t and t > f and a <= seen <= b and months_between(f, t) >= MOVED_MIN:
                row(d)["moved"] += 1
    rows = [r for r in by.values() if r["projects"] or r["moved"]]
    if not rows:
        return None
    rows.sort(key=lambda r: (-r["homes"], -r["moved"], r["place_name"]))
    return {"start": a, "end": b, "rows": rows, "projects": sum(r["projects"] for r in rows),
            "homes": sum(r["homes"] for r in rows), "moved": sum(r["moved"] for r in rows)}


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def week_story(nums: dict, changes: List[dict], now: datetime) -> Story:
    """The Monday story. `changes`: research figures that moved since the month before (`research_changes`), may be empty."""
    start, end = date.fromisoformat(nums["start"]), date.fromisoformat(nums["end"])
    span = f"{_short(start)} to {_short(end)} {end.year}"
    shown = nums["rows"][:WEEK_ROWS]
    facts = [f"Week: {span}.", f"Projects registered with MahaRERA in Pune with a page of ours: {nums['projects']}.",
             f"Homes in those projects: {nums['homes']}.",
             f"Registrations whose filed completion date moved {MOVED_MIN} or more months later: {nums['moved']}."]
    for r in shown:
        facts.append(f"{r['place_name']}: {r['projects']} projects registered, {r['homes']} homes, {r['moved']} filed dates moved later.")
    top = [r for r in shown if r["homes"]][:3]
    lead = (f"From {span}, {_plural(nums['projects'], 'project', 'projects')} with {nums['homes']} homes "
            f"registered with MahaRERA across Pune, and {_plural(nums['moved'], 'registration', 'registrations')} "
            f"filed a completion date {MOVED_MIN} or more months later.")
    paras = [lead]
    if top:
        paras.append("Most homes: " + "; ".join(f"{r['place_name']}, {_plural(r['homes'], 'home', 'homes')} in "
                                               f"{_plural(r['projects'], 'project', 'projects')}" for r in top) + ".")
    moved = sorted((r for r in shown if r["moved"]), key=lambda r: -r["moved"])[:3]
    if moved:
        paras.append("Filed dates moved later: " + "; ".join(f"{r['place_name']}, {r['moved']}" for r in moved) + ".")
    for c in changes:
        facts.append(c["fact"])
    if changes:
        paras.append(" ".join(c["line"] for c in changes))
    tables = {"title": f"Pune homes, {span}",
              "columns": [{"key": "place_name", "label": "Place"}, {"key": "projects", "label": "Projects registered"},
                          {"key": "homes", "label": "Homes"}, {"key": "moved", "label": "Filed dates moved later"}],
              "rows": [{k: r[k] for k in ("place", "place_name", "slug", "projects", "homes", "moved")} for r in shown],
              "total": {"place_name": "All of Pune", "projects": nums["projects"], "homes": nums["homes"], "moved": nums["moved"]}}
    if changes:
        tables["more"] = [{"title": "Since the month before",
                           "columns": [{"key": "place_name", "label": "Place"}, {"key": "what", "label": "What"},
                                       {"key": "before", "label": "Before"}, {"key": "now", "label": "Now"}],
                           "rows": [{k: c[k] for k in ("place", "place_name", "what", "before", "now", "before_on", "now_on")}
                                    for c in changes]}]
    y, w, _ = start.isocalendar()
    sources = [(SOURCE, "https://maharera.maharashtra.gov.in"), (f"{brand.NAME} new projects", f"{brand.SITE}/projects")]
    if changes:
        sources.append((f"{brand.NAME} neighbourhood research", f"{brand.SITE}/projects"))
    return Story(id=f"data-week-{y}-w{w:02d}", kind="week", title=f"Pune homes this week: {nums['homes']} homes registered, "
                 f"{_plural(nums['moved'], 'date', 'dates')} moved", facts=facts, paras=paras,
                 check="Open the MahaRERA record of any project you are looking at and match its completion date with your agreement.",
                 sources=sources, link=f"{brand.SITE}/news", pillar="market", areas=[], keys=[f"week|{y}-w{w:02d}"],
                 homes=nums["homes"], table=tables)


# --- research figures month on month ---------------------------------------------------------------------------------------------

def research_reading(view: Optional[dict]) -> dict:
    """{rent: {month, values: {bhk: median}}, commute: {on, values: {hub: [am low, am high]}}} from a place's area_view (the
    neighbourhood module's contract with the site); empty parts are left out."""
    blocks = (view or {}).get("blocks") or {}
    out: dict = {}
    rent = blocks.get("rent") or {}
    vals = {str(r["bhk"]): count(r.get("median")) for r in rent.get("rows") or [] if r.get("bhk") and r.get("median")}
    if vals and rent.get("month"):
        out["rent"] = {"on": str(rent["month"]), "values": vals}
    com = blocks.get("commute") or {}
    vals = {str(r.get("hub")): [count(x) for x in r["am"][:2]] for r in com.get("rows") or []
            if r.get("hub") and isinstance(r.get("am"), list) and len(r["am"]) >= 2}
    if vals and com.get("updated"):
        out["commute"] = {"on": str(com["updated"]), "values": vals}
    return out


HISTORY = 3  # readings kept per place and kind


def remember(history: Dict[str, dict], place: str, reading: dict) -> Dict[str, dict]:
    """The place's stored readings with this one added when it is from a new month (rent) or a new measurement (commute)."""
    mine = dict(history.get(place) or {})
    for kind, r in reading.items():
        past = list(mine.get(kind) or [])
        if not past or past[-1].get("on") != r["on"]:
            past.append(r)
        else:
            past[-1] = r
        mine[kind] = past[-HISTORY:]
    return {**history, place: mine}


def _bhk(k: str) -> str:
    return k if "bhk" in k.lower() else f"{k} BHK"


def research_changes(history: Dict[str, dict], names: Dict[str, str]) -> List[dict]:
    """What moved between a place's last two readings: asked rent medians (rupees a month) and 9 am drive times (minutes)."""
    out = []
    for place, kinds in sorted(history.items()):
        name = names.get(place) or place
        rent = kinds.get("rent") or []
        if len(rent) >= 2 and rent[-1]["on"][:7] != rent[-2]["on"][:7]:
            before, now = rent[-2], rent[-1]
            for k in sorted(set(before["values"]) & set(now["values"])):
                a, b = before["values"][k], now["values"][k]
                if a and b and a != b:
                    what = f"{_bhk(k)} asked rent, median"
                    out.append({"place": place, "place_name": name, "what": what, "before": a, "now": b,
                                "before_on": before["on"], "now_on": now["on"],
                                "fact": f"{name}: {what}, Rs {a:,} a month in {before['on']} and Rs {b:,} in {now['on']}.",
                                "line": f"In {name} the median asked rent for a {_bhk(k)} moved from Rs {a:,} to Rs {b:,} a month."})
        com = kinds.get("commute") or []
        if len(com) >= 2 and com[-1]["on"] != com[-2]["on"]:
            before, now = com[-2], com[-1]
            for hub in sorted(set(before["values"]) & set(now["values"])):
                a, b = before["values"][hub], now["values"][hub]
                if a != b and all(a) and all(b):
                    what = f"9 am drive to {hub}"
                    out.append({"place": place, "place_name": name, "what": what, "before": f"{a[0]} to {a[1]} min",
                                "now": f"{b[0]} to {b[1]} min", "before_on": before["on"], "now_on": now["on"],
                                "fact": f"{name}: {what}, {a[0]} to {a[1]} minutes on {before['on']} and {b[0]} to {b[1]} minutes on {now['on']}.",
                                "line": f"From {name} the 9 am drive to {hub} was {b[0]} to {b[1]} minutes, against {a[0]} to {a[1]} before."})
    return out
