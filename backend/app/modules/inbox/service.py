"""Inbox: every conversation the agent has, in one list and one thread per person (owner, 2026-10-17: 'WhatsApp messages and other
messages are difficult to follow, we need clear pages').

Sources (read only, except the WhatsApp reply)
  whatsapp_conversations + whatsapp_messages   WhatsApp on our number; the full thread comes from whatsapp_messages (both directions)
  dm_conversations                             Facebook Messenger / Instagram DMs (last messages kept on the conversation)
  chat_sessions                                website chat on the agent's pages (by agent_slug)
  engage_comments                              comments on our Facebook/Instagram posts, one thread per commenter (2026-10-17: they moved here
                                               from the Interest screen); 'ignored' ones (emoji, tags) and our own are left out

A thread id is "<kind>-<base64url of the stored _id>" (kind: wa, dm, web; cm: "<channel>|<commenter id>"), so ids never carry a raw phone number.
"Needs you" = the last message is theirs: nobody (bot or person) has answered it.
A person's reply goes out on WhatsApp only inside the 24-hour window, through WhatsAppService._send (same caps, dry run and
records); the bot then stays quiet with that buyer until someone turns it back on (tracking/botoff.py), so it does not talk over the person. On a website chat it is kept on
the chat (chat/team.py) and the visitor's page shows it, now or when they next open the site in that browser (owner, 2026-12-18: a
website buyer who left a half-written number could not be answered at all). Every message a person sends keeps who sent it (by_id),
and Studio shows their name on it. suggest.py drafts replies for the person to pick, change and send; it sends nothing. Outside the window a person can
start (or restart) a chat from a lead with the approved follow-up template, once per 24 hours (start). The template alone does not
hold the bot back: their answer to it gets the bot's reply at once (2026-10-23: Rahul's "Hi" sat unanswered for hours because the
template started the 12-hour hold and nobody was watching). The template's questions go once, and only to a buyer who named no
area and asked for nothing: otherwise the template says the team will call about what they want. Messaging a New lead moves it to Contacted.
"""
import base64
import binascii
import hashlib
import hmac
import logging
import re
from datetime import datetime, timedelta
from typing import Callable, List, Optional
from urllib.parse import quote

from app.core import brand
from app.core.config import settings
from app.modules.areastats import pages as project_pages
from app.modules.chat import team as chat_team
from app.modules.chat.service import page_grounding, project_page, real_chat as chat_real
from app.modules.listings import freshness_of
from app.modules.onboarding import roles, seats
from app.modules.tracking import botoff, numbers
from app.modules.tracking.due import CLEAR_TEAM, for_account, lock_phone, phone_hidden
from app.modules.tracking.replied import replied
from app.modules.tracking.requirement import KIND_LABEL, NOT_HOMES
from app.modules.tracking.schemas import DraftIn
from app.modules.tracking.service import TrackingService
from app.modules.whatsapp import agentreport as wa_report
from app.modules.whatsapp import checkin as wa_checkin
from app.modules.whatsapp.graph import WhatsAppGraphError
from app.modules.whatsapp.service import mask
from app.platform.text import greeting_name, money
from app.core import paths

from . import coverage as coveragemod
from . import handover
from . import suggest as suggestions

log = logging.getLogger(__name__)
_ask_post = None   # app.wiring: the boost, keep or remove question (propertyfacts.run_news), a domain above this one


def configure(ask_post) -> None:
    global _ask_post
    _ask_post = ask_post


HUMAN_HOLD = botoff.OLD_HOLD   # still kept on a chat (`human_until`), though the bot now stays quiet until turned back on
#: A website visitor who left no number or email can be answered only in the chat window on their open page. Past this long since we last
#: saw them (their last message, or their page asking for our replies), they have left: the chat moves out of "Needs you" to "Left, no
#: number", and a message written there waits for them in case they come back (owner's review, 18 Dec 2026: "do I need to see Needs you
#: for a website visitor if no contact given?").
WEB_LEFT_AFTER = timedelta(hours=1)
MAX_THREADS = 100
MAX_LOCKED = 2000        # leads whose number is hidden from one account, read to hide it in its Inbox
MAX_MESSAGES = 200
SHOWN_KINDS = ("location", "document", "image", "video")   # a message that is not plain text: Studio says what it was
MAP_URL = "https://www.google.com/maps?q={lat},{lon}"
MAX_REPLY = 1000
MAX_COMMENTS = 300
COMMENT_CHANNEL = {"facebook": "facebook_comment", "instagram": "instagram_comment"}
COMMENT_TROUBLE = ("capped", "failed")   # the bot could not answer: a person should
AGENT_FIT_VERSION = "agent-fit-v1"
TEMPLATE_GAP = timedelta(hours=24)
CHECKIN_QUIET = timedelta(days=3)   # a buyer who wrote to us this lately is in touch: no check-in
FOLLOWUP_OLD = "enquiry_followup_v1"       # approved UTILITY template on our WABA; each body below must match Meta's copy
FOLLOWUP_OLD_BODY = ("Namaste {} ji, this is Avasetu. You asked about a {} in Pune ({}). Thank you!\n\n"
                     "To shortlist the right homes, could you tell us:\n"
                     "1. Which part of Pune you'd like to live in, or where you or your family work?\n"
                     "2. Ready to move, or under construction is fine?\n"
                     "3. Is it for your family to live in, or an investment?\n\n"
                     "Hindi mein baat karna ho to bataiye.")
# owner, 2026-11-06: "why we say can we talk in Hindi, why not Marathi also". A template's words are fixed by Meta, so the new wording is a new
# template: v2 goes first, and until Meta approves it the send fails and v1 goes instead, so no lead waits.
FOLLOWUP_TEMPLATE = "enquiry_followup_v2"
FOLLOWUP_BODY = FOLLOWUP_OLD_BODY.replace("Hindi mein baat", "Hindi ya Marathi mein baat")
# An enquiry on a project page already says where and what (2026-10-30: Subhash Girase asked for a site visit at 96 Arrcade,
# Kharadi, and the template above asked him which part of Pune he wanted). It gets this one; until Meta approves it the send fails
# and FOLLOWUP_TEMPLATE goes instead, so no lead waits.
PROJECT_OLD = "project_enquiry_v1"   # UTILITY, submitted 2026-10-30; each body below must match Meta's copy
PROJECT_OLD_BODY = ("Namaste {} ji, this is Avasetu. Thank you for asking about {} on our website.\n\n"
                    "You asked for {}. Our team will call you shortly about it.\n\n"
                    "If you have a question before that, reply here. Hindi mein baat karna ho to bataiye.\n\n"
                    "Avasetu team")
PROJECT_TEMPLATE = "project_enquiry_v2"
PROJECT_BODY = PROJECT_OLD_BODY.replace("Hindi mein baat", "Hindi ya Marathi mein baat")
PROJECT_WANT = {"A site visit": "a site visit", "Floor plans": "the floor plans", "A call back": "a call back"}
# The questions above go only to a buyer we know nothing about, and once. One who named an area, or asked for a call, a visit or plans,
# or was asked before, gets the project template's words, already approved, about what they want; there is no fallback to the
# questions (2026-11-07: a Kothrud buyer told the bot where, when and why, and the button sent the same three questions 35 hours
# later; owner, 29 Dec 2026: a Ravet buyer who asked for a call back was asked which part of Pune).
ASKED_WANT = "a shortlist of homes"


def lead_slug(lead: Optional[dict]) -> Optional[str]:
    """The project page a lead is about: the page the form was on, else the project they asked about on WhatsApp
    (`project_slug`, whatsapp/adapters.upsert_lead), else the page they landed on (either address, core/paths.py)."""
    if not lead:
        return None
    ft = lead.get("first_touch") or {}
    return (paths.project_slug((ft.get("enquiry_page") or "").split("?")[0]) or lead.get("project_slug")
            or paths.project_slug((ft.get("landing") or "").split("?")[0]))


class InboxError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _enc(kind: str, raw: str) -> str:
    return f"{kind}-" + base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _file_key(message_id) -> str:
    """A photo's name in its chat. Not Meta's message id, which holds the buyer's number."""
    return hashlib.sha256(str(message_id).encode()).hexdigest()[:24]


def _wa_files(m: dict) -> dict:
    """What the buyer saw or sent besides words: our photo or document by its public address, their photo by its key (InboxService.photo)."""
    if m.get("direction") == "out":
        link = str(m.get("link") or "")
        return {"link": link} if m.get("type") in ("image", "document", "video") and link.startswith("https://") else {}
    return {"file": _file_key(m["_id"])} if m.get("type") in ("image", "sticker") and m.get("media_id") else {}


def _wa_status(m: dict) -> Optional[str]:
    """Ours: what became of it. Meta's receipt (delivered, read, failed) says more than our own "sent"."""
    if m.get("direction") != "out":
        return None
    return m["delivery"] if m.get("status") == "sent" and m.get("delivery") in ("delivered", "read", "failed") else m.get("status")


def _dec(tid: str):
    kind, _, b = (tid or "").partition("-")
    if kind not in ("wa", "dm", "web", "cm") or not b or len(b) > 200:
        raise InboxError("Conversation not found", 404)
    try:
        return kind, base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode()
    except (binascii.Error, UnicodeDecodeError, ValueError):
        raise InboxError("Conversation not found", 404)


# A WhatsApp thread's id is its stored key in base64, and the key ends in the buyer's number. An agent's sales person, and an agent
# this buyer's number is hidden from (tracking/numbers.py), get an id made of the lead and a keyed mark instead: nothing in it reads
# back to the number, and it opens only through a lead that is theirs (InboxService._own). A raw id from them is refused, so an id
# can't be used to try out a number either.
def _mark(raw: str) -> str:
    return hmac.new(settings.jwt_secret_key.encode(), f"thread:{raw}".encode(), hashlib.sha256).hexdigest()[:16]


def team_tid(lead_id: str, raw: str) -> str:
    return _enc("wa", f"lead:{lead_id}:{_mark(raw)}")


def _iso(dt) -> Optional[str]:
    return dt.isoformat() + "Z" if isinstance(dt, datetime) else (str(dt) if dt else None)


def _who(role: str, sent_by: Optional[str] = None) -> str:
    """them = the buyer or agent who wrote to us; bot = our assistant; you = a person on our side."""
    if role in ("user", "in"):
        return "them"
    if sent_by in ("owner", "agent", "person") or role in ("agent", "human", "person"):
        return "you"
    return "bot"


class InboxService:
    def __init__(self, db, whatsapp=None, now: Callable[[], datetime] = datetime.utcnow, llm=None):
        self.db, self.whatsapp, self.now, self.llm = db, whatsapp, now, llm

    def c(self, name: str):
        return self.db.get_collection(name)

    async def _slug(self, agent_id: str) -> Optional[str]:
        prof = await self.c("agent_public_profiles").find_one({"agent_id": agent_id})
        return (prof or {}).get("slug")

    # ---- the list ---------------------------------------------------------------------------------------------------
    async def _team_threads(self, agent_id: str, only: str) -> List[dict]:
        """The chats of the leads assigned to this sales person, found through the leads: no other chat of the account shows. A few
        reads for the whole list, and the same rule as opening one chat (_own): the account has the chat, and its lead is theirs."""
        leads = {l["_id"]: l for l in await self.c("contacts").find(for_account(agent_id, only))
                 .sort("last_activity_at", -1).limit(MAX_THREADS).to_list(MAX_THREADS)}
        if not leads:
            return []
        ids, by_phone = list(leads), {l["phone"]: l for l in leads.values() if l.get("phone")}
        by_anon = {a: l for l in leads.values() for a in l.get("anon_ids") or [] if isinstance(a, str)}
        digits = {d: l for ph, l in by_phone.items() if (d := _wa_digits(ph))}
        slug = await self._slug(agent_id)
        found: List[tuple] = []
        for kind, col, ways in (
                ("wa", "whatsapp_conversations", [{"lead_id": {"$in": ids}}, {"wa_id": {"$in": list(digits)}}]),
                ("dm", "dm_conversations", [{"lead_id": {"$in": ids}}]),
                ("web", "chat_sessions", [{"lead_id": {"$in": ids}}, {"data.phone": {"$in": list(by_phone)}}, {"anon_id": {"$in": list(by_anon)}},
                                          {"_id": {"$in": [a[5:] for a in by_anon if a.startswith("chat-")]}}])):
            docs: dict = {}
            for way in ways:
                for d in await self.c(col).find(way).to_list(MAX_THREADS * 2):
                    docs[d["_id"]] = d
            found += [(kind, d) for d in docs.values()]
        rows = []
        for kind, d in found:
            if kind == "web":
                ours = agent_id in (d.get("passed_to"), d.get("passed_by")) or (slug and d.get("agent_slug") == slug)
                if not (d.get("messages") and d.get("said", 1) > 0):
                    continue
            else:
                ours = agent_id in (d.get("agent_id"), d.get("passed_by"))
            lead = leads.get(d.get("lead_id")) if d.get("lead_id") in leads else await self._thread_lead(kind, d, agent_id) if ours else None
            if ours and lead and lead["_id"] in leads:
                rows.append(self._team_head(kind, d, lead, agent_id, only))
        rows = sorted(rows, key=lambda r: r["last_at"] or "", reverse=True)[:MAX_THREADS]
        await self._with_projects(rows)
        return rows

    def _team_head(self, kind: str, d: dict, lead: dict, agent_id: str, only: str) -> dict:
        """A chat's row for a sales person: under an id that holds no number, and without the number unless it is shown to them."""
        data = d.get("data") or {}
        if kind == "wa":
            row = self._row("wa", d, "whatsapp", d.get("name"), mask(d.get("wa_id", "")), d.get("role") or "buyer",
                            window=self._window(d), opted_out=bool(d.get("opted_out")), viewer=agent_id)
            row["id"] = team_tid(lead["_id"], str(d["_id"]))
        else:
            row = self._row(kind, d, (d.get("platform") or "messenger") if kind == "dm" else "website", data.get("name"), "", "buyer",
                            opted_out=bool(d.get("opted_out")), viewer=agent_id, unreachable=kind == "web" and self._web_left(d))
        row["lead_id"], row["lead_saved"] = lead["_id"], True
        if phone_hidden(lead, only):
            row.update(phone="", name=numbers.redact(row["name"]), last_text=numbers.redact(row["last_text"]), summary=numbers.redact(row["summary"]))
        return row

    async def threads(self, agent_id: str, only: Optional[str] = None) -> List[dict]:
        if only:
            return await self._team_threads(agent_id, only)
        out = []
        raw = {}   # a row's id -> the chat it is of
        mine = {"$or": [{"agent_id": agent_id}, {"passed_by": agent_id}]}
        for d in await self.c("whatsapp_conversations").find(mine).sort("updated_at", -1).limit(MAX_THREADS).to_list(MAX_THREADS):
            raw[_enc("wa", str(d["_id"]))] = d
            out.append(self._row("wa", d, "whatsapp", d.get("name"), mask(d.get("wa_id", "")), d.get("role") or "buyer",
                                 window=self._window(d), opted_out=bool(d.get("opted_out")), viewer=agent_id))
        for d in await self.c("dm_conversations").find(mine).sort("updated_at", -1).limit(MAX_THREADS).to_list(MAX_THREADS):
            out.append(self._row("dm", d, d.get("platform") or "messenger", (d.get("data") or {}).get("name"), "", "buyer",
                                 opted_out=bool(d.get("opted_out")), viewer=agent_id))
        slug = await self._slug(agent_id)
        web = {"$or": [{"agent_slug": slug}, {"passed_to": agent_id}]} if slug else {"passed_to": agent_id}
        for d in await self.c("chat_sessions").find(web).sort("updated_at", -1).limit(MAX_THREADS).to_list(MAX_THREADS):
            if d.get("messages") and d.get("said", 1) > 0:   # the widget's own "hi" is no chat (chat.service.real_chat)
                raw[_enc("web", str(d["_id"]))] = d
                out.append(self._row("web", d, "website", (d.get("data") or {}).get("name"), "", "buyer", viewer=agent_id,
                                     unreachable=self._web_left(d)))
        out += self._comment_rows(await self._comments(agent_id))
        out.sort(key=lambda r: r["last_at"] or "", reverse=True)
        out = out[:MAX_THREADS]
        locked = await self.c("contacts").find({"phone_locked.for": agent_id}).to_list(MAX_LOCKED)
        by_id, by_phone = {l["_id"]: l for l in locked}, {l["phone"]: l for l in locked if l.get("phone")}
        by_anon = {a: l for l in locked for a in l.get("anon_ids") or [] if isinstance(a, str)}
        for r in out if locked else []:   # the number is hidden from this person (tracking/numbers.py): not in the words, nor in the id
            d = raw.get(r["id"]) or {}
            lead = by_id.get(r.get("lead_id"))
            if not lead and d.get("wa_id"):   # a chat not tied to its lead yet, as _thread_lead finds it
                lead = by_phone.get("+" + str(d["wa_id"]))
            elif not lead and d:
                lead = by_phone.get((d.get("data") or {}).get("phone")) or by_anon.get(f"chat-{d['_id']}") or by_anon.get(d.get("anon_id"))
            if lead:
                r.update(phone="", name=numbers.redact(r["name"]), last_text=numbers.redact(r["last_text"]), summary=numbers.redact(r["summary"]))
                if r["id"].startswith("wa-"):
                    r["id"] = team_tid(lead["_id"], str(d["_id"]))
        await self._with_projects(out)
        return out

    async def _with_projects(self, rows: List[dict]) -> None:
        """Each conversation's project page as {name, url}, or None: the page a website chat was on, else its lead's project
        (lead_slug). One read of the leads and one of the pages for the whole list (owner 2026-12-06: "messages don't have the
        link of projects ... I never understand what it is about")."""
        ids = [r["lead_id"] for r in rows if r.get("lead_id") and not r.get("_page")]
        leads = {d["_id"]: d async for d in self.c("contacts").find({"_id": {"$in": ids}}, {"first_touch": 1, "project_slug": 1})} if ids else {}
        slugs = [r.pop("_page", None) or lead_slug(leads.get(r.get("lead_id"))) for r in rows]
        links = await project_pages.page_links(self.db, [s for s in slugs if s])
        for r, s in zip(rows, slugs):
            r["project"] = links.get(s) if s else None

    # ---- comments on our posts ------------------------------------------------------------------------------------
    async def _comments(self, agent_id: str, key: Optional[str] = None) -> List[dict]:
        flt = {"agent_id": agent_id, "status": {"$ne": "ignored"}}
        if key:
            channel, _, sender = key.partition("|")
            flt.update({"channel": channel, "from_id": sender} if channel != "facebook" else
                       {"$or": [{"channel": "facebook"}, {"channel": None}], "from_id": sender})
        docs = await self.c("engage_comments").find(flt).sort("processed_at", -1).limit(MAX_COMMENTS).to_list(MAX_COMMENTS)
        return [d for d in docs if not str(d.get("reason") or "").startswith("own comment") and d.get("from_id")]

    @staticmethod
    def _comment_key(d: dict) -> str:
        return f"{d.get('channel') or 'facebook'}|{d['from_id']}"

    @staticmethod
    def _comment_needs(d: dict) -> bool:
        return not d.get("done_at") and (bool(d.get("needs_human")) or d.get("status") in COMMENT_TROUBLE)

    def _comment_rows(self, docs: List[dict]) -> List[dict]:
        groups: dict = {}
        for d in docs:  # newest first, so the first of each group is the latest comment
            groups.setdefault(self._comment_key(d), []).append(d)
        return [self._comment_head(key, ds) for key, ds in groups.items()]

    def _comment_head(self, key: str, docs: List[dict]) -> dict:
        last = docs[0]
        channel = key.partition("|")[0]
        replied = last.get("status") == "replied" and last.get("reply")
        return {"id": _enc("cm", key), "channel": COMMENT_CHANNEL.get(channel, "facebook_comment"), "name": (last.get("from_name") or "").strip() or None,
                "phone": "", "role": "buyer", "last_text": ((last.get("reply") if replied else last.get("text")) or "")[:160],
                "last_from": "bot" if replied else "them", "last_at": _iso(last.get("replied_at") if replied else last.get("processed_at")),
                "needs_you": any(self._comment_needs(d) for d in docs), "passed": None, "passed_at": None,
                "lead_id": None, "lead_saved": any(d.get("phone") for d in docs), "window_open": False, "opted_out": False, "can_reply": False,
                "summary": "", "messages": len(docs), "post_url": last.get("permalink"),
                "reason": next((self._comment_why(d) for d in docs if self._comment_needs(d)), None)}

    @staticmethod
    def _comment_why(d: dict) -> str:
        if d.get("status") == "capped":
            return "The bot already answered this person enough times today"
        if d.get("status") == "failed":
            return "The bot's reply did not go out"
        return d.get("reason") or "Please answer this one"

    def _comment_thread(self, docs: List[dict]) -> List[dict]:
        msgs = []
        for d in reversed(docs):  # oldest first
            msgs.append({"from": "them", "text": d.get("text") or "", "at": _iso(d.get("processed_at")), "status": None, "error": None})
            if d.get("reply") and d.get("status") in ("replied", "dry_run"):
                msgs.append({"from": "bot", "text": d["reply"], "at": _iso(d.get("replied_at") or d.get("processed_at")),
                             "status": "dry_run" if d["status"] == "dry_run" else None, "error": None})
        return msgs[-MAX_MESSAGES:]

    async def done(self, agent_id: str, tid: str) -> dict:
        """'Done' on a comment thread: the person answered it on Facebook/Instagram (or it needs no answer); it stops needing you."""
        kind, raw = _dec(tid)
        if kind != "cm":
            raise InboxError("Only comments can be marked done; answer chats by replying", 409)
        docs = await self._comments(agent_id, raw)
        if not docs:
            raise InboxError("Conversation not found", 404)
        now = self.now()
        for d in docs:
            if self._comment_needs(d):
                await self.c("engage_comments").update_one({"_id": d["_id"]}, {"$set": {"done_at": now, "done_by": agent_id}})
        return await self.thread(agent_id, tid)

    def _window(self, conv: dict) -> bool:
        last = conv.get("last_inbound_at")
        return bool(last) and self.now() - last < timedelta(hours=24)

    def _row(self, kind: str, d: dict, channel: str, name, phone: str, role: str, window: bool = False, opted_out: bool = False,
             viewer: Optional[str] = None, unreachable: bool = False) -> dict:
        """passed: "out" = this viewer passed it to an agent (no longer his to answer), "in" = passed to this viewer.
        unreachable: a website visitor who left without a number (_web_left): not "Needs you", since nobody can reach them."""
        msgs = d.get("messages") or []
        passed = "out" if d.get("passed_by") and d.get("passed_by") == viewer else "in" if d.get("passed_to") and d.get("passed_to") == viewer else None
        last = msgs[-1] if msgs else {}
        who = _who(last.get("role", ""), last.get("sent_by"))
        data = d.get("data") or {}
        return {"id": _enc(kind, str(d["_id"])), "channel": channel, "name": (name or "").strip() or None, "phone": phone, "role": role,
                "last_text": (last.get("text") or "")[:160], "last_from": who if msgs else None,
                "last_at": _iso(last.get("ts") or d.get("updated_at")),
                "needs_you": (bool(msgs) and (who == "them" or self._handed_off(kind, d, msgs) or self._bot_done(d, msgs)) and not opted_out
                              and passed != "out" and not unreachable),
                "unreachable": unreachable,
                "passed": passed, "passed_at": _iso(d.get("passed_at")) if passed else None,
                "lead_id": d.get("lead_id"), "lead_saved": bool(d.get("lead_id") or d.get("lead_created")),
                "window_open": window, "opted_out": opted_out, "can_reply": (kind == "wa" and window and not opted_out) or (kind == "web" and bool(msgs)),
                "summary": self._summary(data), "messages": len(msgs), "follow_up_sent_at": _iso(d.get("template_sent_at")),
                "_page": paths.project_slug(str(d.get("page_path") or data.get("page_path") or "").split("?")[0]) if kind == "web" else None}

    def _web_left(self, d: dict) -> bool:
        """A website visitor we cannot reach: no lead, number or email from them, and not seen on the site for WEB_LEFT_AFTER (their last
        message, or the open page asking for our replies, chat/team.py presence)."""
        data = d.get("data") or {}
        if d.get("lead_id") or d.get("lead_created") or data.get("phone") or data.get("email"):
            return False
        now = self.now()
        if chat_team.presence(d, now)["here"]:
            return False
        times = [m.get("ts") for m in d.get("messages") or [] if m.get("role") == "user"] + [d.get("seen_at")]
        times = [t for t in times if isinstance(t, datetime)]
        return not times or now - max(times) >= WEB_LEFT_AFTER

    @staticmethod
    def _handed_off(kind: str, d: dict, msgs: List[dict]) -> bool:
        """A website chat the bot passed to a person (it could not answer, or they asked for one: needs_human) waits for us even though
        the bot's "our team will get back to you" is its last line, until a person on our team writes in it."""
        if kind != "web" or not d.get("needs_human"):
            return False
        return not any(chat_team.is_team(m) for m in msgs)

    @staticmethod
    def _bot_done(d: dict, msgs: List[dict]) -> bool:
        """The bot handed this buyer over (tracking/botoff.py) and no person has written since."""
        at = d.get("handover_at")
        return bool(at) and not any(_who(m.get("role", ""), m.get("sent_by")) == "you" and m.get("sent_by") != "auto"
                                    and (m.get("ts") or at) >= at for m in msgs)

    @staticmethod
    def _summary(data: dict) -> str:
        bits = []
        if data.get("unit_kind") in NOT_HOMES:
            bits.append(KIND_LABEL[data["unit_kind"]])
        if data.get("bhk"):
            bits.append(f"{int(data['bhk']) if float(data['bhk']).is_integer() else data['bhk']} BHK")
        if data.get("locality"):
            bits.append(str(data["locality"]).replace("_", " ").title())
        if data.get("budget_max"):
            bits.append(f"up to Rs {data['budget_max'] / 1e7:.2f} Cr" if data["budget_max"] >= 1e7 else f"up to Rs {data['budget_max'] / 1e5:.0f} L")
        return ", ".join(bits)

    # ---- one thread -------------------------------------------------------------------------------------------------
    async def _own(self, agent_id: str, tid: str, only: Optional[str] = None):
        """The chat if this viewer may open it. `only`: the account's sales person, for whom a chat exists only through a lead
        assigned to them."""
        kind, raw = _dec(tid)
        if only:
            if kind == "cm":
                raise InboxError("Conversation not found", 404)
            if kind == "wa":
                raw = await self._team_raw(agent_id, only, raw)
            kind, doc = await self._chat(agent_id, kind, raw)
            lead = await self._thread_lead(kind, doc, agent_id)
            if not lead or lead.get("agent_id") != agent_id or lead.get("assigned_to") != only:
                raise InboxError("Conversation not found", 404)
            return kind, doc
        if kind != "wa":
            return await self._chat(agent_id, kind, raw)
        if raw.startswith("lead:"):   # the id given while the number was hidden; it still opens once the number is shown
            return await self._chat(agent_id, kind, await self._team_raw(agent_id, None, raw))
        kind, doc = await self._chat(agent_id, kind, raw)
        lead = await self._thread_lead(kind, doc)
        if lead and phone_hidden(lead, agent_id):
            raise InboxError("Conversation not found", 404)
        return kind, doc

    async def _chat(self, agent_id: str, kind: str, raw: str):
        """(kind, chat) by its stored key, if it is this account's."""
        if kind == "cm":
            raise InboxError("Comments are answered on Facebook or Instagram", 409)
        ours = set(roles.desk_accounts(agent_id))
        if kind == "wa":
            doc = await self.c("whatsapp_conversations").find_one({"_id": raw})
            ok = doc is not None and bool(ours & {doc.get("agent_id"), doc.get("passed_by")})
        elif kind == "dm":
            doc = await self.c("dm_conversations").find_one({"_id": raw})
            ok = doc is not None and bool(ours & {doc.get("agent_id"), doc.get("passed_by")})
        else:
            doc = await self.c("chat_sessions").find_one({"_id": raw})
            ok = doc is not None and (bool(ours & {doc.get("passed_to"), doc.get("passed_by")}) or doc.get("agent_slug") == await self._slug(agent_id))
        if not ok:
            raise InboxError("Conversation not found", 404)
        return kind, doc

    async def tid_of(self, agent_id: str, conv: dict) -> str:
        """The id this account opens a WhatsApp chat by: one that holds no number when the buyer's is hidden from them."""
        lead = await self._thread_lead("wa", conv)
        return self._wa_tid(agent_id, lead, str(conv["_id"]))

    @staticmethod
    def _wa_tid(agent_id: str, lead: Optional[dict], raw: str, only: Optional[str] = None) -> str:
        return team_tid(lead["_id"], raw) if lead and phone_hidden(lead, agent_id) or only else _enc("wa", raw)

    async def _team_raw(self, agent_id: str, only: Optional[str], raw: str) -> str:
        """A WhatsApp thread id made by team_tid back to the stored key, through the viewer's lead."""
        word, _, rest = raw.partition(":")
        lead_id, _, mark = rest.rpartition(":")
        lead = await self.c("contacts").find_one(for_account(agent_id, only, lead_id)) if word == "lead" and lead_id else None
        for d in await self._lead_wa(lead) if lead else []:
            if hmac.compare_digest(_mark(str(d["_id"])), mark):
                return str(d["_id"])
        raise InboxError("Conversation not found", 404)

    async def _lead_wa(self, lead: dict) -> List[dict]:
        """The WhatsApp chats of a lead: by its id, and by the number it is with."""
        docs = await self.c("whatsapp_conversations").find({"lead_id": lead["_id"]}).to_list(20)
        digits = _wa_digits(lead.get("phone"))
        if digits:
            docs += await self.c("whatsapp_conversations").find({"wa_id": digits}).to_list(20)
        return list({d["_id"]: d for d in docs}.values())

    async def _cards(self, ids: set, slug: Optional[str]) -> dict:
        """The cards a chat showed, as the visitor saw them: {id: {title, url, price}}. The chat stores only their ids
        ("project-<MahaRERA no.>" or a listing's id), and the Inbox showed the text alone (owner, 2026-11-30)."""
        out = {}
        for cid in ids:
            if cid.startswith("project-"):
                regno = cid.removeprefix("project-")
                doc = await project_pages.Store(self.db).project(regno.upper())
                page = await project_pages.page_for(self.db, regno) if doc else None
                if page:
                    out[cid] = {"title": project_pages.names(doc)[0], "url": page["path"], "price": None}
            else:
                doc = await self.c("listings").find_one({"_id": cid})
                if doc:
                    price = doc.get("price_inr")
                    out[cid] = {"title": (doc.get("title") or "Home")[:90], "url": f"/agent/{slug}/listings/{cid}" if slug else None,
                                "price": money(price) if isinstance(price, int) else None}
        return out

    async def thread(self, agent_id: str, tid: str, only: Optional[str] = None) -> dict:
        if tid.startswith("cm-") and not only:
            docs = await self._comments(agent_id, _dec(tid)[1])
            if not docs:
                raise InboxError("Conversation not found", 404)
            return {**self._comment_head(self._comment_key(docs[0]), docs), "thread": self._comment_thread(docs), "bot_off": None,
                    "passed_to_name": None}
        kind, doc = await self._own(agent_id, tid, only)
        if kind == "wa":
            head = self._row("wa", doc, "whatsapp", doc.get("name"), mask(doc.get("wa_id", "")), doc.get("role") or "buyer",
                             window=self._window(doc), opted_out=bool(doc.get("opted_out")), viewer=agent_id)
            rows = await self.c("whatsapp_messages").find({"wa_id": doc["wa_id"], "phone_number_id": doc["phone_number_id"]}).to_list(MAX_MESSAGES * 2)
            rows.sort(key=lambda m: m.get("ts") or m.get("received_at") or datetime.min)
            # the buttons a reply carried and what a pin or file was, so Studio shows what the buyer saw (15 Dec 2026: the day
            # buttons under "Pick a day below" and the map pin showed as text alone, or as the project's bare name)
            msgs = [{"from": _who(m.get("direction", ""), m.get("sent_by")), "text": m.get("text") or m.get("caption") or f"[{m.get('type') or 'message'}]",
                     "at": _iso(m.get("ts")), "status": _wa_status(m),
                     "error": m.get("error") if _wa_status(m) in ("failed", "refused") else None,
                     "_by": m.get("by_id"), **_wa_files(m),
                     **({"buttons": [str(b) for b in m["buttons"]]} if m.get("buttons") else {}),
                     **({"kind": m["type"]} if m.get("type") in SHOWN_KINDS else {}),
                     **({"map": MAP_URL.format(**m["location"])} if m.get("type") == "location" and isinstance(m.get("location"), dict)
                        and {"lat", "lon"} <= set(m["location"]) else {})}
                    for m in rows][-MAX_MESSAGES:]
        else:
            channel = (doc.get("platform") or "messenger") if kind == "dm" else "website"
            head = self._row(kind, doc, channel, (doc.get("data") or {}).get("name"), "", "buyer", opted_out=bool(doc.get("opted_out")), viewer=agent_id)
            msgs = [{"from": _who(m.get("role", ""), m.get("sent_by")), "text": m.get("text") or "", "at": _iso(m.get("ts")),
                     "status": m.get("status"), "error": None, "cards": m.get("cards") or [], "_by": m.get("by_id")}
                    for m in (doc.get("messages") or [])][-MAX_MESSAGES:]
            named = await self._cards({c for m in msgs for c in m["cards"]}, doc.get("agent_slug"))
            for m in msgs:
                m["cards"] = [named[c] for c in m["cards"] if c in named]
        senders = {str(m["_by"]) for m in msgs if m.get("_by")}
        names = {**await roles.names(self.db, senders),   # the account's sales people by the name their agent gave them
                 **{p: n for (_, p), n in (await seats.member_names(self.db, [(agent_id, s) for s in senders])).items()}}
        for m in msgs:
            by = m.pop("_by", None)
            if m["from"] == "you" and by and names.get(str(by)):
                m["by_name"] = names[str(by)]
        if kind == "web":
            # whether a message from us can reach them, and when (chat/team.py presence)
            seen = chat_team.presence(doc, self.now())
            head["visitor"] = {"here": seen["here"], "seen_at": _iso(seen["seen_at"]), "since_reply": seen["since_reply"]}
        other = doc.get("passed_to") if head["passed"] == "out" else None
        prof = await self.c("agent_public_profiles").find_one({"agent_id": other}) if other else None
        head["passed_to_name"] = self._agent_name(prof) if prof else None
        lead = await self._thread_lead(kind, doc, agent_id if only else None)
        if only:   # _own found the lead; its row has an id that holds no number
            head.update({k: v for k, v in self._team_head(kind, doc, lead, agent_id, only).items() if k != "_page"})
        about = lead or await self._thread_lead(kind, doc, agent_id)   # a website chat found by the number left in it
        if kind == "web" and about and not head["lead_id"]:   # said on the screen too: Open lead, and WhatsApp to them
            lead, head["lead_id"], head["lead_saved"] = about, about["_id"], True
        hidden = bool(about) and phone_hidden(about, only or agent_id)
        if hidden:
            if kind == "wa":
                head["id"] = team_tid(about["_id"], str(doc["_id"]))
            # the number is hidden from this person (tracking/numbers.py): not in the head, nor in what the buyer typed in the chat
            head["phone"] = ""
            head["name"], head["summary"], head["last_text"] = (numbers.redact(head[k]) for k in ("name", "summary", "last_text"))
            for m in msgs:
                m["text"], m["error"] = numbers.redact(m["text"]), numbers.redact(m["error"])
                if m.pop("file", None):   # a photo can show the number (a visiting card, a screenshot)
                    m["file_hidden"] = True
                if m.get("buttons"):
                    m["buttons"] = [numbers.redact(b) for b in m["buttons"]]
        head["number_hidden"] = hidden
        # our WhatsApp can reach them through their lead's number (a website chat whose buyer left one): Studio offers the approved
        # templates there, sent by the server, so nobody needs to see the number (owner, 18 Dec 2026)
        head["lead_whatsapp"] = bool(lead) and lead.get("agent_id") == agent_id and bool(_wa_digits(lead.get("phone")))
        await self._with_projects([head])
        off = botoff.off(about, [doc])
        return {**head, "thread": msgs, "bot_off": {"why": off["why"], "at": _iso(off["at"])} if off else None}

    async def photo(self, agent_id: str, tid: str, key: str, only: Optional[str] = None) -> tuple:
        """(bytes, type) of a photo in this chat, for someone who may open the chat and see the buyer's number."""
        doc = await self.thread(agent_id, tid, only)
        if not any(m.get("file") == key for m in doc["thread"]):
            raise InboxError("Photo not found", 404)
        _, conv = await self._own(agent_id, tid, only)
        rows = await self.c("whatsapp_messages").find({"wa_id": conv["wa_id"], "phone_number_id": conv["phone_number_id"], "direction": "in"}).to_list(MAX_MESSAGES * 2)
        media = next(m["media_id"] for m in rows if _file_key(m["_id"]) == key)
        graph = getattr(self.whatsapp, "graph", None)
        if graph is None:
            raise InboxError("WhatsApp is not connected", 503)
        try:
            return await graph.photo(media)
        except WhatsAppGraphError as e:
            log.info("inbox: a buyer's photo could not be read: %s", e)
            raise InboxError("WhatsApp no longer has this photo, or could not be reached", 502)

    # ---- a person replies (WhatsApp, website chat) ------------------------------------------------------------------
    async def _thread_lead(self, kind: str, doc: dict, account: Optional[str] = None) -> Optional[dict]:
        """The lead a chat belongs to: by its lead id, else (WhatsApp) by the number it is with. With `account`, a website chat with
        no lead id is matched to that account's lead the way the lead page finds it (_lead_tids): the number left in it, or its browser."""
        if doc.get("lead_id"):
            lead = await self.c("contacts").find_one({"_id": doc["lead_id"]})
            if lead:
                return lead
        if kind == "wa" and doc.get("wa_id"):
            return await self.c("contacts").find_one({"phone": "+" + str(doc["wa_id"]), "agent_id": doc.get("agent_id")})
        if kind == "web" and account:
            phone = (doc.get("data") or {}).get("phone")
            anon = [f"chat-{doc['_id']}", *([doc["anon_id"]] if doc.get("anon_id") else [])]
            ways = ([{"phone": phone}] if phone else []) + [{"anon_ids": a} for a in anon]
            for way in ways:
                lead = await self.c("contacts").find_one({"agent_id": account, **way})
                if lead:
                    return lead
        return None

    async def reply(self, agent_id: str, tid: str, text: str, by: str, by_id: Optional[str] = None, only: Optional[str] = None) -> dict:
        """`by_id`: the person signed in, kept on the message so Studio can say who sent it."""
        text = (text or "").strip()
        if not text:
            raise InboxError("Write a message first", 422)
        if len(text) > MAX_REPLY:
            raise InboxError(f"Keep it under {MAX_REPLY} characters", 422)
        kind, conv = await self._own(agent_id, tid, only)
        if kind == "web":
            now = self.now()
            try:
                await chat_team.post_team_reply(self.db, conv["_id"], text, by_id, now)
            except chat_team.TeamReplyError as e:
                raise InboxError(str(e), e.status_code)
            await self._contacted(kind, conv, agent_id, by_id, now)
            return await self.thread(agent_id, tid, only)
        if kind != "wa":
            raise InboxError("Reply to Messenger and Instagram chats from the Facebook or Instagram inbox", 409)
        if conv.get("opted_out"):
            raise InboxError("They replied STOP. Do not message them on WhatsApp.", 409)
        if not self._window(conv):
            raise InboxError("More than 24 hours since their last message. WhatsApp allows a reply only after they write again.", 409)
        if self.whatsapp is None:
            raise InboxError("WhatsApp is not connected", 503)
        now = self.now()
        rec = await self.whatsapp._send(conv, text, now)
        await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {"sent_by": by, "by_id": by_id}})
        if rec["status"] not in ("sent", "dry_run"):
            raise InboxError(f"Not sent: {rec.get('error') or rec['status']}", 502)
        msgs = (conv.get("messages") or []) + [{"role": "agent", "sent_by": by, "by_id": by_id, "text": text, "ts": now, "status": rec["status"]}]
        await self.c("whatsapp_conversations").update_one({"_id": conv["_id"]}, {"$set": {
            "messages": msgs[-20:], "replies": conv.get("replies", []), "human_until": now + HUMAN_HOLD, "person_at": now, "updated_at": now}})
        await self._contacted(kind, conv, agent_id, by_id, now)
        return await self.thread(agent_id, tid, only)

    async def _contacted(self, kind: str, conv: dict, agent_id: str, by_id: Optional[str], now: datetime) -> None:
        """The buyer a person just wrote to is no longer New. The message has gone, so trouble here is never told as "not sent"."""
        try:
            lead = await self._thread_lead(kind, conv, agent_id)
            if lead:
                await replied(self.db, lead["_id"], by_id or agent_id, now)
        except Exception:
            log.exception("could not move the lead of chat %s to Contacted", kind)

    async def ask_about_post(self, agent_id: str, tid: str) -> dict:
        """The owner asks an agent, any time: boost, keep or remove their latest post, with its numbers. A template, so it goes
        outside the 24-hour window too."""
        kind, conv = await self._own(agent_id, tid)
        if kind != "wa" or conv.get("role") != "agent":
            raise InboxError("This is for a WhatsApp chat with an agent", 409)
        if conv.get("opted_out"):
            raise InboxError("They replied STOP. Do not message them on WhatsApp.", 409)
        if not _ask_post or not await _ask_post(self.db, conv["wa_id"]):
            raise InboxError("This agent has no post to ask about yet", 409)
        return await self.thread(agent_id, tid)

    # ---- a person starts a WhatsApp chat with a lead --------------------------------------------------------------
    # Our number is on the Cloud API, so nobody can open it in the WhatsApp app (owner, 2026-10-21: "we need a way to send a
    # WhatsApp message"). Inside the 24-hour window the person just writes in the thread; outside it the only thing WhatsApp allows is
    # an approved template, sent at most once per TEMPLATE_GAP so a quiet buyer is not chased.
    async def _opening(self, agent_id: str, lead_id: str, only: Optional[str] = None, passed: bool = False) -> dict:
        """What a message from our number to this lead would be now: the lead, their number, the chat if there is one, and the approved
        templates to try in order (none when they wrote in the last 24 hours, so the person can write freely). Sends and saves nothing.
        `passed`: also a buyer this desk gave out (owner, 25 Dec 2026: every action on a passed lead, WhatsApp included)."""
        lead = await self.c("contacts").find_one(for_account(agent_id, only, lead_id))
        if not lead and passed and not only:
            lead = await self.c("contacts").find_one({"_id": lead_id, "passed_by": {"$in": roles.desk_accounts(agent_id)}})
        if not lead:
            raise InboxError("Lead not found", 404)
        digits = _wa_digits(lead.get("phone"))
        if not digits:
            raise InboxError("This lead has no Indian mobile number to message", 422)
        if self.whatsapp is None or not self.whatsapp.cfg.phone_number_id:
            raise InboxError("WhatsApp is not connected", 503)
        pid = str(self.whatsapp.cfg.phone_number_id)
        cid = f"{pid}:{digits}"
        conv = await self.c("whatsapp_conversations").find_one({"_id": cid})
        out = {"lead": lead, "digits": digits, "pid": pid, "cid": cid, "conv": conv, "project": None, "tries": []}
        if conv and conv.get("opted_out"):
            raise InboxError("They replied STOP. Do not message them on WhatsApp.", 409)
        if conv and self._window(conv):
            return out
        if conv and conv.get("template_sent_at") and self.now() - conv["template_sent_at"] < TEMPLATE_GAP:
            raise InboxError("The follow-up message already went out in the last 24 hours. Wait for their reply, or call them.", 409)
        project = await self.project_of(lead)
        asked = bool(conv and (conv.get("last_inbound_at") or conv.get("template_sent_at")))
        want = asked_want(lead)
        if project:
            about = project_params(lead, project)
        elif asked or want or area_told(lead, conv):
            about = asked_params(lead, conv or {})
            about[2] = want or about[2]
        else:
            about = None
        if about:
            tries = [(PROJECT_TEMPLATE, PROJECT_BODY, about), (PROJECT_OLD, PROJECT_OLD_BODY, about)]
        else:
            general = followup_params(lead)
            tries = [(FOLLOWUP_TEMPLATE, FOLLOWUP_BODY, general), (FOLLOWUP_OLD, FOLLOWUP_OLD_BODY, general)]
        return {**out, "project": project, "tries": tries}

    async def opening(self, agent_id: str, lead_id: str, only: Optional[str] = None, passed: bool = False) -> dict:
        """The words `start` would send, for the person to read before they press Send (owner, 22 Dec 2026: the button sent a message
        nobody had seen). `text` is the first template tried; an older wording goes only if Meta refuses it."""
        o = await self._opening(agent_id, lead_id, only, passed)
        if not o["tries"]:
            return {"can_write": True, "text": None}
        _, body, params = o["tries"][0]
        return {"can_write": False, "text": body.format(*params)}

    async def start(self, agent_id: str, lead_id: str, by: str, by_id: Optional[str] = None, only: Optional[str] = None,
                    passed: bool = False) -> dict:
        o = await self._opening(agent_id, lead_id, only, passed)
        lead, digits, pid, cid, conv, project = (o[k] for k in ("lead", "digits", "pid", "cid", "conv", "project"))
        now = self.now()
        tid = self._wa_tid(agent_id, lead, cid, only)
        if not o["tries"]:
            return {"id": tid, "sent": False}
        if not conv:
            name = (lead.get("name") or "").strip()[:60]
            from app.modules.whatsapp import adapters
            # a buyer the desk gave out: the chat is the agent's, as a passed chat is, so their replies reach the one working the lead
            away = lead["agent_id"] != agent_id and lead.get("passed_by")
            given = ({"agent_id": lead["agent_id"], "passed_by": lead["passed_by"], "passed_to": lead["agent_id"], "passed_at": now}
                     if away else {"agent_id": agent_id})
            conv = {"_id": cid, "wa_id": digits, "phone_number_id": pid, **given, "routed_by": "lead_start", "name": name,
                    "data": adapters.new_chat_state("+" + digits, name or None), "messages": [], "created_at": now, "opted_out": False,
                    "notice_sent_at": None, "lead_id": lead_id, "context": None, "language": None, "needs_human_notified": False, "replies": []}
            await self.c("whatsapp_conversations").insert_one(conv)
        rec = None
        for name, body, params in o["tries"]:
            text = body.format(*params)
            rec = await self.whatsapp.send_template(conv, name, "en", params, text, now)
            if rec["status"] != "failed":
                break
        await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {"sent_by": by, "by_id": by_id}})
        if rec["status"] not in ("sent", "dry_run"):
            raise InboxError(f"Not sent: {rec.get('error') or rec['status']}", 502)
        msgs = (conv.get("messages") or []) + [{"role": "agent", "sent_by": by, "by_id": by_id, "text": text, "ts": now, "status": rec["status"]}]
        changes = {"messages": msgs[-20:], "lead_id": conv.get("lead_id") or lead_id, "template_sent_at": now, "updated_at": now}
        if project and project.get("slug"):
            # the reply to this message is about the project it names (7 Dec 2026: a Baner enquiry's "what is the project name?" got
            # Godrej Upper Kharadi, from a post the same number had tapped weeks before)
            changes["context"] = project_context(project)
        await self.c("whatsapp_conversations").update_one({"_id": cid}, {"$set": changes})
        if by != "auto" and lead.get("stage", "new") == "new":
            # Contacted says a person called or wrote (owner, 27 Dec 2026): after the automatic follow-up the lead is still New
            await self.c("contacts").update_one({"_id": lead_id, "agent_id": lead["agent_id"], "stage": "new"}, {"$set": {
                "stage": "contacted", "contacted_at": now, "follow_up_due_at": now + timedelta(days=2), "last_activity_at": now},
                "$push": {"stage_changes": {"from": "new", "to": "contacted", "at": now, "by": by, "why": "WhatsApp follow-up sent"}}})
        return {"id": tid, "sent": True}

    # ---- the week's check-in (whatsapp/checkin.py; sent by followups.checkins) -------------------------------------------
    async def checkin(self, lead: dict) -> dict:
        """The check-in template to one lead from our number: {status: sent | dry_run | failed | skipped, why}. Skipped when they
        replied STOP or wrote to us lately (they are in touch: no need to ask). The template's record carries the lead and what
        they asked about, so a tap on its buttons is answered as a check-in (whatsapp/service.py)."""
        digits = _wa_digits(lead.get("phone"))
        if not digits:
            return {"status": "skipped", "why": "no Indian mobile"}
        if self.whatsapp is None or not self.whatsapp.cfg.phone_number_id:
            raise InboxError("WhatsApp is not connected", 503)
        now = self.now()
        pid = str(self.whatsapp.cfg.phone_number_id)
        cid = f"{pid}:{digits}"
        conv = await self.c("whatsapp_conversations").find_one({"_id": cid})
        if conv and conv.get("opted_out"):
            return {"status": "skipped", "why": "replied STOP"}
        if conv and conv.get("last_inbound_at") and now - conv["last_inbound_at"] < CHECKIN_QUIET:
            return {"status": "skipped", "why": "wrote to us lately"}
        if conv and conv.get("checkin_sent_at"):   # one buyer, two enquiries: asked once
            return {"status": "skipped", "why": "asked already"}
        if not conv:
            name = (lead.get("name") or "").strip()[:60]
            from app.modules.whatsapp import adapters
            conv = {"_id": cid, "wa_id": digits, "phone_number_id": pid, "agent_id": lead.get("passed_by") or lead.get("agent_id"),
                    "routed_by": "lead_checkin", "name": name, "data": adapters.new_chat_state("+" + digits, name or None), "messages": [],
                    "created_at": now, "opted_out": False, "notice_sent_at": None, "lead_id": lead["_id"], "context": None, "language": None,
                    "needs_human_notified": False, "replies": []}
            await self.c("whatsapp_conversations").insert_one(conv)
        # the chat's own lead says what this buyer asked us about: a Goyal My Home buyer on WhatsApp, who had earlier filled the V Crossway
        # form, was asked about V Crossway (5 Dec 2026 review)
        own = await self.c("contacts").find_one({"_id": conv["lead_id"]}) if conv.get("lead_id") and conv["lead_id"] != lead["_id"] else None
        own = own or lead
        project = await self.project_of(own)
        ctx = conv.get("context") or {}
        about = (project_params(own, project)[1] if project else
                 re.sub(r"\s+", " ", ctx["title"]).strip()[:100] if ctx.get("kind") == "register" and ctx.get("title") else
                 asked_params(own, conv)[1])
        params = [_first_name(own), _day_month(own.get("created_at") or now), about]
        text = wa_checkin.BODY.format(*params)
        rec = await self.whatsapp.send_template(conv, wa_checkin.TEMPLATE, "en", params, text, now)
        await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {"sent_by": "auto", "checkin_lead": own["_id"], "about": about}})
        if rec["status"] not in ("sent", "dry_run"):
            return {"status": "failed", "why": rec.get("error") or rec["status"], "record": rec["_id"]}
        msgs = (conv.get("messages") or []) + [{"role": "agent", "sent_by": "auto", "text": text, "ts": now, "status": rec["status"]}]
        await self.c("whatsapp_conversations").update_one({"_id": cid}, {"$set": {
            "messages": msgs[-20:], "lead_id": conv.get("lead_id") or lead["_id"], "template_sent_at": now, "checkin_sent_at": now, "updated_at": now}})
        return {"status": rec["status"], "why": None}

    # ---- the agent's report on a lead we passed (whatsapp/agentreport.py; sent by followups.agent_reports) ---------------
    async def ask_agent_report(self, lead: dict) -> dict:
        """The report template, from our number to the WhatsApp the pass card went to: did they reach the buyer? {status: sent |
        dry_run | failed | skipped, why, record}. The template's record carries the lead and the agent, so a tap on its buttons is
        recorded as their report (whatsapp/service.py)."""
        if self.whatsapp is None or not self.whatsapp.cfg.phone_number_id:
            raise InboxError("WhatsApp is not connected", 503)
        try:
            prof = await self._live_agent(lead.get("agent_id"))
        except InboxError as e:
            return {"status": "skipped", "why": str(e), "record": None}
        digits = _lead_digits(prof)
        if not digits:
            return {"status": "skipped", "why": "the agent has no Indian mobile", "record": None}
        project = await self.project_of(lead)
        about = (re.sub(r"\s+", " ", f"{project['name']}{', ' + project['area'] if project.get('area') else ''}").strip()[:100] if project
                 else asked_params(lead, {})[1])
        passed = lead.get("passed_at") or self.now()
        params = [_day_month(passed + timedelta(hours=5, minutes=30)), _first_name(lead), about]
        conv = {"wa_id": digits, "phone_number_id": str(self.whatsapp.cfg.phone_number_id), "agent_id": str(prof["agent_id"])}
        rec = await self.whatsapp.send_template(conv, wa_report.TEMPLATE, "en", params, wa_report.BODY.format(*params), self.now())
        await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {
            "sent_by": "auto", "report_lead": lead["_id"], "report_agent": str(prof["agent_id"]), "report_agent_name": self._agent_name(prof)}})
        if rec["status"] not in ("sent", "dry_run"):
            return {"status": "failed", "why": rec.get("error") or rec["status"], "record": rec["_id"]}
        return {"status": rec["status"], "why": None, "record": rec["_id"]}

    # ---- a lead's conversations (the lead page shows them) -----------------------------------------------------------
    async def for_lead(self, agent_id: str, lead_id: str, only: Optional[str] = None) -> List[dict]:
        """Every chat with this lead, newest first: WhatsApp (by lead or by their mobile on our number), Messenger/Instagram (by
        lead), website chat (by the number they gave). Same thread shape as the inbox."""
        lead = await self.c("contacts").find_one(for_account(agent_id, only, lead_id))
        if not lead and not only:
            lead = await self.c("contacts").find_one({"_id": lead_id, "$or": [{k: {"$in": roles.desk_accounts(agent_id)}} for k in ("agent_id", "passed_by")]})   # the desk's look at a buyer it gave out
        if not lead:
            raise InboxError("Lead not found", 404)
        out = []
        for tid in await self._lead_tids(agent_id, lead, only):
            try:
                out.append(await self.thread(agent_id, tid, only))
            except InboxError:
                continue   # passed to another agent, or no longer this viewer's
        out.sort(key=lambda r: r["last_at"] or "", reverse=True)
        return out

    async def _lead_tids(self, agent_id: str, lead: dict, only: Optional[str] = None) -> List[str]:
        lead_id = lead["_id"]
        tids = [self._wa_tid(agent_id, lead, str(d["_id"]), only) for d in await self._lead_wa(lead)]
        for d in await self.c("dm_conversations").find({"lead_id": lead_id}).to_list(20):
            tids.append(_enc("dm", str(d["_id"])))
        slug = await self._slug(agent_id)
        # the website chats on this account's pages, and the ones passed to it with the lead (an agent given a house lead has the
        # house's chat, on the house's pages: 18 Dec 2026)
        whose = {"$or": [{"agent_slug": slug}, {"passed_to": agent_id}]} if slug else {"passed_to": agent_id}
        # the number they gave in the chat, or the browser the chat was in: a lead made from a chat keeps it as "chat-<session>" or as
        # the site's browser id (chat.service), so a chat whose number did not match still opens from its lead (owner, 2026-12-18)
        anon = [a for a in lead.get("anon_ids") or [] if isinstance(a, str)]
        ways = [{"_id": {"$in": [a[5:] for a in anon if a.startswith("chat-")]}}, {"anon_id": {"$in": anon}}] if anon else []
        if lead.get("phone"):
            ways.append({"data.phone": lead["phone"]})
        for way in ways:
            for d in await self.c("chat_sessions").find({**whose, **way}).to_list(20):
                if chat_real(d):
                    tids.append(_enc("web", str(d["_id"])))
        return list(dict.fromkeys(tids))

    # ---- suggested replies ------------------------------------------------------------------------------------------
    async def suggest(self, agent_id: str, tid: str, draft: str = "", steer: Optional[str] = None, note: str = "",
                      only: Optional[str] = None) -> dict:
        """Two or three replies for the person to pick, change and send (suggest.py), or, with `steer` or `note`, the reply in the box
        reworked their way. Sends nothing."""
        doc = await self.thread(agent_id, tid, only)
        kind, conv = await self._own(agent_id, tid, only)
        lead = await self.c("contacts").find_one({"_id": doc["lead_id"]}) if doc.get("lead_id") else None
        slug = None
        if kind == "web":
            slug = paths.project_slug(str(conv.get("page_path") or "").split("?")[0])
        if not slug and kind == "wa":
            slug = ((conv.get("context") or {}).get("slug")) or None
        slug = slug or lead_slug(lead)
        g = None
        page = await project_page(self.db, slug) if slug else None
        if page:
            g = await page_grounding(self.db, page, self.now(), "The buyer asked about")
        name = (doc.get("name") or (lead or {}).get("name") or "").strip() or None
        if name and name.lower() in ("website visitor", "buyer"):
            name = None
        has_phone = bool(_wa_digits((lead or {}).get("phone")) or _wa_digits((conv.get("data") or {}).get("phone")) or kind == "wa")
        if steer or (note or "").strip():
            return await suggestions.rework(doc["thread"], g, self.llm, name, draft, steer, note)
        return await suggestions.suggest(doc["thread"], g, self.llm, doc["channel"], name, has_phone)

    async def suggest_for_lead(self, agent_id: str, lead_id: str, draft: str = "", steer: Optional[str] = None, note: str = "",
                               language: Optional[str] = None, only: Optional[str] = None) -> dict:
        """The same help on a lead's Draft follow-up, which has no chat of its own (owner, 22 Dec 2026): other messages to pick from, or
        the one in the box changed. Their latest chat is what was said; with none, the words of their enquiry. Sends nothing."""
        lead = await self.c("contacts").find_one(for_account(agent_id, only, lead_id))
        if not lead:
            raise InboxError("Lead not found", 404)
        msgs = next((t["thread"] for t in await self.for_lead(agent_id, lead_id, only) if t["thread"] and not t["channel"].endswith("_comment")), [])
        if not msgs and (lead.get("message") or "").strip():
            msgs = [{"from": "them", "text": lead["message"].strip()}]
        slug = lead_slug(lead)
        page = await project_page(self.db, slug) if slug else None
        g = await page_grounding(self.db, page, self.now(), "The buyer asked about") if page else None
        known = ""
        if not phone_hidden(lead, only or agent_id):   # the draft is for the person's own phone: not offered with the number hidden
            known = (await TrackingService(self.db, now=self.now).followup_draft(agent_id, lead_id, DraftIn(language="en"), only))["message"]
        name = (lead.get("name") or "").strip() or None
        if name and name.lower() in ("website visitor", "buyer"):
            name = None
        if steer or (note or "").strip():
            return await suggestions.rework(msgs, g, self.llm, name, draft, steer, note, language, known)
        return await suggestions.suggest(msgs, g, self.llm, "whatsapp", name, True, language, known)

    # ---- the owner passes a buyer to an agent -----------------------------------------------------------------------
    # The lead and every chat with them move to the agent (his Inbox and Leads; WhatsApp routing keeps them with him, since
    # routed_by is no longer "owner"); the owner still sees the chats, marked "Passed to". The agent gets the handover card
    # (handover.py: every fact on the lead) as a Studio alert and, from our number, as the approved agent template; the owner also
    # gets a wa.me link with the same card to send from his own WhatsApp when the template could not go.
    # A pass can also be automatic: the owner's rules (lead_routes) send leads about a project or an area to one agent
    # (followups.auto_passes).
    async def agents(self, owner_id: str) -> List[dict]:
        rows = await self.c("agent_public_profiles").find({"agent_id": {"$nin": [owner_id, None, ""]}}).to_list(500)
        phones = [p["phone"] for p in rows if p.get("phone")]
        off = {u.get("phone") for u in await self.c("users").find({"phone": {"$in": phones}, "is_active": False}).to_list(1000)}
        out = [{"agent_id": str(p["agent_id"]), "name": self._agent_name(p), "has_whatsapp": bool(_lead_digits(p)),
                "slug": p.get("slug")} for p in rows if _live(p) and p.get("phone") not in off]
        # our own sales people sign in without an agent page, so they are taken from the team (24 Dec 2026: a sales person the admin
        # had just added was in no list, could be given nothing and saw an empty Leads)
        have = {str(p["agent_id"]) for p in rows}
        out += [{"agent_id": r["user_id"], "name": r["name"] or r["phone"], "has_whatsapp": bool(_wa_digits(r["phone"])), "slug": None, "sales": True}
                for r in await roles.sales_people(self.db) if r["user_id"] not in have and r["user_id"] != owner_id]
        return sorted(out, key=lambda a: a["name"].lower())

    async def _live_agent(self, agent_id: str) -> dict:
        """The agent's profile; a retired or switched-off account cannot take a buyer (2026-10-26: Saket went to the retired copy of
        House Deal, whose Studio nobody opens, because both accounts read "House Deal" in the picker)."""
        prof = await self.c("agent_public_profiles").find_one({"agent_id": agent_id}) if agent_id else None
        if not prof:
            sales = await roles.sales_people(self.db, agent_id) if agent_id else []
            if not sales:
                raise InboxError("Agent not found", 404)
            return {"agent_id": agent_id, "agent_name": sales[0]["name"] or sales[0]["phone"], "phone": sales[0]["phone"]}
        user = await self.c("users").find_one({"phone": prof["phone"]}) if prof.get("phone") else None
        if not _live(prof) or (user is not None and user.get("is_active") is False):
            raise InboxError(f"{self._agent_name(prof)} ({prof.get('slug')}) is a retired account. Pick their live one.", 409)
        return prof

    @staticmethod
    def _agent_name(profile: dict) -> str:
        return ((profile.get("branding_data") or {}).get("business_name") or profile.get("agent_name") or profile.get("slug") or "Agent").strip()

    async def project_of(self, lead: dict) -> Optional[dict]:
        """The project page they enquired on (name, area, MahaRERA number): the page the form was on, else the project page they
        asked about on WhatsApp (`project_slug`, whatsapp/adapters.upsert_lead), else the page they landed on; one record is read."""
        slug = lead_slug(lead)
        return await project_pages.chat_brief(self.db, slug) if slug else None

    async def handover_for(self, owner_id: str, lead_id: str) -> dict:
        """The card as the agent will get it, and the agent a rule would pick, for the owner to check before passing."""
        lead = await self.c("contacts").find_one({"_id": lead_id, "agent_id": owner_id})
        if not lead:
            raise InboxError("Lead not found", 404)
        project = await self.project_of(lead)
        tids = await self._lead_tids(owner_id, lead)
        return {"card": await self._card(owner_id, lead, project, tids), "project": project,
                "rule": await self.route_for(owner_id, lead, project), "areas": self._areas(lead, project),
                "shortlist": await self.agent_shortlist(owner_id, lead, project)}

    async def agent_shortlist(self, owner_id: str, lead: dict, project: Optional[dict] = None,
                              include_unmatched: bool = False) -> List[dict]:
        """A deterministic, owner-facing shortlist. It ranks only observable area and current-listing fit signals.

        Availability, capacity, and recommendation opt-in are not captured reliably yet, so every candidate says that
        those facts are unknown. This is an aid to the owner, not an automatic assignment or a claim of agent quality.
        """
        areas = [str(a).strip().casefold() for a in self._areas(lead, project) if str(a).strip()]
        req = lead.get("requirement") or {}
        rows = []
        for candidate in await self.agents(owner_id):
            agent_id = candidate["agent_id"]
            profile = await self.c("agent_public_profiles").find_one({"agent_id": agent_id}) or {}
            branding = profile.get("branding_data") or {}
            declared_areas = branding.get("areas") or []
            if not declared_areas:
                declared_areas = profile.get("areas") or []
            declared = {str(a).strip().casefold() for a in declared_areas if str(a).strip()}
            listings = await self.c("listings").find(
                {"agent_id": agent_id, "status": {"$in": ["live", "under_offer"]}}
            ).to_list(200)
            area_listings = []
            unconfirmed_area_listings = []
            hidden_area_listings = 0
            for listing in listings:
                if str(listing.get("locality") or "").strip().casefold() not in areas:
                    continue
                freshness, age_days = freshness_of(listing, self.now())
                if freshness == "hidden":
                    hidden_area_listings += 1
                elif freshness == "fresh" and age_days is not None:
                    area_listings.append(listing)
                else:
                    # The listing either needs agent confirmation or has no freshness timestamp. Neither is fresh evidence.
                    unconfirmed_area_listings.append(listing)
            reasons = []
            if areas and declared.intersection(areas):
                matched = next(str(a) for a in self._areas(lead, project) if str(a).casefold() in declared)
                reasons.append(f"Agent-declared service area: {matched}")
            if area_listings:
                localities = list(dict.fromkeys(str(l.get("locality")) for l in area_listings if l.get("locality")))
                reasons.append(f"{len(area_listings)} fresh active listing{'s' if len(area_listings) != 1 else ''} in " + ", ".join(localities))
                bhk = req.get("bhk")
                def same_bhk(value) -> bool:
                    try:
                        return bhk is not None and value is not None and float(value) == float(bhk)
                    except (TypeError, ValueError):
                        return False
                if bhk is not None and any(
                    same_bhk(l.get("bhk")) or any(isinstance(c, dict) and same_bhk(c.get("bhk"))
                                                   for c in (l.get("configurations") or []))
                    for l in area_listings
                ):
                    reasons.append(f"Has an active listing in the requested {float(bhk):g} BHK configuration")
                lo, hi = req.get("budget_min_inr"), req.get("budget_max_inr")
                if lo is not None or hi is not None:
                    def in_budget(listing: dict) -> bool:
                        prices = [listing.get("price_inr")]
                        prices += [c.get("price_inr") for c in listing.get("configurations") or [] if isinstance(c, dict)]
                        return any(isinstance(p, int) and (lo is None or p >= lo) and (hi is None or p <= hi) for p in prices)
                    if any(in_budget(l) for l in area_listings):
                        reasons.append("Has an active listing within the buyer's stated budget")
            unknowns = ["Current availability and capacity are not recorded",
                        "Agent recommendation opt-in is not recorded",
                        "Buyer language preference is not recorded"]
            if unconfirmed_area_listings:
                unknowns.append(f"{len(unconfirmed_area_listings)} area listing(s) need freshness confirmation or have no freshness date")
            if hidden_area_listings:
                unknowns.append(f"{hidden_area_listings} area listing(s) excluded by freshness rules")
            rows.append({**candidate, "reasons": reasons, "evidence_count": len(reasons), "unknowns": unknowns})
        rows.sort(key=lambda a: (-a["evidence_count"], a["name"].casefold(), a["agent_id"]))
        rows = rows if include_unmatched else [row for row in rows if row["evidence_count"] > 0]
        return rows if include_unmatched else rows[:5]

    async def _record_agent_choice(self, owner_id: str, lead_id: str, selected_agent: str, by: str,
                                   candidates: List[dict], shown_agent_ids: List[str], now: datetime,
                                   rule: Optional[dict] = None) -> None:
        """Keep a minimal snapshot for evaluating operator choices. Never copy buyer contact details or conversation text."""
        selected = next((a for a in candidates if a["agent_id"] == selected_agent
                         and a["agent_id"] in shown_agent_ids and a["evidence_count"] > 0), None)
        await self.c("agent_recommendation_events").insert_one({
            "owner_id": owner_id,
            "lead_id": lead_id,
            "event": "lead_passed",
            "fit_version": AGENT_FIT_VERSION,
            "candidate_count": len(candidates),
            "candidates": [{"agent_id": a["agent_id"], "reasons": list(a["reasons"]),
                            "evidence_count": a["evidence_count"], "unknowns": list(a["unknowns"])}
                           for a in candidates],
            "selected_agent_id": selected_agent,
            "selected_from_shortlist": selected is not None,
            "selected_reasons": list(selected["reasons"]) if selected else [],
            "decision_by": by,
            "route_rule": {k: rule[k] for k in ("kind", "label") if rule and rule.get(k)},
            "at": now,
            "outcome": None,
        })

    async def _card(self, agent_id: str, lead: dict, project: Optional[dict], tids: List[str], hide_phone: bool = False) -> dict:
        chats = []
        for tid in tids:
            try:
                _, doc = await self._own(agent_id, tid)
                chats.append({**await self.thread(agent_id, tid), "data": doc.get("data")})
            except InboxError:
                continue
        events = await self.c("events").find({"$or": [{"contact_id": lead["_id"]}, {"anon_id": {"$in": lead.get("anon_ids") or []}}]}
                                             ).sort("ts", 1).to_list(200)
        return handover.card(lead, project, chats, [e.get("path") for e in events if e.get("path")], hide_phone=hide_phone)

    async def pass_lead(self, owner_id: str, lead_id: str, to_agent: str, by: str = "owner", rule: Optional[dict] = None,
                        always: Optional[str] = None) -> dict:
        """Pass a lead and every chat with them. `always` ('area' or 'project') also adds the rule that sends the next lead about
        this one's area or project page to the same agent by itself.
        The buyer's number is not on the card and stays hidden in the holder's Studio until someone who approves numbers shows it
        to them, however the lead was given, the lead board included (owner, 18 Dec 2026; tracking/numbers.py). A holder whose role
        sees every number (onboarding.roles `see_numbers`) gets it at once."""
        lead = await self.c("contacts").find_one({"_id": lead_id, "agent_id": owner_id})
        if not lead:
            raise InboxError("Lead not found", 404)
        if not to_agent or to_agent == owner_id:
            raise InboxError("Pick an agent", 422)
        prof = await self._live_agent(to_agent)
        now = self.now()
        project = await self.project_of(lead)
        candidates = await self.agent_shortlist(owner_id, lead, project, include_unmatched=True)
        shown_agent_ids = [a["agent_id"] for a in candidates if a["evidence_count"] > 0][:5]
        tids = await self._lead_tids(owner_id, lead)
        lock = not roles.role_can(await roles.stored_role(self.db, to_agent), "see_numbers")
        card = await self._card(owner_id, lead, project, tids, hide_phone=lock)   # read before anything moves: the chats are still the owner's
        mark = {"passed_by": owner_id, "passed_to": to_agent, "passed_at": now}
        for tid in tids:
            try:
                kind, doc = await self._own(owner_id, tid)
            except InboxError:
                continue
            await self._move_chat(kind, doc, mark, lead_id)
        kept = await self._move_lead(lead_id, owner_id, to_agent, lead.get("phone") or "", now)
        if kept and lock:
            await lock_phone(self.db, kept, to_agent, now)
        sent = await self._tell_agent(prof, card, now)
        await self.c("contacts").update_one({"_id": kept}, {"$set": {"handover": {
            "to": to_agent, "by": by, "rule": rule, "at": now, "text": card["text"], **sent}}})
        try:
            await self._record_agent_choice(owner_id, lead_id, to_agent, by, candidates, shown_agent_ids, now, rule)
        except Exception:
            # A failed audit write must not turn a completed lead transfer into an apparent failed pass.
            log.exception("agent recommendation audit write failed for lead %s", lead_id)
        who = (lead.get("name") or "A buyer").strip()
        about = next((x["value"] for x in card["lines"] if x["label"] == "Project"), "")
        from app.modules.notifications.service import notify
        await notify(self.db, to_agent, "buyer_passed", f"{who} was passed to you{': ' + about if about else ''}. "
                     + ("Tap Claim, then message them from the lead in Studio. Ask there for their number when they want a call or a visit."
                        if lock else "Call them today."),
                     {"screen": "/studio/act" if lock else f"/studio/leads/{kept}", "lead_id": kept}, now)
        added = None
        if always == "project" and project:
            added = {"kind": "project", "key": project["slug"], "label": project["name"]}
        elif always == "area" and self._areas(lead, project):
            area = self._areas(lead, project)[0]
            added = {"kind": "area", "key": area, "label": area}
        if added:
            await self.add_route(owner_id, to_agent, added["kind"], added["label"], key=added["key"])
        digits = _lead_digits(prof)
        return {"passed_to": self._agent_name(prof), "lead_id": kept, "card": card, **sent, "rule_added": added,
                "whatsapp_url": f"https://wa.me/{digits}?text={quote(card['text'])}" if digits else None}

    async def take_back(self, owner_id: str, lead_id: str, by: str, why: str) -> dict:
        """A lead the owner passed comes back to the owner, with every chat (the response clock's reassignment, an agent's Pass, the
        owner's Take over; spec, 6 Dec 2026). The pass stays on record (`passed_back`), and `passed_*` is cleared so the lead reads as
        the owner's again and can be passed anew. -> {lead_id, from_agent}."""
        lead = await self.c("contacts").find_one({"_id": lead_id})
        if not lead:
            raise InboxError("Lead not found", 404)
        holder = lead.get("agent_id")
        if holder == owner_id:
            raise InboxError("This lead is already yours", 409)
        if lead.get("passed_by") != owner_id:
            raise InboxError("Only a lead you passed can come back to you", 409)
        now = self.now()
        back = {"from": holder, "at": now, "by": by, "why": why[:200]}
        for d in await self.c("whatsapp_conversations").find({"lead_id": lead_id}).to_list(20):
            await self.c("whatsapp_conversations").update_one({"_id": d["_id"]}, {"$set": {"agent_id": owner_id, "routed_by": "owner_take_back"},
                                                                                 "$unset": {"passed_to": "", "passed_at": "", "passed_by": ""}})
        for d in await self.c("dm_conversations").find({"lead_id": lead_id}).to_list(20):
            await self.c("dm_conversations").update_one({"_id": d["_id"]}, {"$set": {"agent_id": owner_id, "routed_by": "owner_take_back"},
                                                                           "$unset": {"passed_to": "", "passed_at": "", "passed_by": ""}})
        for d in await self.c("chat_sessions").find({"lead_id": lead_id}).to_list(20):
            await self.c("chat_sessions").update_one({"_id": d["_id"]}, {"$unset": {"passed_to": "", "passed_at": "", "passed_by": ""}})
        await self.c("contacts").update_one({"_id": lead_id}, {"$set": {"agent_id": owner_id, "last_activity_at": now},
                                                              "$unset": {"passed_to": "", "passed_at": "", "passed_by": "", **CLEAR_TEAM},
                                                              "$push": {"passed_back": back}})
        return {"lead_id": lead_id, "from_agent": holder}

    async def tell_agent_of_lead(self, lead: dict) -> dict:
        """A buyer who enquired on an agent's own site: the agent gets the card as the site-enquiry template from our number, which
        names their business; while Meta has not approved that one, the pass template goes instead so no enquiry waits.
        -> {whatsapp_status, whatsapp_error, text, agent_name}. Raises InboxError for a retired account."""
        agent_id = lead["agent_id"]
        prof = await self._live_agent(agent_id)
        project = await self.project_of(lead)
        card = await self._card(agent_id, lead, project, await self._lead_tids(agent_id, lead))
        name = self._agent_name(prof)
        sent = await self._tell_agent(prof, card, self.now(), handover.SITE_TEMPLATE, handover.site_params(card, name), handover.SITE_BODY)
        if sent["whatsapp_status"] == "failed":
            sent = await self._tell_agent(prof, card, self.now())
        return {**sent, "text": card["text"], "agent_name": name}

    async def reach(self, to: str) -> dict:
        """Who our WhatsApp writes to on our side: the agent's profile, or, for a sales person, who has none, the number they sign in
        with, in a profile's shape (_lead_digits, _tell_agent)."""
        prof = await self.c("agent_public_profiles").find_one({"agent_id": to})
        return prof or {"agent_id": to, "phone": await seats.phone_of(self.db, to)}

    async def _tell_agent(self, prof: dict, card: dict, now: datetime, template: str = handover.AGENT_TEMPLATE,
                          params: Optional[List[str]] = None, body: str = handover.AGENT_BODY) -> dict:
        """An approved agent template from our number (the pass card unless another is given). -> {whatsapp_status,
        whatsapp_error}; a failure never stops the pass."""
        digits = _lead_digits(prof)
        if not digits:
            return {"whatsapp_status": "no_mobile", "whatsapp_error": "The agent's site has no Indian mobile"}
        if self.whatsapp is None or not self.whatsapp.cfg.phone_number_id:
            return {"whatsapp_status": "failed", "whatsapp_error": "WhatsApp is not connected"}
        params = params or handover.template_params(card)
        conv = {"wa_id": digits, "phone_number_id": str(self.whatsapp.cfg.phone_number_id), "agent_id": str(prof["agent_id"])}
        try:
            rec = await self.whatsapp.send_template(conv, template, "en", params, body.format(*params), now)
        except Exception as e:   # the pass is done either way; the owner still has the wa.me link
            return {"whatsapp_status": "failed", "whatsapp_error": str(e)[:200]}
        return {"whatsapp_status": rec["status"], "whatsapp_error": rec.get("error")}

    async def _move_chat(self, kind: str, doc: dict, mark: dict, lead_id: Optional[str]) -> None:
        if kind == "web":
            await self.c("chat_sessions").update_one({"_id": doc["_id"]}, {"$set": {**mark, **({"lead_id": lead_id} if lead_id else {})}})
        else:
            col = "whatsapp_conversations" if kind == "wa" else "dm_conversations"
            await self.c(col).update_one({"_id": doc["_id"]}, {"$set": {**mark, "agent_id": mark["passed_to"], "routed_by": "owner_pass",
                                                                     **({"lead_id": lead_id} if lead_id else {})}})

    async def pass_to(self, owner_id: str, tid: str, to_agent: str, always: Optional[str] = None) -> dict:
        """Pass from a chat. A chat with a lead passes the whole lead (pass_lead); a chat with no lead yet moves on its own, with
        what the chat knows."""
        kind, doc = await self._own(owner_id, tid)
        if (doc.get("role") or "buyer") == "agent":
            raise InboxError("This chat is from an agent, not a buyer", 409)
        if not to_agent or to_agent == owner_id:
            raise InboxError("Pick an agent", 422)
        data = doc.get("data") or {}
        phone = ("+" + doc["wa_id"]) if kind == "wa" else (data.get("phone") or "")
        contacts = self.c("contacts")
        lead = await contacts.find_one({"_id": doc.get("lead_id"), "agent_id": owner_id}) if doc.get("lead_id") else None
        lead = lead or (await contacts.find_one({"agent_id": owner_id, "phone": phone}) if phone else None)
        if lead:
            return await self.pass_lead(owner_id, lead["_id"], to_agent, always=always)
        prof = await self._live_agent(to_agent)
        now = self.now()
        await self._move_chat(kind, doc, {"passed_by": owner_id, "passed_to": to_agent, "passed_at": now}, None)
        who = (doc.get("name") if kind == "wa" else data.get("name")) or "A buyer"
        wants = self._summary(data)
        from app.modules.notifications.service import notify
        await notify(self.db, to_agent, "buyer_passed", f"{who} was passed to you{': ' + wants if wants else ''}. Call or message them soon.",
                     {"screen": f"/studio/inbox/{tid}"}, now)
        digits = _lead_digits(prof)
        text = self._handover_text(doc, kind, who, phone, wants)
        return {"passed_to": self._agent_name(prof), "lead_id": None, "card": {"text": text, "lines": [], "missing": []},
                "whatsapp_status": None, "whatsapp_error": None, "rule_added": None,
                "whatsapp_url": f"https://wa.me/{digits}?text={quote(text)}" if digits else None}

    async def passed(self, owner_id: str, days: int = 14, watched: bool = True) -> List[dict]:
        """The owner's recent passes, newest first: who, to whom, how (by hand or by a rule), the card and whether the WhatsApp to
        the agent went out, with a wa.me link to send it again from the owner's phone. A passed lead leaves the owner's Leads, so
        this is where the owner still sees it. `watched`: False for root presales, for whom an agent's own site enquiries are not listed."""
        since = self.now() - timedelta(days=days)
        # passes, and the enquiries made on an agent's own site that the owner watches (followups.agent_site_enquiries)
        ways = [{"passed_by": owner_id, "passed_at": {"$gte": since}}] + ([{"watched_by": owner_id, "agent_wa_at": {"$gte": since}}] if watched else [])
        rows = await self.c("contacts").find({"$or": ways}).to_list(200)
        profs: dict = {}
        staff = await roles.names(self.db, (c.get("passed_to") or c.get("agent_id") for c in rows))   # sales people have no page
        out = []
        for c in sorted(rows, key=lambda r: r.get("passed_at") or r["agent_wa_at"], reverse=True):
            to = c.get("passed_to") or c.get("agent_id")
            if to not in profs:
                profs[to] = await self.c("agent_public_profiles").find_one({"agent_id": to}) or {}
            site = not c.get("passed_at")
            h = ({"by": "site", "whatsapp_status": c.get("agent_wa_status"), "whatsapp_error": c.get("agent_wa_error"),
                  "text": c.get("agent_wa_text")} if site else c.get("handover") or {})
            digits = _lead_digits(profs[to])
            out.append({"lead_id": c["_id"], "name": c.get("name"), "passed_at": _iso(c["agent_wa_at"] if site else c["passed_at"]),
                        "agent_id": to, "agent_name": self._agent_name(profs[to]) if profs[to] else staff.get(to) or "Agent", "by": h.get("by") or "owner",
                        "rule": (h.get("rule") or {}).get("label"), "whatsapp_status": h.get("whatsapp_status"),
                        "whatsapp_error": h.get("whatsapp_error"), "text": h.get("text"),
                        "whatsapp_url": f"https://wa.me/{digits}?text={quote(h['text'])}" if digits and h.get("text") else None})
        return out

    # ---- the owner's rules: leads about a project or an area go to one agent by themselves ---------------------------
    @staticmethod
    def _areas(lead: dict, project: Optional[dict]) -> List[str]:
        out = [project["area"]] if project and project.get("area") else []
        return list(dict.fromkeys(out + list((lead.get("requirement") or {}).get("localities") or [])))

    async def routes(self, owner_id: str) -> List[dict]:
        rows = await self.c("lead_routes").find({"owner_id": owner_id}).to_list(200)
        names: dict = await roles.names(self.db, (r["agent_id"] for r in rows))   # sales people have no page
        paged: set = set()
        for r in rows:
            if r["agent_id"] not in paged:
                paged.add(r["agent_id"])
                prof = await self.c("agent_public_profiles").find_one({"agent_id": r["agent_id"]})
                names[r["agent_id"]] = self._agent_name(prof) if prof else names.get(r["agent_id"]) or "Agent"
        return sorted([{"id": r["_id"], "agent_id": r["agent_id"], "agent_name": names[r["agent_id"]], "kind": r["kind"],
                        "label": r.get("label") or r["key"], "passed": r.get("passed", 0)} for r in rows],
                      key=lambda r: (r["agent_name"].lower(), r["label"].lower()))

    async def add_route(self, owner_id: str, agent_id: str, kind: str, label: str, key: Optional[str] = None) -> dict:
        """kind 'area' (label = an area's name, e.g. Wagholi) or 'project' (key = a project page's slug, label its name).
        One agent per area or project."""
        label = (label or "").strip()
        key = (key or label).strip()
        key = key.lower() if kind == "area" else key
        if kind not in ("area", "project") or not key or len(key) > 120:
            raise InboxError("Say which area or project page", 422)
        await self._live_agent(agent_id)
        rid = f"{owner_id}:{kind}:{key}"
        now = self.now()
        if await self.c("lead_routes").find_one({"_id": rid}):
            await self.c("lead_routes").update_one({"_id": rid}, {"$set": {"agent_id": agent_id, "label": label, "updated_at": now}})
        else:
            await self.c("lead_routes").insert_one({"_id": rid, "owner_id": owner_id, "agent_id": agent_id, "kind": kind, "key": key,
                                                    "label": label, "created_at": now, "passed": 0})
        return {"id": rid}

    async def remove_route(self, owner_id: str, rid: str) -> dict:
        await self.c("lead_routes").delete_one({"_id": rid, "owner_id": owner_id})
        return {"removed": rid}

    async def route_for(self, owner_id: str, lead: dict, project: Optional[dict]) -> Optional[dict]:
        """The rule that picks this lead: its project page first, then Coverage (the lead's area, else its zone: coverage.py), then
        the owner's older per-area rules, which still apply wherever Coverage has no rule. A Coverage rule that says "presales
        decide", or whose agents cannot take a lead now, leaves it with the house."""
        if project:
            r = await self.c("lead_routes").find_one({"_id": f"{owner_id}:project:{project['slug']}"})
            if r:
                return {"id": r["_id"], "agent_id": r["agent_id"], "kind": "project", "label": r.get("label") or project["slug"]}
        cov = await coveragemod.Coverage(self.db, self.now).resolve(self._areas(lead, project))
        if cov:
            got = coveragemod.pick(cov, await self.takers(owner_id))
            if cov["mode"] == "presales" or not got:
                return None
            word = "one partner" if cov["mode"] == "partner" else "in turns"
            return {"id": f"coverage:{cov['level']}:{cov['id']}", "agent_id": got[0], "kind": "area",
                    "label": f"{cov['name']} ({word})", "coverage": {"level": cov["level"], "id": cov["id"], "cursor": got[1]}}
        for a in self._areas(lead, project):
            r = await self.c("lead_routes").find_one({"_id": f"{owner_id}:area:{a.lower()}"})
            if r:
                return {"id": r["_id"], "agent_id": r["agent_id"], "kind": "area", "label": r.get("label") or a.lower()}
        return None

    async def takers(self, owner_id: str = "") -> List[str]:
        """The agents who can be given a lead now: live accounts with a WhatsApp number who have not set themselves Away."""
        away = {d["_id"] for d in await self.c("lead_desk").find({"available": False}).to_list(500)}
        return [a["agent_id"] for a in await self.agents(owner_id) if a["has_whatsapp"] and a["agent_id"] not in away]

    async def rule_used(self, rule: Optional[dict]) -> None:
        """A Coverage rule gave a lead: the next lead in turns starts after that agent."""
        cov = (rule or {}).get("coverage")
        if cov:
            await coveragemod.Coverage(self.db, self.now).used(cov["level"], cov["id"], cov["cursor"])

    async def has_coverage_rules(self) -> bool:
        return await coveragemod.Coverage(self.db, self.now).has_rules()

    async def coverage_pool(self, lead: dict, project: Optional[dict]) -> Optional[dict]:
        """The Coverage rule for this lead, or None when Coverage says nothing about it (the lead desk then uses its old way)."""
        return await coveragemod.Coverage(self.db, self.now).resolve(self._areas(lead, project))

    async def _move_lead(self, lead_id: Optional[str], owner_id: str, to_agent: str, phone: str, now: datetime) -> Optional[str]:
        """The owner's lead becomes the agent's; if the agent already has this phone as a lead, that one is kept (and the owner's
        copy is marked passed, so the automatic pass does not try it again)."""
        contacts = self.c("contacts")
        lead = await contacts.find_one({"_id": lead_id, "agent_id": owner_id}) if lead_id else None
        if not lead and phone:
            lead = await contacts.find_one({"agent_id": owner_id, "phone": phone})
        if not lead:
            return None
        mark = {"passed_by": owner_id, "passed_to": to_agent, "passed_at": now}
        if lead.get("phone"):
            theirs = await contacts.find_one({"agent_id": to_agent, "phone": lead["phone"]})
            if theirs:
                await contacts.update_one({"_id": lead["_id"]}, {"$set": mark})
                return theirs["_id"]
        await contacts.update_one({"_id": lead["_id"]}, {"$set": {"agent_id": to_agent, **mark}, "$unset": CLEAR_TEAM})
        return lead["_id"]

    def _handover_text(self, doc: dict, kind: str, who: str, phone: str, wants: str) -> str:
        channel = {"wa": "WhatsApp", "web": "our website chat"}.get(kind, (doc.get("platform") or "Messenger").title())
        said = next((m.get("text") for m in reversed(doc.get("messages") or []) if m.get("role") in ("user", "in") and m.get("text")), "")
        lines = [f"New buyer for you from {brand.NAME}", f"Name: {who}"]
        lines.append(f"Phone: {phone}" if phone else f"No number yet: they wrote on {channel}. See the chat in Studio > Inbox.")
        if wants:
            lines.append(f"Wants: {wants}")
        if said:
            lines.append(f'They said: "{said[:200]}"')
        lines.append("Please call or WhatsApp them today.")
        return "\n".join(lines)


def _money(inr) -> str:
    return f"Rs {inr / 1e7:.2f}".rstrip("0").rstrip(".") + " Cr" if inr >= 1e7 else f"Rs {inr / 1e5:.0f} L"


# names a lead gets when the buyer gave none: the website chat's placeholder must not become "Namaste Website ji"
PLACEHOLDER_NAMES = ("website visitor", "a website visitor")


def _first_name(lead: dict) -> str:
    raw = (lead.get("name") or "").strip()
    name = None if raw.lower() in PLACEHOLDER_NAMES else greeting_name(raw)   # "A" or an emoji is no name: "Namaste Sir ji"
    return name[:40] if name else "Sir"


def project_context(project: dict) -> dict:
    """The WhatsApp chat's subject after our message about a project page (areastats.pages.chat_brief): the same shape the project
    page's own WhatsApp button gives (whatsapp/brain.page_ask), so the bot answers from that project's page."""
    slug = project["slug"]
    return {"kind": "register", "ref": None, "slug": slug, "title": project.get("name") or slug, "locality": project.get("area"),
            "came_from": f"asked about the project page {project.get('url') or slug} on our website"}


def project_params(lead: dict, project: dict) -> List[str]:
    """{{1}} name, {{2}} the project and its area, {{3}} what they asked for on its page (the form's line, handover.ask_of)."""
    where = f", {project['area']}" if project.get("area") else ""
    want = PROJECT_WANT.get(handover.ask_of(lead.get("message"))["want"] or "", "the price sheet and floor plans")
    return [_first_name(lead), re.sub(r"\s+", " ", f"{project['name']}{where}").strip()[:100], want]


def _day_month(d: datetime) -> str:
    """'18 November': the check-in's {{2}}, the day they asked."""
    return f"{d.day} {d.strftime('%B')}"


def asked_want(lead: dict) -> Optional[str]:
    """What this buyer asked the team for, in the template's words ("a call back"), from the form's line or what the chat marked on
    the lead; None when they asked for nothing."""
    want = handover.ask_of(lead.get("message"))["want"]
    if not want:
        want = "A site visit" if lead.get("visit_request") else "A call back" if lead.get("callback") else None
    return PROJECT_WANT.get(want or "")


def _area_of(lead: dict, conv: Optional[dict]) -> str:
    """The area they are looking in: the lead's requirement first, then what they told the bot. '' when neither names one."""
    said = ((conv or {}).get("data") or {}).get("locality")
    return ", ".join((lead.get("requirement") or {}).get("localities") or []) or (said if said != "Other" else "") or ""


def area_told(lead: dict, conv: Optional[dict]) -> bool:
    return bool(_area_of(lead, conv))


def asked_params(lead: dict, conv: dict) -> List[str]:
    """The project template's {{1}} name, {{2}} what they are looking for, {{3}} ASKED_WANT, for a lead with no project page. The lead's
    requirement comes first, then what they told the bot."""
    req, said = lead.get("requirement") or {}, conv.get("data") or {}
    kind = req.get("unit_kind") or said.get("unit_kind")
    bhk = req.get("bhk") or said.get("bhk")
    area = _area_of(lead, conv)
    what = f"{int(bhk) if float(bhk).is_integer() else bhk} BHK homes" if bhk else "homes"
    topic = f"{what} in {area}" if area else what if bhk else "a home in Pune"
    if kind in NOT_HOMES:
        what = {"shop": "shops", "office": "offices"}.get(kind, "shops or offices")
        topic = f"{what} in {area}" if area else f"{what} in Pune"
    return [_first_name(lead), re.sub(r"\s+", " ", topic).strip()[:100], ASKED_WANT]


def followup_params(lead: dict) -> List[str]:
    """{{1}} name, {{2}} what they want, {{3}} the budget, else 'your enquiry on our website' (the questions go only to a buyer who
    named no area); WhatsApp rejects empty or multi-line parameters."""
    req = lead.get("requirement") or {}
    bhk = req.get("bhk")
    what = f"{int(bhk) if float(bhk).is_integer() else bhk} BHK home" if bhk else "home"
    kind = req.get("unit_kind")
    if kind in NOT_HOMES:
        what = {"shop": "shop", "office": "office"}.get(kind, "shop or office")
    lo, hi = req.get("budget_min_inr"), req.get("budget_max_inr")
    budget = f"{_money(lo)} to {_money(hi)}" if lo and hi and lo != hi else f"up to {_money(hi)}" if hi else ""
    return [_first_name(lead), what, budget or "your enquiry on our website"]


def _live(profile: dict) -> bool:
    """A profile that can take buyers: not switched off and not a merged-away copy (slug '<name>-retired-<date>')."""
    return profile.get("is_active") is not False and "-retired-" not in (profile.get("slug") or "")


def _lead_digits(profile: dict) -> Optional[str]:
    """Where the agent gets buyers on WhatsApp: the office number on their site (branding_data.office_phone) when they set one, else
    the profile phone. House Deal (2026-10-30): the office line +91 74472 12121 is also the phone of their retired login, so it
    cannot be the profile phone (that is how a retired account is recognised) and lives in office_phone instead."""
    return _wa_digits((profile.get("branding_data") or {}).get("office_phone")) or _wa_digits(profile.get("phone"))


def _wa_digits(phone) -> Optional[str]:
    """'+91 98765 43210' -> '919876543210'; the same for a number from abroad stored with +; else None."""
    d = re.sub(r"\D", "", str(phone or ""))
    if str(phone or "").strip().startswith("+") and not d.startswith("91"):   # from abroad, stored with its country code
        return d if 8 <= len(d) <= 15 else None
    if len(d) == 10 and d[0] in "6789":
        d = "91" + d
    return d if len(d) == 12 and d.startswith("91") and d[2] in "6789" else None
