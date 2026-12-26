"""The facts a project page says from a MahaRERA sheet's kept page, one entry each (FACTS): where the fact is in the page's text
and how it is checked (`read`), and how the page says it (`show`). A new fact is a new entry here and its tests: the sheets keep the
page's text, so it is read off the ones already saved, and the site draws whatever this list says (SheetFact in
frontend/lib/site/register.ts).

`read` returns None when the text does not say, and never more than the text bears out: a summary of a table gives no count. `show`
gets the registrations that said something and how many the page stands for; it returns None to say nothing. A fact with no
`show` is kept and not shown. No names of people are read.
"""
import re
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class Fact:
    key: str
    title: str
    read: Callable[[str], Optional[dict]]
    show: Optional[Callable[[List[Tuple[str, dict]], int], Optional[str]]] = None


# -- court cases -----------------------------------------------------------------------------------------------------------------

LITIGATION = re.compile(r"Is\s+there\s+any\s+litigation\s+against\s+this\s+proposed\s+project\s*[:?]*\s*(Yes|No)\b", re.I)
LITIGATION_END = re.compile(r"Building\s+Details|Financial\s+Encumber|Summary\s+of\s+Apartments|Complaint\s+Details|"
                            r"Proforma\s+Allotment|Other\s+Legal\s+Documents|Do\s+you\s+have", re.I)
_YEAR = re.compile(r"(?:19|20)\d\d")
_ROW_START = re.compile(r"^\s*(\d{1,3})[\t ]")
_STATUS = r"(Ongoing|Pending|Closed|Disposed(?:\s+Off)?)"
# a row of the page's table copied with spaces for tabs: it ends in the page's own "Download Document" or "View"
_SPACED_ROW = re.compile(r"^\s*\d{1,3}\s+(.*?)\s+(\S+)\s+((?:19|20)\d\d)(?:\s+" + _STATUS + r")?\s+(?:Download(?:\s+Document)?|View)\s*$",
                         re.I)
# a reader's row: "1 <court>; <city>; Case 2396; 2023; Ongoing"
_NOTED_ROW = re.compile(r"^\s*\d{1,3}\s+([^;]+);(?:[^;]*;)?\s*Case\s+([^;]+?)\s*;\s*((?:19|20)\d\d)\s*;\s*" + _STATUS + r"?\s*$", re.I)
# a reader's brief note that is a list of cases and nothing else: "(341/2016 ongoing, 732/2020 closed)". Anything more in the
# brackets ("14 entries, ... only 285/2017 shows a status") is no list, and gives no count.
_BRIEF_CASE = re.compile(r"(?:civil\s+case\s+)?(\d+)/((?:19|20)\d\d),?\s+" + _STATUS, re.I)
_ITEM = r"(?:civil\s+case\s+)?\d+/(?:19|20)\d\d,?\s+(?:Ongoing|Pending|Closed|Disposed(?:\s+Off)?)"
_BRIEF_LIST = re.compile(r"\s*\(\s*" + _ITEM + r"(?:\s*,\s*" + _ITEM + r")*\s*\)\s*$", re.I)


def _case_status(text: Optional[str]) -> Optional[str]:
    word = (text or "").strip().lower()
    if word.startswith(("ongoing", "pending")):
        return "ongoing"
    if word.startswith(("closed", "disposed")):
        return "closed"
    return None


def _case(court: Optional[str], number: str, year: str, status: Optional[str]) -> dict:
    return {"court": " ".join(court.split()) if court else None, "number": number, "year": int(year), "status": _case_status(status)}


def _case_row(line: str) -> Optional[dict]:
    """One numbered row of the cases: court, case number, year and status. None when the line is not a whole row."""
    if "\t" in line:
        cells = [c.strip() for c in line.split("\t")]
        for i in range(len(cells) - 1, 1, -1):
            if _YEAR.fullmatch(cells[i]):
                return _case(cells[1], cells[i - 1], cells[i], cells[i + 1] if i + 1 < len(cells) else None)
        return None
    m = _NOTED_ROW.match(line) or _SPACED_ROW.match(line)
    return _case(*m.groups()) if m else None


def read_litigation(text: str) -> Optional[dict]:
    """{"answer": True/False, "cases": [...] or None}; None when the text does not hold the page's Yes or No. `cases` only where
    every case is there: the page's table with each numbered row in order, or a note that is nothing but a list of them."""
    text = text or ""
    m = LITIGATION.search(text)
    if not m:
        return None
    if m.group(1).lower() == "no":
        return {"answer": False, "cases": []}
    rest = text[m.end():m.end() + 20_000]
    note = rest.split("\n", 1)[0]
    if _BRIEF_LIST.match(note):
        return {"answer": True, "cases": [_case(None, *c) for c in _BRIEF_CASE.findall(note)]}
    end = LITIGATION_END.search(rest)
    cases: List[dict] = []
    for line in rest[:end.start() if end else None].splitlines():
        start = _ROW_START.match(line)
        if not start:
            continue
        row = _case_row(line.rstrip())
        if row is None or int(start.group(1)) != len(cases) + 1:   # a row not read, or one missing: the count is not known
            return {"answer": True, "cases": None}
        cases.append(row)
    return {"answer": True, "cases": cases or None}


def _merged(said: List[Tuple[str, dict]]) -> Optional[List[dict]]:
    """The cases over these registrations, one filed under several counted once (same number and year, and the same court where
    both name it); still going if any of them says so. None when any registration's cases are not all there."""
    merged: List[dict] = []
    for _, value in said:
        if not value.get("cases"):
            return None
        earlier = len(merged)   # rows of one registration are never merged with each other
        for case in value["cases"]:
            same = next((m for m in merged[:earlier] if (m["number"], m["year"]) == (case["number"], case["year"])
                         and (not m["court"] or not case["court"] or m["court"].lower() == case["court"].lower())), None)
            if same is None:
                merged.append(dict(case))
            elif case["status"] == "ongoing":
                same["status"] = "ongoing"
    return merged


def show_court_cases(said: List[Tuple[str, dict]], registrations: int) -> Optional[str]:
    """What MahaRERA lists, with no judgement. "No litigation" only when every registration of the page says No: one not read is
    never taken as having none."""
    yes = [(regno, v) for regno, v in said if v["answer"]]
    unread = len(said) < registrations
    if not yes:
        return None if unread else "On MahaRERA the builder declares no litigation against this project."
    if registrations == 1:
        of = "this project"
    elif len(yes) == 1:
        of = f"registration {yes[0][0]}, one of the project's {registrations}"
    else:
        of = f"{len(yes)} of the project's {registrations} registrations"
    tail = f" We have read {len(said)} of its {registrations} registrations for this." if unread else ""
    cases = _merged(yes)
    if cases is None:
        return f"MahaRERA lists litigation against {of}.{tail}"
    counts = [(sum(1 for c in cases if c["status"] == status), words) for status, words in
              (("ongoing", "ongoing"), ("closed", "closed"), (None, "with no status given"))]
    parts = ", ".join(f"{n} {words}" for n, words in counts if n)
    return f"MahaRERA lists {len(cases)} court case{'' if len(cases) == 1 else 's'} for {of}: {parts}.{tail}"


# -- encumbrance -----------------------------------------------------------------------------------------------------------------

ENCUMBRANCE = re.compile(r"Do\s+you\s+have\s+Financial\s+Encumber[ae]nce\s*[:?]*\s*(Yes|No)\b", re.I)


def read_encumbrance(text: str) -> Optional[dict]:
    """MahaRERA's "Do you have Financial Encumberance" answer; None when the text does not hold it."""
    m = ENCUMBRANCE.search(text or "")
    return {"answer": m.group(1).lower() == "yes"} if m else None


# -- the list --------------------------------------------------------------------------------------------------------------------

FACTS: Tuple[Fact, ...] = (
    Fact("court_cases", "Court cases", read_litigation, show_court_cases),   # owner, 2026-12-26
    Fact("encumbrance", "Financial encumbrance", read_encumbrance),           # kept; showing it is the owner's call
)


def read_all(text: str) -> Dict[str, dict]:
    """{fact key: value} for the facts this page text states."""
    return {f.key: v for f in FACTS for v in (f.read(text),) if v is not None}


def shown_keys() -> Tuple[str, ...]:
    return tuple(f.key for f in FACTS if f.show)
