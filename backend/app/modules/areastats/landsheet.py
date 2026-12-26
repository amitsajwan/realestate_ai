"""MahaRERA land sheets: a registration's land, recreational open space, built-up area and boundary roads, read from its
MahaRERA page by a person (docs/plan/maharera-sheets.md).

The land section of MahaRERA's public page loads only after a captcha that the page checks in the browser before signing in
with a shared account. We neither solve the captcha by code nor use that sign-in from here (owner, 2026-12-16). The page is
opened in a browser and its captcha typed there, by the owner or by the assistant once the owner allows that check (owner,
2026-12-19); the assistant then sends the page's text, and this
module reads the figures out of it by their labels. No model reads the page: every figure is a number printed under its label.

The figures barely change after registration, so one read per registration is enough; a newer MahaRERA certificate on the
register record (`maharera_certificate_at`, kept by refresh.details) puts it back on the worklist.

Owns the collection `maharera_sheets` (one document per registration, _id = the registration number; only this module writes
it). Complaints are on the same page but are not read here: they come from MahaRERA's open complaint service, and are kept but
not shown (owner, 2026-12-16). Complainants' names are never read into a sheet.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.core import definitions
from app.modules.newsroom import register
from app.modules.newsroom.store import Store

from . import landview, sheetchanges, sheetchecks
from .enrich import AI_FROM
from .landview import SHEETS, SQFT_PER_SQM, SQM_PER_ACRE, figures  # noqa: F401  (moved to landview; kept here for callers)
from .pages import area_of, project_page as page_view
from .service import _day

log = logging.getLogger(__name__)

PROJECTS = "projects"
CHANGES = "maharera_sheet_changes"   # what a re-read found different (sheetchanges); only this module writes it
TOP = 300                    # the registrations we sell most: the worklist's size (owner, 2026-12-16)
HOMES_TOLERANCE = 0.10       # the page's homes may differ this much from the register's count before we doubt the page
MIN_ROAD_M, MAX_ROAD_M = 3.0, 100.0
MAX_TEXT = 200_000

_NUM = r"([\d,]+(?:\.\d+)?)"
# label -> field. The value is the first number after the label with nothing but spaces, a colon or line breaks between, so an
# empty field never takes the next field's number.
LABELS: Dict[str, str] = {
    "layout_sqm": r"Total\s+Land\s+Area\s+of\s+Approved\s+Layout\s*\(\s*Sq\.?\s*Mts\.?\s*\)",
    "land_sqm": r"Land\s+Area\s+for\s+Project\s+Applied\s+for\s+this\s+Registration\s*\(\s*Sq\.?\s*Mts\.?\s*\)",
    "permissible_sqm": r"Permissible\s+Built[\s-]*up\s+Area",
    "sanctioned_sqm": r"Sanctioned\s+Built[\s-]*up\s+Area\s+of\s+the\s+Project\s+applied\s+for\s+Registration",
    "open_space_sqm": r"Aggregate\s+area\s*\(\s*in\s+sq\.?\s*mts\.?\s*\)\s*of\s+recreational\s+open\s+space\s+as\s+per\s+Layout\s*/\s*DP\s+Remarks",
}
REGNO = re.compile(r"Registration\s+Number\s*:?\s*([A-Z]{1,3}\d{8,14})")
AUTHORITY = re.compile(r"Full\s+Name\s+of\s+(?:the\s+)?Planning\s+Authority[ \t]*:?[ \t]*(?:\r?\n[ \t]*\r?\n?[ \t]*)?([^\r\n]{3,120})", re.I)
VILLAGE = re.compile(r"\bVillage\b[ \t]*:?[ \t]*(?:\r?\n[ \t]*)?([^\r\n]{2,100})", re.I)
# the authority when the page has no "Full Name of the Planning Authority" line: the value printed under "Planning Authority" itself
AUTHORITY_VALUE = re.compile(r"^[ \t]*Planning\s+Authority[ \t]*:?[ \t]*\n+[ \t]*([^\n]{3,120})", re.I | re.M)
VILLAGE_NAME = re.compile(r"^[A-Za-z][A-Za-z .\-]{1,38}$")   # a village is a name: plot text has numbers, commas and "Gat No"
BOUNDARY = re.compile(r"Boundaries\s+(East|West|South|North)\s*:?\s*\n?\s*([^\n]*)", re.I)
ROAD = re.compile(r"\broad\b|\brd\.?\b", re.I)
ROAD_WIDTH = re.compile(r"(\d+(?:\.\d+)?)\s*[- ]*\s*(m(?:eters?|etres?)?|metres?|mts?|mtrs?|mt|feet|foot|ft)\b", re.I)
SECTION_BUILDINGS = re.compile(r"\bBuilding\s+Details\b\s*(.*?)(?=\bSummary\s+of\s+Apartments(?:/Units?)?\b|\Z)", re.S | re.I)
# a building row without tabs: "1 Tower A NA 43 38 298 43" (index, name, wing, floors, lived-in floors, homes, CC floors)
ROW_SPACED = re.compile(r"^\d+\s+(.+?)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$")


class SheetError(ValueError):
    """The text cannot be saved as this registration's sheet; the message says why, for the person at the browser."""


def _num(s: str) -> Optional[float]:
    try:
        v = float(s.replace(",", ""))
    except ValueError:
        return None
    return v if v >= 0 else None


def _label_value(text: str, label: str) -> Optional[float]:
    m = re.search(label + r"[ \t]*:?[ \t]*\n?[ \t]*" + _NUM + r"(?![\d/])", text, re.I)
    return _num(m.group(1)) if m else None


def _roads(text: str) -> List[dict]:
    out = []
    for side, line in BOUNDARY.findall(text):
        if not ROAD.search(line):
            continue
        matches = list(ROAD_WIDTH.finditer(line))
        width = None
        if matches:
            match = matches[-1]
            width = float(match.group(1))
            if match.group(2).lower() in {"ft", "foot", "feet"}:
                width *= 0.3048
            if not MIN_ROAD_M <= width <= MAX_ROAD_M:
                width = None
            elif width is not None:
                width = round(width, 2)
        out.append({"side": side.title(), "width_m": width})
    return out


def _buildings(text: str) -> Optional[dict]:
    """Towers, sanctioned homes and the most lived-in floors, from the Building Details table (tabs kept or not)."""
    m = SECTION_BUILDINGS.search(text)
    if not m:
        return None
    rows, total = [], None
    for line in m.group(1).splitlines():
        line = line.rstrip()
        if not line.strip():
            continue
        if line.lstrip().lower().startswith("total"):
            nums = [int(x) for x in re.findall(r"\d+", line)]
            total = nums[-1] if nums else None
            continue
        if not line[:1].isdigit():
            continue
        if "\t" in line:
            cells = [c.strip() for c in line.split("\t")]
            if len(cells) >= 6 and all(c.isdigit() for c in cells[3:6]):
                rows.append((int(cells[4]), int(cells[5])))
            continue
        r = ROW_SPACED.match(line.strip())
        if r:
            rows.append((int(r.group(4)), int(r.group(5))))
    if not rows:
        return None
    homes = sum(h for _, h in rows)
    return {"towers": len(rows), "homes": total if total and abs(total - homes) <= 1 else homes,
            "floors_max": max(f for f, _ in rows)}


def parse(text: str, regno: str, units_total: Optional[int] = None) -> dict:
    """The sheet's fields from a MahaRERA page's text. Raises SheetError when the text is not this registration's page after the
    captcha. A figure that fails its check is left out and the reason kept in `problems`."""
    text = (text or "")[:MAX_TEXT].replace("\r\n", "\n").replace("\xa0", " ")
    want = (regno or "").strip().upper()
    found = REGNO.search(text)
    if not found:
        raise SheetError("No registration number on the page: open the project's MahaRERA page and pass the captcha first")
    if found.group(1).upper() != want:
        raise SheetError(f"This page is {found.group(1)}, not {want}")
    fields: dict = {k: _label_value(text, label) for k, label in LABELS.items()}
    for key in ("permissible_sqm", "sanctioned_sqm"):
        if not fields[key]:
            fields[key] = None
    problems: List[str] = []
    land, layout, open_space = fields.get("land_sqm"), fields.get("layout_sqm"), fields.get("open_space_sqm")
    if not land:
        raise SheetError("The land figures are not on the page: the captcha may not have been passed, or the page had not loaded")
    if layout and land > layout * 1.01:
        problems.append(f"land {land:g} m2 is more than the layout's {layout:g} m2")
        fields["layout_sqm"] = None
    open_phase = open_space
    if open_space is not None and layout and layout > land:
        open_phase = round(open_space * land / layout, 2)
    if open_phase is not None and open_phase >= land:
        problems.append(f"open space {open_phase:g} m2 is not smaller than the land {land:g} m2")
        open_phase = None
    fields["open_space_phase_sqm"] = open_phase
    fields["authority"] = _authority(text)
    fields["village"] = _village(text)
    fields["roads"] = _roads(text)
    b = _buildings(text)
    if b and units_total and abs(b["homes"] - units_total) > HOMES_TOLERANCE * units_total:
        problems.append(f"the page's {b['homes']} homes differ from the register's {units_total}")
        b = None
    fields["buildings"] = b
    fields.update(sheetchecks.read_extras(text))
    fields["lat"], fields["lon"], point_flag = sheetchecks.map_point(fields["lat"], fields["lon"])
    flags, more = sheetchecks.flags_for(fields, regno, (b or {}).get("homes") or units_total)
    fields["flags"] = ([point_flag] if point_flag else []) + flags
    fields["problems"] = problems + more
    fields.update(sheetchecks.read_litigation(text))
    fields["encumbrance"] = sheetchecks.read_encumbrance(text)
    return fields


def _authority(text: str) -> Optional[str]:
    """The planning authority's name: its "Full Name" line, else the value under "Planning Authority" (unless that says Others, which
    only points at the Full Name line). PMRDA pages were saved with none."""
    a = AUTHORITY.search(text)
    if a:
        return " ".join(a.group(1).split())
    for m in AUTHORITY_VALUE.finditer(text):
        value = " ".join(m.group(1).split())
        if value.lower() not in {"others", "other", "select"} and not value.lower().startswith("full name"):
            return value
    return None


def _village(text: str) -> Optional[str]:
    """The village from the first "Village" label whose value is a name. A plot description that mentions a village (Geras Avive
    Phase I) came out as the village before, and the register then kept it as the project's village."""
    for m in VILLAGE.finditer(text):
        value = m.group(1).strip()
        if VILLAGE_NAME.match(value):
            return value
    return None


def _kept_text(text: str) -> str:
    """Keep the page for parser regression work, with complainants' personal names removed."""
    text = (text or "")[:MAX_TEXT].replace("\r\n", "\n")
    return re.sub(r"Complaint\s+Details\b.*?(?=Appeal\s+Details\b|\Z)",
                  "Complaint Details\n[complaint details redacted]\n", text, flags=re.S | re.I)


async def save(db, regno: str, text: str, by: str, now: datetime) -> dict:
    """Read the page text and keep the sheet (one per registration). Raises SheetError (the text is not this page) and KeyError
    (no such registration in the register)."""
    regno = (regno or "").strip().upper()
    doc = await db.get_collection(PROJECTS).find_one({"_id": regno})
    if doc is None:
        raise KeyError(regno)
    fields = parse(text, regno, doc.get("units_total"))
    await _check_duplicate(db, doc, regno, fields)
    mid = register.maharera_id(doc.get("source_url", ""))
    old = await db.get_collection(SHEETS).find_one({"_id": regno})
    sheet = {"_id": regno, **fields, "text": _kept_text(text), "maharera_id": mid, "url": doc.get("source_url"), "captured_at": now, "captured_by": by,
             "first_captured_at": (old or {}).get("first_captured_at") or now,
             "certificate_at": doc.get("maharera_certificate_at")}
    await db.get_collection(SHEETS).replace_one({"_id": regno}, sheet, upsert=True)
    changes = sheetchanges.diff(old, sheet)
    if changes:   # a re-read that found something new: kept for the owner's list (a first reading is not a change)
        await db.get_collection(CHANGES).insert_one({"regno": regno, "at": now, "by": by, "changes": changes,
                                                     "big": any(c["big"] for c in changes), "say": [sheetchanges.say(c) for c in changes]})
    if fields.get("village"):
        await Store(db).set_project(regno, village=fields["village"])
    if landview.shown(old) != landview.shown(sheet):
        # what the page shows changed (or the first sheet): its date moves, so the page is remade and sent (pages.page_updated)
        await Store(db).set_project(regno, land_sheet_at=now)
    landview.forget()   # the page shows the sheet at once, not after the minute the sheets are kept
    log.info("maharera sheet %s saved by %s (%d problems)", regno, by, len(fields["problems"]))
    return {**{k: v for k, v in sheet.items() if k not in {"_id", "text"}}, "regno": regno, "figures": figures(sheet)}


async def _siblings(db, doc: dict) -> Dict[str, dict]:
    """{registration number: sheet} of the other registrations of this record's project (its cluster), as saved."""
    cid = doc.get("cluster_id")
    if not cid:
        return {}
    ids = [d["_id"] async for d in db.get_collection(PROJECTS).find({"cluster_id": cid}, {"_id": 1}) if d["_id"] != doc["_id"]]
    return await sheets_for(db, ids)


def _flag_duplicate(fields: dict, regno: str, siblings: Dict[str, dict]) -> None:
    other = sheetchecks.duplicate_of(regno, fields, siblings)
    if other and "same_land_as" not in fields["flags"]:
        fields["flags"] = fields["flags"] + ["same_land_as"]
        fields["same_land_as"] = other
        fields["problems"] = fields["problems"] + [f"{other} of the same project filed exactly these land figures: one of the two is wrong"]


async def _check_duplicate(db, doc: dict, regno: str, fields: dict) -> None:
    _flag_duplicate(fields, regno, await _siblings(db, doc))


REPARSE_KEYS = ("village", "authority", "status", "project_type", "lat", "lon", "flags", "problems", "same_land_as",
                "encumbrance") + landview.SHOWN


async def reparse(db, apply: bool = False, now: Optional[datetime] = None) -> List[dict]:
    """Read every saved sheet's kept page again with today's parser (scripts/maharera_reparse.py): [{regno, changes: {field: [old,
    new]}}] for the sheets whose reading changed. Nothing is written unless `apply`; then a changed sheet keeps its capture time,
    and a change a page shows moves the page's date, as a fresh save does. A sheet whose text no longer parses is listed with
    `error` and left as it was."""
    now = now or datetime.now(timezone.utc)
    sheets = {s["_id"]: s async for s in db.get_collection(SHEETS).find({})}
    out: List[dict] = []
    parsed: Dict[str, dict] = {}
    for regno, old in sorted(sheets.items()):
        doc = await db.get_collection(PROJECTS).find_one({"_id": regno})
        try:
            fields = parse(old.get("text") or "", regno, (doc or {}).get("units_total"))
        except SheetError as e:
            out.append({"regno": regno, "error": str(e)})
            continue
        parsed[regno] = fields
    # a copy is judged against the sheets as they will stand, not as they were saved
    for regno, fields in parsed.items():
        doc = await db.get_collection(PROJECTS).find_one({"_id": regno}) or {}
        cid = doc.get("cluster_id")
        mates = [d["_id"] async for d in db.get_collection(PROJECTS).find({"cluster_id": cid}, {"_id": 1})] if cid else []
        _flag_duplicate(fields, regno, {r: parsed.get(r) or sheets[r] for r in mates if r != regno and r in sheets})
    for regno, fields in parsed.items():
        old = sheets[regno]
        # "No" and "not on the page" differ for these two (a filed No is kept as False), so they are compared as they are
        changes = {k: [old.get(k), fields.get(k)] for k in REPARSE_KEYS
                   if (old.get(k) != fields.get(k) if k in ("litigation", "encumbrance")
                       else (old.get(k) or None) != (fields.get(k) or None))}
        if not changes:
            continue
        out.append({"regno": regno, "changes": changes})
        if apply:
            new = {**old, **{k: fields.get(k) for k in REPARSE_KEYS}}
            await db.get_collection(SHEETS).replace_one({"_id": regno}, new)
            if fields.get("village"):
                await Store(db).set_project(regno, village=fields["village"])
            if landview.shown(old) != landview.shown(new):
                await Store(db).set_project(regno, land_sheet_at=now)
    if apply:
        landview.forget()
    return out


async def stamp_existing(db) -> int:
    """One-off for the sheets saved before `land_sheet_at` existed: their record takes the capture time, so the pages they reach
    are remade once. Returns how many records it set."""
    n = 0
    async for sheet in db.get_collection(SHEETS).find({}):
        doc = await db.get_collection(PROJECTS).find_one({"_id": sheet["_id"]})
        if doc is not None and not doc.get("land_sheet_at") and isinstance(sheet.get("captured_at"), datetime):
            await Store(db).set_project(sheet["_id"], land_sheet_at=sheet["captured_at"])
            n += 1
    landview.forget()
    return n


async def sheets_for(db, regnos: List[str]) -> Dict[str, dict]:
    """{registration number: sheet} for the registrations that have one."""
    if not regnos:
        return {}
    return {d["_id"]: d async for d in db.get_collection(SHEETS).find({"_id": {"$in": list(regnos)}})}


def _wanted(d: dict) -> bool:
    """A registration worth a person's minute: MahaRERA page known, possession filed for AI_FROM or later."""
    return bool(register.maharera_id(d.get("source_url", ""))) and (_day(d.get("completion_now")) or "") >= AI_FROM


REREAD_AFTER = timedelta(days=90)   # a read sheet comes back on the list after 3 months (owner, 2026-12-16)


def _old(sheet: dict, now: datetime) -> bool:
    at = sheet.get("captured_at")
    if not isinstance(at, datetime):
        return False
    return now - (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) >= REREAD_AFTER


def _stale(d: dict, sheet: Optional[dict], now: Optional[datetime] = None) -> bool:
    """No sheet yet, read 3 months ago or more, or MahaRERA has issued a certificate (a correction, an extension) since.
    A sheet saved before the register knew any certificate date has none of its own, so the day it was read stands in: a date
    learnt later but issued on or before that day was already on the page we read."""
    if not sheet:
        return True
    if now is not None and _old(sheet, now):
        return True
    cert, had = d.get("maharera_certificate_at"), sheet.get("certificate_at")
    if not cert:
        return False
    read = sheet.get("captured_at")
    had = had or (read.date().isoformat() if isinstance(read, datetime) else None)
    return not had or str(cert)[:10] > str(had)[:10]


async def preview(db, regno: str) -> dict:
    """One registration's sheet and what its project page says from it: the land block, the roads and "How it compares", as
    pages.project_page sends them, so the person capturing can see the result at once. KeyError: no such registration."""
    regno = (regno or "").strip().upper()
    doc = await db.get_collection(PROJECTS).find_one({"_id": regno}, {"page_slug": 1, "cluster_primary": 1, "name": 1})
    if doc is None:
        raise KeyError(regno)
    sheet = await db.get_collection(SHEETS).find_one({"_id": regno})
    out: dict = {"regno": regno, "name": doc.get("name"), "sheet": None, "page": None, "held": []}
    if sheet:
        out["sheet"] = {**{k: v for k, v in sheet.items() if k not in {"_id", "text"}}, "figures": figures(sheet)}
        out["held"] = list(sheetchecks.impossible(sheet).values())
    primary = await db.get_collection(PROJECTS).find_one({"_id": doc["cluster_primary"]}, {"page_slug": 1}) \
        if doc.get("cluster_primary") else doc
    slug = (primary or {}).get("page_slug")
    view = await page_view(db, slug) if slug else None
    if view:
        out["page"] = {"path": view.get("path"), "maharera_land": view.get("maharera_land"), "roads": view.get("roads"),
                       "court_cases": view.get("court_cases"),
                       "compare_stars": view.get("compare_stars")}
    return out


TARGET = definitions.COMPARE_MIN + 1   # projects read in an area before every one of them has COMPARE_MIN others to compare with
HOW = ("Open each url in the browser. The owner types the captcha, or you complete it only after the owner allows that check "
       "on your captcha card; never by code. Then send the page's text with "
       "maharera_sheet_save {regno, text}, whole and not summarised (court cases are read off the page's own table), and say "
       "what came back.")


def _place(d: dict) -> tuple:
    """(key, name) of the area a project is compared within, as the page's stars do (pages.area_of)."""
    field, name = area_of(d)
    return ((field, d[field]) if field else None), name


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


async def worklist(db, limit: int = 10, place: Optional[str] = None, now: Optional[datetime] = None,
                   skip: Optional[set] = None, cap: int = 50) -> dict:
    """What to read next and why (owner, 2026-12-16: "MCP should be able to tell which projects we should work on next").

    The TOP hot registrations with possession from AI_FROM, a project's registrations together (whole-project land needs every
    one of them, an older phase included). Order: a sheet MahaRERA has re-certified since we read it; then the projects whose read
    gives the most pages their open-space stars per read: an area at TARGET already (the page gets its own stars at once), an area
    short by one (TARGET pages at once), and so on; then the rest by hot score. Each item says why, and `areas` says where each
    area stands. `place` ("kharadi") keeps one area, every hot project there (not only the TOP): a batch of 30 tabs at a time,
    and the next call gives the next ones. A sheet read 3 months ago comes back (REREAD_AFTER). `skip` is a set of registrations
    to leave out (the desk's queue already holds them); `cap` is the most `limit` may ask for (the desk asks for more than a tab batch)."""
    now = now or datetime.now(timezone.utc)
    skip = skip or set()
    want = _norm(place) if place else ""
    fields = {"_id": 1, "regno": 1, "name": 1, "source_url": 1, "hot_score": 1, "completion_now": 1, "cluster_id": 1,
              "cluster_primary": 1, "units_total": 1, "maharera_certificate_at": 1, "pune_place": 1, "pune_place_name": 1,
              "locality": 1, "market_name": 1, "marketed_name_override": 1}
    col = db.get_collection(PROJECTS)
    hot = [d async for d in col.find({"hot_score": {"$gt": 0}}, fields)]
    hot.sort(key=lambda d: -(d.get("hot_score") or 0))
    by_cluster: Dict[str, List[dict]] = {}
    clusters = [d["cluster_id"] for d in hot if d.get("cluster_id")]
    if clusters:
        async for d in col.find({"cluster_id": {"$in": clusters}}, fields):
            by_cluster.setdefault(d["cluster_id"], []).append(d)
    # projects (a cluster, or one registration), hottest first, while the list has room
    units: List[dict] = []
    seen, count = set(), 0
    for d in hot:
        key = d.get("cluster_id") or d["_id"]
        if key in seen:
            continue
        seen.add(key)
        regs = sorted(by_cluster.get(d["cluster_id"], [d]) if d.get("cluster_id") else [d], key=lambda x: x["_id"])
        regs = [r for r in regs if register.maharera_id(r.get("source_url", ""))]
        if not regs or not any(_wanted(r) for r in regs):
            continue
        primary = next((r for r in regs if not r.get("cluster_primary")), regs[0])
        if want:
            pk, pn = _place(primary)
            names_of = {_norm(pn or ""), _norm(pk[1] if pk else "")}
            exact = want in names_of
            if not exact and not any(want in n for n in names_of if n):
                continue
        else:
            exact = True
        units.append({"key": key, "regs": regs, "hot": d.get("hot_score") or 0, "primary": primary, "exact": exact})
        count += len(regs)
        if count >= TOP and not want:
            break
    if want and any(u["exact"] for u in units):   # "kharadi" is Kharadi, not Upper Kharadi too, when Kharadi exists
        units = [u for u in units if u["exact"]]
    # every sheet we hold, and which areas' projects are fully read (a project counts when all its registrations are)
    held = {d["_id"]: d async for d in db.get_collection(SHEETS).find({}, {"_id": 1, "certificate_at": 1, "captured_at": 1})}
    read_by_area: Dict[tuple, set] = {}
    names: Dict[tuple, str] = {}
    if held:
        recs = [d async for d in col.find({"_id": {"$in": list(held)}}, fields)]
        groups: Dict[str, List[dict]] = {}
        for r in recs:
            groups.setdefault(r.get("cluster_id") or r["_id"], []).append(r)
        for key, rs in groups.items():
            members = by_cluster.get(key) or rs
            if all(m["_id"] in held for m in members if register.maharera_id(m.get("source_url", ""))):
                place, name = _place(next((m for m in members if not m.get("cluster_primary")), members[0]))
                if place:
                    read_by_area.setdefault(place, set()).add(key)
                    names[place] = name
    open_by_area: Dict[tuple, int] = {}
    for u in units:
        u["place"], u["place_name"] = _place(u["primary"])
        if u["place"]:
            names.setdefault(u["place"], u["place_name"])
        u["due"] = [r for r in u["regs"] if r["_id"] not in skip and _stale(r, held.get(r["_id"]), now)]
        if u["due"] and u["place"] and u["key"] not in read_by_area.get(u["place"], set()):
            open_by_area[u["place"]] = open_by_area.get(u["place"], 0) + 1

    def worth(u: dict) -> tuple:
        again = all(r["_id"] in held for r in u["due"])     # only re-certified sheets left to read
        have = len(read_by_area.get(u["place"], ())) if u["place"] else 0
        need = max(0, TARGET - have)
        reachable = u["place"] and have + open_by_area.get(u["place"], 0) >= TARGET
        gain = 1.0 if need == 0 else (TARGET / need if reachable else 0.0)
        # stars come per project, a captcha per registration: an area still short of TARGET takes one-sheet projects first
        cost = len(u["due"]) if need else 0
        return (0 if again else 1, -gain, cost, -u["hot"])

    def why(u: dict) -> str:
        if all(r["_id"] in held for r in u["due"]):
            r = u["due"][0]
            if _old(held[r["_id"]], now):
                return f"Read on {_day(held[r['_id']].get('captured_at'))}, 3 months ago or more: read it again to keep it current."
            return (f"MahaRERA issued a new certificate on {_day(r.get('maharera_certificate_at'))}, after our sheet: read it again "
                    "so the page keeps MahaRERA's current figures.")
        place, name = u["place"], u["place_name"] or "its area"
        have = len(read_by_area.get(place, ())) if place else 0
        left = open_by_area.get(place, 0) if place else 0
        parts = f" ({len(u['regs'])} registrations: all must be read for whole-project figures)" if len(u["regs"]) > 1 else ""
        if have >= TARGET:
            return f"{name} has {have} projects read: this page gets its open-space and room stars as soon as it is read{parts}."
        if have + left >= TARGET:
            more = TARGET - have
            return (f"{name}: {have} of {TARGET} projects read; {more} more turn on open-space and room stars for every read "
                    f"{name} page{parts}.")
        return (f"{name}: only {have + left} of our top projects there, short of {TARGET} for stars; read for the page's own land "
                f"and open space (hot score {u['hot']}){parts}.")

    todo = sorted((u for u in units if u["due"]), key=worth)
    limit = max(1, min(int(limit or 10), cap))
    nxt: List[dict] = []
    for u in todo:
        reason = why(u)
        for r in u["due"]:
            nxt.append({"regno": r["_id"], "project": u["primary"].get("marketed_name_override") or u["primary"].get("market_name")
                        or u["primary"].get("name"), "name": r.get("name"), "place": u["place_name"], "hot_score": u["hot"],
                        "url": r.get("source_url"), "again": r["_id"] in held, "why": reason})
        if len(nxt) >= limit:
            break
    total = sum(len(u["regs"]) for u in units)
    remaining = sum(len(u["due"]) for u in units)
    areas = sorted(({"place": names.get(k) or k[1], "projects_read": len(read_by_area.get(k, ())), "target": TARGET,
                     "left_in_list": open_by_area.get(k, 0), "stars_on": len(read_by_area.get(k, ())) >= TARGET}
                    for k in set(read_by_area) | set(open_by_area)),
                   key=lambda a: (a["stars_on"], -(a["projects_read"] + a["left_in_list"] >= TARGET),
                                  TARGET - a["projects_read"]))
    return {"top": total, "done": total - remaining, "remaining": remaining, "next": nxt, "areas": areas, "how": HOW}
