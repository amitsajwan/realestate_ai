"""MahaRERA land sheets as a project page shows them: the figures, the whole project's or one registration's, the roads at the plot
and the area's middle project (docs/plan/maharera-sheets.md, section 3).

Apart from landsheet (which reads and stores the sheets) because landsheet imports enrich and enrich imports pages: pages reads
the sheets through this module, which imports nothing of areastats but `service`, so no cycle forms.

The sheets are read whole and kept SHARED_SECONDS, as Store.shared_projects keeps the register: the collection is small (TOP =
300 registrations and their re-captures), and one read a minute costs less than one query per page view. Past ~2,000 sheets,
switch to an $in over the page's registrations.
"""
import logging
import re
import time
from datetime import datetime
from statistics import median
from typing import Dict, Iterable, List, Optional

from app.core import definitions

from . import sheetchecks, sheetfacts
from .service import _day

log = logging.getLogger(__name__)

SHEETS = "maharera_sheets"
SQM_PER_ACRE = 4046.8564224
SQFT_PER_SQM = 10.7639
SHARED_SECONDS = 60
# what a page shows of a sheet: a change to any of them is a change a reader sees (landsheet.save stamps the record)
SHOWN = ("land_sqm", "layout_sqm", "sanctioned_sqm", "open_space_sqm", "open_space_phase_sqm", "authority", "roads", "buildings", "flags")
_KEEP = SHOWN + ("captured_at", "url")
_SIDES = ("East", "West", "South", "North")
_SURVEY_LINE = re.compile(r"Survey\s+Number[ \t]*:?[ \t]*\n[ \t]*([^\n]+)", re.I)
_SURVEY_NO = re.compile(r"\d+(?:/\d+[A-Za-z]?)+")

_CACHE: Dict[int, tuple] = {}   # id(db) -> (expires, sheets, db)
_VERSION = [0]


def survey_numbers(text: str) -> tuple:
    """The plot's survey numbers as the page files them ("93/5", "93/6"): () when it prints none in that form."""
    m = _SURVEY_LINE.search((text or "").replace("\r\n", "\n"))
    return tuple(sorted(set(_SURVEY_NO.findall(m.group(1))))) if m else ()


def figures(sheet: dict, homes: Optional[int] = None) -> dict:
    """What the sheet says a buyer can compare: open space as a share of the land and per home, homes per acre, and built-up
    area over the land. `homes` defaults to the sheet's own sanctioned homes."""
    land, open_space = sheet.get("land_sqm"), _open_space(sheet)
    homes = homes or (sheet.get("buildings") or {}).get("homes")
    out: dict = {"land_acres": round(land / SQM_PER_ACRE, 2) if land else None, "open_space_pct": None,
                 "open_space_per_home_sqm": None, "open_space_per_home_sqft": None, "homes_per_acre": None, "built_over_land": None}
    if land and open_space is not None:
        out["open_space_pct"] = round(100 * open_space / land, 1)
    if homes and open_space is not None:
        out["open_space_per_home_sqm"] = round(open_space / homes, 1)
        out["open_space_per_home_sqft"] = round(open_space * SQFT_PER_SQM / homes)
    if land and homes:
        out["homes_per_acre"] = round(homes / (land / SQM_PER_ACRE))
    if land and sheet.get("sanctioned_sqm"):
        out["built_over_land"] = round(sheet["sanctioned_sqm"] / land, 2)
    if "footprint_land" in (sheet.get("flags") or []):   # the land is not the plot: nothing measured against it means anything
        out["open_space_pct"] = out["homes_per_acre"] = out["built_over_land"] = None
    return out


def _open_space(sheet: dict) -> Optional[float]:
    """The part of layout open space assigned to this registration, or the filed figure when it is the whole layout."""
    if "open_space_phase_sqm" in sheet:
        return sheet["open_space_phase_sqm"]
    raw, layout, land = sheet.get("open_space_sqm"), sheet.get("layout_sqm"), sheet.get("land_sqm")
    if raw is not None and layout and land and layout > land:
        raw = round(raw * land / layout, 2)
    return raw


def shown(sheet: Optional[dict]) -> Optional[dict]:
    """The fields of a sheet a page shows; None for no sheet. landsheet.save compares the old and new to decide whether the
    page changed (a re-capture with the same figures leaves its date alone)."""
    if not sheet:
        return None
    facts = sheet["facts"] if "facts" in sheet else sheetfacts.read_all(sheet.get("text"))
    return {**{k: (sheet.get(k) or []) if k == "flags" else sheet.get(k) for k in SHOWN},
            **{k: facts.get(k) for k in sheetfacts.shown_keys()}}


async def all_sheets(db) -> Dict[str, dict]:
    """{registration number: sheet} for every sheet, slimmed to what pages read, read once per SHARED_SECONDS per database."""
    key = id(db)
    hit = _CACHE.get(key)
    if hit and hit[2] is db and hit[0] > time.monotonic():
        return hit[1]
    # the listed facts are read off the kept page here, so a sheet saved before a fact was listed shows it without a second reading
    sheets = {d["_id"]: {**{k: d[k] for k in _KEEP if k in d}, "survey": survey_numbers(d.get("text")),
                         "facts": sheetfacts.read_all(d.get("text"))}
              async for d in db.get_collection(SHEETS).find({})}
    if hit and hit[2] is db and hit[1] == sheets:   # nothing new: what pages worked out over them still holds (version)
        sheets = hit[1]
    else:
        _VERSION[0] += 1
    _CACHE[key] = (time.monotonic() + SHARED_SECONDS, sheets, db)
    return sheets


def version() -> int:
    """Counts the reads that found the sheets changed: what pages works out over the sheets is remembered under it, so a new read is never answered
    from the old."""
    return _VERSION[0]


def forget() -> None:
    """Let the kept sheets go: a sheet was saved, and its page must show it at once."""
    _CACHE.clear()
    _VERSION[0] += 1


def _regno(d: dict) -> str:
    return d.get("regno") or d["_id"]


def _homes(sheet: dict, reg: dict) -> Optional[int]:
    totals = reg.get("building_totals") or {}
    residential = totals.get("units_residential")
    other = totals.get("units_other")
    kind = str(reg.get("project_type") or "").lower()
    if "plotted" in kind:
        return None
    if isinstance(residential, (int, float)) and residential >= 0:
        return int(residential) or None
    if isinstance(other, (int, float)) and other > 0:
        return None
    if "commercial" in kind or "mixed" in kind:
        return None
    h = (sheet.get("buildings") or {}).get("homes")
    if h:
        return int(h)
    total = reg.get("units_total")
    return int(total) if isinstance(total, (int, float)) and total > 0 else None


def _read_on(sheets: Iterable[dict]) -> Optional[str]:
    days = [_day(s.get("captured_at")) if not isinstance(s.get("captured_at"), datetime) else s["captured_at"].date().isoformat()
            for s in sheets]
    days = [d for d in days if d]
    return max(days) if days else None


def _scope(regs: List[dict], sheets: Dict[str, dict], main_regno: Optional[str]) -> Optional[tuple]:
    """("project", [(reg, sheet), ...]) when every registration has a sheet with its land; else ("registration", [(reg, sheet)])
    for the page's own registration, or the first that has one; None when none has."""
    read = [(r, sheets[_regno(r)]) for r in regs if (sheets.get(_regno(r)) or {}).get("land_sqm")]
    if not read:
        return None
    if len(regs) > 1 and len(read) == len(regs):
        return "project", read
    read.sort(key=lambda x: (_regno(x[0]) != main_regno, _regno(x[0])))
    return "registration", read[:1]


def _filed_own_share(sheet: dict, read: list) -> bool:
    """This registration's open space is already its phase's part and must not be pro-rated again. Told by another registration of
    the same layout with a different figure: a bigger one that this is the land's share of (Harico Divaam's second tower showed
    111 m2 for its 466), or one in the same proportion to its own land (Calistara's three towers each file a tenth of theirs)."""
    raw, layout, land = sheet.get("open_space_sqm"), sheet.get("layout_sqm"), sheet.get("land_sqm")
    if not raw or not layout or not land:
        return False
    for _, o in read:
        other, other_land = o.get("open_space_sqm"), o.get("land_sqm")
        if o.get("layout_sqm") != layout or not other or not other_land or abs(other - raw) <= 0.02 * raw:
            continue
        if other > raw and abs(other * land / layout - raw) <= 0.02 * raw:
            return True
        if abs(other / other_land - raw / land) <= 0.02 * raw / land:
            return True
    return False


def project_land(regs: List[dict], sheets: Dict[str, dict], main_regno: Optional[str]) -> Optional[dict]:
    """The page's land block (MahaReraLand in frontend/lib/site/register.ts), or None without a sheet. `regs` are the records the
    page stands for (pages.members). The whole project's figures only when every registration has a sheet (rule 11): land, homes
    and built-up area add up, and a layout's open space counts once, since phases of one layout file the same layout figures
    (same layout_sqm and open_space_sqm), and never hold more land than it; registrations on the same survey numbers never hold
    more than their largest layout. Otherwise one registration's, named.

    A figure that cannot be true is None, never replaced (sheetchecks.impossible, and the same limits on the sum). A sum with one
    wrong land in it is no plot, so then the land, its layout and everything worked from them are held (`land_held`)."""
    picked = _scope(regs, sheets, main_regno)
    if picked is None:
        return None
    kind, read = picked
    layouts: Dict[tuple, dict] = {}
    filed: Dict[tuple, float] = {}
    for r, s in read:
        k = (s.get("layout_sqm"), s.get("open_space_sqm")) if s.get("layout_sqm") else ("own", _regno(r))
        layouts.setdefault(k, s)
        filed[k] = filed.get(k, 0) + s["land_sqm"]
    # parts of one layout cannot hold more land than the layout: phases that each file the whole layout as their own land
    # are counted as the layout, with its open space, once
    over = {k for k, s in layouts.items() if s.get("layout_sqm") and filed[k] > s["layout_sqm"] * 1.01}
    land = sum(layouts[k]["layout_sqm"] if k in over else v for k, v in filed.items())
    # One plot (every registration on the same survey numbers) is no bigger than its largest sanctioned layout. A layout revised
    # between phases is filed as two figures, and adding both showed V Uptown's 4.6 acres as 9.7 (2026-12-26).
    plots = {tuple(s.get("survey") or ()) for _, s in read}
    plot_layouts = [s.get("layout_sqm") for _, s in read]
    if len(plots) == 1 and plots != {()} and all(plot_layouts):
        if land > max(plot_layouts) * 1.01:
            land = max(plot_layouts)
    opens, seen_layouts, counted_whole = [], set(), set()
    # whole figures first, so a later phase's share of an open space already counted in full is not added again
    def shared(s: dict) -> bool:
        layout, phase_land = s.get("layout_sqm"), s.get("land_sqm")
        return (layout, s.get("open_space_sqm")) in over or bool(layout and phase_land and layout <= phase_land)

    for r, s in sorted(read, key=lambda x: not shared(x[1])):
        whole_key = (s.get("layout_sqm"), s.get("open_space_sqm"))
        key = whole_key if shared(s) else ("registration", _regno(r))
        if key in seen_layouts:
            continue
        seen_layouts.add(key)
        if shared(s):
            counted_whole.add(s.get("open_space_sqm"))
        elif s.get("open_space_sqm") and s.get("open_space_sqm") in counted_whole:
            continue
        opens.append(s.get("open_space_sqm") if whole_key in over or (not shared(s) and _filed_own_share(s, read))
                     else _open_space(s))
    open_space = sum(opens) if opens and all(o is not None for o in opens) else None
    # a filed 0 is a field the builder left at 0, not a project measured to have none (12 of Kharadi's 31 sheets file 0, and it
    # made "0 m² a home" the area's yardstick, 2026-12-22): the page says the sheet shows 0 and nothing is worked out from it
    filed_zero = open_space == 0
    if filed_zero:
        open_space = None
    lays = [s.get("layout_sqm") for s in layouts.values()]
    if lays and all(lays):
        # one layout that covers all the land is the layout: a smaller figure beside it is an earlier or partial filing of it
        layout = max(lays) if max(lays) * 1.01 >= land else sum(set(lays))
    else:
        layout = None
    homes = [_homes(s, r) for r, s in read]
    total_homes = sum(homes) if all(homes) else None
    built = [s.get("sanctioned_sqm") for _, s in read]
    built_up = sum(built) if all(built) else None
    has_non_residential_type = any(any(word in str(r.get("project_type") or "").lower() for word in ("commercial", "mixed"))
                                   or ((r.get("building_totals") or {}).get("units_other") or 0) > 0 for r, _ in read)
    plotted = any("plotted" in str(r.get("project_type") or "").lower() for r, _ in read) or (
        not has_non_residential_type and built_up in (None, 0) and total_homes is not None and land > 0
        and total_homes / (land / SQM_PER_ACRE) < 20
    )
    if plotted:
        total_homes = None
    # a building that is mostly shops or offices: its few homes over the whole plot are no density, and its open space is not
    # theirs alone (Raajwada Legacy, 2 homes over 31 shops, was "12 homes an acre" with five stars, 2027-01-02)
    other_units = sum((r.get("building_totals") or {}).get("units_other") or 0 for r, _ in read)
    mostly_shops = total_homes is not None and other_units > total_homes
    blds = [s.get("buildings") or {} for _, s in read]
    towers = sum(b.get("towers") or 0 for b in blds) or None
    floors = max((b.get("floors_max") or 0 for b in blds), default=0) or None
    flags = {fl for _, s in read for fl in s.get("flags") or []}
    f = figures({"land_sqm": land, "open_space_sqm": open_space, "open_space_phase_sqm": open_space,
                 "sanctioned_sqm": built_up, "flags": sorted(flags)}, total_homes)
    if flags & sheetchecks.NOT_COMPARABLE:   # abeyance, commercial, a copied sheet: kept off "How it compares" (the row says no figure)
        f["open_space_per_home_sqm"] = f["open_space_per_home_sqft"] = f["homes_per_acre"] = None
    bad = [sheetchecks.impossible(s) for _, s in read]
    land_held = any("land" in b for b in bad) or bool(
        (built_up and built_up / land > sheetchecks.MAX_BUILT_OVER_LAND)
        or (total_homes and total_homes / (land / SQM_PER_ACRE) > sheetchecks.DENSE_HOMES_PER_ACRE))
    open_held = land_held or any("open_space" in b for b in bad) or bool(
        open_space and open_space > sheetchecks.MAX_OPEN_SHARE * land)
    main = read[0]
    authority = next((s.get("authority") for r, s in read if _regno(r) == main_regno and s.get("authority")), None) \
        or next((s.get("authority") for _, s in read if s.get("authority")), None)
    block = {"scope": kind, "regno": None if kind == "project" else _regno(main[0]), "registrations": len(regs),
            "with_sheet": sum(1 for r in regs if (sheets.get(_regno(r)) or {}).get("land_sqm")),
            "land_sqm": round(land, 2), "land_acres": f["land_acres"], "layout_sqm": round(layout, 2) if layout else None,
            "open_space_sqm": round(open_space, 2) if open_space is not None else None, "open_space_pct": f["open_space_pct"],
            "open_space_filed_zero": filed_zero,
            "open_space_per_home_sqm": f["open_space_per_home_sqm"], "open_space_per_home_sqft": f["open_space_per_home_sqft"],
            "homes": total_homes, "homes_per_acre": None if plotted else f["homes_per_acre"], "plotted": plotted,
            "built_up_sqm": round(built_up, 2) if built_up else None, "built_over_land": f["built_over_land"],
            "authority": authority, "towers": towers, "floors_max": floors,
            "read_on": _read_on(s for _, s in read),
            "maharera_url": (main[1].get("url") or main[0].get("source_url")) if kind == "registration"
            else next((r.get("source_url") for r, _ in read if _regno(r) == main_regno), None) or main[0].get("source_url"),
            "land_held": land_held, "area": None}
    if mostly_shops:
        block.update(dict.fromkeys(("open_space_per_home_sqm", "open_space_per_home_sqft", "homes_per_acre")))
    if open_held:
        block.update(dict.fromkeys(("open_space_sqm", "open_space_pct", "open_space_per_home_sqm", "open_space_per_home_sqft")))
    if land_held:
        block.update(dict.fromkeys(("land_sqm", "land_acres", "layout_sqm", "homes_per_acre", "built_over_land")))
    return block


def page_facts(regs: List[dict], sheets: Dict[str, dict]) -> List[dict]:
    """The listed facts (sheetfacts.FACTS) as the page says them, over the page's registrations: [{key, title, text, read_on,
    url}], the date of the reading and the MahaRERA page it was read from. Empty when no sheet says anything."""
    out = []
    for fact in sheetfacts.FACTS:
        if not fact.show:
            continue
        said = [(r, sheets[_regno(r)]) for r in regs if fact.key in ((sheets.get(_regno(r)) or {}).get("facts") or {})]
        if not said:
            continue
        text = fact.show([(_regno(r), s["facts"][fact.key]) for r, s in said], len(regs))
        if not text:
            continue
        # the registration to open: the first that says Yes, else the first read
        r, s = next((x for x in said if x[1]["facts"][fact.key].get("answer")), said[0])
        out.append({"key": fact.key, "title": fact.title, "text": text, "read_on": _read_on(s for _, s in said),
                    "url": s.get("url") or r.get("source_url")})
    return out


def list_facts(regs: List[dict], sheets: Dict[str, dict], main_regno: Optional[str]) -> dict:
    """What a list card says from the land sheets, in the project page's own figures: {land: {acres, open_space_pct,
    homes_per_acre, regno} or None, court: {text, listed} or None}. `regs` are the records the card's page stands for
    (pages.members). `regno` is set only when the land figures are one registration's of several (rule 11). `listed` is True when
    MahaRERA lists litigation against any registration read, False only when every one was read and says none."""
    land = project_land(regs, sheets, main_regno)
    block = None
    if land and not land["plotted"] and land["land_acres"] is not None:
        block = {"acres": land["land_acres"], "open_space_pct": land["open_space_pct"],
                 "homes_per_acre": land["homes_per_acre"], "regno": None if whole(land) else land["regno"]}
    court = None
    said = next((f for f in page_facts(regs, sheets) if f["key"] == "court_cases"), None)
    if said:
        answers = [(sheets.get(_regno(r)) or {}).get("facts", {}).get("court_cases") for r in regs]
        court = {"text": said["text"], "listed": any(a and a["answer"] for a in answers)}
    return {"land": block, "court": court}


def whole(land: Optional[dict]) -> bool:
    """The block's figures are the whole page's: the whole project, or the page is one registration. Only then may they be set
    beside another project's or the area's, or against the page's homes (cautions)."""
    return bool(land) and (land["scope"] == "project" or land["registrations"] == 1)


def roads(regs: List[dict], sheets: Dict[str, dict], main_regno: Optional[str]) -> Optional[dict]:
    """The roads at the plot's boundaries (PlotRoads): the widest on each side, widest first; None when no sheet names a road.
    Scoped as project_land: every registration's boundaries, or one registration's."""
    picked = _scope(regs, sheets, main_regno)
    if picked is None:
        return None
    kind, read = picked
    widest: Dict[str, float] = {}
    for _, s in read:
        for r in s.get("roads") or []:
            side, w = str(r.get("side") or "").title(), r.get("width_m")
            if side in _SIDES and isinstance(w, (int, float)) and w > widest.get(side, 0):
                widest[side] = float(w)
    if not widest:
        return None
    rows = sorted(({"side": k, "width_m": v} for k, v in widest.items()), key=lambda x: (-x["width_m"], _SIDES.index(x["side"])))
    return {"scope": kind, "regno": None if kind == "project" else _regno(read[0][0]), "read_on": _read_on(s for _, s in read),
            "rows": rows}


def area_land(values: List[dict]) -> Optional[dict]:
    """The area's middle project with a land sheet: {projects, open_space_per_home_sqm, homes_per_acre}, each median only with
    COMPARE_MIN projects that have the figure; None when neither has. `values`: one per project (its whole land figures)."""
    def mid(key: str) -> Optional[float]:
        xs = [v[key] for v in values if v.get(key) is not None]
        return median(xs) if len(xs) >= definitions.COMPARE_MIN else None

    space, room = mid("open_space_per_home_sqm"), mid("homes_per_acre")
    if space is None and room is None:
        return None
    return {"projects": len(values), "with_open_space": sum(1 for v in values if v.get("open_space_per_home_sqm") is not None),
            "open_space_per_home_sqm": round(space, 1) if space is not None else None,
            "homes_per_acre": round(room) if room is not None else None}
