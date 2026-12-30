"""What the Studio assistant reads that Studio's own screens do not give it in a safe form (the assistant's list, 5 Dec 2026: "to
review the bot I had to log into the server and read raw database records ... I accidentally pulled a buyer's name and number").

Every route here only reads, and is on the allowlist as `read`. Nothing a buyer is (name, phone, email) leaves: chats are cut to
their words with names and numbers masked (`scrub`), leads are named by the board's `ref` (a hash), never their id.
  GET /assistant/conversations   chats by channel and date, needs a person or the bot's fallback reply, words masked
  GET /assistant/followups       what buyers wait on us for, longest first (inbox/promises.py)
  GET /assistant/board           the owner's lead board rows, without the history
  GET /assistant/leads/{ref}     one lead: its row and what happened, who did each step, words masked
  GET /assistant/visits          who is on the site now and today's visits step by step, a lead named by its ref, never its name
  GET /assistant/lead-stats      leads per day by where they came from, with the one lead definition (tracking/leadcount.py)
  GET /assistant/agents          agents with their MahaRERA number, check status and listings
  GET /assistant/rera-check      a MahaRERA agent number's shape, whose it is here, and the register's search link
  GET /assistant/bot-quality     per day: buyer messages, the bot's fallback replies, buttons it did not act on, hand-offs
  GET /assistant/plans-missing   project pages with no floor plan or no photo, in the area pages' order (seo/plansmissing.py)
"""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

from fastapi import APIRouter, Depends, HTTPException

from app.core.database import get_database
from app.models.user import User
from app.modules.inbox import handover
from app.modules.inbox.board import LeadBoard, ref_of
from app.modules.inbox.router import get_board
from app.modules.onboarding import verification
from app.modules.onboarding import roles
from app.modules.tracking import leadcount
from app.modules.tracking.live import build_live
from app.modules.tracking.service import TrackingService
from app.modules.knowledge.review import STATUSES
from app.modules.seo import plansmissing
from app.modules.whatsapp import brain as wa_brain
from app.modules.whatsapp import checkin as wa_checkin
from app.modules.whatsapp import writer_replay

from .router import owner_only

router = APIRouter()

IST = timedelta(hours=5, minutes=30)
MAX_TEXT = 300
MAX_DAYS = 31
# the bot's "I cannot answer this" replies, every language: a fallback, whatever it said around it
FALLBACKS = tuple(t for d in (wa_brain.NOT_IN_POST, wa_brain.PERSON_WILL_ANSWER) for t in d.values())
# buttons a person taps on our templates; one followed by a fallback was ignored (2 Dec: an agent's Boost got "team will reply")
BUTTONS = tuple(wa_checkin.BUTTONS) + ("Boost", "Keep", "Remove")
REGISTER_SEARCH = "https://maharera.maharashtra.gov.in/"   # Registration > Agents search; its search is not read by code

_DIGITS = re.compile(r"(?:\+?\d[\d\s\-]{3,}\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_GREETING = re.compile(r"\b(Namaste|Namaskar|Hi|Hello|Dear)\s+([A-Za-z][\w.]*)(\s+ji)?\b")


def scrub(text: Optional[str], names: Iterable[str] = ()) -> str:
    """A message without who sent it: numbers of 5 digits or more, emails, the greeting's name and the given names masked."""
    out = _EMAIL.sub("[email]", str(text or ""))
    out = _DIGITS.sub(lambda m: "[number]" if sum(ch.isdigit() for ch in m.group(0)) >= 5 else m.group(0), out)
    out = _GREETING.sub(lambda m: f"{m.group(1)} [name]{m.group(3) or ''}", out)
    for n in {w for name in names for w in str(name or "").split() if len(w) >= 3}:
        out = re.sub(rf"\b{re.escape(n)}\b", "[name]", out, flags=re.I)
    out = " ".join(out.split())
    return out if len(out) <= MAX_TEXT else out[:MAX_TEXT - 1] + "…"


def is_fallback(text: Optional[str]) -> bool:
    t = str(text or "")
    return any(f in t for f in FALLBACKS)


def _cref(cid: str) -> str:
    return hashlib.sha256(f"chat:{cid}".encode()).hexdigest()[:10]


def _since(days: int, now: datetime) -> datetime:
    return now - timedelta(days=max(1, min(days, MAX_DAYS)))


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def get_db():
    return get_database()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)   # Mongo stores naive UTC


CHANNELS = {"whatsapp": "whatsapp_conversations", "website": "chat_sessions", "dm": "dm_conversations"}


def chat_view(channel: str, doc: dict, since: datetime) -> dict:
    """One chat as the assistant reads it: no name or number, its messages in the window with each side's words masked."""
    names = [doc.get("name"), (doc.get("data") or {}).get("name")]
    msgs = [m for m in doc.get("messages") or [] if isinstance(m.get("ts"), datetime) and _naive(m["ts"]) >= since]
    data = doc.get("data") or {}
    return {
        "ref": _cref(str(doc["_id"])), "channel": channel if channel != "dm" else (doc.get("platform") or "dm"),
        "lead_ref": ref_of(doc["lead_id"]) if doc.get("lead_id") else None,
        "role": doc.get("role") or "buyer", "updated_at": doc.get("updated_at"),
        "needs_human": bool(doc.get("needs_human") or data.get("needs_human")),
        "opted_out": bool(doc.get("opted_out")), "not_a_lead": (doc.get("not_a_lead") or {}).get("reason"),
        "about": (doc.get("context") or {}).get("title") or None,
        "fallbacks": sum(1 for m in msgs if m.get("role") == "bot" and is_fallback(m.get("text"))),
        "messages": [{"at": m["ts"], "from": {"user": "buyer", "bot": "bot", "assistant": "bot"}.get(m.get("role"), "team" if
                      m.get("sent_by") not in ("auto", "materials") else "auto"),
                      "text": scrub(m.get("text"), names), "fallback": m.get("role") == "bot" and is_fallback(m.get("text"))}
                     for m in msgs],
    }


async def conversations(db, since: datetime, channel: str = "all", needs_human: Optional[bool] = None,
                        fallback: Optional[bool] = None, limit: int = 40) -> List[dict]:
    out: List[dict] = []
    for ch, col in CHANNELS.items():
        if channel not in ("all", ch):
            continue
        for d in await db.get_collection(col).find({"updated_at": {"$gte": since}}).sort("updated_at", -1).to_list(500):
            v = chat_view(ch, d, since)
            if not v["messages"] or (needs_human is not None and v["needs_human"] != needs_human) \
                    or (fallback is not None and bool(v["fallbacks"]) != fallback):
                continue
            out.append(v)
    out.sort(key=lambda v: v["updated_at"] or since, reverse=True)
    return out[:max(1, min(limit, 200))]


ROW_KEYS = ("ref", "project_name", "project_url", "project_price", "areas", "bhk", "budget", "when", "temperature", "came_from",
            "came_in", "stage", "status", "holder", "passed", "reached", "contact", "request", "contact_only", "not_a_lead", "new_today")


def board_row(r: dict, now: datetime) -> dict:
    """An owner board row without the lead id or the buyer's words; the wait as text."""
    row = {k: r.get(k) for k in ROW_KEYS}
    req = r.get("request")
    if req:
        row["request"] = {k: req[k] for k in ("kind", "label", "at", "action", "broken")}
        mins = int((now - _naive(req["at"])).total_seconds() // 60)
        row["request"]["waited"] = f"{mins // 1440} d {mins % 1440 // 60} h" if mins >= 1440 else f"{mins // 60} h" if mins >= 60 else f"{mins} min"
        row["request"]["late"] = mins > 12 * 60
    return row


async def owner_rows(board: LeadBoard, owner_id: str) -> List[dict]:
    got = await board.cards(owner_id)
    if not got.get("owner"):
        raise HTTPException(403, "The board's owner view is the owner's")
    return got["items"]


async def lead_stats(db, owners: List[str], since: datetime, now: datetime) -> dict:
    """Leads per India day by channel and by source, with the one definition every report uses, and the contact-only and wrong
    numbers among them."""
    known = await leadcount.known_numbers(db)
    rows = await db.get_collection("contacts").find({"$or": [{"agent_id": {"$in": owners}}, {"passed_by": {"$in": owners}}],
                                                     "created_at": {"$gte": since}}).to_list(5000)
    days: Dict[str, dict] = {}
    d = (since + IST).date()
    while d <= (now + IST).date():
        days[d.isoformat()] = {"date": d.isoformat(), "leads": 0, "by_channel": {}, "by_source": {}, "contact_only": 0, "wrong_number": 0}
        d += timedelta(days=1)
    for c in rows:
        if not leadcount.is_lead(c, known):
            continue
        day = days.get((c["created_at"] + IST).date().isoformat())
        if day is None:
            continue
        day["leads"] += 1
        ch, src = leadcount.channel_of(c), handover.source_text(c)
        day["by_channel"][ch] = day["by_channel"].get(ch, 0) + 1
        day["by_source"][src] = day["by_source"].get(src, 0) + 1
        req = {k: v for k, v in (c.get("requirement") or {}).items() if k not in ("source", "field_sources")}
        if not any(req.values()) and not c.get("project_slug") and not handover.ask_of(c.get("message"))["topic"]:
            day["contact_only"] += 1
        if (c.get("not_a_lead") or {}).get("reason") == "wrong_number":
            day["wrong_number"] += 1
    total = sum(x["leads"] for x in days.values())
    return {"definition": leadcount.__doc__.strip().split("\n\n")[0] if leadcount.__doc__ else None, "total": total,
            "days": list(days.values())}


A_NUMBER = re.compile(r"^A\d{11,12}$")


def rera_shape(number: Optional[str]) -> dict:
    """What a MahaRERA agent number's shape says: 'A' and 11 or 12 digits (A52100000001, A031262600893)."""
    n = re.sub(r"[\s-]", "", str(number or "")).upper()
    if not n:
        return {"number": None, "ok": False, "problem": "no number"}
    if A_NUMBER.match(n):
        return {"number": n, "ok": True, "problem": None}
    digits = sum(ch.isdigit() for ch in n)
    if not n.startswith("A"):
        problem = "an agent number starts with A (P... or PR... is a project's)"
    elif digits < 11:
        problem = f"{11 - digits} or {12 - digits} digits short: an agent number has 11 or 12 digits after A"
    else:
        problem = "too many digits: an agent number has 11 or 12 digits after A"
    return {"number": n, "ok": False, "problem": problem}


async def agents(db) -> List[dict]:
    rows = await verification.checks(db)
    listings = {}
    for l in await db.get_collection("listings").find({}, {"agent_id": 1, "status": 1}).to_list(20000):
        a = str(l.get("agent_id"))
        listings.setdefault(a, {"all": 0, "live": 0})
        listings[a]["all"] += 1
        listings[a]["live"] += l.get("status") in ("live", "under_offer")
    out = []
    for r in rows:
        out.append({**{k: r[k] for k in ("agent_id", "slug", "name", "rera_agent_no", "status", "checked_at", "note", "number_changed")},
                    "number_shape": rera_shape(r["rera_agent_no"]), "listings": listings.get(r["agent_id"], {"all": 0, "live": 0})})
    return out


async def bot_quality(db, since: datetime, now: datetime) -> dict:
    """Per India day on WhatsApp: buyer messages, the bot's replies and its fallbacks, buttons followed by a fallback, chats handed
    to a person; and website chats with and without a message. `checks`: how the replies the model wrote were checked before they went
    (knowledge/review.py), on WhatsApp, the DMs and the website, with the latest few that were held back and why."""
    days: Dict[str, dict] = {}

    def day(ts: datetime) -> dict:
        k = (_naive(ts) + IST).date().isoformat()
        return days.setdefault(k, {"date": k, "buyer_messages": 0, "bot_replies": 0, "fallbacks": 0, "buttons_ignored": 0,
                                   "handed_to_person": 0, "website_chats": 0, "website_chats_with_a_message": 0})
    checks, wrong = {s: 0 for s in STATUSES}, []

    def count_checks(messages: list) -> None:
        for m in messages or []:
            c = m.get("check") if m.get("role") == "bot" else None
            if c and c.get("status") in checks and isinstance(m.get("ts"), datetime) and _naive(m["ts"]) >= since:
                checks[c["status"]] += 1
                if c.get("why"):
                    wrong.append({"at": m["ts"], "status": c["status"], "why": scrub(c["why"])})
    for c in await db.get_collection("dm_conversations").find({"updated_at": {"$gte": since}}).to_list(2000):
        count_checks(c.get("messages"))
    for c in await db.get_collection("whatsapp_conversations").find({"updated_at": {"$gte": since}}).to_list(2000):
        count_checks(c.get("messages"))
        if c.get("role") == "agent":   # an agent's own chat with us is not the bot serving buyers
            continue
        msgs = [m for m in c.get("messages") or [] if isinstance(m.get("ts"), datetime) and _naive(m["ts"]) >= since]
        for i, m in enumerate(msgs):
            if m.get("role") == "user":
                day(m["ts"])["buyer_messages"] += 1
            elif m.get("role") == "bot":
                d = day(m["ts"])
                d["bot_replies"] += 1
                if is_fallback(m.get("text")):
                    d["fallbacks"] += 1
                    prev = msgs[i - 1] if i else {}
                    if prev.get("role") == "user" and any(str(prev.get("text") or "").strip().startswith(b) for b in BUTTONS):
                        d["buttons_ignored"] += 1
        if c.get("needs_human") and isinstance(c.get("updated_at"), datetime):
            day(c["updated_at"])["handed_to_person"] += 1
    for s in await db.get_collection("chat_sessions").find({"created_at": {"$gte": since}}, {"messages": 1, "created_at": 1}).to_list(5000):
        count_checks(s.get("messages"))
        d = day(s["created_at"])
        d["website_chats"] += 1
        d["website_chats_with_a_message"] += any(m.get("role") == "user" for m in s.get("messages") or [])
    rows = sorted(days.values(), key=lambda r: r["date"])
    tot = {k: sum(r[k] for r in rows) for k in ("buyer_messages", "bot_replies", "fallbacks", "buttons_ignored", "handed_to_person")}
    tot["fallback_share"] = round(tot["fallbacks"] / tot["bot_replies"], 3) if tot["bot_replies"] else None
    wrong.sort(key=lambda w: _naive(w["at"]), reverse=True)
    return {"days": rows, "total": tot, "checks": checks, "put_right_or_held": wrong[:20], "fallback_texts": "the bot's 'I cannot answer' replies (whatsapp/brain.py NOT_IN_POST, PERSON_WILL_ANSWER)"}


async def replayed(db, ref: str, llm, last: int) -> Optional[dict]:
    """One WhatsApp chat through the AI writer, nothing sent or stored (whatsapp/writer_replay.py), words masked."""
    docs = await db.get_collection("whatsapp_conversations").find({}).sort("updated_at", -1).to_list(1000)
    doc = next((d for d in docs if _cref(str(d["_id"])) == ref), None)
    if doc is None:
        return None
    names = [doc.get("name"), (doc.get("data") or {}).get("name")]
    out = await writer_replay.replay(db, doc, llm, last)
    for row in out["turns"]:
        row.update({k: scrub(row[k], names) for k in ("buyer", "old", "new")})
        if "does" in row:
            row["does"] = {k: scrub(v, names) if isinstance(v, str) else v for k, v in row["does"].items()}
    return {"ref": ref, **out}


def get_replay_llm():
    return writer_replay.default_llm()


# ---- routes ----------------------------------------------------------------------------------------------------------------
@router.get("/conversations")
async def conversations_route(days: int = 7, channel: str = "all", needs_human: Optional[bool] = None, fallback: Optional[bool] = None,
                              limit: int = 40, replay: Optional[str] = None, turns: int = 8, user: User = Depends(owner_only),
                              db=Depends(get_db), llm=Depends(get_replay_llm)) -> dict:
    if replay:
        got = await replayed(db, replay, llm, turns)
        if got is None:
            raise HTTPException(404, "No WhatsApp chat with that ref")
        return got
    if channel not in ("all", *CHANNELS):
        raise HTTPException(422, "channel: all, whatsapp, website or dm")
    now = _now()
    items = await conversations(db, _since(days, now), channel, needs_human, fallback, limit)
    return {"days": days, "count": len(items), "items": items, "masked": "names, phone numbers and emails"}


@router.get("/followups")
async def followups_route(user: User = Depends(owner_only), board: LeadBoard = Depends(get_board)) -> dict:
    now = _now()
    rows = [board_row(r, now) for r in await owner_rows(board, str(user.id)) if r.get("request")]
    rows.sort(key=lambda r: r["request"]["at"])
    return {"count": len(rows), "late": sum(1 for r in rows if r["request"]["late"]), "items": rows}


@router.get("/board")
async def board_route(stage: Optional[str] = None, user: User = Depends(owner_only), board: LeadBoard = Depends(get_board)) -> dict:
    now = _now()
    got = await board.cards(str(user.id))
    if not got.get("owner"):
        raise HTTPException(403, "The board's owner view is the owner's")
    rows = [board_row(r, now) for r in got["items"] if not stage or r.get("stage") == stage]
    return {"totals": got.get("totals"), "count": len(rows), "items": rows}


@router.get("/leads/{ref}")
async def lead_route(ref: str, user: User = Depends(owner_only), board: LeadBoard = Depends(get_board)) -> dict:
    now = _now()
    row = next((r for r in await owner_rows(board, str(user.id)) if r["ref"] == ref), None)
    if row is None:
        raise HTTPException(404, "No lead with that ref on the board")
    lead = await board.c("contacts").find_one({"_id": row["lead_id"]}) or {}
    names = [lead.get("name")]
    return {**board_row(row, now), "activity": row.get("activity"), "signals": row.get("signals"),
            "history": [{"at": h["at"], "when": h["when"], "who": h["who_word"], "what": scrub(h["what"], names)}
                        for h in row.get("history") or []]}


@router.get("/lead-stats")
async def lead_stats_route(days: int = 14, user: User = Depends(owner_only), board: LeadBoard = Depends(get_board), db=Depends(get_db)) -> dict:
    now = _now()
    return await lead_stats(db, list(board.owners) or [str(user.id)], _since(days, now), now)


@router.get("/agents")
async def agents_route(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    rows = await agents(db)
    return {"count": len(rows), "items": rows, "statuses": list(verification.STATUSES)}


@router.get("/rera-check")
async def rera_check_route(number: str = "", name: str = "", user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    """A number's shape and whose it is here. The register itself is not read: its search page is linked for a person (or a browser)
    to confirm the name, and approving an agent stays the owner's."""
    shape = rera_shape(number)
    rows = await agents(db)
    same = [r for r in rows if shape["number"] and r["rera_agent_no"] == shape["number"]]
    by_name = [r for r in rows if name and name.strip().lower() in r["name"].lower()] if name else []
    return {**shape, "ours": same, "named_here": by_name, "register_search": REGISTER_SEARCH,
            "note": "Shape and our own records only. Confirm the number and name on MahaRERA's agent search before approving."}


@router.get("/bot-quality")
async def bot_quality_route(days: int = 14, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    now = _now()
    return await bot_quality(db, _since(days, now), now)


def _unnamed(who: dict) -> dict:
    """A visitor as the assistant sees it: a lead is "Lead <ref>" (the board's hash), never the buyer's name or record id."""
    if who.get("kind") != "lead":
        return who
    ref = ref_of(who["lead_id"])
    return {"kind": "lead", "label": f"Lead {ref}", "ref": ref}


def visits_view(live: dict) -> dict:
    """Studio's Results > Right now and today's visits (tracking.live) with every visitor's name taken out."""
    now, today = live.get("now") or {}, live.get("today") or {}
    return {"as_of": live.get("as_of"),
            "now": {**now, "visitors": [{**v, "who": _unnamed(v["who"])} for v in now.get("visitors") or []]},
            "today": {**today, "stories": [{**s, "who": _unnamed(s["who"])} for s in today.get("stories") or []]},
            "masked": "a lead is named by its ref; open it with lead_detail"}


@router.get("/visits")
async def visits_route(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    return visits_view(await build_live(TrackingService(db), roles.desk_id(user)))


@router.get("/plans-missing")
async def plans_missing(place: Optional[str] = None, limit: int = 60, offset: int = 0, user: User = Depends(owner_only), db=Depends(get_database)) -> dict:
    """Which projects still need floor plans or photos: each area page's top projects first, in its order, then the area's rest."""
    found = await plansmissing.missing(db, datetime.now(timezone.utc), place)
    return {**found, "rows": found["rows"][max(0, offset):max(0, offset) + min(max(1, limit), 200)]}
