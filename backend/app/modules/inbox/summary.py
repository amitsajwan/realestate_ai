"""The team summary and the coverage overview for admin and presales (Studio > Desk; docs/plan/studio-coverage.md).

Presales do not need every lead: they need to see whose turn each lead is, and for how long. So every lead of the house is put in
one of five buckets, the same wherever it is counted (the one lead definition is tracking.leadcount):
  us      the buyer waits for us: nobody has called or written yet, or they wrote last (contact.state_of: not_contacted, waiting_you)
  buyer   we reached out and it is the buyer's turn, or a talk is going on
  moving  a site visit is booked or a price is being talked about (stage site_visit, negotiating) and nothing waits on us
  won, lost, not_interested  closed (tracking.stages says how the last two differ)
A lead in `us` is `late` when its response clock ran past the owner's alert time (clock.overdue_minutes: working hours, tighter for
hot leads) or, with no clock, when it has waited a day (STUCK). Counts, never percentages: a day brings about three leads.

A lead's place is read from its project page, else what the buyer named (InboxService._areas), then its zone comes
from Coverage (coverage.py), so moving an area moves past numbers too: a lead stores only what the buyer named.
"""
import logging
from collections import Counter
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from app.modules.areastats import pages as project_pages
from app.modules.onboarding import roles
from app.modules.tracking import contact as contactmod
from app.modules.tracking import leadcount
from app.modules.tracking.stages import CLOSED, OPEN, WORKED

from . import clock as ck
from . import coverage as cov
from .service import InboxService, lead_slug

log = logging.getLogger(__name__)

BUCKETS = ("us", "buyer", "moving", *CLOSED)
STUCK = timedelta(hours=24)
MAX_LEADS = 1500
DAYS = (7, 30, 90)
GROUPS = ("agent", "area", "zone")
DEFINITIONS = {
    "us": "The buyer is waiting for us: nobody has called or written, or they wrote last.",
    "late": "Waiting past its response time (15 minutes to a few hours of working time by how hot it is), or a whole day.",
    "buyer": "We reached out. It is the buyer's turn, or a talk is going on.",
    "moving": "A site visit is booked or a price is being talked about, and nothing waits on us.",
    "closed": "Won, lost or not interested.",
}
HOUSE = "house"


def hours_text(hours: float) -> str:
    if hours < 1:
        return f"{max(1, round(hours * 60))} min"
    if hours < 48:
        return f"{round(hours)} h"
    return f"{round(hours / 24)} days"


def bucket_of(lead: dict, state: dict, clock: Optional[dict], now: datetime) -> dict:
    """{bucket, since, late} for one lead: whose turn it is and, when it is ours, since when and whether that is too long."""
    stage = lead.get("stage") or "new"
    if stage in CLOSED:
        return {"bucket": stage, "since": None, "late": False}
    if state.get("state") in ("not_contacted", "waiting_you"):
        since = state.get("at") if isinstance(state.get("at"), datetime) else lead.get("created_at")
        open_clock = clock is not None and not clock.get("responded_at") and not clock.get("closed_at")
        late = (open_clock and ck.overdue_minutes(clock, now) > 0) or (isinstance(since, datetime) and now - since >= STUCK)
        return {"bucket": "us", "since": since, "late": bool(late)}
    if stage in WORKED:
        return {"bucket": "moving", "since": None, "late": False}
    return {"bucket": "buyer", "since": None, "late": False}


async def _house_leads(db, owners: List[str], now: datetime, days: int) -> List[dict]:
    """Every lead of the house: the ones that came in these days, and older ones still open (as the lead board counts them)."""
    mine = {"$or": [{"agent_id": {"$in": owners}}, {"passed_by": {"$in": owners}}]}
    since = now - timedelta(days=days)
    known = await leadcount.known_numbers(db)
    recent = await leadcount.leads(db, {**mine, "created_at": {"$gte": since}}, known, MAX_LEADS)
    older = await leadcount.leads(db, {**mine, "created_at": {"$lt": since}, "stage": {"$in": list(OPEN)}}, known, MAX_LEADS)
    seen, out = set(), []
    for lead in recent + older:
        if lead["_id"] not in seen:
            seen.add(lead["_id"])
            out.append(lead)
    return out[:MAX_LEADS]


async def _holder_names(db, owners: List[str], ids: Iterable[str]) -> Dict[str, str]:
    ids = [i for i in set(ids) if i and i not in owners]
    out: Dict[str, str] = {}
    if ids:
        for p in await db.get_collection("agent_public_profiles").find({"agent_id": {"$in": ids}}).to_list(len(ids) + 5):
            out[str(p["agent_id"])] = InboxService._agent_name(p)
        rest = [i for i in ids if i not in out]
        if rest:
            out.update(await roles.names(db, rest))
    return out


async def classify(db, inbox: InboxService, owners: List[str], now: datetime, days: int = 30) -> List[dict]:
    """Every house lead as a flat row: who holds it, its bucket, its place, area and zone."""
    leads = await _house_leads(db, owners, now, days)
    convs = await contactmod.conversations_by_lead(db, leads)
    clocks = {d["_id"]: d for d in await db.get_collection("lead_clocks").find({"_id": {"$in": [x["_id"] for x in leads]}}).to_list(MAX_LEADS + 5)}
    coverage = cov.Coverage(db, lambda: now)
    areas = {a["id"]: a for a in await coverage.areas()}
    zones = {z["id"]: z for z in await coverage.zones()}
    names = await _holder_names(db, owners, [x.get("agent_id") for x in leads])
    projects: Dict[str, Optional[dict]] = {}
    out = []
    for lead in leads:
        slug = lead_slug(lead)
        if slug and slug not in projects:
            projects[slug] = await project_pages.chat_brief(db, slug)
        project = projects.get(slug) if slug else None
        place = next((pk for pk in (cov.place_key(t) for t in inbox._areas(lead, project)) if pk), None)
        area = areas.get(place) if place else None
        zone_id = area["zone_id"] if area else ""
        b = bucket_of(lead, contactmod.state_of(lead, [c for c in convs.get(lead["_id"], [])]), clocks.get(lead["_id"]), now)
        holder = lead.get("agent_id")
        house = holder in owners
        out.append({
            "lead_id": lead["_id"], "name": lead.get("name") or None, "created_at": lead.get("created_at"), "project": (project or {}).get("name"),
            "holder_id": HOUSE if house else holder, "holder": "Unassigned (with the house)" if house else names.get(holder) or "An agent",
            "place": place, "place_name": area["name"] if area else None,
            "zone_id": zone_id or None, "zone_name": zones[zone_id]["name"] if zone_id in zones else None, **b})
    return out


def group_key(item: dict, group_by: str) -> Dict[str, object]:
    """The row an item is counted in."""
    if group_by == "agent":
        return {"key": item["holder_id"] or "none", "name": item["holder"]}
    if group_by == "zone":
        return {"key": item["zone_id"] or "unknown", "name": item["zone_name"] or "Place not known"}
    if item["place"]:
        return {"key": item["place"], "name": item["place_name"]}
    return {"key": "unknown", "name": "Place not known"}


def _blank(g: dict) -> dict:
    return {**g, **{b: 0 for b in BUCKETS}, "late": 0, "total": 0, "oldest_hours": 0.0}


def tally(items: List[dict], group_by: str, now: datetime) -> List[dict]:
    rows: Dict[str, dict] = {}
    for it in items:
        g = group_key(it, group_by)
        r = rows.setdefault(str(g["key"]), _blank(g))
        r[it["bucket"]] += 1
        r["total"] += 1
        if it["late"]:
            r["late"] += 1
        if it["bucket"] == "us" and isinstance(it.get("since"), datetime):
            r["oldest_hours"] = max(r["oldest_hours"], (now - it["since"]).total_seconds() / 3600)
    for r in rows.values():
        r["oldest"] = hours_text(r["oldest_hours"]) if r["us"] and r["oldest_hours"] else None
        r["oldest_hours"] = round(r["oldest_hours"], 1)
    return sorted(rows.values(), key=lambda r: (-r["late"], -r["us"], -r["total"], str(r["name"]).lower()))


def totals(items: List[dict]) -> dict:
    c = Counter(it["bucket"] for it in items)
    return {**{b: c.get(b, 0) for b in BUCKETS}, "late": sum(1 for it in items if it["late"]), "total": len(items),
            "unassigned": sum(1 for it in items if it["holder_id"] == HOUSE and it["bucket"] in ("us", "buyer", "moving"))}


def _select(items: List[dict], areas: Iterable[str] = ()) -> List[dict]:
    want = {a for a in areas if a}
    if not want:
        return items
    return [it for it in items if (it["place"] or "unknown") in want]


async def team_summary(db, inbox: InboxService, owners: List[str], now: datetime, group_by: str = "agent", days: int = 30,
                       areas: Iterable[str] = ()) -> dict:
    group_by = group_by if group_by in GROUPS else "agent"
    days = days if days in DAYS else 30
    items = await classify(db, inbox, owners, now, days)
    shown = _select(items, areas)
    rows = tally(shown, group_by, now)
    if group_by == "agent":
        since = now - timedelta(days=days)
        clocks = await db.get_collection("lead_clocks").find({"$or": [{"started_at": {"$gte": since}}, {"history.started_at": {"$gte": since}}]}).to_list(2000)
        stats = {s["agent_id"]: s for s in ck.agent_stats(clocks, since, now)}
        for r in rows:
            s = stats.get(r["key"])
            r["first_call"] = ck.minutes_text(s["median_minutes"]) if s and s["median_minutes"] is not None else None
            r["contacted_in_time"] = f"{s['within']} of {s['leads']}" if s else None
    choices = _area_choices(items)
    return {"days": days, "group_by": group_by, "totals": totals(shown), "rows": rows, "areas": choices, "definitions": DEFINITIONS,
            "selected_areas": sorted({a for a in areas if a})}


def _area_choices(items: List[dict]) -> List[dict]:
    seen: Dict[str, str] = {}
    for it in items:
        g = group_key(it, "area")
        seen.setdefault(str(g["key"]), str(g["name"]))
    return sorted(({"id": k, "name": n} for k, n in seen.items()), key=lambda a: a["name"].lower())


async def team_leads(db, inbox: InboxService, owners: List[str], owner: str, now: datetime, group_by: str, key: str, bucket: str = "",
                     days: int = 30, areas: Iterable[str] = (), limit: int = 40) -> dict:
    """The leads behind one cell of the matrix (every row when `key` is empty), the ones waiting longest first; a lead nobody holds
    also says who a rule would give it to."""
    group_by = group_by if group_by in GROUPS else "agent"
    items = [it for it in _select(await classify(db, inbox, owners, now, days if days in DAYS else 30), areas)
             if (not key or str(group_key(it, group_by)["key"]) == key) and (not bucket or it["bucket"] == bucket or (bucket == "late" and it["late"]))]
    items.sort(key=lambda it: (not it["late"], it["since"] or now, it["lead_id"]))
    out = []
    for it in items[:limit]:
        row = {"lead_id": it["lead_id"], "name": it["name"], "project": it["project"], "area": it["place_name"],
               "holder": it["holder"], "holder_id": it["holder_id"], "bucket": it["bucket"], "late": it["late"],
               "waited": hours_text((now - it["since"]).total_seconds() / 3600) if it["bucket"] == "us" and isinstance(it["since"], datetime) else None,
               "suggested": None}
        if it["holder_id"] == HOUSE and it["bucket"] in ("us", "buyer", "moving"):
            lead = await db.get_collection("contacts").find_one({"_id": it["lead_id"]})
            rule = await inbox.route_for(owner, lead, await inbox.project_of(lead)) if lead else None
            if rule:
                prof = await db.get_collection("agent_public_profiles").find_one({"agent_id": rule["agent_id"]})
                row["suggested"] = {"agent_id": rule["agent_id"], "name": InboxService._agent_name(prof) if prof else "An agent",
                                    "why": rule["label"]}
        out.append(row)
    return {"key": key, "bucket": bucket, "total": len(items), "items": out}


# ---- coverage overview --------------------------------------------------------------------------------------------------------
async def coverage_overview(db, inbox: InboxService, owners: List[str], owner: str, now: datetime, by: str) -> dict:
    """Studio > More > Coverage: every zone with its areas and rules, the buyers each area had in 30 days, and who its next lead would go
    to."""
    coverage = cov.Coverage(db, lambda: now)
    await coverage.ensure_seed(by)
    zones, areas = await coverage.zones(), await coverage.areas()
    items = await classify(db, inbox, owners, now, 30)
    buyers = Counter(it["place"] for it in items if it["place"] and it["created_at"] >= now - timedelta(days=30))
    takers = set(await inbox.takers(owner))
    rule_ids = {a for r in [x["rule"] for x in zones + areas] for a in r["agents"]}
    listed = {a["agent_id"]: a for a in await inbox.agents(owner)}
    names = await _holder_names(db, owners, rule_ids - set(listed))
    away = {d["_id"] for d in await db.get_collection("lead_desk").find({"available": False}).to_list(500)}
    agents = [{"agent_id": a["agent_id"], "name": a["name"], "has_whatsapp": a["has_whatsapp"], "available": a["agent_id"] not in away}
              for a in listed.values()]
    name_of = lambda i: (listed.get(i) or {}).get("name") or names.get(i) or "A retired account"   # noqa: E731
    zone_rule = {z["id"]: z["rule"] for z in zones}

    def effective(area_rule: dict, zid: str) -> dict:
        if area_rule["mode"] != "inherit":
            return area_rule
        return zone_rule.get(zid) or area_rule

    def view_rule(r: dict) -> dict:
        return {**r, "agent_names": [name_of(a) for a in r["agents"]]}

    def nxt(r: dict) -> Optional[dict]:
        got = cov.pick(r, takers)
        return {"agent_id": got[0], "name": name_of(got[0])} if got else None

    out_zones = []
    gaps = 0
    for z in zones:
        if z["retired"]:
            continue
        zareas = []
        for a in [x for x in areas if x["zone_id"] == z["id"]]:
            eff = effective(a["rule"], z["id"])
            n = buyers.get(a["id"], 0)
            gap = bool(n) and not cov.decides(eff)
            gaps += gap
            zareas.append({"id": a["id"], "name": a["name"], "rule": view_rule(a["rule"]), "buyers_30d": n,
                           "next": nxt(eff) if eff["mode"] in cov.AGENT_MODES else None, "gap": gap})
        out_zones.append({"id": z["id"], "name": z["name"], "builtin": z["builtin"], "rule": view_rule(z["rule"]), "areas": zareas,
                          "buyers_30d": sum(a["buyers_30d"] for a in zareas)})
    return {"zones": out_zones, "agents": agents, "gaps": gaps,
            "history": [{**h, "at": h["at"].isoformat() if isinstance(h["at"], datetime) else h["at"]} for h in await coverage.history(20)]}
