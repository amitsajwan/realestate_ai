"""What a MahaRERA page's own words say about whether its land figures can be compared (docs/plan/maharera-photo-upkeep-2026-12-19.md, 1.1).

Plain functions over a parsed sheet: no database, no clock. `landsheet.parse` reads the figures by their labels; these checks decide,
from what it read, whether a figure is safe to set beside another project's. A check never changes a figure it doubts: it adds a
flag (a short code, kept on the sheet) and a plain sentence to the sheet's problems, and the page leaves that comparison out.

Flags:
  footprint_land   the land is a tower's footprint, not the plot: homes an acre would be absurd (DENSE_HOMES_PER_ACRE), or the
                   built-up area is more times the land than any plot carries (MAX_BUILT_OVER_LAND)
  abeyance         MahaRERA's page says the registration is in abeyance, lapsed, deregistered or revoked
  commercial       shops or offices, not homes (project type, or a PC registration number)
  same_land_as     another registration of the same project filed exactly these land figures: one of the two is a copy
  map_point_zero   MahaRERA's map point is 0,0 (never filled in) and is dropped
  map_point_far    the map point is outside Pune district and is dropped

`impossible` says which of a sheet's figures cannot be true; landview holds those back from the page. The other two readers here
take the page's litigation and encumbrance sections (read_litigation, read_encumbrance).
"""
import re
from typing import Dict, List, Optional, Tuple

SQM_PER_ACRE = 4046.8564224
DENSE_HOMES_PER_ACRE = 400            # a real tower scheme is 100 to 300; above this the "land" is the buildings' footprint
# Pune allows about 4 to 5 floor area on a plot with every premium, and stairs and balconies may double it; ten times is a wrong
# land figure (Silver Altair Tower C filed its 1,044 m2 footprint under 16,859 m2 of building, 2026-12-26)
MAX_BUILT_OVER_LAND = 10.0
MAX_OPEN_SHARE = 0.5                  # recreational open space over half of a plot with buildings on it is a wrong filing
PUNE_LAT, PUNE_LON = (17.85, 19.25), (73.20, 75.20)   # a box round Pune district: wide on purpose, it only catches nonsense
BAD_STATUS = ("abeyance", "lapsed", "deregistered", "revoked")
NOT_COMPARABLE = frozenset({"abeyance", "commercial", "same_land_as"})   # these keep a sheet out of "How it compares"

STATUS = re.compile(r"Project\s+Status\s*:?\s*\n+\s*([A-Za-z][A-Za-z \-]{2,40}?)\s*(?:\n|$)", re.I)
PROJECT_TYPE = re.compile(r"Project\s+Type\s*:?\s*\n+\s*([^\n]{3,80})", re.I)
LATITUDE = re.compile(r"Latitude\s*:?\s*(-?\d{1,3}\.\d+)", re.I)
LONGITUDE = re.compile(r"Longitude\s*:?\s*(-?\d{1,3}\.\d+)", re.I)


def read_extras(text: str) -> dict:
    """The page's status, project type and map point as printed (None for what is not there)."""
    def first(rx: "re.Pattern[str]") -> Optional[str]:
        m = rx.search(text)
        return " ".join(m.group(1).split()) if m else None

    def num(rx: "re.Pattern[str]") -> Optional[float]:
        m = rx.search(text)
        return float(m.group(1)) if m else None

    return {"status": first(STATUS), "project_type": first(PROJECT_TYPE), "lat": num(LATITUDE), "lon": num(LONGITUDE)}


def map_point(lat: Optional[float], lon: Optional[float]) -> Tuple[Optional[float], Optional[float], Optional[str]]:
    """(lat, lon, flag): the point, or (None, None, the flag) when it is 0,0 or outside Pune district. No point at all gives no flag."""
    if lat is None or lon is None:
        return None, None, None
    if abs(lat) < 0.01 and abs(lon) < 0.01:
        return None, None, "map_point_zero"
    if not (PUNE_LAT[0] <= lat <= PUNE_LAT[1] and PUNE_LON[0] <= lon <= PUNE_LON[1]):
        return None, None, "map_point_far"
    return lat, lon, None


def flags_for(fields: dict, regno: str, homes: Optional[int]) -> Tuple[List[str], List[str]]:
    """(flags, problems) for one parsed sheet. `homes` is the page's own count, else the register's; None when neither is known."""
    flags: List[str] = []
    problems: List[str] = []
    land = fields.get("land_sqm")
    if land and homes and homes / (land / SQM_PER_ACRE) > DENSE_HOMES_PER_ACRE:
        flags.append("footprint_land")
        problems.append(f"{homes} homes on {land:g} m2 is {round(homes / (land / SQM_PER_ACRE))} homes an acre: "
                        f"the land looks like the towers' footprint, so no density is shown")
    built = fields.get("sanctioned_sqm")
    if land and built and built / land > MAX_BUILT_OVER_LAND and "footprint_land" not in flags:
        flags.append("footprint_land")
        problems.append(_built_reason(built, land))
    status = (fields.get("status") or "").lower()
    if any(word in status for word in BAD_STATUS):
        flags.append("abeyance")
        problems.append(f"MahaRERA shows this registration as {fields.get('status')}")
    kind = (fields.get("project_type") or "").lower()
    if regno[:2].upper() == "PC" or ("commercial" in kind and "residential" not in kind):
        flags.append("commercial")
        problems.append("a commercial registration: no homes figures are shown for it")
    return flags, problems


def _built_reason(built: float, land: float) -> str:
    return (f"built-up {built:g} m2 is {built / land:.1f} times the land {land:g} m2, more than a plot can carry: "
            f"the land figure is held back")


def impossible(sheet: dict) -> Dict[str, str]:
    """{"land": why, "open_space": why} for the figures of one sheet that cannot be true; empty when none. Worked out from the
    figures at read time, so a sheet saved before a check existed is held by it too. No figure is ever put in its place."""
    out: Dict[str, str] = {}
    land, built = sheet.get("land_sqm"), sheet.get("sanctioned_sqm")
    if not land:
        return out
    if "footprint_land" in (sheet.get("flags") or []):
        out["land"] = f"land {land:g} m2 looks like the towers' footprint, not the plot: the land figure is held back"
    elif built and built / land > MAX_BUILT_OVER_LAND:
        out["land"] = _built_reason(built, land)
    open_space = sheet.get("open_space_phase_sqm")
    if open_space and open_space > MAX_OPEN_SHARE * land:
        out["open_space"] = f"open space {open_space:g} m2 is more than half of the land {land:g} m2: held back"
    return out


# -- litigation and encumbrance -------------------------------------------------------------------------------------------------

LITIGATION = re.compile(r"Is\s+there\s+any\s+litigation\s+against\s+this\s+proposed\s+project\s*[:?]*\s*(Yes|No)\b", re.I)
ENCUMBRANCE = re.compile(r"Do\s+you\s+have\s+Financial\s+Encumber[ae]nce\s*[:?]*\s*(Yes|No)\b", re.I)
LITIGATION_END = re.compile(r"Building\s+Details|Financial\s+Encumber|Summary\s+of\s+Apartments|Complaint\s+Details|"
                            r"Proforma\s+Allotment|Other\s+Legal\s+Documents", re.I)
_YEAR = re.compile(r"(?:19|20)\d\d")
_ROW_START = re.compile(r"^\s*(\d{1,3})[\t ]")
# a row of the page's table copied with spaces for tabs: it ends in the page's own "Download Document" or "View"
_SPACED_ROW = re.compile(r"^\s*\d{1,3}\s+(.*?)\s+(\S+)\s+((?:19|20)\d\d)(?:\s+(Ongoing|Pending|Closed|Disposed(?:\s+Off)?))?\s+"
                         r"(?:Download(?:\s+Document)?|View)\s*$", re.I)


def _case_status(text: str) -> Optional[str]:
    word = (text or "").strip().lower()
    if word.startswith(("ongoing", "pending")):
        return "ongoing"
    if word.startswith(("closed", "disposed")):
        return "closed"
    return None


def _case_row(line: str) -> Optional[dict]:
    """One row of the litigation table: court, case number, year and status. None when the line is not a whole row."""
    if "\t" in line:
        cells = [c.strip() for c in line.split("\t")]
        for i in range(len(cells) - 1, 1, -1):
            if _YEAR.fullmatch(cells[i]):
                return {"court": cells[1], "number": cells[i - 1], "year": int(cells[i]),
                        "status": _case_status(cells[i + 1] if i + 1 < len(cells) else "")}
        return None
    m = _SPACED_ROW.match(line)
    return {"court": " ".join(m.group(1).split()), "number": m.group(2), "year": int(m.group(3)),
            "status": _case_status(m.group(4))} if m else None


def read_litigation(text: str) -> dict:
    """{"litigation": True/False/None, "cases": [...] or None}. None for litigation: the text does not hold the page's answer,
    so nothing may be said either way. `cases` is read only off the page's own table, copied whole: every numbered row, in order.
    A reader's summary of the cases ("Yes (341/2016 ongoing)") gives litigation True and cases None, so no count is said from
    it. The table has no parties' names, and none is kept."""
    text = text or ""
    m = LITIGATION.search(text)
    if not m:
        return {"litigation": None, "cases": None}
    if m.group(1).lower() == "no":
        return {"litigation": False, "cases": []}
    rest = text[m.end():m.end() + 20_000]
    end = LITIGATION_END.search(rest)
    cases: List[dict] = []
    for line in rest[:end.start() if end else None].splitlines():
        start = _ROW_START.match(line)
        if not start:
            continue
        row = _case_row(line.rstrip())
        if row is None or int(start.group(1)) != len(cases) + 1:   # a row not read, or one missing: the count is not known
            return {"litigation": True, "cases": None}
        cases.append(row)
    return {"litigation": True, "cases": cases or None}


def read_encumbrance(text: str) -> Optional[bool]:
    """MahaRERA's "Do you have Financial Encumberance" answer; None when the text does not hold it."""
    m = ENCUMBRANCE.search(text or "")
    return m.group(1).lower() == "yes" if m else None


def duplicate_of(regno: str, fields: dict, siblings: Dict[str, dict]) -> Optional[str]:
    """The other registration of the same project that filed exactly these land figures (land, layout, built-up and open space),
    or None. A real second phase has its own land; an identical set means one of the two was copied or read from the wrong page."""
    mine = tuple(fields.get(k) for k in ("land_sqm", "layout_sqm", "sanctioned_sqm", "open_space_sqm"))
    if not mine[0]:
        return None
    for other, sheet in sorted(siblings.items()):
        if other != regno and tuple(sheet.get(k) for k in ("land_sqm", "layout_sqm", "sanctioned_sqm", "open_space_sqm")) == mine:
            return other
    return None
