"""What each picture of a project is, and the section of the page it belongs to (docs/plan/project-pages.md, "Floor plans").

One table, `project_photos`, holds every owner-managed picture, and its `kind` says which section shows it (owner, 2026-12-24: "we
should have floor plan section"):
  real, render             photos: the hero, the gallery, a list card, a shared link's picture
  floor_plan               the Floor plans section, one card a home type
  master_plan, site_plan   the same section's last cards: the whole site, not a home
A plan is never the main picture. This file is only rules over a row or a caption: no database, no network, no clock.
"""
import re
from typing import Optional

FLOOR_PLAN = "floor_plan"
SITE_KINDS = ("master_plan", "site_plan")
PHOTO_KINDS = ("render", "real")
KINDS = (*PHOTO_KINDS, FLOOR_PLAN, *SITE_KINDS)
PLAN_TYPES = ("unit", "typical_floor")
# how many a project may hold in each section, hidden ones included since they can come back
CAPS = {"photos": 20, "floor_plans": 16, "site_plans": 4}
MAX_ROWS = sum(CAPS.values())
SAID = {"photos": "photo", "floor_plans": "floor plan", "site_plans": "master or site plan"}
SQFT = (50, 20000)
NAMES = {FLOOR_PLAN: "Floor plan", "master_plan": "Master plan", "site_plan": "Site plan"}

# The night photo run of 2026-12-25 uploaded plans as render or real, captioned "Floor plan: ...", before the kind existed: such a
# row is a floor plan on the page from the moment this is deployed, whether or not the migration has run.
OPENS = re.compile(r"^\s*floor[\s-]*plan\s*[:\-–]\s*", re.I)
TYPICAL_LINE = "Typical floor plan"
_SITE = re.compile(r"\b(master|site)[\s-]*(?:plan|layout)s?\b", re.I)
_TYPICAL = re.compile(r"\btypical\b", re.I)
_FLOOR = re.compile(r"\b(?:floor|unit|flat|apartment)[\s-]*(?:plan|layout)s?\b|\btypical\s+floor\b|\blayouts?\b", re.I)
_BHK = re.compile(r"\b(\d(?:\.5)?)\s*(?:bhk|bed(?:room)?s?)\b", re.I)
_STUDIO = re.compile(r"\bstudio\b", re.I)
_UNIT = re.compile(r"\b\d(?:\.5)?\s*BHK(?:\s*(?:\+|with|and)\s*(?:study|servant|store|terrace)(?:\s+room)?)?", re.I)
_TOWER = re.compile(r"\b((?i:tower|wing|building|block))s?[\s-]+((?:[A-Z]{1,2}\d{0,2}|\d{1,2}[A-Z]?)\b(?:\s*(?:,|&|and)\s*(?:[A-Z]|\d{1,2})\b)*)")
_AREA = re.compile(r"\b(\d{1,2},?\d{3}|\d{3})(?:\.\d+)?\s*(?:sq\.?\s*f(?:ee|oo)?t\.?|sqft|sft)", re.I)


def kind_of(row: dict) -> str:
    """The kind a row is shown as. The caption rule is only for what was uploaded through the tool: a picture the builder-site
    reader filed as a photo stays one until the owner relabels it, because the reader's own words were wrong before."""
    kind = str(row.get("kind") or "")
    if kind in (FLOOR_PLAN, *SITE_KINDS):
        return kind
    if row.get("managed") is not False and OPENS.match(str(row.get("caption") or "")):
        return FLOOR_PLAN
    return kind


def section(kind: str) -> str:
    return "floor_plans" if kind == FLOOR_PLAN else "site_plans" if kind in SITE_KINDS else "photos"


def section_of(row: dict) -> str:
    return section(kind_of(row))


def is_photo(row: dict) -> bool:
    """May be the hero, in the gallery, on a card or a shared link's picture."""
    return section_of(row) == "photos"


def bhk_of(text: Optional[str]) -> Optional[float]:
    """"2 BHK with study" -> 2, "Studio" -> 0, None when no home type is named. The page's chips group plans by it."""
    m = _BHK.search(text or "")
    if m:
        n = float(m.group(1))
        return int(n) if n == int(n) else n
    return 0 if _STUDIO.search(text or "") else None


def several_types(caption: Optional[str]) -> bool:
    """A typical floor that holds more than one home type ("two 3 BHK and two 2 BHK homes"): it is a plan of none of them alone."""
    return bool(_TYPICAL.search(caption or "")) and len(set(_BHK.findall(caption or ""))) > 1


def _said_in(fact: str, text: str) -> bool:
    """Whether the owner's words already say a fact. A size matches with its decimals ("708.26 sq ft" says 708 sq ft)."""
    size = re.fullmatch(r"([\d,]+) sq ft", fact)
    if size:
        return any(m.group(1).replace(",", "") == size.group(1).replace(",", "") for m in _AREA.finditer(text))
    if fact == TYPICAL_LINE:
        return bool(_TYPICAL.search(text))
    return bool(re.search(rf"(?<!\w){re.escape(fact)}(?!\w)", text, re.I))


def read_caption(caption: Optional[str]) -> dict:
    """What a caption says a picture is: {kind, plan_type, unit_type, tower, size_sqft}, or {} when it names no plan. Only what is
    written: "Floor plan: 2 BHK, Tower A" -> floor_plan, unit, "2 BHK", "Tower A"."""
    text = " ".join(str(caption or "").split())
    site = _SITE.search(text)
    if site and not OPENS.match(text):
        return {"kind": f"{site.group(1).lower()}_plan"}
    if not (_FLOOR.search(text) or OPENS.match(text)):
        return {}
    unit, tower, area = _UNIT.search(text), _TOWER.search(text), _AREA.search(text)
    said = None if several_types(text) else unit.group(0) if unit else "Studio" if _STUDIO.search(text) else None
    out = {"kind": FLOOR_PLAN, "plan_type": "typical_floor" if _TYPICAL.search(text) else "unit" if said else None,
           "unit_type": re.sub(r"\s*bhk", " BHK", said, flags=re.I) if said else None,
           "tower": f"{tower.group(1).title()} {tower.group(2)}" if tower else None,
           "size_sqft": int(area.group(1).replace(",", "")) if area else None}
    if out["size_sqft"] and not SQFT[0] <= out["size_sqft"] <= SQFT[1]:
        out["size_sqft"] = None
    return out


def label(row: dict) -> str:
    """The line under a plan, each fact once: "2 BHK, 680 sq ft, Tower A". The owner's own words lead when they already say some of
    it, with what they leave out after them; words that say none of it follow the facts. The size is said as the plan prints it,
    never called carpet by us: a plan's figure can be built-up (a MahaRERA carpet area comes with the unit types)."""
    own = OPENS.sub("", str(row.get("caption") or "")).strip()
    facts = [x for x in (row.get("unit_type"), f"{row['size_sqft']:,} sq ft" if row.get("size_sqft") else None, row.get("tower")) if x]
    if not row.get("unit_type") and row.get("plan_type") == "typical_floor":
        facts.insert(0, TYPICAL_LINE)
    if own.lower() in ("", "floor plan", "master plan", "site plan"):
        return ", ".join(facts) or NAMES.get(kind_of(row), "Floor plan")
    left = own.lower()
    for f in facts:
        left = left.replace(f.lower(), "")
    if not re.search(r"[a-z0-9]", left):   # only the facts again ("3 BHK Tower B")
        return ", ".join(facts) or own
    missing = [f for f in facts if not _said_in(f, own)]
    if len(missing) == len(facts):
        return ": ".join(x for x in (", ".join(facts), own) if x)
    return ", ".join([own[:1].upper() + own[1:], *missing])


def alt(row: dict) -> str:
    """The picture's alt text, only from fields we hold: "2 BHK floor plan, 680 sq ft, Tower A". The page puts the project first."""
    kind = kind_of(row)
    if kind in SITE_KINDS:
        return NAMES[kind]
    what = f"{row['unit_type']} floor plan" if row.get("unit_type") else TYPICAL_LINE if row.get("plan_type") == "typical_floor" else "Floor plan"
    return ", ".join(x for x in (what, f"{row['size_sqft']:,} sq ft" if row.get("size_sqft") else None, row.get("tower")) if x)
