"""Lead board: the owner's open buyer leads shown to signed-in agents without the buyer's name or number, so an agent can ask for
one and say what they would pay for it (owner, 2026-10-31: "we are getting leads ... agents signed in but haven't added listings.
A report of genuine leads, how old and how genuine, they see the lead but no number and name, and decide or bid. A page we can pass
the link to").

Who is on the board (owner, 2026-10-31: "show all leads even if they are passed to House Deal before, we will manage leads from
there"): every lead of an owner account, and every lead the owner passed to an agent (by hand, by a rule or from the board), at
any age, unless the deal is won. A lost lead stays, marked lost (another agent may still serve it). A lead with no mobile number
stays when it says what they want (a BHK, budget, area or date); a comment or hello with nothing more is a conversation and lives
in the Inbox. Every lead reads as open, whoever had it before (owner, 2026-10-31: "start from scratch, as if nothing shared"):
any agent, the holder too, can ask, and no card says who has it or how far our follow-up got ("think how it can be sold, not
information that is not required"). Giving it moves it from the holder to the new agent (or leaves it with the holder, if they
are the one given it).

Left out: any lead whose number is ours or an agent's (every Studio sign-in, every agent page's number and office number, our
WhatsApp line and the owner's own mobile; owner, 2026-10-31: "remove leads which have any phone numbers we know"), and, of the
owner's own leads, an enquiry from a signed-in Studio browser (its events are marked staff) or one with "test" in the name.
Anything else the owner takes off with "Remove from board" (`lead_board_off`, written only here).

Each card says only what helps an agent decide: the project or area, BHK, budget, when, how they pay, where they came from, how
old the lead is, why we think the buyer is real (they wrote back, picked up our call, gave their own budget, came back on other
days, compared projects), and what they did on the site (owner, 2026-10-31: "what the visitor was checking, what pages, anything
that helps agents decide"): the pages in order with reading time, visits and days, phone or computer, the city of the visit, taps
on WhatsApp or call. Never the name, the phone, or their own words, since a buyer's words often carry a name or a number.

A card is named by `ref`, a hash of the lead id, so the board never shows the id that opens the lead in Studio.
Asks (`lead_asks`, written only here): one per agent per lead, free, with an optional note. An agent sees how many agents asked;
the owner sees every ask and gives the lead to one of them, which is an ordinary pass (InboxService.pass_lead, by "board"), and the
others are told it went.

Offers are off (owner, 2026-11-27, docs/plan/agent-network.md): asks used to carry a sealed offer (a fee for the lead, or a share
of the brokerage). Nobody may pay for a higher place, and a fee for passing a buyer may need a MahaRERA agent registration, so new
asks carry none and no screen shows one. Offers already stored stay in `lead_asks` untouched until the owner and a RERA lawyer
decide.

The board is for all of Pune (docs/plan/agent-network.md step 2): every MahaRERA-verified agent sees every open card
(onboarding/verification.py); an agent not verified yet is told why, and sees no cards. Each card says why it fits the viewer,
from the same signals as the owner's shortlist: a fresh listing in the project or the area, or an area they said they cover.
Studio filters on it ("Fits you" / "All Pune"), and on area and BHK.
"""
import hashlib
import re
import logging
from datetime import datetime, timedelta
from typing import Callable, Dict, Iterable, List, Optional

from app.modules.areastats import leadlinks, pages as project_pages
from app.modules.chat import places as chat_places
from app.modules.listings.freshness import freshness_of
from app.modules.onboarding import roles, verification
from app.modules.notifications.service import notify
from app.modules.tracking import contact as contactmod
from app.modules.tracking import abroad, leadcount, live, prospect, scoring
from app.modules.tracking.service import TrackingService, lead_project_slug
from app.modules.tracking.schemas import StageUpdate
from app.modules.tracking.stages import is_closed
from app.modules.tracking.untouched import mark_note
from app.modules.tracking.requirement import KIND_LABEL, NOT_HOMES, TIMELINE_LABEL, bhk_text, budget_text
from app.core import paths

from . import handover, promises
from . import waiting as waiting_mod
from .service import InboxError, InboxService, _lead_digits

log = logging.getLogger(__name__)

MAX_LEADS = 500
DONE = "lead_board_done"   # the owner's "Mark done" per lead (promises.py)
# the viewer id of "View as an agent": an agent who holds nothing and asked for nothing (owner, 2026-10-31: "I cannot view it
# myself, as I am always logged in, I need a third party view")
PREVIEW = "agent-preview"
OUR_NUMBERS = leadcount.OUR_NUMBERS
MAX_NOTE = 200
MANY_PAGES = 5
LIVE_LISTING = ("live", "under_offer")
CHANNEL_WORDS = {"whatsapp": "WhatsApp", "messenger": "Messenger", "instagram": "Instagram", "website": "the website chat"}
_TEST = re.compile(r"\btest", re.I)
MAX_PAGES = 8
NAMES_TTL = timedelta(hours=1)
IST = timedelta(hours=5, minutes=30)
AGENT_PAGES = handover.AGENT_PAGES
_SKIP = handover.SKIP_PAGES
_names: Dict[str, tuple] = {}   # project page slug -> (name, read at, area): a board read every 30 s must not re-read the register
DEMAND_DAYS = 7
DEMAND_TTL = timedelta(minutes=10)
MAX_DEMAND_EVENTS = 50000
_demand: Dict[str, tuple] = {}  # owners key -> (demand, read at)


def _title(slug: str) -> str:
    return slug.replace("-", " ").strip().title()


def _path(e: dict) -> str:
    return (e.get("path") or "").split("?")[0].split("#")[0]


def page_label(path: str, names: Dict[str, str]) -> Optional[str]:
    """A page as a person names it: 'Mansha Phase-II', 'Kharadi projects (2 BHK)', 'Upper Kharadi area guide'. None for pages that
    say nothing about what a buyer wants (an agent's own site, the enquiry form, a short link, our pages for agents)."""
    path = path.split("?")[0].split("#")[0].rstrip("/") or "/"
    if path.startswith(_SKIP) or path.startswith(AGENT_PAGES):
        return None
    fixed = {"/": "Home page", "/projects": "All projects", "/localities": "Areas list", "/news": "News", "/builders": "Builders",
             "/check": "MahaRERA project check", "/insights": "Market insights"}
    if path in fixed:
        return fixed[path]
    parts = path.strip("/").split("/")
    if parts[0] == "projects" and len(parts) >= 3 and parts[1] == "area":
        extra = ("top picks" if parts[3] == "top" else parts[3].upper().replace("-", " ")) if len(parts) > 3 else None
        return f"{_title(parts[2])} projects" + (f" ({extra})" if extra else "")
    if parts[0] == "projects" and len(parts) == 2:
        return names.get(parts[1]) or _title(parts[1])
    if parts[0] == "localities" and len(parts) == 2:
        return f"{_title(parts[1])} area guide"
    if parts[0] in ("1-bhk", "2-bhk", "3-bhk") and len(parts) >= 2:
        return f"{parts[0][0]} BHK in {_title(parts[1])}"
    prefix = {"news": "News", "guides": "Guide", "builders": "Builder"}.get(parts[0])
    if prefix and len(parts) >= 2:
        return f"{prefix}: {_title(parts[-1])}"
    return _title(parts[-1])


def _took(start: datetime, end: datetime) -> str:
    """'40 minutes', '2 hours', '3 days'."""
    mins = max(1, int((end - start).total_seconds() // 60))
    if mins < 60:
        return f"{mins} minute{'s' if mins != 1 else ''}"
    hours = mins // 60
    if hours < 48:
        return f"{hours} hour{'s' if hours != 1 else ''}"
    return f"{hours // 24} days"


def _device(label: Optional[str]) -> Optional[str]:
    low = (label or "").lower()
    if not low:
        return None
    if "ipad" in low or "tablet" in low:
        return "Tablet"
    return "Phone" if ("phone" in low or "android" in low) else "Computer"


def activity(events: List[dict], names: Dict[str, str]) -> dict:
    """What they did on the site, from their events (any order). Robot views are dropped."""
    evs = sorted((e for e in events if not e.get("robot") and isinstance(e.get("ts"), datetime)), key=lambda e: e["ts"])
    views = [e for e in evs if e["type"] in live.VIEW_TYPES]
    pages: Dict[str, dict] = {}
    for e in views:
        label = page_label(_path(e), names)
        if label:
            row = pages.setdefault(label, {"label": label, "read_s": 0})
            row["read_s"] += e.get("read_s") or 0
    last = next((e for e in reversed(views) if e.get("device") or e.get("area")), {})
    return {
        "pages": [{"label": r["label"], "minutes": round(r["read_s"] / 60)} for r in list(pages.values())[:MAX_PAGES]],
        "more_pages": max(0, len(pages) - MAX_PAGES),
        "page_count": len(pages),
        "projects_seen": len({paths.project_slug(_path(e)) for e in views} - {None}),   # either address (core/paths.py)
        "visits": len(live.visits_of(views)),
        "days": len({(e["ts"] + IST).date() for e in views}),
        "read_min": round(sum(e.get("read_s") or 0 for e in views) / 60),
        "device": _device(last.get("device")),
        "city": (last.get("area") or "").split(",")[0] or None,
        "taps": [live.ACTIONS[t] for t in ("whatsapp_click", "call_click", "share") if any(e["type"] == t for e in evs)],
        "enquiries": sum(1 for e in evs if e["type"] == "inquiry"),
        "agent_pages": any(_path(e).startswith(AGENT_PAGES) for e in views),
    }


def ref_of(lead_id: str) -> str:
    return hashlib.sha256(f"lead-board:{lead_id}".encode()).hexdigest()[:12]


def _age(created: datetime, now: datetime) -> str:
    days = (now - created).days
    if days <= 0:
        return "Came in today"
    return "Came in yesterday" if days == 1 else f"Came in {days} days ago"


def _when_ist(at: datetime) -> str:
    """'30 Nov, 5:46 pm' in India time."""
    t = at + IST
    return f"{t.day} {t:%b}, {t:%I:%M %p}".replace(" 0", " ").replace("AM", "am").replace("PM", "pm")


def _fold(v) -> str:
    return str(v or "").strip().casefold()


def fit(row: dict, project: Optional[dict], declared: Iterable[str], listings: List[dict]) -> List[str]:
    """Why this card fits one agent, strongest first; empty when nothing we know says it does. `listings` are the agent's fresh
    live ones, `declared` the areas they said they cover. Missing evidence says nothing, never a guess."""
    areas = {_fold(a): a for a in row["areas"] if _fold(a)}
    regno = _fold((project or {}).get("regno"))
    out = []
    if regno and any(_fold(l.get("rera_no")) == regno for l in listings):
        out.append("You have a listing in this project")
    here = [areas[_fold(l.get("locality"))] for l in listings if _fold(l.get("locality")) in areas]
    if here and not out:
        out.append(f"You have a listing in {here[0]}")
    covered = [areas[d] for d in (_fold(a) for a in declared) if d in areas]
    if covered:
        out.append(f"You cover {covered[0]}")
    return out


def signals(lead: dict, convs: List[dict], act: dict) -> List[str]:
    """Why we think this is a real buyer, strongest first; each one is something that happened, never a guess."""
    out = []
    wrote = [c["channel"] for c in convs for m in (c["doc"].get("messages") or []) if (m.get("role") or "") in contactmod.THEM]
    if wrote:
        n = len(wrote)
        out.append(f"Replied to us on {CHANNEL_WORDS.get(wrote[-1], wrote[-1])}" + (f" ({n} messages)" if n > 1 else ""))
    if any(k.get("outcome") == "answered" for k in lead.get("calls") or []):
        out.append("Picked up our call")
    req = lead.get("requirement") or {}
    told = [w for w, v in (("budget", req.get("budget_min_inr") or req.get("budget_max_inr")), ("BHK", req.get("bhk")),
                           ("when", req.get("timeline"))) if v]
    if told and req.get("source") in ("stated", "mixed"):
        out.append("Told us their " + ", ".join(told) + " themselves")
    if act["days"] > 1:
        out.append(f"Came back on {act['days']} different days")
    if act["enquiries"] > 1:
        out.append(f"Sent {act['enquiries']} enquiries")
    asked = lead.get("asked_projects") or []
    if len(asked) > 1:   # price sheets asked on WhatsApp, each one an enquiry (inbox/clock.py; 6 Dec 2026)
        out.append(f"Asked about {len(asked)} projects on WhatsApp")
    if act["projects_seen"] > 1:
        out.append(f"Compared {act['projects_seen']} projects")
    elif act["page_count"] >= MANY_PAGES:
        out.append(f"Read {act['page_count']} pages on the site")
    if act["taps"]:
        out.append(", ".join(act["taps"]))
    # "No number yet: reached us on WhatsApp" read as a contradiction (owner review, 18 Dec 2026): the source is where they came
    # from, often a shared WhatsApp link, not where they wrote to us
    out.append("Left a mobile number" if contactmod.wa_digits(lead.get("phone")) else "No number yet (came from "
               + (handover.source_text(lead) if lead.get("source") else "the website") + ")")
    return out


def unit_of(lead: dict, project: Optional[dict] = None) -> Optional[str]:
    """"Shop", "Office" or "Shop or office" for a lead who is not after a home: what they said, else the project they asked about
    sells no home. None for a home buyer (their BHK says it)."""
    kind = (lead.get("requirement") or {}).get("unit_kind")
    if kind not in NOT_HOMES and kind != "home" and (project or {}).get("use") == "commercial":
        kind = "commercial"
    return KIND_LABEL.get(kind)


def card(lead: dict, project: Optional[dict], convs: List[dict], events: List[dict], names: Dict[str, str], now: datetime) -> dict:
    """What an agent sees of one lead. Pure: the caller reads the lead, its project page brief, its chats, its events and the
    names of the project pages in them."""
    req = lead.get("requirement") or {}
    # an area as the Pune place it names ("Kamshey Na Plots" is Kamshet); an answer naming no place is left out (5 Dec 2026: answers
    # saved word for word before the chat read them as places showed as areas on the board)
    said = [chat_places.area_in_reply(str(a)) for a in req.get("localities") or []]
    areas = list(dict.fromkeys(([project["area"]] if project and project.get("area") else [])
                               + [a for a in said if a and a != chat_places.OTHER]))
    value = scoring.of(lead, now)
    act = activity(events, names)
    sig = signals(lead, convs, act)
    # nobody on our side has reached them, or their last message is unanswered: since when (a callback that waited 3 days read
    # only "Came in 3 days ago", 5 Dec 2026 review)
    st = contactmod.state_of(lead, convs)
    waiting = st["at"] if st["state"] in ("not_contacted", "waiting_you") and isinstance(st.get("at"), datetime) else None
    unit = unit_of(lead, project)
    bhk, budget, when = unit or bhk_text(req.get("bhk")), budget_text(req.get("budget_min_inr"), req.get("budget_max_inr")), TIMELINE_LABEL.get(req.get("timeline") or "")
    return {
        "ref": ref_of(lead["_id"]),
        "project": project["name"] if project else None,
        "areas": areas,
        "bhk": bhk,   # "2 BHK", or "Shop", "Office", "Shop or office"
        "budget": budget,
        "when": when,
        # nothing known of what they want (no project, area, size, budget or date): a number to call, shown below real buyers
        "contact_only": not (project or areas or bhk or budget or when),
        "waiting_since": waiting,
        "waiting": f"Waiting since {_when_ist(waiting)}" if waiting else None,
        "paying": handover.FINANCING_LABEL.get(req.get("financing") or ""),
        "wants": handover.ask_of(lead.get("message"))["want"],
        "came_from": handover.source_text(lead),
        "age": _age(lead["created_at"], now),
        "created_at": lead["created_at"],
        "last_active_at": scoring.buyer_at(lead),   # "active 3h ago" is the buyer, not our note on them
        "temperature": scoring.heat(lead, now),
        "abroad": abroad.of(lead.get("phone"), events),
        # called = a call to them was answered (a person spoke with them); replied = they wrote back to our message (2026-10-31: five
        # leads read "spoke with us" for replying "Yes" or "Katraj" to our WhatsApp bot, and nobody had called any of them)
        "genuine": ("called" if any(k.get("outcome") == "answered" for k in lead.get("calls") or [])
                    else "replied" if sig[0].startswith("Replied")
                    else "number" if contactmod.wa_digits(lead.get("phone")) else "no_number"),
        "signals": sig,
        "activity": {k: v for k, v in act.items() if k != "agent_pages"},
        # they opened our pages for agents: worth a look before paying for it (an agent trying the form, not a buyer)
        "caution": "Also opened our pages for agents: may be an agent, not a buyer" if act["agent_pages"] else None,
    }


def _wants_something(lead: dict) -> bool:
    """A BHK, budget, area or date they gave. A comment's text alone is not one (the Studio Leads list draws the same line)."""
    req = {k: v for k, v in (lead.get("requirement") or {}).items() if k != "source"}
    return any(req.values())


def _on_board(lead: dict) -> bool:
    return (lead.get("stage") != "won" and isinstance(lead.get("created_at"), datetime) and isinstance(lead.get("last_activity_at"), datetime)
            and (bool(contactmod.wa_digits(lead.get("phone"))) or _wants_something(lead)))


async def mark_done(db, lead_id: str, by: str, note: str, now: datetime) -> None:
    """The one writer of `lead_board_done`: what the buyer waited for was done (sent, called, booked), by whom and how. The board's
    "Mark done" and Act now's (inbox/desk.py, for the lead's holder too) both come here."""
    col = db.get_collection(DONE)
    if await col.find_one({"_id": lead_id}):
        await col.update_one({"_id": lead_id}, {"$set": {"at": now, "by": by, "note": note}})
    else:
        await col.insert_one({"_id": lead_id, "at": now, "by": by, "note": note})


class LeadBoard:
    def __init__(self, db, inbox: InboxService, owners: Iterable[str], now: Optional[Callable[[], datetime]] = None):
        self.db, self.inbox, self.owners = db, inbox, [o for o in owners if o]
        self.now = now or datetime.utcnow

    def c(self, name: str):
        return self.db.get_collection(name)

    def is_owner(self, user_id: str) -> bool:
        return user_id in self.owners

    async def _leads(self) -> List[dict]:
        rows = await self.c("contacts").find({"$or": [{"agent_id": {"$in": self.owners}}, {"passed_by": {"$in": self.owners}}]}).sort(
            "created_at", -1).limit(MAX_LEADS).to_list(MAX_LEADS)
        rows = [r for r in rows if _on_board(r)]
        off = {d["_id"] for d in await self.c("lead_board_off").find({"_id": {"$in": [r["_id"] for r in rows]}}).to_list(MAX_LEADS)}
        known = await self._known_numbers()
        # an enquiry from a signed-in Studio browser (its events are marked staff) is one of us trying the form; a passed lead
        # was looked at when it was passed, so only its number counts
        own = [r["_id"] for r in rows if not r.get("passed_by")]
        staff = {e["contact_id"] for e in await self.c("events").find(
            {"contact_id": {"$in": own}, "staff": True}, {"contact_id": 1}).to_list(MAX_LEADS * 20)}

        def test(r: dict) -> bool:
            return not leadcount.is_lead(r, known) or not r.get("passed_by") and r["_id"] in staff
        return [r for r in rows if r["_id"] not in off and not test(r)]

    async def _project_names(self, events: List[dict]) -> Dict[str, str]:
        """The names shown on the project pages in these events; one register read per slug an hour."""
        now = self.now()
        slugs = {s for s in (paths.project_slug(_path(e)) for e in events) if s}
        for slug in slugs:
            if slug not in _names or now - _names[slug][1] > NAMES_TTL:
                brief = await project_pages.chat_brief(self.db, slug)
                _names[slug] = (brief["name"] if brief else None, now, brief.get("area") if brief else None)
        return {slug: _names[slug][0] for slug in slugs if _names[slug][0]}

    async def _area_of(self, path: str) -> Optional[str]:
        """The area a page is about: a project page's area, an area list or an area guide; None for other pages."""
        parts = path.split("?")[0].strip("/").split("/")
        if len(parts) >= 3 and parts[:2] == ["projects", "area"]:
            return _title(parts[2])
        if len(parts) == 2 and parts[0] == "localities":
            return _title(parts[1])
        if len(parts) == 2 and parts[0] == "projects":
            await self._project_names([{"path": path}])
            return (_names.get(parts[1]) or (None, None, None))[2]
        return None

    async def demand(self) -> dict:
        """What buyers did on our pages in the last DEMAND_DAYS, from the events (robots and our own signed-in browsers left out):
        people who read our pages, enquiries sent, and per area the people who read its pages and the enquiries made on them
        (owner, 2026-10-31: the board should look like a working system; this is the real activity behind it, never made up)."""
        now = self.now()
        key = ",".join(sorted(self.owners))
        if key in _demand and now - _demand[key][1] < DEMAND_TTL:
            return _demand[key][0]
        since = now - timedelta(days=DEMAND_DAYS)
        rows = await self.c("events").find({"agent_id": {"$in": self.owners}, "ts": {"$gte": since},
                                            "type": {"$in": live.VIEW_TYPES + ["inquiry"]}},
                                           {"anon_id": 1, "path": 1, "type": 1, "robot": 1, "staff": 1}).to_list(MAX_DEMAND_EVENTS)
        skip = {e.get("anon_id") for e in rows if e.get("robot") or e.get("staff")}
        rows = [e for e in rows if e.get("anon_id") and e["anon_id"] not in skip]
        readers: Dict[str, set] = {}
        asked: Dict[str, int] = {}
        for e in rows:
            area = await self._area_of(_path(e))
            if not area:
                continue
            if e["type"] == "inquiry":
                asked[area] = asked.get(area, 0) + 1
            else:
                readers.setdefault(area, set()).add(e["anon_id"])
        areas = [{"area": a, "readers": len(r), "enquiries": asked.get(a, 0)} for a, r in readers.items()]
        out = {"days": DEMAND_DAYS,
               "visitors": len({e["anon_id"] for e in rows if e["type"] != "inquiry"}),
               "enquiries": sum(1 for e in rows if e["type"] == "inquiry"),
               "areas": sorted(areas, key=lambda r: (-r["readers"], -r["enquiries"], r["area"]))[:8]}
        _demand[key] = (out, now)
        return out

    async def _known_numbers(self) -> set:
        """Every number that is ours or an agent's (tracking.leadcount, the one lead definition every report uses)."""
        return await leadcount.known_numbers(self.db)

    async def remove(self, owner_id: str, ref: str) -> dict:
        """The owner takes a lead off the board (a test, or one they keep for themselves). Open asks on it close quietly."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner removes leads", 403)
        lead = await self._find(ref)
        now = self.now()
        await self.c("lead_board_off").insert_one({"_id": lead["_id"], "by": owner_id, "at": now})
        for a in await self.c("lead_asks").find({"lead_id": lead["_id"], "status": "open"}).to_list(200):
            await self.c("lead_asks").update_one({"_id": a["_id"]}, {"$set": {"status": "removed", "closed_at": now}})
        return {"ok": True}

    async def _find(self, ref: str) -> dict:
        lead = next((r for r in await self._leads() if ref_of(r["_id"]) == ref), None)
        if lead is None:
            raise InboxError("This lead is no longer on the board", 404)
        return lead

    async def cards(self, viewer: str) -> dict:
        """The board for one viewer, newest lead first. An agent sees their own ask and how many asked; the owner sees every ask
        with the offer, and the lead id to open it."""
        owner = self.is_owner(viewer)
        me = None
        if not owner and viewer != PREVIEW:
            me = await self.c("agent_public_profiles").find_one({"agent_id": viewer})
            locked = self._locked(me)
            if locked:
                return {"items": [], "owner": False, "preview": False, "locked": locked}
        leads = await self._leads()
        now = self.now()
        declared, listings = await self._fit_evidence(me, now) if me else ([], [])
        convs = await contactmod.conversations_by_lead(self.db, leads)
        ids = [r["_id"] for r in leads]
        # their events: those tied to the lead, and the same browsers' visits that were not (before the enquiry on another page,
        # or after it)
        events: Dict[str, List[dict]] = {i: [] for i in ids}
        by_anon = {a: r["_id"] for r in leads for a in r.get("anon_ids") or []}
        rows = await self.c("events").find({"$or": [{"contact_id": {"$in": ids}}, {"anon_id": {"$in": list(by_anon)}}]}, {
            "contact_id": 1, "anon_id": 1, "path": 1, "type": 1, "ts": 1, "last_seen": 1, "read_s": 1, "device": 1, "area": 1,
            "network": 1, "staff": 1, "robot": 1}).to_list(20000)
        for e in rows:
            lid = e.get("contact_id") if e.get("contact_id") in events else by_anon.get(e.get("anon_id"))
            if lid in events:
                events[lid].append(e)
        names = await self._project_names(rows)
        asks: Dict[str, List[dict]] = {i: [] for i in ids}
        for a in await self.c("lead_asks").find({"lead_id": {"$in": ids}, "status": "open"}).to_list(2000):
            asks[a["lead_id"]].append(a)
        agents = await self._names({a["agent_id"] for rows in asks.values() for a in rows}) if owner else {}
        if owner:
            # what each buyer is waiting on us for (promises.py): open WhatsApp waits, and the owner's "Mark done" marks
            waits: Dict[str, List[dict]] = {i: [] for i in ids}
            for w in await self.c(waiting_mod.COLLECTION).find({"lead_id": {"$in": ids}, "resolved_at": None}).to_list(MAX_LEADS):
                waits[w["lead_id"]].append(w)
            marks = {d["_id"]: d for d in await self.c(DONE).find({"_id": {"$in": ids}}).to_list(MAX_LEADS)}
            done = {i: d["at"] for i, d in marks.items()}
            holders = await self._names({r["agent_id"] for r in leads if r["agent_id"] not in self.owners}
                                        | {k["by"] for r in leads for k in (r.get("calls") or []) + (r.get("notes") or []) if k.get("by")})
            today = promises.day_of(now)
            # the project page each lead is about: name, full address and its price range (leadlinks; one read for all)
            links = await leadlinks.page_links(self.db, [lead_project_slug(r) for r in leads], now)
        out = []
        for lead in leads:
            project = await self.inbox.project_of(lead)
            row = card(lead, project, convs[lead["_id"]], events[lead["_id"]], names, now)
            row["fit"] = fit(row, project, declared, listings) if me else []
            mine = next((a for a in asks[lead["_id"]] if a["agent_id"] == viewer), None)
            # given from the board to another agent: the others see how fast it went, and cannot ask any more
            h = lead.get("handover") or {}
            row["given"] = (f"Given to an agent {_took(lead['created_at'], h['at'])} after it came in"
                            if h.get("by") == "board" and isinstance(h.get("at"), datetime) and lead["agent_id"] != viewer and not owner
                            else None)
            row["asked"] = len(asks[lead["_id"]])
            row["mine"] = self._ask_view(mine) if mine else None
            if owner:
                row["lead_id"] = lead["_id"]
                views = [e["ts"] for e in events[lead["_id"]] if e.get("type") in live.VIEW_TYPES and isinstance(e.get("ts"), datetime) and not e.get("robot")]
                req = promises.open_request(lead, convs[lead["_id"]], waits[lead["_id"]], done.get(lead["_id"]), now)
                closed = is_closed(lead) or bool(lead.get("not_a_lead"))
                row["request"] = None if closed else req
                row["holder"] = holders.get(lead["agent_id"]) if lead["agent_id"] not in self.owners else None
                row["stage"] = ("closed" if closed else "act" if req else "contact" if row["contact_only"]
                                else "agent" if row["holder"] else "open")
                row["new_today"] = promises.day_of(lead["created_at"]) == today
                row["came_in"] = _when_ist(lead["created_at"])
                row["not_a_lead"] = (lead.get("not_a_lead") or {}).get("reason")
                link = links.get(lead_project_slug(lead) or "")
                row["project_url"] = (link or {}).get("url") or (project or {}).get("url")
                row["project_name"] = (link or {}).get("name") or row["project"]
                row["project_price"] = (link or {}).get("price")
                row["project_use"] = (link or {}).get("use") or (project or {}).get("use")
                row["rank"] = prospect.rank(lead, row["project_price"])
                # the lead's own status, who it was passed to, and whether anyone reached the buyer (owner, 5 Dec 2026), in the words
                # Studio's Leads list uses (tracking/contact.state_of)
                row["status"] = lead.get("stage") or "new"
                row["contact"] = contactmod.state_of(lead, convs[lead["_id"]])
                row["reached"] = promises.reached(lead, convs[lead["_id"]])
                h = lead.get("handover") or {}
                row["passed"] = ({"to": row["holder"] or "an agent", "at": lead.get("passed_at") or h.get("at"), "by": h.get("by")}
                                 if lead.get("passed_by") else None)
                row["history"] = promises.history(lead, convs[lead["_id"]], activity(events[lead["_id"]], names), min(views, default=None),
                                                  holders, self.owners, marks.get(lead["_id"]))
                row["asks"] = [{**self._ask_view(a), "agent_id": a["agent_id"], "agent_name": agents.get(a["agent_id"], "Agent")}
                               for a in sorted(asks[lead["_id"]], key=lambda a: a["at"])]
            out.append(row)
        # real buyers first, for the owner high value first and small budgets last, newest first within each (a stable sort)
        out.sort(key=lambda r: (r["contact_only"], r.get("rank", 1)))
        new_week = sum(1 for r in leads if now - r["created_at"] <= timedelta(days=DEMAND_DAYS))
        result = {"items": out, "owner": owner, "preview": viewer == PREVIEW, "demand": {**await self.demand(), "new_leads": new_week}}
        if owner:
            result["totals"] = promises.totals(out, {r["_id"]: r for r in leads}, self.owners, now, DEMAND_DAYS)
        return result

    async def done(self, owner_id: str, ref: str, note: str = "") -> dict:
        """The owner marks what a buyer was waiting for as done (sent it, called them, booked it): it leaves Act now until they ask
        again. Kept in `lead_board_done` (written only here), one mark per lead, the latest, with the owner's note saying what was
        done (5 Dec 2026: every change on a lead says what happened)."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner marks leads done", 403)
        note = " ".join((note or "").split())[:300]
        if not note:
            raise InboxError("Write a short note saying what was done", 422)
        lead = await self._find(ref)
        now = self.now()
        await mark_done(self.db, lead["_id"], owner_id, note, now)
        # on the lead too, as Act now's does: "Ringing" kept only here left the lead reading "nobody has called" (27 Dec 2026)
        await TrackingService(self.db, now=self.now).update_stage(lead["agent_id"], lead["_id"], StageUpdate(note=mark_note(lead, note)), by=owner_id)
        return {"ok": True, "at": now}

    async def remove_call(self, owner_id: str, ref: str, at: datetime, note: str) -> dict:
        """The owner takes out a call logged by mistake (5 Dec 2026: a "No answer" nobody made read as "Person called" and
        "Contacted" on a buyer nobody had called). The call moves to `calls_removed` with who removed it and why; when that call is
        what made the lead Contacted (its status change, or `contacted_at` at the call's time) and no other call is left, the lead
        goes back to the status it had, with the change and the note on the lead."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner removes a call", 403)
        note = " ".join((note or "").split())[:300]
        if not note:
            raise InboxError("Write a short note saying why the call is wrong", 422)
        lead = await self._find(ref)
        at = at.replace(tzinfo=None) - (at.utcoffset() or timedelta(0)) if at.tzinfo else at
        calls = lead.get("calls") or []
        hit = next((k for k in calls if isinstance(k.get("ts"), datetime) and abs((k["ts"] - at).total_seconds()) < 1), None)
        if hit is None:
            raise InboxError("That call is not on the lead any more", 404)
        now = self.now()
        rest = [k for k in calls if k is not hit]
        sets: dict = {"calls": rest, "last_activity_at": now}
        push: dict = {"calls_removed": {**hit, "removed_at": now, "removed_by": owner_id, "removed_note": note},
                      "notes": {"text": f"Removed a wrong call entry: {note}", "ts": now, "stage": lead.get("stage") or "new", "by": owner_id}}
        made = next((ch for ch in lead.get("stage_changes") or [] if ch.get("why") == "call logged"
                     and isinstance(ch.get("at"), datetime) and abs((ch["at"] - hit["ts"]).total_seconds()) < 1), None)
        was = (made or {}).get("from") or ("new" if isinstance(lead.get("contacted_at"), datetime)
                                            and abs((lead["contacted_at"] - hit["ts"]).total_seconds()) < 1 else None)
        if was and not rest and lead.get("stage") == "contacted":
            sets["stage"] = was
            push["stage_changes"] = {"from": "contacted", "to": was, "at": now, "by": owner_id, "why": "wrong call entry removed", "note": note}
            push["notes"]["stage"] = was
        upd: dict = {"$set": sets, "$push": push}
        if "stage" in sets and was == "new":
            upd["$unset"] = {"contacted_at": ""}
        await self.c("contacts").update_one({"_id": lead["_id"]}, upd)
        return {"ok": True, "stage": sets.get("stage") or lead.get("stage")}

    @staticmethod
    def _ask_view(a: dict) -> dict:
        # an offer stored before 2026-11-27 stays in lead_asks and is never shown (offers are off: see the module docstring)
        return {"note": a.get("note"), "at": a["at"]}

    @staticmethod
    def _locked(profile: Optional[dict]) -> Optional[dict]:
        """Why an agent cannot see the board yet, or None when they can: only MahaRERA-verified agents see it."""
        if verification.is_verified(profile):
            return None
        status = verification.status_of(profile) if profile else "pending"
        if not profile or not verification.number_of(profile):
            reason = "Add your MahaRERA agent number to your profile. We check it on the MahaRERA register, then the board opens."
        elif status == "rejected":
            reason = "We could not match your MahaRERA agent number on the register. Check the number on your profile, or message us."
        else:
            reason = "We are checking your MahaRERA agent number on the register. The board opens as soon as it is verified."
        return {"status": status, "reason": reason}

    async def _fit_evidence(self, profile: dict, now: datetime):
        """The areas the agent said they cover, and their fresh live listings (the shortlist's signals)."""
        b = profile.get("branding_data") or {}
        declared = list(b.get("areas") or profile.get("areas") or [])
        rows = await self.c("listings").find({"agent_id": profile["agent_id"], "status": {"$in": list(LIVE_LISTING)}}).to_list(500)
        # a listing with no date is not fresh evidence (the shortlist draws the same line)
        return declared, [r for r in rows if freshness_of(r, now)[1] is not None and freshness_of(r, now)[0] == "fresh"]

    async def _names(self, agent_ids) -> Dict[str, str]:
        """Agents by their page's name; anyone else on the team (presales, sales without a page) by their account's name."""
        ids = list(agent_ids)
        rows = await self.c("agent_public_profiles").find({"agent_id": {"$in": ids}}).to_list(500)
        out = {str(p["agent_id"]): self.inbox._agent_name(p) for p in rows}
        rest = [i for i in ids if i and str(i) not in out]
        return {**(await roles.names(self.db, rest) if rest else {}), **out}

    async def ask(self, agent_id: str, ref: str, note: Optional[str] = None) -> dict:
        """A verified agent asks for a lead, free (asking again changes their note). The owner gets a Studio alert."""
        if self.is_owner(agent_id):
            raise InboxError("These are your own leads. Give one to an agent from its card.", 409)
        prof = await self.inbox._live_agent(agent_id)   # a lead can only be passed to an agent with a live page
        locked = self._locked(prof)
        if locked:
            raise InboxError(locked["reason"], 403)
        lead = await self._find(ref)
        owner = self._owner_of(lead)
        now = self.now()
        rid = f"{lead['_id']}:{agent_id}"
        doc = {"lead_id": lead["_id"], "owner_id": owner, "agent_id": agent_id, "status": "open",
               "offer_kind": "none", "offer_value": None, "note": (note or "").strip()[:MAX_NOTE] or None, "at": now}
        if await self.c("lead_asks").find_one({"_id": rid}):
            await self.c("lead_asks").update_one({"_id": rid}, {"$set": doc})
        else:
            await self.c("lead_asks").insert_one({"_id": rid, **doc})
        row = card(lead, await self.inbox.project_of(lead), [], [], {}, now)
        what = " · ".join(p for p in (row["bhk"], row["project"] or ", ".join(row["areas"][:2])) if p) or "a buyer"
        await notify(self.db, owner, "lead_asked", f"{self.inbox._agent_name(prof)} asked for the lead ({what}).",
                     {"screen": "/studio/lead-board?tab=asks", "lead_id": lead["_id"]}, now)
        return self._ask_view(doc)

    def _owner_of(self, lead: dict) -> str:
        """The owner whose lead it is: the account it is in, or the one that passed it on."""
        return lead["agent_id"] if lead["agent_id"] in self.owners else lead.get("passed_by") or lead["agent_id"]

    async def agents(self, owner_id: str) -> List[dict]:
        """The live agents the owner can send the board to from their own WhatsApp (owner, 2026-10-31: "if I send from my personal
        number, how will I get the agent list; there should be a button to select agents"), with their WhatsApp digits, how many
        listings they have (the ones with none are who the board is for) and whether they asked for a lead yet."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner sends the board", 403)
        rows = []
        for a in await self.inbox.agents(owner_id):
            prof = await self.c("agent_public_profiles").find_one({"agent_id": a["agent_id"]}) or {}
            digits = _lead_digits(prof)
            if not digits:
                continue
            rows.append({"agent_id": a["agent_id"], "name": a["name"], "first_name": (prof.get("agent_name") or a["name"]).split()[0].title(),
                         "whatsapp": digits, "listings": await self.c("listings").count_documents({"agent_id": a["agent_id"]}),
                         "asked": await self.c("lead_asks").count_documents({"agent_id": a["agent_id"]})})
        return sorted(rows, key=lambda r: (r["listings"] > 0, r["name"].lower()))

    async def withdraw(self, agent_id: str, ref: str) -> dict:
        lead = await self._find(ref)
        await self.c("lead_asks").delete_one({"_id": f"{lead['_id']}:{agent_id}", "status": "open"})
        return {"ok": True}

    async def decline(self, owner_id: str, ref: str, agent_id: str) -> dict:
        """The owner says no to one agent's ask (Studio's "Agents asked" tab): the ask closes as declined, the lead stays on the
        board for others, and the agent gets a Studio alert so they are not left waiting."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner declines asks", 403)
        lead = await self._find(ref)
        rid = f"{lead['_id']}:{agent_id}"
        if not await self.c("lead_asks").find_one({"_id": rid, "status": "open"}):
            raise InboxError("That agent has no open ask on this lead", 404)
        now = self.now()
        await self.c("lead_asks").update_one({"_id": rid}, {"$set": {"status": "declined", "closed_at": now}})
        await notify(self.db, agent_id, "lead_ask_closed",
                     "A lead you asked for on the lead board is not coming to you this time. New leads come up on the board every day.",
                     {"screen": "/studio/lead-board"}, now)
        log.info("lead board: ask on %s by %s declined", lead["_id"], agent_id)
        return {"ok": True}

    async def give(self, owner_id: str, ref: str, agent_id: str) -> dict:
        """The owner gives the lead to an agent who asked: the usual pass (lead, chats, card on WhatsApp); every other ask on it
        closes and those agents get a Studio alert."""
        if not self.is_owner(owner_id):
            raise InboxError("Only the owner gives leads", 403)
        lead = await self._find(ref)
        passed = lead["agent_id"] not in self.owners
        if not passed and lead["agent_id"] != owner_id or passed and lead.get("passed_by") != owner_id:
            raise InboxError("This lead is in another owner account", 409)
        chosen = await self.c("lead_asks").find_one({"_id": f"{lead['_id']}:{agent_id}", "status": "open"})
        if not chosen:
            raise InboxError("That agent has not asked for this lead", 404)
        now = self.now()
        if lead["agent_id"] == agent_id:
            # they had it from before: it stays with them, now as given from the board
            await self.c("contacts").update_one({"_id": lead["_id"]}, {"$set": {"handover.by": "board", "handover.at": now}})
            name = (await self._names([agent_id])).get(agent_id, "the agent")
            result = {"passed_to": name, "lead_id": lead["_id"], "card": {"text": "", "lines": [], "missing": []},
                      "whatsapp_status": None, "whatsapp_error": None, "rule_added": None, "whatsapp_url": None}
        else:
            # a lead passed before moves on from the agent who has it, and stays the owner's pass (Leads > Passed)
            result = await self.inbox.pass_lead(lead["agent_id"], lead["_id"], agent_id, by="board")
            if passed:
                await self.c("contacts").update_one({"_id": result["lead_id"]}, {"$set": {"passed_by": owner_id}})
        for a in await self.c("lead_asks").find({"lead_id": lead["_id"], "status": "open"}).to_list(200):
            won = a["agent_id"] == agent_id
            await self.c("lead_asks").update_one({"_id": a["_id"]}, {"$set": {"status": "given" if won else "closed", "closed_at": now}})
            if not won:
                await notify(self.db, a["agent_id"], "lead_ask_closed",
                             "A lead you asked for on the lead board went to another agent. New leads come up on the board every day.",
                             {"screen": "/studio/lead-board"}, now)
        log.info("lead board: %s given to %s", lead["_id"], agent_id)
        return result
