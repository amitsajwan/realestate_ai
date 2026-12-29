"""One brochure file is understood once, ever (owner, 2026-11-07; docs/plan/brochure-reading.md).

The file's sha256 is the key. Whoever attaches it, on whichever listing, the stored reading is used and no model is called. A
file that could not be read stays "could not read": nothing tries it again by itself, and a better reader does not re-read
anything unless the owner says so. Marketing runs, chat and the page writer never open the PDF.

    sweep     a brochure attached to a listing gets a job in `brochure_jobs` (the dispatch loop asks every 20 s)
              so does a brochure a builder's own project page links (areastats.profile.brochure_links: a `site:<regno>`
              job, downloaded under robots.txt, held to the project's own number like an agent's)
    run_once  the Cloud Run renderer takes one job: pages, Gemini labels, the useful pages read, stored in `brochure_reads`
    adopt     Brochures.adopt turns the reading into the listing's kit, so the confirm actions, the posts' images and the
              project page's plans work as they always did

The pilot on two real PDFs set the rules here. Gemini reads at low thinking: the default took 74 s a page and cost five times
as much with no better reading. A MahaRERA number read off a whole page was wrong by one character, so it is cropped, read
twice and the reads must agree; a text layer is read by code, never by a model. Only Gemini reads plans: free vision models made
up room sizes. An area table is checked by code (sq m to sq ft). A plan with no printed carpet area or a joined label
("4 BHK, F-08+09") is a picture only, never a home type the project sells. This module is the only writer of both collections.
"""
import asyncio
import hashlib
import io
import logging
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import urlparse

import httpx

from app.modules.areastats import budget, webfacts
from app.platform import gemini, llm

from . import brochure as br
from . import brochure_autocheck as autocheck
from . import brochure_parse as bp
from . import brochure_triage as triage
from . import files

log = logging.getLogger(__name__)

VERSION = 4                 # 2: the server trial's fixes; 3: its second run's; 4: what checking by eye found (2026-12-25). A trial file read by an older reader may be read again
READS, JOBS = "brochure_reads", "brochure_jobs"
ANSWERS = "brochure_answers"   # one model answer per page picture and prompt (asker), so a reread pays only for what changed
LITE_MODELS = (llm.GEMINI_LITE_MODEL,) + tuple(gemini.READ_MODELS)
CAP_INR = 10.0              # owner, 2026-11-07: one brochure stops here
MAX_TRIES = 3
WAIT = timedelta(hours=6)   # no credit or a full day's budget: not a try, it waits
READ_S = 300.0              # pages and thumbnails; the upload's own 30 s is for a request, this is a background job
PAGE_S = 150.0              # one model call: a slower page is skipped, not a crash
THINKING = "low"
NUMBER_SIDE = 3000          # a page's long side when its MahaRERA number is read
TABLE_SIDE = 2600
FACT_SIDE = 1600
FACT_PAGES = 6
NUMBER_PAGES = 3
# builders' brochures run longer than agents' uploads (Livience Aleenta: 56 pages); the ₹10 cap still stops a costly one
MAX_PAGES = 64
SQM_SQFT, SQM_TOLERANCE = 10.7639, 0.015
FACT_KINDS = ("legal", "cover", "amenities", "specs", "text", "master_plan", "location_map")
NO_TRY = re.compile(r"HTTP (401|402|403|429)\b")
NOT_A_NAME = re.compile(r"area statement|floor plan|brochure|disclaimer|\bbhk\b|unit\s+(?:type|plan)|"
                        r"^\W*(?:the\s+)?(?:towers?|residences?|homes|heights|apartments?|phase\s*\w*)\W*$", re.I)
# which page kinds a text rule's finding may come from (server trial, 2026-12-25): a floor plan's room labels are not
# specifications ("Kitchen 3825 x 1050" on Godrej Nurture), its "UNIT TYPE: 2 BHK" is not the project's name, and a render's or
# lifestyle page's headline ("The wonder of a ready, grand CLUBHOUSE" on Majestique Towers, "Style Highlight your" on Arvind
# Elan's highlights page) is not an amenities list
RULE_KINDS = {"amenities": ("amenities", "specs", "master_plan"), "specifications": ("specs", "text"),
              "project_name": ("cover", "legal", "text"), "towers": ("cover", "text", "master_plan", "legal", "specs"),
              "floors": ("cover", "text", "master_plan", "legal", "specs"), "units": ("cover", "text", "master_plan", "legal", "specs")}
COUNT = re.compile(r"\s*\d{1,4}\s*(?:towers?|buildings?|wings?|floors?|storeys?|units|flats|homes|apartments)?\s*", re.I)
AREA_PAGES = 2              # pages that are not plans but print an area statement (Godrej 24's "PRODUCT CONFIGURATION")
CARPET_WORDS = re.compile(r"carpet\s+area|area\s+as\s+per\s+rera|rera\s+carpet", re.I)

Ask = Callable[[List[bytes], str], Awaitable[Any]]

BOX = ("Find every MahaRERA registration number printed on this page. Answer JSON {\"boxes\": [[ymin, xmin, ymax, xmax]]} from "
       "0 to 1000, one box around each number with its label, or {\"boxes\": []} when no number is printed.")
NUMBERS_MAX = 6             # boxes read on one page: Goel Ganga's Platino cover prints three wings' numbers
NUMBER = ("Read every MahaRERA registration number on this picture character by character, exactly as printed. They look like "
          "P52100012345, or two letters then 13 digits like PR1260001234567. JSON {\"numbers\": [each number, top first]}, or "
          "{\"numbers\": []} when none is printed. Never guess.")
HEADINGS = ("Read the headings of this floor plan page. JSON {\"plans\": [{\"title\": that plan's own heading as printed, "
            "\"carpet_area\": its carpet area with the unit as printed or null, \"area_label\": the words printed with that "
            "figure (such as carpet, RERA carpet, total, saleable) or null when none are, \"unit_label\": the flat label such as "
            "F-08 or null}]}. One entry for each plan drawn, never the rows of an area table. A figure that includes a balcony or "
            "terrace is not the carpet area. Never guess; null when it is not printed.")
AREAS = ("Read the area statement table on this page exactly. A row's type is the one printed in that row (a FLAT TYPE column), "
         "not the table's or the page's title, which may name one type over rows of several. For each home type give every area column printed for it, each "
         "with its heading as printed (carpet, RERA carpet, area as per RERA, balcony, terrace, exclusive, total, saleable and so "
         "on). JSON {\"rows\": [{\"units\": as printed, \"type\": as printed, \"columns\": [{\"label\": that column's "
         "heading as printed, \"sqm\": the number or null, \"sqft\": the number or null}]}]}, or {\"rows\": []} when there "
         "is no such table. A range is given as printed, like \"50.65-50.91\". Never guess or convert; null when that unit is "
         "not printed.")
FACTS = ("This is a page of an Indian real-estate project brochure. Read only what is printed. JSON {\"project_name\": null, "
         "\"builder\": null, \"configurations\": [], \"possession\": null, \"amenities\": [], \"specifications\": [], \"address\": "
         "null, \"towers\": null, \"floors\": null, \"units\": null, \"land_area\": null, \"location_claims\": []}. "
         "configurations are the home types this project sells, from a title, plan or area table, never from a specifications "
         "list. amenities are facilities a resident can use, never a headline, a slogan, a level's name or a footnote. "
         "land_area is this project's own land, never a township's or a whole development's. Never guess or work "
         "anything out; null or [] when it is not printed.")


class OverCap(Exception):
    """The brochure reached CAP_INR."""


class NoCredit(Exception):
    """The model refused for money or quota: not the file's fault, so it is not a try."""


class ReadFailed(Exception):
    """This try could not read the file."""


@dataclass
class Cost:
    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0
    reused: int = 0             # answers taken from ANSWERS, at no cost
    inr: float = 0.0
    usd_inr: float = field(default_factory=lambda: budget.load().usd_inr)

    def add(self, usage: Dict[str, Any]) -> None:
        self.calls += 1
        self.tokens_in += int(usage.get("tokens_in") or 0)
        self.tokens_out += int(usage.get("tokens_out") or 0)
        self.inr += budget.cost_inr(str(usage.get("model") or ""), int(usage.get("tokens_in") or 0),
                                    int(usage.get("tokens_out") or 0), self.usd_inr)


def models_for(prompt: str) -> Sequence[str]:
    """The page facts (names, amenities, specifications) are read by the lite model, a third of the price in; the page
    sorting, tables and numbers, which decide what reaches a page, by the full one. Each falls back to the full model."""
    return LITE_MODELS if prompt == FACTS else gemini.READ_MODELS


def answer_key(images: List[bytes], prompt: str) -> str:
    h = hashlib.sha256()
    for part in ("|".join(models_for(prompt)).encode(), prompt.encode(), *images):
        h.update(hashlib.sha256(part).digest())
    return h.hexdigest()


def empty(answer: Any) -> bool:
    """An answer with nothing in it ({"rows": []}, {"number": null}): never kept, so asking again asks the model again."""
    if isinstance(answer, dict):
        return not any(v not in (None, "", [], {}) for v in answer.values())
    return not answer


def asker(cost: Cost, answers: Any = None) -> Ask:
    """One model call for this read, counted. A page that fails gives None; running out of credit stops the read.
    `answers`: the collection of earlier answers by page picture and prompt (ANSWERS). A file read again after a fix asks
    the model only for the pages and prompts that changed (owner, 2026-12-25: "Don't waste money. Get it economical")."""
    async def ask(images: List[bytes], prompt: str) -> Any:
        key = answer_key(images, prompt) if answers is not None else ""
        if key:
            held = await answers.find_one({"_id": key})
            if held is not None:
                cost.reused += 1
                return held.get("answer")
        if cost.inr >= CAP_INR:
            raise OverCap()
        try:
            out, usage = await gemini.read_counted(images, prompt, models=models_for(prompt), timeout=PAGE_S, thinking=THINKING)
        except gemini.GeminiError as e:
            if NO_TRY.search(str(e)):
                raise NoCredit(str(e))
            log.info("brochure read: a page failed (%s)", str(e)[:120])
            return None
        cost.add(usage)
        if key and not empty(out):
            await answers.update_one({"_id": key}, {"$set": {"answer": out, "model": usage.get("model"), "at": datetime.utcnow()}},
                                     upsert=True)
        return out
    return ask


def page_jpeg(pdf: bytes, n: int, long_side: int, box: Optional[Sequence[float]] = None) -> bytes:
    """Page `n` (from 1) as a JPEG, or the part of it inside `box` ([ymin, xmin, ymax, xmax], 0 to 1000) with a margin."""
    import pypdfium2 as pdfium  # heavy optional library, loaded on first use

    with br._pdfium_lock:
        doc = pdfium.PdfDocument(pdf)
        try:
            page = doc[n - 1]
            w, h = page.get_size()
            im = page.render(scale=long_side / max(w, h, 1.0), may_draw_forms=False).to_pil().convert("RGB")
            page.close()
        finally:
            doc.close()
    if box:
        y0, x0, y1, x1 = box
        W, H = im.size
        pad = 25
        im = im.crop((max(0, int((x0 - pad) * W / 1000)), max(0, int((y0 - pad) * H / 1000)),
                      min(W, int((x1 + pad) * W / 1000)), min(H, int((y1 + pad) * H / 1000))))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def _box(v: Any) -> Optional[List[float]]:
    if not isinstance(v, list) or len(v) != 4 or not all(isinstance(x, (int, float)) for x in v):
        return None
    return v if v[0] < v[2] and v[1] < v[3] else None


def _boxes(answer: Any) -> List[List[float]]:
    """Every box the model drew; Gemini names one box "box" or "box_2d", and a list of them "boxes"."""
    if not isinstance(answer, dict):
        return []
    many = answer.get("boxes")
    if isinstance(many, list) and many and isinstance(many[0], dict):   # [{"box_2d": [...]}, ...]
        many = [m.get("box_2d") or m.get("box") for m in many]
    one = answer.get("box") or answer.get("box_2d")
    found = [b for b in (many if isinstance(many, list) else [one]) if _box(b)]
    return found[:NUMBERS_MAX]


def _numbers_read(answer: Any) -> List[str]:
    """The numbers one read of a crop gives: a list now, or the older one-number answer."""
    if not isinstance(answer, dict):
        return []
    said = answer.get("numbers")
    said = said if isinstance(said, list) else [answer.get("number")]
    return [n for n in (bp.rera_no(str(v or "")) for v in said) if n]


async def read_numbers(pdf: bytes, page: int, ask: Ask) -> List[str]:
    """Every MahaRERA number printed on a picture page, first drawn first. Each crop is read twice and a number is kept only
    when both reads give it: one wrong character can put another project's plans on a page, so a near match is no match. The
    first alone was kept: Platino's cover prints its PQR, V (shops) and STUV numbers, and V's would have held the brochure
    (Kharadi trial, 2026-12-25). A crop holds every number in it: Venkatesh Vanaya's plan prints "PHASE 3 : PR1261012601229"
    over "PHASE 2 : PR1261012601206" in one box, each read gave one of the two, and the disagreeing reads dropped both, so its
    own number was never found (area-page run, 2026-12-25)."""
    whole = await asyncio.to_thread(page_jpeg, pdf, page, 1600)
    out: List[str] = []
    for box in _boxes(await ask([whole], BOX)):
        crop = await asyncio.to_thread(page_jpeg, pdf, page, NUMBER_SIDE, box)
        first, second = _numbers_read(await ask([crop], NUMBER)), _numbers_read(await ask([crop], NUMBER))
        out += [n for n in dict.fromkeys(first) if n in second and n not in out]
    return out


async def read_number(pdf: bytes, page: int, ask: Ask) -> str:
    """The first number read_numbers finds, or ""."""
    found = await read_numbers(pdf, page, ask)
    return found[0] if found else ""


CARPET_LABEL = re.compile(r"carpet|rera", re.I)


RANGE = re.compile(r"^\s*(\d[\d,]*(?:\.\d+)?)\s*(?:-|–|to)\s*(\d[\d,]*(?:\.\d+)?)\s*$", re.I)


def _number(v: Any) -> Optional[float]:
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _span(v: Any) -> Tuple[Optional[float], Optional[float]]:
    """(low, high) of a printed figure: one number gives it twice, "50.65-50.91" its two ends (Godrej 24's table prints sq m
    ranges only and gave nothing; Kharadi trial, 2026-12-25)."""
    m = RANGE.match(str(v if v is not None else ""))
    if m:
        lo, hi = sorted((float(m.group(1).replace(",", "")), float(m.group(2).replace(",", ""))))
        return lo, hi
    n = _number(v)
    return n, n


def numbers_of(rules: List[bp.Candidate]) -> List[str]:
    """Every MahaRERA number the text prints, first found first. The first alone was kept: Godrej 24's kit prints Godrej Prana's,
    Greens' and Infinity's numbers in its other-projects pages before its own (Kharadi trial, 2026-12-25), so its own number
    never reached the check."""
    out: List[str] = []
    for c in rules:
        for v in ([c.value] if c.key == "rera_no" else c.value if c.key == "rera_nos" and isinstance(c.value, list) else []):
            n = bp.rera_no(str(v))
            if n and n not in out:
                out.append(n)
    return out


def _label(c: dict) -> str:
    return _once(" ".join(str(c.get("label") or "").split()))[:80]


def _once(text: str) -> str:
    """A heading said twice in a row said once: a group heading over its own column ("AREA AS PER RERA AREA AS PER RERA
    [SQ. MT.]" on Godrej Green Cove's 3 BHK)."""
    words = text.split()
    i = 0
    while i < len(words):
        for size in range((len(words) - i) // 2, 0, -1):
            if [w.lower() for w in words[i:i + size]] == [w.lower() for w in words[i + size:i + 2 * size]]:
                del words[i:i + size]
                break
        else:
            i += 1
    return " ".join(words)


def carpet_column(r: dict) -> Optional[dict]:
    """The one column of a table row that is its carpet area, chosen here and not by the model. A column headed total,
    exclusive, balcony, terrace, built-up or saleable never is ("TOTAL CARPET AREA (A+B+C+D+E)" on Arvind Elan, "TOTAL
    CARPET" on VTP Alpine). A heading that says carpet comes before one that only says RERA: Godrej Ivara prints "Carpet
    Area" 61.96 sq m and "AREA AS PER RERA" 67.81 sq m, the total, for the same home (brochure trial, 2026-12-25). A row of
    one unheaded column is taken as before; never one unheaded column among headed ones."""
    cols = r.get("columns")
    cols = [c for c in cols if isinstance(c, dict)] if isinstance(cols, list) else [r]   # the older one-column answer
    headed = [c for c in cols if _label(c)]
    if not headed:
        return cols[0] if len(cols) == 1 else None
    usable = [c for c in headed if CARPET_LABEL.search(_label(c)) and not bp.NOT_CARPET.search(_label(c))]
    return next((c for c in usable if re.search(r"carpet", _label(c), re.I)), usable[0] if usable else None)


def checked_rows(answer: Any) -> List[dict]:
    """The rows of an area table with their carpet area, its sq m and sq ft agreeing: code checks the model here. Godrej's
    plans print sq ft only for the total (carpet plus the exclusive balcony), and that pair agrees with itself (Kharadi trial,
    2026-12-25), so the column is picked by its heading (carpet_column). A headed carpet column printed in one unit only is
    kept with the other worked out: sq m only on Godrej's, sq ft only on Rohan Harita's ("Usable Carpet Area 733 to 755")."""
    rows = answer.get("rows") if isinstance(answer, dict) else None
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        col = carpet_column(r)
        if col is None:
            continue
        label = _label(col)
        (sqm, sqm_hi), (sqft, sqft_hi) = _span(col.get("sqm")), _span(col.get("sqft"))
        if sqm and sqft is None and label:   # "AREA AS PER RERA [SQ. MT.]" with no sq ft beside it
            sqft, sqft_hi = round(sqm * SQM_SQFT, 1), round(sqm_hi * SQM_SQFT, 1)
        elif sqft and sqm is None and label:
            sqm, sqm_hi = round(sqft / SQM_SQFT, 2), round(sqft_hi / SQM_SQFT, 2)
        if not _agree(sqm, sqft) or not _agree(sqm_hi, sqft_hi):
            continue
        out.append({"units": str(r.get("units") or "")[:200], "type": str(r.get("type") or "")[:40], "sqm": sqm, "sqft": sqft,
                    **({"sqm_max": sqm_hi, "sqft_max": sqft_hi} if sqft_hi != sqft else {}), **({"label": label} if label else {})})
    return out


def _agree(sqm: Optional[float], sqft: Optional[float]) -> bool:
    return sqm is not None and bool(sqft) and sqft > 0 and abs(sqm * SQM_SQFT - sqft) / sqft <= SQM_TOLERANCE


def carpet_facts(rows: List[dict], headings: List[dict], page_of_rows: Dict[str, int], only: str = "") -> List[bp.Candidate]:
    """One carpet area per home type: from the checked table when there is one, else from the plans' own printed headings. A
    plan with no printed area or a joined label says nothing here, nor does a figure too small for its home type. `only`: the
    one home type a brochure sells, for rows that name a type and no BHK ("TYPE B-2" on Arvind Elan, a 2 BHK-only building;
    trial 2026-12-25)."""
    spans: Dict[str, List[float]] = {}
    labels: Dict[str, str] = {}
    for r in rows:
        named = bp.plan_configs(r["type"])
        if len(named) > 1:   # "1 & 2 BHK": the row does not say which
            continue
        config = named[0] if named else only
        sizes = [r["sqft"]] + ([r["sqft_max"]] if r.get("sqft_max") else [])
        if config and not all(bp.plausible(config, x) for x in sizes):
            continue
        spans.setdefault(config, []).extend(sizes)
        if r.get("label"):
            labels.setdefault(config, r["label"])
    out = []
    for config, sizes in spans.items():
        lo, hi = int(round(min(sizes))), int(round(max(sizes)))
        value = f"{lo} sq ft" if lo == hi else f"{lo}-{hi} sq ft"
        said = labels.get(config) or "Area statement"   # the printed heading, so the label is never assumed to be RERA carpet
        out.append(bp.Candidate("carpet_area", value, page_of_rows.get(config, page_of_rows.get("", 1)), f"{said}: {value}", config=config, by="vision"))
    drawn: Dict[str, List[dict]] = {}
    for h in headings:
        plan = heading_area(h)
        if plan and plan["config"] not in spans:
            drawn.setdefault(plan["config"], []).append(plan)
    for config, plans in drawn.items():
        first = plans[0]
        if len(plans) == 1 and not first["metric"]:
            value, quote = first["printed"], f"{first['title']}: {first['printed']}"
        else:
            lo, hi = int(round(min(p["low"] for p in plans))), int(round(max(p["high"] for p in plans)))
            value = f"{lo} sq ft" if lo == hi else f"{lo}-{hi} sq ft"
            printed = ", ".join(dict.fromkeys(p["printed"] for p in plans))
            quote = f"{first['title']}: {value} (printed {printed})"
        out.append(bp.Candidate("carpet_area", value, first["page"], quote, config=config, by="vision"))
    return out


TABLE_TITLE = re.compile(r"statement|table|schedule of", re.I)


def heading_area(h: dict) -> Optional[dict]:
    """What one plan heading says of its carpet area, or None when it cannot be taken: a table's title over its rows ("2 BHK -
    CARPET AREA STATEMENT" gave five 1 BHK flats as 2 BHK), two home types in one title, a figure with no unit, one that
    includes a balcony or terrace, or one nothing calls carpet (Rajmudra Nagari and Godrej Woodsville, 2026-12-25)."""
    title = " ".join(str(h.get("title") or "").split())
    printed = " ".join(str(h.get("carpet_area") or "").split())
    label = " ".join(str(h.get("area_label") or "").split())
    named = bp.plan_configs(title)
    if len(named) != 1 or not printed or joined(h) or TABLE_TITLE.search(title):
        return None
    if bp.NOT_CARPET.search(f"{label} {printed}") or re.search(r"(?i)\btotal\b|balcon|saleable", title):
        return None
    if "area_label" in h and not CARPET_LABEL.search(f"{label} {printed} {title}"):
        return None
    span = bp.area_span(printed)
    if span is None or not (bp.plausible(named[0], span[0]) and bp.plausible(named[0], span[1])):
        return None
    return {"config": named[0], "title": title, "printed": printed, "low": span[0], "high": span[1], "metric": span[2],
            "page": int(h.get("page") or 1)}


def only_config(rules: List[bp.Candidate], headings: List[dict]) -> str:
    """The brochure's one home type, when its text and its plan headings together name exactly one ("2 BHK"), else ""."""
    named = {x for c in rules if c.key == "configurations" and isinstance(c.value, list) for x in c.value}
    named |= {x for h in headings for x in bp.plan_configs(str(h.get("title") or ""))}
    return next(iter(named)) if len(named) == 1 else ""


def joined(heading: dict) -> bool:
    """Two flats drawn as one ("F-08+09"), or a plan with no printed area: shown as a picture, never counted as a home type."""
    return "+" in str(heading.get("unit_label") or "") or not str(heading.get("carpet_area") or "").strip()


def _item(x: Any) -> str:
    """A list item as text: the model sometimes groups them ({"category": "WINDOWS", "details": ["3 Track Sliding Window."]})."""
    if isinstance(x, dict):
        return ": ".join(p for p in (_item(v) for v in x.values()) if p)
    if isinstance(x, list):
        return ", ".join(p for p in (_item(v) for v in x) if p)
    return " ".join(str(x if x is not None else "").split())


def best_of_each(facts: List[bp.Candidate]) -> List[bp.Candidate]:
    """One value for a key that has one answer: the fullest of what the pages say ("KP" on the cover, "Kanifnath Realtors" in the
    small print). An address must read like one ("@NIBM ANNEXE" is a slogan). Carpet areas, one per home type, stay."""
    single: Dict[str, bp.Candidate] = {}
    out: List[bp.Candidate] = []
    for c in facts:
        if c.key == "address" and len(str(c.value).split()) < 3:
            continue
        if c.key == "project_name" and NOT_A_NAME.search(str(c.value)):
            continue
        if c.key in ("project_name", "promoter", "address", "possession", "land_area"):
            held = single.get(c.key)
            if held is None or len(str(c.value)) > len(str(held.value)):
                single[c.key] = c
        else:
            out.append(c)
    return list(single.values()) + out


NO_CONFIGS = ("specs",)      # Venkatesh's specifications name 2 BHK and 4 BHK it does not sell (trial, 2026-12-25)
NO_LAND = ("legal",)        # Green Cove's small print gives the township's 104 acres, not the project's


def trust_rules(rules: List[bp.Candidate], labels: Dict[int, dict], texts: Dict[int, str]) -> List[bp.Candidate]:
    """The text rules' findings, kept only where the page's label says they can be true. A page of another project or the
    developer's portfolio says nothing about this one, except its numbers, which the identity check needs (numbers_of runs
    first); a lifestyle or people page gives only home types, an address and a number. The MahaRERA number shown is the first one printed on this project's own pages: Godrej 24 prints Godrej Prana's
    number on its "our projects" page before its own on the last page (server trial, 2026-12-25)."""
    out: List[bp.Candidate] = []
    for c in rules:
        e = labels.get(c.page)
        if e is None or c.key == "rera_nos":
            out.append(c)
            continue
        if e.get("other_project") or e.get("kind") == "corporate":
            if c.key == "rera_no":
                own = own_number(texts, labels)
                if own:
                    out.append(own)
            continue
        if e.get("kind") in triage.NEVER_READ and c.key not in ("configurations", "rera_no", "address"):
            continue   # a lifestyle page's caption can still say what the project sells ("Arvind Elan offers 2 BHK apartments")
        if c.key in RULE_KINDS and e.get("kind") not in RULE_KINDS[c.key]:
            continue
        out.append(c)
    return out


def own_number(texts: Dict[int, str], labels: Dict[int, dict]) -> Optional[bp.Candidate]:
    """The first MahaRERA number printed on a page that is about this project, or None."""
    for n in sorted(texts):
        e = labels.get(n) or {}
        if e.get("other_project") or e.get("kind") in triage.NEVER_READ + ("corporate",):
            continue
        for m in bp.RERA.finditer(texts[n]):
            if bp.rera_no(m.group(0)):
                return bp.Candidate("rera_no", bp.rera_no(m.group(0)), n, bp._line_of(texts[n], m.start()))
    return None


def needs_headings(table: List[dict], sells: str) -> bool:
    """Whether a plan page's headings must be read too. Its table names each home type and no joined flat on most pages, and
    then a second call per page only doubles the cost (Majestique Towers' 14 plan pages, server trial 2026-12-25). Headings
    are read when the table gave nothing, joins two flats ("F-08+09"), or names its rows by type ("TYPE B-2") in a brochure
    that does not sell one home type only."""
    if not table or any("+" in str(r.get("units") or "") for r in table):
        return True
    return not sells and not any(bp.plan_configs(str(r.get("type") or "")) for r in table)


def area_pages(labels: Dict[int, dict], texts: Dict[int, str], plans: List[int]) -> List[int]:
    """Pages that are not plans but whose text names a carpet area: an area statement or configuration table. Godrej 24
    prints its only carpet areas on such a page, labelled specs, so the plan pages' table read never saw them."""
    out = []
    for n in sorted(texts):
        e = labels.get(n) or {}
        if n in plans or e.get("other_project") or e.get("kind") in ("legal", "people", "corporate", "lifestyle"):
            continue
        if CARPET_WORDS.search(texts[n]) and re.search(r"\b\d(?:\.5)?\s*BHK\b", texts[n], re.I):
            out.append(n)
    return out[:AREA_PAGES]


def vision_lists_first(found: List[bp.Candidate]) -> List[bp.Candidate]:
    """A list the model read from a page replaces the text rules' list of the same page: a two-column page's text layer runs
    the columns together ("Kitchen: Toilet doors – Flush doors laminated with" on Majestique Towers' specifications)."""
    seen = {(c.key, c.page) for c in found if c.by == "vision" and c.key in ("amenities", "specifications")}
    return [c for c in found if not (c.by != "vision" and (c.key, c.page) in seen)]


def page_facts(answer: Any, page: int, kind: str = "") -> List[bp.Candidate]:
    """What one page's answer says, as candidates. A specifications page names no home types and the small print no land
    area: both are about something else (other homes, the township)."""
    if not isinstance(answer, dict):
        return []
    out = []
    for key, field_name in (("project_name", "project_name"), ("promoter", "builder"), ("possession", "possession"),
                            ("address", "address"), ("land_area", "land_area")):
        v = " ".join(str(answer.get(field_name) or "").split())
        if key == "land_area" and kind in NO_LAND:
            continue
        if v:
            out.append(bp.Candidate(key, v[:300], page, v[:200], by="vision"))
    for key in ("towers", "floors", "units"):
        v = answer.get(key)
        if isinstance(v, (int, str)) and not isinstance(v, bool) and COUNT.fullmatch(str(v)):
            out.append(bp.Candidate(key, bp.count_of(v), page, str(v)[:200], by="vision"))   # never a list of building names
    for key in ("configurations", "amenities", "specifications"):
        if key == "configurations" and kind in NO_CONFIGS:
            continue
        items = [t[:bp.ITEM_MAX] for t in (_item(x) for x in answer.get(key) or []) if t]
        if key == "amenities":
            items = bp.amenity_items(items)
        if items:
            out.append(bp.Candidate(key, items[:bp.LIST_MAX], page, ", ".join(items)[:200], by="vision"))
    return out


async def read_file(data: bytes, folder: Path, ask: Ask) -> Dict[str, Any]:
    """Everything one brochure says, with its page pictures in `folder`. Raises ReadFailed when the file gives nothing."""
    read = await asyncio.to_thread(lambda: br.read_pdf(data, folder, max_pages=MAX_PAGES, budget_s=READ_S))
    if read.error:
        raise ReadFailed(read.error)
    jpgs = [str(folder / f"p{n}.jpg") for n in range(1, read.pages + 1)]
    labels: Dict[int, dict] = {}
    for nums in triage.batches(read.pages):
        sheet = await asyncio.to_thread(triage.contact_sheet, [jpgs[n - 1] for n in nums], nums)
        if sheet:
            labels.update(triage.clean(await ask([sheet], f"{triage.SYSTEM} {triage.PROMPT.format(first=nums[0], last=nums[-1])}"), nums))
    if not labels:
        raise ReadFailed("The pages could not be labelled.")
    images = [br._image_doc(n, kind, configs) for n, kind, configs in read.images]
    images, draw = br.merge_triage(images, labels)
    images = br._drawn_only(images, draw, await asyncio.to_thread(br.render_images, data, folder, draw))

    rules = bp.extract(sorted(read.texts.items()))
    numbers = numbers_of(rules)
    rules = trust_rules(rules, labels, read.texts)
    source = "text" if numbers else ""
    number_page = 1
    if not numbers:
        pages = triage.read_order(labels, read.pages)
        order = [n for kinds in (("legal",), ("cover", "text"), ("floor_plan", "master_plan")) for n in pages if labels.get(n, {}).get("kind") in kinds]
        for n in order[:NUMBER_PAGES]:   # a one-sheet brochure prints it on the plan
            found_here = await read_numbers(data, n, ask)
            if found_here:
                numbers, source, number_page = found_here, "vision", n
                break

    rows: List[dict] = []
    headings: List[dict] = []
    table_pages: Dict[str, int] = {}
    page_configs: Dict[int, List[str]] = {}
    page_rows: Dict[int, List[dict]] = {}
    plans = [n for n in sorted(labels) if labels[n]["kind"] == "floor_plan" and not labels[n]["other_project"]]
    sells = only_config(rules, [])
    for n in plans:
        page = await asyncio.to_thread(page_jpeg, data, n, TABLE_SIDE)
        drawn = bool(labels[n].get("cgi"))   # a 3D view of a flat prints no table: its heading names the home
        table = [] if drawn else checked_rows(await ask([page], AREAS))
        if drawn or needs_headings(table, sells):   # the table alone does not say which home each plan is: one more call
            said = await ask([page], HEADINGS)
            for h in (said.get("plans") if isinstance(said, dict) else None) or []:
                if isinstance(h, dict):
                    headings.append({**h, "page": n})
        if not drawn and not table and not [h for h in headings if h["page"] == n]:   # a plan page that gave nothing: asked once more
            table = checked_rows(await ask([page], AREAS))                # (Green Cove's 3 BHK, second server run)
        rows += table
        page_configs[n] = [c for r in table for c in bp.plan_configs(r["type"])]
        page_rows[n] = table
        for r in table:
            table_pages.setdefault(next(iter(bp.plan_configs(r["type"])), ""), n)
    for n in area_pages(labels, read.texts, plans):   # an area statement on a page that is not a plan
        table = checked_rows(await ask([await asyncio.to_thread(page_jpeg, data, n, TABLE_SIDE)], AREAS))
        rows += table
        for r in table:
            table_pages.setdefault(next(iter(bp.plan_configs(r["type"])), ""), n)
    one = only_config(rules, headings)
    n_rows = {n: len(v) for n, v in page_rows.items()}
    for im in images:   # a joined plan keeps its picture, without a home type
        if im.get("kind") == "floor_plan":
            here = [h for h in headings if h.get("page") == im.get("page")]
            configs = [c for h in here if not joined(h) for c in bp.plan_configs(str(h.get("title") or ""))]
            joined_here = any("+" in str(x.get("unit_label") or x.get("units") or "")
                              for x in here + page_rows.get(int(im.get("page") or 0), []))
            if not configs and not joined_here:
                # no heading names a home type (Green Cove's 3 BHK, Majestique's "1ST FLOOR PLAN", Elan's "TYPE- 4"): the
                # page's own area table, or the brochure's one home type when its rows name none
                configs = page_configs.get(int(im.get("page") or 0)) or ([one] if one and n_rows.get(int(im.get("page") or 0)) else [])
            im["configs"] = list(dict.fromkeys(configs))

    found: List[bp.Candidate] = list(rules) + carpet_facts(rows, headings, table_pages, one)
    claims: List[str] = []
    wanted = [n for n in triage.read_order(labels, read.pages) if labels.get(n, {}).get("kind") in FACT_KINDS][:FACT_PAGES]
    for n in wanted:
        answer = await ask([await asyncio.to_thread(page_jpeg, data, n, FACT_SIDE)], FACTS)   # the thumbnails are too small to read
        found += page_facts(answer, n, labels.get(n, {}).get("kind") or "")
        if isinstance(answer, dict):
            claims += [t[:120] for t in (_item(x) for x in answer.get("location_claims") or []) if t]
    if source == "vision":
        found.append(bp.Candidate("rera_no", numbers[0], number_page, f"Read twice: {numbers[0]}", by="vision"))
        if len(numbers) > 1:
            found.append(bp.Candidate("rera_nos", numbers, number_page, f"Read twice: {', '.join(numbers)}", by="vision"))
    facts = best_of_each(bp.merge(vision_lists_first(found), []))
    return {"version": VERSION, "pages": read.pages, "image_only_pages": list(read.image_only), "labels": {str(k): v for k, v in labels.items()},
            "images": images, "numbers": numbers, "number_source": source, "area_rows": rows, "headings": headings,
            "location_claims": list(dict.fromkeys(claims))[:40],
            "facts": [{"key": c.key, "value": c.value, "page": c.page, "quote": c.quote, "label": c.label, "config": c.config, "by": c.by}
                      for c in facts]}


SITE = "site:"              # a job for a brochure a builder's site links, not one an agent attached
TRIAL = "trial:"            # a job the owner's assistant queued to test the reader: read and stored, never adopted
SITE_BROCHURES = 4
MAX_PDF_BYTES = 60_000_000
TRIAL_RESULTS = 10
TRIAL_FACTS = 120


def older(stored: dict) -> bool:
    """A stored reading made by an earlier version of the reader."""
    return int(stored.get("version") or 1) < VERSION


class TrialError(ValueError):
    """A trial read that cannot be queued: the answer says why."""


async def queue_trial(db, regno: str, url: str, now: datetime) -> dict:
    """Queue one PDF for a test read (owner, 2026-12-25: test the reader through the assistant's tools before the wider
    search). It is read like a builder's brochure (robots.txt, the same host after redirects, the day's Gemini budget) and
    stored by its sha256 like any reading, so a later real job of the same file costs nothing, but it never becomes a kit:
    no plan, render or fact reaches a page from a trial."""
    number = bp.rera_no(regno or "")
    if not number:
        raise TrialError("Give the project's MahaRERA registration number.")
    url = (url or "").strip()
    if not url.startswith("https://") or len(url) > 2048 or not urlparse(url).path.lower().endswith(".pdf"):
        raise TrialError("Give the brochure's https address ending in .pdf.")
    jobs = db.get_collection(JOBS)
    jid = f"{TRIAL}{number}:{url}"
    held = await jobs.find_one({"_id": jid})
    if held:
        stored = await db.get_collection(READS).find_one({"_id": held["sha256"]}) if held.get("sha256") else None
        if not (held.get("status") == "done" and stored and stored.get("status") == "done" and older(stored)):
            return {"job_id": jid, "status": held.get("status"), "note": held.get("note") or None, "new": False}
        # read by an older reader: the trial reads it once more, so a fix can be checked on the same file
        await jobs.update_one({"_id": jid}, {"$set": {"status": "queued", "tries": 0, "not_before": now, "note": ""}})
        return {"job_id": jid, "status": "queued", "note": f"Read again by reader version {VERSION}.", "new": True}
    await jobs.insert_one({"_id": jid, "listing_id": f"{TRIAL}{number}", "agent_id": None, "regno": number, "url": url,
                           "trial": True, "file": url.rsplit("/", 1)[-1][:120] or "brochure.pdf", "status": "queued",
                           "tries": 0, "not_before": now, "created_at": now})
    return {"job_id": jid, "status": "queued", "note": None, "new": True}


def trial_summary(regno: str, reading: dict) -> dict:
    """What a stored reading says, page by page, for checking it against the PDF by eye."""
    numbers = list(reading.get("numbers") or [])
    return {"pages": reading.get("pages"), "image_only_pages": reading.get("image_only_pages") or [],
            "labels": reading.get("labels") or {}, "numbers": numbers, "number_source": reading.get("number_source") or "",
            "own_number_printed": bp.rera_no(regno) in numbers,
            "images": [{k: im.get(k) for k in ("page", "kind", "configs", "label", "state", "by")} for im in reading.get("images") or []],
            "area_rows": reading.get("area_rows") or [], "headings": reading.get("headings") or [],
            "facts": [{k: f.get(k) for k in ("key", "value", "page", "quote", "config", "by")}
                      for f in (reading.get("facts") or [])[:TRIAL_FACTS]],
            "location_claims": reading.get("location_claims") or []}


async def trial_results(db, regno: str) -> dict:
    """The project's trial reads, newest first: each job's state and, once read, what the reader took from every page."""
    number = bp.rera_no(regno or "")
    if not number:
        raise TrialError("Give the project's MahaRERA registration number.")
    out = []
    jobs = db.get_collection(JOBS)
    for job in await jobs.find({"listing_id": f"{TRIAL}{number}"}).sort("created_at", -1).limit(TRIAL_RESULTS).to_list(TRIAL_RESULTS):
        row = {"job_id": job["_id"], "url": job.get("url"), "status": job.get("status"), "note": job.get("note") or None,
               "tries": job.get("tries") or 0, "sha256": job.get("sha256")}
        stored = await db.get_collection(READS).find_one({"_id": job["sha256"]}) if job.get("sha256") else None
        if stored:
            row.update(read_status=stored.get("status"), version=stored.get("version"), cost_inr=stored.get("cost_inr"),
                       calls=stored.get("calls"), reused=stored.get("reused") or 0, error=stored.get("error"))
            if stored.get("status") == "done":
                row["reading"] = trial_summary(number, stored.get("reading") or {})
        out.append(row)
    return {"regno": number, "reads": out}


PLAN_SIDE = 2400            # a plan page put on a project page: room sizes stay readable on a phone when zoomed


async def plan_page(db, regno: str, url: str, page: int,
                    download: Optional[Callable[[str], Awaitable[Optional[bytes]]]] = None) -> dict:
    """One page of a trial read, cut from the very file that was read, for the owner's assistant to put on the project page
    as a floor plan (owner, 2026-12-25: "Build the page cutter"). It must be a page the reader labelled a floor plan of this
    project, and the file at the address must still be the one read (its sha256), so the picture is the page that was
    checked by eye. The eye check itself is the assistant's (its verdicts); this only finds and draws the page.
    -> {"image": JPEG bytes, "sha256", "numbers": the numbers the reader found, "label": the page's label}."""
    number = bp.rera_no(regno or "")
    if not number:
        raise TrialError("Give the project's MahaRERA registration number.")
    job = await db.get_collection(JOBS).find_one({"_id": f"{TRIAL}{number}:{(url or '').strip()}"})
    if not job:
        raise TrialError("This PDF has no trial read for this project; queue one with brochure_read first.")
    stored = await db.get_collection(READS).find_one({"_id": job["sha256"]}) if job.get("sha256") else None
    if job.get("status") != "done" or not stored or stored.get("status") != "done":
        raise TrialError("The trial read of this PDF has not finished.")
    reading = stored.get("reading") or {}
    pages = int(reading.get("pages") or 0)
    if not 1 <= page <= pages:
        raise TrialError(f"The PDF has {pages} pages.")
    label = (reading.get("labels") or {}).get(str(page)) or {}
    if label.get("kind") != "floor_plan" or label.get("other_project"):
        raise TrialError(f"Page {page} was not read as a floor plan of this project.")
    data = await (download or download_pdf)(job["url"])
    if data is None:
        raise TrialError("The builder's PDF could not be downloaded again.")
    if hashlib.sha256(data).hexdigest() != job["sha256"]:
        raise TrialError("The PDF at this address has changed since it was read; read it again and check it before using it.")
    image = await asyncio.to_thread(page_jpeg, data, page, PLAN_SIDE)
    return {"image": image, "sha256": job["sha256"], "numbers": list(reading.get("numbers") or []), "label": label}


async def download_pdf(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[bytes]:
    """A builder's brochure, read as the project pages read the builder's site (its robots.txt, our bot's name), or None when it
    is not allowed, not there, too large or not a PDF."""
    if not await webfacts.robots_allow(url, transport):
        return None
    try:
        async with httpx.AsyncClient(timeout=120, follow_redirects=True, transport=transport, headers={"User-Agent": webfacts.UA}) as c:
            async with c.stream("GET", url) as r:
                if r.status_code != 200 or not webfacts.same_owner(url, str(r.url)):
                    return None
                body = b""
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_PDF_BYTES:
                        return None
    except Exception as e:
        log.info("brochure: %s not downloaded (%s)", url, type(e).__name__)
        return None
    return body if body.startswith(b"%PDF") else None


class BrochureReads:
    def __init__(self, db, uploads_dir: Any, kits: Any, now: Callable[[], datetime] = datetime.utcnow,
                 read: Callable[..., Awaitable[Dict[str, Any]]] = read_file,
                 download: Callable[[str], Awaitable[Optional[bytes]]] = download_pdf,
                 check: Optional[Callable[..., Awaitable[Dict[str, int]]]] = None):
        """`check`: brochure_autocheck.run, which ticks or keeps off the new kit's items as a person would (BROCHURE_AUTOCHECK);
        None leaves every item for a person."""
        self.db, self.uploads_dir, self.kits, self.now, self.read, self.download = db, Path(uploads_dir), kits, now, read, download
        self.check = check
        self.reads, self.jobs = db.get_collection(READS), db.get_collection(JOBS)
        self.listings = db.get_collection("listings")

    async def sweep(self) -> int:
        """Queue every attached brochure file not seen yet, and every brochure a builder's own project page links
        (areastats.profile.brochure_links). -> how many."""
        added = 0
        async for doc in self.listings.find({"media.kind": "document"}, {"media": 1, "agent_id": 1}):
            pdf = files.brochure_pdf(doc, self.uploads_dir)
            if not pdf:
                continue
            jid = f"{doc['_id']}:{pdf.name}"
            if await self.jobs.find_one({"_id": jid}):
                continue
            now = self.now()
            await self.jobs.insert_one({"_id": jid, "listing_id": doc["_id"], "agent_id": doc.get("agent_id"), "file": pdf.name,
                                        "status": "queued", "tries": 0, "not_before": now, "created_at": now})
            added += 1
        async for doc in self.db.get_collection("projects").find({"profile.brochure_links.0": {"$exists": True}},
                                                                {"profile.brochure_links": 1, "name": 1, "regno": 1}):
            regno = str(doc.get("regno") or doc["_id"])
            for url in ((doc.get("profile") or {}).get("brochure_links") or [])[:SITE_BROCHURES]:
                jid = f"{SITE}{regno}:{url}"
                if not isinstance(url, str) or not url.startswith("https://") or await self.jobs.find_one({"_id": jid}):
                    continue
                now = self.now()
                await self.jobs.insert_one({"_id": jid, "listing_id": f"{SITE}{regno}", "agent_id": None, "regno": regno, "url": url,
                                            "name": doc.get("name") or "", "file": url.rsplit("/", 1)[-1][:120] or "brochure.pdf",
                                            "status": "queued", "tries": 0, "not_before": now, "created_at": now})
                added += 1
        return added

    async def fail_stale(self) -> None:
        """A job left "reading" by a cut renderer goes back in the queue; its try is already counted."""
        for job in await self.jobs.find({"status": "reading"}).to_list(100):
            await self._after_failure(job, "The read was cut off.")

    async def status(self, listing_id: str) -> Optional[dict]:
        docs = await self.jobs.find({"listing_id": listing_id}).sort("created_at", -1).limit(1).to_list(1)
        if not docs:
            return None
        return {"status": docs[0]["status"], "note": docs[0].get("note") or None}

    async def _claim(self) -> Optional[dict]:
        now = self.now()
        docs = await self.jobs.find({"status": "queued", "not_before": {"$lt": now + timedelta(seconds=1)}}).sort("created_at", 1).limit(1).to_list(1)
        if not docs:
            return None
        res = await self.jobs.update_one({"_id": docs[0]["_id"], "status": "queued"},
                                         {"$set": {"status": "reading", "started_at": now}, "$inc": {"tries": 1}})
        return {**docs[0], "tries": docs[0].get("tries", 0) + 1} if res.modified_count else None

    async def _after_failure(self, job: dict, why: str) -> None:
        if int(job.get("tries") or 0) >= MAX_TRIES:
            await self._close(job, "failed", "We could not read this brochure. Your listing is fine; its plans just stay off the page.")
            if job.get("sha256"):
                await self.reads.update_one({"_id": job["sha256"]},
                                            {"$set": {"status": "failed", "error": why[:200], "read_at": self.now(), "version": VERSION}},
                                            upsert=True)
        else:
            await self.jobs.update_one({"_id": job["_id"]}, {"$set": {"status": "queued", "note": why[:200], "not_before": self.now()}})

    async def _close(self, job: dict, status: str, note: str = "") -> None:
        await self.jobs.update_one({"_id": job["_id"]}, {"$set": {"status": status, "note": note, "finished_at": self.now()}})

    async def _wait(self, job: dict, why: str) -> None:
        """Money or quota: not this file's fault, so the try is given back and it waits."""
        await self.jobs.update_one({"_id": job["_id"]}, {"$set": {"status": "queued", "note": why[:200], "tries": int(job.get("tries") or 1) - 1,
                                                                  "not_before": self.now() + WAIT}})

    async def _reading(self, job: dict, sha: str, data: bytes, folder: Path) -> Optional[dict]:
        """The stored reading of this very file, made now if it has none. None when it could not be read before: never retried."""
        stored = await self.reads.find_one({"_id": sha})
        if stored and stored.get("status") == "done" and not (job.get("trial") and older(stored)):
            first = self.uploads_dir / str(stored.get("folder") or "")
            if stored.get("folder") and first != folder and first.is_dir() and not folder.is_dir():
                await asyncio.to_thread(shutil.copytree, first, folder)
            return stored
        if stored and stored.get("status") in ("failed", "over_cap"):
            return None
        day = await budget.today(self.db, self.now())
        if day["gemini_inr"] >= day["gemini_inr_cap"]:
            raise NoCredit("The day's Gemini budget is spent.")
        cost = Cost()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            reading = await self.read(data, folder, asker(cost, self.db.get_collection(ANSWERS)))
        finally:
            if cost.calls:
                await budget.spend(self.db, self.now(), cost.inr, cost.calls, cost.tokens_in, cost.tokens_out, "brochure")
        doc = {"_id": sha, "status": "done", "version": VERSION, "reading": reading, "read_at": self.now(), "cost_inr": round(cost.inr, 2),
               "calls": cost.calls, "reused": cost.reused, "tokens_in": cost.tokens_in, "tokens_out": cost.tokens_out,
               "folder": folder.relative_to(self.uploads_dir).as_posix(), "first_listing": job["listing_id"]}
        await self.reads.update_one({"_id": sha}, {"$set": doc}, upsert=True)
        return doc

    async def _check_items(self, kit: Optional[dict], reading: dict, data: bytes, project: str) -> None:
        """The new kit's items checked against their pages (brochure_autocheck), on the same day's Gemini budget and the same
        stored answers as the read. With the budget spent, or the brochure's cap reached on the way, the rules still keep
        items off and everything they leave waits for a person. Never raises: the kit stands either way."""
        if not self.check or not kit:
            return
        cost = Cost()
        inner = asker(cost, self.db.get_collection(ANSWERS))
        day = await budget.today(self.db, self.now())
        spent = day["gemini_inr"] >= day["gemini_inr_cap"]

        async def ask(images: List[bytes], prompt: str) -> Any:
            if spent:
                raise autocheck.Stop()
            try:
                return await inner(images, prompt)
            except (NoCredit, OverCap) as e:
                raise autocheck.Stop() from e
        try:
            await self.check(self.kits, kit, reading, data, ask, page_jpeg, project)
        except Exception:
            log.warning("brochure check of %s failed; its items wait for a person", kit.get("_id"), exc_info=True)
        finally:
            if cost.calls:
                await budget.spend(self.db, self.now(), cost.inr, cost.calls, cost.tokens_in, cost.tokens_out, "brochure_check")

    async def run_once(self) -> bool:
        job = await self._claim()
        if not job:
            return False
        try:
            if job.get("url"):   # a builder's brochure: read as an agent's would be, for the project's own number only
                data = await self.download(job["url"])
                if data is None:
                    await self._close(job, "failed", "The builder's brochure could not be downloaded.")
                    return True
                listing = {"_id": job["listing_id"], "agent_id": None, "rera_no": job["regno"], "project_name": job.get("name") or ""}
            else:
                listing = await self.listings.find_one({"_id": job["listing_id"]})
                pdf = files.brochure_pdf(listing, self.uploads_dir) if listing else None
                if not pdf or pdf.name != job["file"]:
                    await self._close(job, "dropped", "The brochure is no longer on this listing.")
                    return True
                data = await asyncio.to_thread(pdf.read_bytes)
            sha = hashlib.sha256(data).hexdigest()
            await self.jobs.update_one({"_id": job["_id"]}, {"$set": {"sha256": sha}})
            job["sha256"] = sha
            stored = await self._reading(job, sha, data, self.kits._dir(job["listing_id"]) / sha)
            if not stored:
                await self._close(job, "failed", "We could not read this brochure. Your listing is fine; its plans just stay off the page.")
                return True
            if job.get("trial"):   # a test read: stored for trial_results, never a kit, so nothing reaches a page
                await self._close(job, "done", "Trial read: kept off every page.")
                return True
            kit = await self.kits.adopt(listing, sha, job["file"], stored["reading"], data)
            await self._check_items(kit, stored["reading"], data, str(listing.get("project_name") or ""))
            await self._close(job, "done")
        except NoCredit as e:
            await self._wait(job, str(e))
        except OverCap:
            await self.reads.update_one({"_id": job["sha256"]}, {"$set": {"status": "over_cap", "read_at": self.now(), "version": VERSION}}, upsert=True)
            await self._close(job, "failed", f"This brochure reached the ₹{CAP_INR:g} limit before it was finished.")
        except ReadFailed as e:
            await self._after_failure(job, str(e))
        except Exception as e:
            log.exception("brochure read %s failed", job["_id"])
            await self._after_failure(job, type(e).__name__)
        return True


def default_reads() -> BrochureReads:
    from app.core.config import settings
    from app.core.database import get_database
    return BrochureReads(get_database(), Path(settings.upload_directory), br.default_brochures(),
                         check=autocheck.run if settings.brochure_autocheck else None)


async def sweep(db: Any) -> int:
    """The dispatch loop's call (app.wiring): it runs where no renderer does, so it only reads the listings and queues."""
    return await default_reads().sweep()


