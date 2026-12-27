"""How far leads got: the numbers behind Studio > Dashboard (docs/plan/studio-crm.md). Over the leads that came in during the last
`days`, each counted once by the furthest it ever got, so a lead lost after a visit still counts as a visit:

  steps    came in > contacted > site visit > negotiating > won
  sources  per source: leads, visits, won. Which source brings buyers who visit, not just enquiries
  visits   per project, source and agent: buyers who visited, liked it, booked, and what stops most of the rest

Interested buyers with no visit booked (`wants_visit`) are marked on the lead itself, so the Dashboard counts what it opens.

Counts, never percentages: a day brings about three leads.
"""
from datetime import datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional

from . import visitresult
from .origin import source_key
from .stages import OPEN, is_closed, worked

STEPS = (*OPEN, "won")
NO_VISIT_AFTER = timedelta(hours=48)


def furthest(lead: dict) -> int:
    """The index in STEPS of the furthest this lead ever got. A closed lead was at least contacted: someone heard the no."""
    been = {lead.get("stage")}
    for m in lead.get("stage_changes") or []:
        if m.get("to") == "new":    # taken back: nobody had contacted them after all
            been.discard("contacted")
        elif m.get("to") != "contacted" or m.get("by") != "auto":    # an automatic message is not a person contacting them
            been |= {m.get("from"), m.get("to")}
    return max([STEPS.index(s) for s in been if s in STEPS] + [1 if is_closed(lead) or lead.get("contacted_at") else 0])


def wants_visit(lead: dict, temperature: str, now: datetime) -> bool:
    """Interested, reached two days ago or more, and still nobody has booked a visit."""
    since = lead.get("contacted_at")
    return (not is_closed(lead) and not worked(lead) and temperature in ("hot", "warm") and not visitresult.visit_at(lead)
            and isinstance(since, datetime) and now - since >= NO_VISIT_AFTER)


def visited(lead: dict) -> bool:
    """They went: the visit's result says so, else the lead moved on from Site visit. One booked and not yet done is not a visit."""
    r = visitresult.latest(lead)
    return r["result"] != "missed" if r else furthest(lead) > STEPS.index("site_visit")


def source_of(lead: dict) -> str:
    """As the origins report names it (service.origins): 'unknown' for a lead from before pages were tracked."""
    source = None if lead.get("source") == "chat" else lead.get("source")
    if not source and lead.get("first_touch") is None:
        return "unknown"
    return source_key(source, (lead.get("first_touch") or {}).get("referrer"), lead.get("utm"))


def _groups(leads: Iterable[dict], key: Callable[[dict], Optional[str]]) -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    for lead in leads:
        if key(lead):
            out.setdefault(key(lead), []).append(lead)
    return out


def _won(leads: List[dict]) -> int:
    return sum(1 for lead in leads if lead.get("stage") == "won")


def visits(leads: List[dict], key: Callable[[dict], Optional[str]]) -> List[dict]:
    rows = [{"name": name, "visits": len(mine), "liked": sum(1 for x in mine if (visitresult.latest(x) or {}).get("result") == "liked"),
             "booked": _won(mine), "stopping": visitresult.main_reason([x for x in mine if x.get("stage") != "won"])}
            for name, mine in _groups((x for x in leads if visited(x)), key).items()]
    return sorted(rows, key=lambda r: (-r["visits"], -r["booked"], r["name"].lower()))


def report(leads: List[dict], days: int, project: Callable[[dict], Optional[str]], agent: Callable[[dict], Optional[str]]) -> dict:
    got = [furthest(lead) for lead in leads]
    sources = [{"source": name, "leads": len(mine), "visits": sum(1 for x in mine if visited(x)), "won": _won(mine)}
               for name, mine in _groups(leads, source_of).items()]
    return {
        "days": days,
        "steps": [{"stage": s, "count": sum(1 for g in got if g >= i)} for i, s in enumerate(STEPS)],
        "sources": sorted(sources, key=lambda r: (r["source"] == "unknown", -r["visits"], -r["leads"], r["source"])),
        "visits": {"project": visits(leads, project), "source": visits(leads, source_of), "agent": visits(leads, agent)},
    }
