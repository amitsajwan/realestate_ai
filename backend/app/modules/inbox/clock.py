"""The lead response clock: how long a buyer may wait for a person, and what happens when nobody comes (spec, 6 Dec 2026: "a
person answers every lead within 15 minutes during working hours; no lead waits more than 60 minutes without being escalated".
That day 18 of 19 leads had never been answered by a person and the longest had waited 6 days 21 hours).

Everything here is pure: desk.py reads the leads, chats and clocks, and calls these.

A clock starts when
  - a lead comes in (its heat from what it asked for: a call back or a site visit, or several enquiries, is hot; floor plans or a
    price sheet alone is cold; the rest warm), or
  - the buyer told our week's check-in "No, nobody called" (whatsapp/checkin.py): hot again at once, whatever it was.
It stops only when a person reaches out after it started: a call logged by a person (picked up or not: the attempt is the answer,
and the no-answer retries take over), a WhatsApp or chat message a person typed, or, for a cold lead, the price sheet or floor
plans sent into its chat. Automatic messages (the welcome template, the bot, the check-in) never stop it.

The ladder counts WORKING minutes, 9 am to 9 pm IST every day; outside them the clock stands still, so a lead that comes in at
11 pm is due a reminder at 9:05 the next morning, not at 11:05 pm (timings after Sell.Do's ladder, tighter for hot leads):
                 remind the agent   alert the owner   reassign
  hot            5 min              15 min            30 min
  warm           15 min             45 min            2 hours
  cold           1 hour             4 hours           the next working morning
A buyer's reply in an open chat has its own clock in inbox/waiting.py (agent at once, reminder at 10 minutes here, owner at 30).
"""
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import Dict, Iterable, List, Optional

from app.modules.tracking import prospect, scoring
from app.modules.tracking.stages import is_closed

from . import handover
from .promises import kind_of

IST = timedelta(hours=5, minutes=30)
WORK_START, WORK_END = 9, 21          # IST hours: the clock runs between them, every day
DAY_MIN = (WORK_END - WORK_START) * 60


@dataclass(frozen=True)
class Ladder:
    remind: int                       # working minutes
    owner: int
    reassign: Optional[int]           # None: the next working morning


LADDERS: Dict[str, Ladder] = {
    "hot": Ladder(5, 15, 30),
    "warm": Ladder(15, 45, 120),
    "cold": Ladder(60, 240, None),
}
REPLY_REMIND = 10                     # minutes: a buyer's reply nobody answered (inbox/waiting.py alerts at once, owner at 30)
STEPS = ("remind", "owner", "reassign")
HEATS = tuple(LADDERS)

# what the buyer asked for, as the board says it
WANT_HOT = ("A call back", "A site visit")
COLD_KINDS = ("floor_plans", "price_sheet", "brochure")


# ---- working time ---------------------------------------------------------------------------------------------------------------
def _local(at: datetime) -> datetime:
    return at + IST


def _utc(local: datetime) -> datetime:
    return local - IST


def in_hours(at: datetime) -> bool:
    return WORK_START <= _local(at).hour < WORK_END


def _day_bounds(local: datetime):
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return day + timedelta(hours=WORK_START), day + timedelta(hours=WORK_END)


def working_minutes(start: datetime, end: datetime) -> float:
    """Minutes between `start` and `end` that fall inside working hours (IST)."""
    if end <= start:
        return 0.0
    a, b = _local(start), _local(end)
    total = 0.0
    day = a.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= b:
        lo, hi = _day_bounds(day)
        s, e = max(a, lo), min(b, hi)
        if e > s:
            total += (e - s).total_seconds() / 60
        day += timedelta(days=1)
    return total


def add_working(start: datetime, minutes: float) -> datetime:
    """The moment `minutes` working minutes after `start`."""
    t = _local(start)
    left = float(minutes)
    while True:
        lo, hi = _day_bounds(t)
        if t < lo:
            t = lo
        if t >= hi:
            t = lo + timedelta(days=1)
            continue
        room = (hi - t).total_seconds() / 60
        if left <= room:
            return _utc(t + timedelta(minutes=left))
        left -= room
        t = lo + timedelta(days=1)


def next_morning(start: datetime) -> datetime:
    """9 am IST of the working day after the one `start` counts in (a lead from 11 pm counts in the next day)."""
    t = _local(start)
    lo, hi = _day_bounds(t)
    if t >= hi:
        lo += timedelta(days=1)
    return _utc(lo + timedelta(days=1))


def ist_text(at: Optional[datetime]) -> str:
    if not isinstance(at, datetime):
        return ""
    t = _local(at)
    return f"{t.day} {t:%b}, {t:%I:%M %p}".replace(" 0", " ").replace("AM", "am").replace("PM", "pm")


def minutes_text(minutes: float) -> str:
    """'12 min', '2 h 5 min', '3 d 4 h'."""
    m = max(0, int(round(minutes)))
    if m < 60:
        return f"{m} min"
    h, m = divmod(m, 60)
    if h < 24:
        return f"{h} h" + (f" {m} min" if m else "")
    d, h = divmod(h, 24)
    return f"{d} d" + (f" {h} h" if h else "")


# ---- what starts a clock ----------------------------------------------------------------------------------------------------------
# The project page's WhatsApp ask, "(page <slug>)" with the site's tags after it (", alt", ", src google", ", v <visitor>"): each one
# is an enquiry about that project, as the website form is (6 Dec 2026: Sagar asked for three Wagholi projects' price sheets in 11
# minutes on WhatsApp and the lead read "Cold 10", while a website buyer with three enquiries read hot).
PAGE_TAG = re.compile(r"\(page\s+([a-z0-9][a-z0-9-]{1,120})(?:,[^)]*)?\)", re.I)
HOT_PROJECTS = 2


def whatsapp_asks(convs: Iterable[dict]) -> List[str]:
    """The projects they asked about from a project page's WhatsApp button, oldest first."""
    out: List[str] = []
    for c in convs:
        for m in c["doc"].get("messages") or []:
            if m.get("role") in ("user", "in"):
                out += [x.lower() for x in PAGE_TAG.findall(m.get("text") or "")]
    return list(dict.fromkeys(out))


def asked_projects(lead: dict, convs: Iterable[dict] = ()) -> List[str]:
    """The projects the buyer asked about, oldest first: their WhatsApp page asks and the project page of their enquiry."""
    out = whatsapp_asks(convs)
    out += [str(x).lower() for x in lead.get("asked_projects") or []]
    if lead.get("project_slug"):
        out.append(str(lead["project_slug"]).lower())
    return list(dict.fromkeys(out))


def open_promise(convs: Iterable[dict]) -> bool:
    """The bot told them "our team will send ... shortly" (whatsapp/materials.py) and no person has written since."""
    for c in convs:
        p = c["doc"].get("promise") or {}
        at = p.get("at")
        if isinstance(at, datetime) and not any(_person(m) and isinstance(m.get("ts"), datetime) and m["ts"] >= at
                                                 for m in c["doc"].get("messages") or []):
            return True
    return False


def heat_of(lead: dict, now: datetime, convs: Iterable[dict] = ()) -> str:
    """hot | warm | cold for a new lead: hot when they asked for a call back or a site visit, asked about 2 or more projects (on
    the website or WhatsApp), or scored hot; cold only when all they asked for is one project's floor plans, price sheet or
    brochure and nothing is promised to them; else warm. An open promise from the bot is never cold: a person owes them."""
    convs = list(convs)
    if prospect.is_light(lead):   # a budget under 20 lakh: answered, never urgent (owner, 2026-12-29)
        return "cold"
    if lead.get("checkin_answer") == "not_reached":
        return "hot"
    if len(asked_projects(lead, convs)) >= HOT_PROJECTS:
        return "hot"
    want = handover.ask_of(lead.get("message"))["want"]
    if want in WANT_HOT or (lead.get("visit_request") or {}).get("asked_at"):
        return "hot"
    last = lead.get("last_activity_at") or lead.get("created_at") or now
    temp = scoring.temperature(scoring.score(lead.get("score_base", 0), last, now, (lead.get("requirement") or {}).get("timeline")))
    if temp == "hot":
        return "hot"
    if (want == "Floor plans" or kind_of(lead.get("last_message") or lead.get("message")) in COLD_KINDS) and not open_promise(convs):
        return "cold"
    return "warm"


def start_of(lead: dict, now: datetime, convs: Iterable[dict] = ()) -> Optional[dict]:
    """The latest thing that started this lead's clock: {kind: lead | checkin, at, heat}; None for a closed lead."""
    if is_closed(lead) or lead.get("not_a_lead"):
        return None
    starts = []
    # an imported buyer is the agent's already: nobody owes them a first call (tracking.importing)
    if isinstance(lead.get("created_at"), datetime) and not lead.get("imported_at"):
        starts.append({"kind": "lead", "at": lead["created_at"], "heat": heat_of(lead, now, convs)})
    if lead.get("checkin_answer") == "not_reached" and isinstance(lead.get("checkin_answered_at"), datetime):
        starts.append({"kind": "checkin", "at": lead["checkin_answered_at"], "heat": heat_of(lead, now, convs)})
    return max(starts, key=lambda s: s["at"]) if starts else None


def _person(m: dict) -> bool:
    return m.get("role") == "agent" and m.get("sent_by") not in ("auto", "materials")


def first_response(lead: dict, convs: List[dict], since: datetime, heat: str, done_at: Optional[datetime] = None) -> Optional[dict]:
    """The first time a person reached out after `since`: {at, by, how: call | message | materials | done}; None while nobody has."""
    found = []
    for k in lead.get("calls") or []:
        if isinstance(k.get("ts"), datetime) and k["ts"] >= since:
            found.append({"at": k["ts"], "by": k.get("by"), "how": "call"})
    for c in convs:
        for m in c["doc"].get("messages") or []:
            ts = m.get("ts")
            if not isinstance(ts, datetime) or ts < since:
                continue
            if _person(m):
                found.append({"at": ts, "by": m.get("by") or m.get("agent_id"), "how": "message"})
            elif heat == "cold" and m.get("sent_by") == "materials":
                found.append({"at": ts, "by": m.get("by"), "how": "materials"})
    if isinstance(done_at, datetime) and done_at >= since:
        found.append({"at": done_at, "by": None, "how": "done"})
    return min(found, key=lambda f: f["at"]) if found else None


# ---- the ladder -----------------------------------------------------------------------------------------------------------------
def deadlines(started_at: datetime, heat: str) -> Dict[str, datetime]:
    """When each step falls due."""
    lad = LADDERS[heat]
    return {"remind": add_working(started_at, lad.remind), "owner": add_working(started_at, lad.owner),
            "reassign": add_working(started_at, lad.reassign) if lad.reassign is not None else next_morning(started_at)}


def limit_minutes(heat: str) -> int:
    """The time limit a first contact is measured against: before the owner is alerted."""
    return LADDERS[heat].owner


def due_steps(clock: dict, now: datetime) -> List[str]:
    """The steps whose time has come and that were not taken yet, in order."""
    if clock.get("responded_at") or clock.get("closed_at"):
        return []
    done = set(clock.get("taken") or [])   # the ladder steps taken since the lead was last assigned
    dl = clock.get("deadlines") or {}
    return [s for s in STEPS if s not in done and isinstance(dl.get(s), datetime) and dl[s] <= now]


def next_deadline(clock: dict) -> Optional[dict]:
    """The next step still to come: {step, at}; None when the clock stopped or every step was taken."""
    if clock.get("responded_at") or clock.get("closed_at"):
        return None
    done = set(clock.get("taken") or [])   # the ladder steps taken since the lead was last assigned
    dl = clock.get("deadlines") or {}
    for s in STEPS:
        if s not in done and isinstance(dl.get(s), datetime):
            return {"step": s, "at": dl[s]}
    return None


def time_left(clock: dict, now: datetime) -> Optional[float]:
    """Working minutes until the owner is alerted (negative once past it): what the agent's countdown shows."""
    owner_at = (clock.get("deadlines") or {}).get("owner")
    if not isinstance(owner_at, datetime) or clock.get("responded_at") or clock.get("closed_at"):
        return None
    if owner_at >= now:
        return working_minutes(now, owner_at)
    return -working_minutes(owner_at, now)


def overdue_minutes(clock: dict, now: datetime) -> float:
    """Working minutes past the owner's alert time (0 when not past it)."""
    left = time_left(clock, now)
    return -left if left is not None and left < 0 else 0.0


# ---- no answer: try again ---------------------------------------------------------------------------------------------------------
RETRY_HOUR = 10   # IST: the next-day and day-5 tries are due at 10 am


def _at_hour(day: datetime, hour: int) -> datetime:
    local = _local(day).replace(hour=hour, minute=0, second=0, microsecond=0)
    return _utc(local)


def retry_after(no_answers: int, first_try: datetime, now: datetime) -> Optional[datetime]:
    """When to call again after the `no_answers`-th call nobody picked up: in 2 working hours, then the next day, then on day 5
    after the first try; None after the fourth (3 tries, then the lead goes cold)."""
    if no_answers <= 1:
        return add_working(now, 120)
    if no_answers == 2:
        return _at_hour(now + timedelta(days=1), RETRY_HOUR)
    if no_answers == 3:
        return _at_hour(first_try + timedelta(days=5), RETRY_HOUR)
    return None


# ---- the week's numbers -------------------------------------------------------------------------------------------------------------
def cycles_of(clock: dict) -> List[dict]:
    """Every clock run on this lead: the earlier ones (history) and the current one."""
    cur = {k: clock.get(k) for k in ("started_at", "kind", "heat", "first_agent", "agent_id", "responded_at", "responded_by", "steps",
                                     "backlog", "closed_at")}
    return list(clock.get("history") or []) + [cur]


def agent_stats(clocks: Iterable[dict], since: datetime, now: datetime, names: Optional[Dict[str, str]] = None) -> List[dict]:
    """Per agent, the clocks that started since `since`: median working minutes to first contact (of those contacted), share
    contacted within the limit (unanswered past the limit count against it), and leads reassigned away from them."""
    per: Dict[str, dict] = {}
    for clock in clocks:
        for c in cycles_of(clock):
            start = c.get("started_at")
            if not isinstance(start, datetime) or start < since or c.get("backlog"):
                continue
            who = c.get("first_agent") or c.get("agent_id") or "?"   # the agent it started with: a reassignment counts against them
            row = per.setdefault(who, {"agent_id": who, "leads": 0, "contacted": 0, "within": 0, "late_open": 0, "reassigned": 0,
                                       "minutes": []})
            heat = c.get("heat") if c.get("heat") in LADDERS else "warm"
            row["leads"] += 1
            if any(s.get("step") == "reassign" and not s.get("shadow") for s in c.get("steps") or []):
                row["reassigned"] += 1
            if isinstance(c.get("responded_at"), datetime):
                took = working_minutes(start, c["responded_at"])
                row["contacted"] += 1
                row["minutes"].append(took)
                row["within"] += took <= limit_minutes(heat)
            elif not c.get("closed_at") and working_minutes(start, now) > limit_minutes(heat):
                row["late_open"] += 1
    out = []
    for row in per.values():
        mins = row.pop("minutes")
        judged = row["contacted"] + row["late_open"]
        out.append({**row, "name": (names or {}).get(row["agent_id"]) or "An agent",
                    "median_minutes": round(median(mins), 1) if mins else None,
                    "within_pct": round(100 * row["within"] / judged) if judged else None})
    return sorted(out, key=lambda r: -r["leads"])
