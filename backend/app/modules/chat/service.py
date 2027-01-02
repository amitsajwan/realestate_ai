"""Chat sessions (`chat_sessions`, _id = session id from the visitor's browser), rate limits, hand-off of a confirmed lead to the tracking module,
matching homes (the agent's own live listings, through tracking.matching), agent alerts (notifications) and the optional WhatsApp hand-over."""
import logging
import os
import re
import urllib.parse
from datetime import datetime, timedelta
from typing import Callable, List, Optional

from app.core import brand
from app.modules.areastats import hubs as project_hubs, pages as project_pages, prices as project_prices, upcoming
from app.modules.knowledge.grounding import Grounding, Ref, facts_for
from app.modules.listings.freshness import is_hidden
from app.platform.text import money
from app.modules.notifications.service import notify
from app.modules.tracking import botoff, matching, numbers, origin, samenumber, visits
from app.modules.tracking import requirement as rq
from app.modules.tracking.schemas import InquiryIn
from app.modules.tracking.due import book_time, visit_asked, callback_wanted
from app.modules.tracking.service import TrackingError

from . import agent as chat_agent, booking, carry, engine, nudge as chat_nudge, plan as home_plan, plans_link, team, visit as visit_pages
from .phrases import say
from .projects import project_cards
from .visit import place_name

_brief_facts = None   # app.wiring: buyermind.chat_facts (db, lead_id) -> lines; the buyer mind sits above this module


def configure(brief_facts=None) -> None:
    """What the buyer mind checked for a lead, which the website chat may say once the visitor is a lead (WhatsApp has it too)."""
    global _brief_facts
    _brief_facts = brief_facts

log = logging.getLogger(__name__)
SESSION_RX = re.compile(r"^[A-Za-z0-9_-]{12,64}$")
ID_RX = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
AREA_RX = re.compile(r"^[A-Za-z][A-Za-z _-]{1,39}$")
PROJECT_RX = re.compile(r"^[a-z0-9][a-z0-9-]{1,119}$")
MAX_TEXT = 500
MAX_PER_HOUR = 60
MAX_MESSAGES_KEPT = 40
PUBLIC = {"status": {"$in": list(matching.LIVE)}, "visibility": {"$in": ["public", "network"]}}
CARD_MIN_PCT = 60  # tracking.matching's 'recommend this to the buyer' level: a 40-59% 'maybe' is not shown as a fit
MAX_LISTINGS_SCANNED = 200
# the kinds of page the browser may name (frontend lib/site/chatContext.ts); anything else is read as "other"
PAGE_KINDS = ("home", "project", "list", "area", "builder", "guide", "news", "listing", "agents", "other")
LISTS = ("all", "top", "new-launches", "ready-to-move")
SLUG_RX = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,15}$")


def page_locality(context: Optional[dict]) -> Optional[str]:
    """The place a page is about, as a slug: an area page's or list's own, or a guide's when the guide is about a place."""
    ctx = context or {}
    if ctx.get("locality"):
        return str(ctx["locality"])
    if ctx.get("page") == "guide" and place_name(ctx.get("topic")):
        return str(ctx["topic"])
    return None


def platform_whatsapp_number() -> Optional[str]:
    """The platform's public WhatsApp number as wa.me digits (WHATSAPP_PUBLIC_NUMBER, else NEXT_PUBLIC_WHATSAPP_NUMBER), or None: then the chat
    never offers 'Continue on WhatsApp'."""
    raw = (os.environ.get("WHATSAPP_PUBLIC_NUMBER") or os.environ.get("NEXT_PUBLIC_WHATSAPP_NUMBER") or "").strip()
    d = re.sub(r"\D", "", raw)
    if re.fullmatch(r"[6-9]\d{9}", d):
        d = "91" + d
    return d if 11 <= len(d) <= 15 else None


def is_sample(doc: dict) -> bool:
    return (doc.get("title") or "").strip().lower().startswith("sample") or bool(doc.get("sample_key"))


def card(doc: dict, slug: str) -> dict:
    """A home card for the chat. Samples carry no price (they are illustrations); the title drops the 'Sample:' prefix (the card says Sample)."""
    sample = is_sample(doc)
    imgs = sorted([m for m in (doc.get("media") or []) if isinstance(m, dict) and m.get("kind", "image") == "image" and m.get("url")],
                  key=lambda m: m.get("order") or 0)
    title = re.sub(r"^\s*sample\s*[:\-]\s*", "", doc.get("title") or "", flags=re.I).strip() or "Home"
    if sample:  # 'Sample: 2 BHK apartment for sale in Kharadi' -> '2 BHK apartment in Kharadi' (a sample is never for sale)
        title = re.sub(r"\s+for\s+(sale|rent)\b", "", title, flags=re.I)
    rent = (doc.get("transaction") or "sale") == "rent"
    price = doc.get("price_inr")
    return {"id": str(doc["_id"]), "title": title[:90], "locality": doc.get("locality"), "bhk": doc.get("bhk"), "carpet_sqft": doc.get("carpet_sqft"),
            "price_text": None if sample or not isinstance(price, int) else money(price, rent), "sample": sample,
            "price_inr": None if sample or not isinstance(price, int) else price,
            "url": f"/agent/{slug}/listings/{doc['_id']}", "image_url": imgs[0]["url"] if imgs else None}


async def page_grounding(db, p: dict, now: datetime, who: str = "The visitor is on") -> Grounding:
    """What a chat may say about a project page (areastats.pages.chat_brief `p`): its name, area, MahaRERA number, the page's own
    paragraph and the prices the page shows. WhatsApp uses it for the project page a buyer wrote from."""
    where = f" in {p['area']}, Pune" if p.get("area") else ", Pune"
    facts = [f"{who} the page of {p['name']}{where}, MahaRERA {p['regno']}.", p["paragraph"]]
    use = p.get("use") or ""
    if use == "commercial":
        facts.append("This project is shops and offices only.")
    elif use == "mixed":
        facts.append("This project has homes and also shops or offices.")
    prices = await project_prices.for_chat(db, p["slug"], now)
    if prices:   # what the page itself shows: the chat said "not listed here" beside a page showing ₹97.5 L (2026-11-18)
        facts.append(f"Prices shown on this page ({prices['said']}; today's price can differ): {'; '.join(prices['lines'])}.")
    return Grounding(subject=p["name"], kind="project", locality=p.get("area"), facts=facts, prices=prices, use=use)


def real_chat(session: dict) -> bool:
    """A chat the visitor took part in. Opening the widget sends "hi" for them and the note beside the button saves a session too, so
    53 sessions in a week held 3 real chats (2026-12-05): `said` counts what they typed other than a greeting. Sessions from before
    it was counted keep their old rule (any message)."""
    return bool(session.get("messages")) and session.get("said", 1) > 0


def page_summary(g: Grounding) -> Optional[str]:
    """The first two sentences of a project page's own paragraph (who builds it, where, its filed completion, how many homes are
    booked): what the chat can say before it asks for a number. None when the page has none."""
    para = (g.facts[1] if len(g.facts) > 1 else "") or ""
    parts = re.split(r"(?<=[.!?])\s+", para.strip())
    out = " ".join(parts[:2]).strip()
    return out[:300] or None


async def project_page(db, slug: str) -> Optional[dict]:
    """A project page's brief by its slug (areastats.pages.chat_brief), or None when the slug is not a page."""
    if not slug or not PROJECT_RX.match(str(slug)):
        return None
    return await project_pages.chat_brief(db, str(slug))


class ChatError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class ChatService:
    def __init__(self, db, tracking, llm=None, now: Callable[[], datetime] = datetime.utcnow, agent: bool = False):
        self.sessions = db.get_collection("chat_sessions")
        self.profiles = db.get_collection("agent_public_profiles")
        self.db, self.listings, self.calendar = db, db.get_collection("listings"), db.get_collection("content_calendar")
        self.tracking, self.llm, self.now = tracking, llm, now
        self.agent = agent   # the LLM leads the conversation (chat/agent.py); off: the rules engine alone

    async def conversations(self, agent_id: str, limit: int = 30) -> list:
        """The agent's recent website chats: which need a person, which became leads. Never includes phone numbers (leads hold those)."""
        profile = await self.profiles.find_one({"agent_id": agent_id})
        if not profile:
            return []
        docs = await self.sessions.find({"agent_slug": profile["slug"]}).sort("updated_at", -1).limit(limit).to_list(limit)
        return [{"id": d["_id"][-8:], "updated_at": d.get("updated_at"), "needs_human": bool(d.get("needs_human")) and not d.get("lead_created"),
                 "lead_created": bool(d.get("lead_created")), "summary": engine.summary(d["data"]), "questions": d["data"].get("questions", [])[-3:], "missing": d["data"].get("missing", [])[-3:],
                 "name": d["data"].get("name"), "messages": len(d.get("messages", [])), "origin": d.get("origin"), "page_path": d.get("page_path"),
                 "from": origin.source_key(d["origin"].get("source"), d["origin"].get("referrer")) if d.get("origin") else None}
                for d in docs if real_chat(d)]

    async def _public_listing(self, lid) -> Optional[dict]:
        if not lid or not ID_RX.match(str(lid)):
            return None
        return await self.listings.find_one({"_id": str(lid), **PUBLIC})

    async def _project(self, context: Optional[dict]) -> Optional[dict]:
        slug = (context or {}).get("project")
        if not slug or not PROJECT_RX.match(str(slug)):
            return None
        return await visit_pages.project_brief(self.db, str(slug))

    async def grounding_for(self, context: Optional[dict]):
        """What we know about the page the visitor is on: a public listing, a published post, a project page or an area (in that order).
        None when unknown.
        The context comes from the browser, so every id is looked up and checked here; nothing in it is trusted."""
        ctx = context or {}
        lid, pid, loc = ctx.get("listing_id"), ctx.get("post_id"), page_locality(ctx)
        try:
            if await self._public_listing(lid):
                return await facts_for(Ref.listing(str(lid)), self.db)
            if pid and ID_RX.match(str(pid)):
                doc = await self.calendar.find_one({"_id": str(pid), "status": "published"})
                if doc:
                    return await facts_for(Ref.calendar(str(pid)), self.db)
            p = await self._project(context)
            if p:   # 'book a visit' or 'floor plans' on a project page is about that project (2026-10-25: it asked which area)
                return await page_grounding(self.db, p, self.now())
            if loc and AREA_RX.match(str(loc)):
                return await facts_for(Ref.area(str(loc)), self.db)
        except Exception as e:  # knowledge is a help, never a reason to fail a chat message
            log.info("chat grounding failed: %s", e)
        return None

    async def page_for(self, context: Optional[dict], grounding, path: Optional[str] = None, prev: Optional[dict] = None) -> dict:
        """The engine's view of the page (for the greeting, 'similar homes' and the prompts): only checked, public data.

        Always {kind, audience, site, ...}: `audience` is "agent" only on the pages for agents, else "buyer" (an agent's own site
        too: its visitors are that agent's buyers); `site` is "agent" on an agent's own site (/agent/<slug>), else "house". The
        subject comes from our records, never from the URL alone: a project or listing that exists, a place we know, a builder with
        projects. A page whose subject does not check out is "other". `prev` (the session's page) saves looking a builder up again."""
        ctx = context or {}
        kind = ctx.get("page") if ctx.get("page") in PAGE_KINDS else None
        base = {"audience": "agent" if kind == "agents" else "buyer",
                "site": "agent" if ctx.get("site") == "agent" or str(path or "").startswith("/agent/") else "house"}
        doc = await self._public_listing(ctx.get("listing_id"))
        if doc:
            return {"kind": "listing", "listing_id": doc["_id"], "agent_id": doc.get("agent_id"), "bhk": doc.get("bhk"), "locality": doc.get("locality"),
                    "property_type": doc.get("property_type"),
                    "carpet_sqft": doc.get("carpet_sqft"), "transaction": doc.get("transaction") or "sale", "sample": is_sample(doc),
                    "title": doc.get("title"), **base}
        if grounding is not None and getattr(grounding, "kind", None) == "project":
            project = await self._project(context) or {}
            return {"kind": "project", "name": grounding.subject, "locality": grounding.locality, "prices": grounding.prices,
                    "use": grounding.use, "slug": project.get("slug"), "takes_interest": bool(project.get("takes_interest")),
                    "summary": page_summary(grounding), **base}
        if kind == "list" and place_name(ctx.get("locality")):
            bhk = ctx.get("bhk") if isinstance(ctx.get("bhk"), int) and 1 <= ctx["bhk"] <= 4 else None
            return {"kind": "list", "locality": place_name(ctx["locality"]), "list": ctx.get("list") if ctx.get("list") in LISTS else "all",
                    "bhk": bhk, **base}
        slug = str(ctx.get("builder") or "")
        if kind == "builder" and SLUG_RX.match(slug):
            b = prev if prev and prev.get("kind") == "builder" and prev.get("builder") == slug else None
            if b is None:
                try:
                    found = await project_hubs.chat_builder(self.db, slug)
                except Exception as e:   # the greeting is a help, never a reason to fail a chat message
                    log.info("chat builder lookup failed: %s", e)
                    found = None
                b = {"builder": slug, "name": found["name"], "areas": found["areas"]} if found and found.get("name") else None
            if b:
                return {"kind": "builder", "builder": slug, "name": b["name"], "areas": list(b.get("areas") or []), **base}
        if grounding is not None and getattr(grounding, "kind", None) == "area" and grounding.locality:
            return {"kind": "area", "locality": grounding.locality, **base}
        if kind in (None, "area", "guide") and place_name(page_locality(ctx)):
            return {"kind": "area", "locality": place_name(page_locality(ctx)), **base}
        return {"kind": kind if kind in ("home", "guide", "news", "agents") else "other", **base}

    async def visit_history(self, agent_id: Optional[str], anon_id: Optional[str], data: dict, now: datetime) -> List[dict]:
        """The checked pages this browser read in the visit in progress (chat/visit.py), oldest first. Only this site's and this browser's
        own views (tracking.visits), never another visitor's or an old visit's. Resolved paths are kept on the session (`visit_cache`)."""
        try:
            paths = await visits.pages_this_visit(self.db, agent_id, anon_id, now)
            cache = {k: v for k, v in data.get("visit_cache") or []}
            items = await visit_pages.pages_read(self.db, paths, cache, place_name)
            data["visit_cache"] = [[k, v] for k, v in cache.items()]   # a list, since a path is no safe Mongo key
            # a finished home plan: its answers stay with the chat, and the lead shows it with the pages they read
            done = home_plan.read(await visits.plan_this_visit(self.db, agent_id, anon_id, now))
            if done:
                data["plan"] = done
            return items + ([data["plan"]] if data.get("plan") else [])
        except Exception as e:   # what they read is a help, never a reason to fail a chat message
            log.info("chat visit history failed: %s", e)
            return []

    async def homes_agent(self, profile: dict, page: Optional[dict]) -> tuple:
        """-> (agent_id, slug) whose homes are shown: the site's agent; on a page about another agent's home (platform or demo pages), that agent."""
        if page and page.get("agent_id") and page["agent_id"] != profile.get("agent_id"):
            other = await self.profiles.find_one({"agent_id": page["agent_id"], "is_public": True})
            if other:
                return other["agent_id"], other["slug"]
        return profile.get("agent_id"), profile["slug"]

    def finder(self, agent_id: Optional[str], slug: str):
        async def find(req: dict, exclude: Optional[str]) -> List[dict]:
            if not agent_id:
                return []
            docs = await self.listings.find({"agent_id": agent_id, **PUBLIC}).to_list(MAX_LISTINGS_SCANNED)
            now = self.now()
            docs = [d for d in docs if d["_id"] != exclude and not is_hidden(d, now)]
            by_id = {d["_id"]: d for d in docs}
            tx = req.pop("transaction", "sale")
            top = matching.top_matches(req, docs, tx, limit=10)
            cards = [card(by_id[m["listing_id"]], slug) for m in top if m["match_pct"] >= CARD_MIN_PCT and m["listing_id"] in by_id][:3]
            return cards or await project_cards(self.db, {**req, "transaction": tx}, now)   # no listing fits: our project pages there
        return find

    async def whatsapp_url(self, data: dict, page: Optional[dict], ref: Optional[str] = None) -> Optional[str]:
        """wa.me link to the platform number with a prefilled message naming the home (its interest code when one exists, which the WhatsApp
        module routes on) or the requirement, and `ref`, which takes this chat across with them (chat/carry.py). Never the buyer's phone number."""
        number = platform_whatsapp_number()
        if not number:
            return None
        if page and page.get("kind") == "listing":
            link = await self.db.get_collection("interest_links").find_one({"kind": "listing", "ref": page["listing_id"]})
            what = (page.get("title") or "this home")[:80]
            msg = f"Hi {brand.NAME}, I am interested in {what}" + (f" (ref {link['code']})" if link and link.get("code") else f" ({page['listing_id']})") + "."
        elif page and page.get("kind") == "project":
            msg = f"Hi {brand.NAME}, I am interested in {page['name'][:80]}."
        else:
            want = ", ".join(x for x in (rq.bhk_text(data.get("bhk")), data.get("locality") if data.get("locality") != "Other" else None,
                                        engine._budget_text(data)) if x)
            msg = f"Hi {brand.NAME}, I am looking for a home" + (f": {want}" if want else "") + "."
        if ref:
            msg = f"{msg} (chat {ref})"
        return f"https://wa.me/{number}?text={urllib.parse.quote(msg, safe='')}"

    async def _checked_for_them(self, data: dict, agent_id: Optional[str]) -> None:
        """The buyer mind's checked facts for this lead, for the reply to say (18 Dec 2026 review: only WhatsApp had them, so a website
        lead who asked again got less than the same buyer on WhatsApp). Nothing before the number, and a failure costs only the facts."""
        data.pop("checked_for_them", None)
        if _brief_facts is None or not data.get("phone") or not agent_id:
            return
        try:
            found = list(await _brief_facts(self.db, await self._contact_id(agent_id, data["phone"])))
        except Exception:
            log.exception("chat: buyer mind facts not read")
            return
        if found:
            data["checked_for_them"] = found

    async def _contact_id(self, agent_id: str, phone: str) -> Optional[str]:
        doc = await samenumber.find(self.db, agent_id, phone)
        return doc["_id"] if doc else None

    async def _read_visit(self, data: dict, profile: dict, context: Optional[dict], visit: dict, grounding, now: datetime) -> dict:
        """The page they are on and what they read, on the session's data; the same for a message and for the note beside the button."""
        page = await self.page_for(context, grounding, visit.get("path"), data.get("page"))
        data["page"], data["audience"] = page, page["audience"]
        data["page_path"] = str(visit.get("path") or "").split("?")[0][:200] or None
        if page and page.get("kind") == "project":   # the project's area stands for theirs until they name another, so it is not asked
            data["project"] = page["name"]
            if page.get("locality") and (not data.get("locality") or data.get("locality_src") == "history"):
                data["locality"], data["locality_src"] = page["locality"], "page"
        if page.get("kind") in ("area", "list"):   # a note answered with no greeting first still knows the area the page is about
            engine._prefill(data, "locality", page.get("locality"))
        # what they read earlier in this visit: a buyer's only (the agents' pages keep their own greeting), from our own record of this
        # browser's views, each page checked against our records
        data["history"] = await self.visit_history(profile.get("agent_id"), visit.get("anon_id"), data, now) if page["audience"] == "buyer" else []
        if data["history"]:
            data["read"] = data["history"]     # it outlives the visit: what goes with them to WhatsApp (chat/carry.py)
        engine.prefill_history(data)
        home_plan.prefill(data)
        return page

    async def _save(self, s: dict) -> None:
        if await self.sessions.find_one({"_id": s["_id"]}):
            await self.sessions.update_one({"_id": s["_id"]}, {"$set": {k: v for k, v in s.items() if k != "_id"}})
        else:
            await self.sessions.insert_one(s)

    def _new_session(self, session_id: str, agent_slug: str, now: datetime, tag: Optional[str], visit: dict) -> dict:
        return {"_id": session_id, "agent_slug": agent_slug, "created_at": now, "data": engine.new_data(localise=True), "messages": [], "hits": [], "said": 0,
                "origin": {"source": tag, "landing": visit.get("landing"), "referrer": visit.get("referrer")}}

    async def nudge(self, session_id: str, agent_slug: str, context: Optional[dict], visit: dict, seconds: int) -> Optional[dict]:
        """The note beside the chat button (chat/nudge.py), or None. It waits on the session and joins the conversation only if they answer
        it (message), so a note nobody tapped is never a chat in Studio."""
        if not SESSION_RX.match(session_id or ""):
            raise ChatError("Invalid session")
        profile = await self.profiles.find_one({"slug": agent_slug, "is_public": True})
        if not profile:
            raise ChatError("Unknown site", 404)
        now = self.now()
        s = await self.sessions.find_one({"_id": session_id}) or self._new_session(session_id, agent_slug, now, None, visit)
        data = s["data"]
        if data.get("nudged_at") and now - data["nudged_at"] < chat_nudge.GAP:
            return None
        if s.get("messages") and s.get("updated_at") and now - s["updated_at"] < chat_nudge.CHAT_QUIET:
            return None
        await self._read_visit(data, profile, context, visit, await self.grounding_for(context), now)
        n = chat_nudge.pick(data, seconds)
        if n is None:
            return None
        data["nudge"], data["nudge_key"], data["nudged_at"] = n["text"], n["key"], now   # nudge_key stays: which notes led to a chat
        s["updated_at"] = s.get("updated_at") or now
        await self._save(s)
        return n

    async def _lead_of(self, s: dict, agent_id: Optional[str]) -> Optional[dict]:
        """The lead this chat is of: the one it names, else the one with the number given in it."""
        contacts = self.db.get_collection("contacts")
        if s.get("lead_id"):
            return await contacts.find_one({"_id": s["lead_id"]})
        phone = (s.get("data") or {}).get("phone")
        owner = s.get("passed_to") or agent_id
        return await samenumber.find(self.db, owner, phone) if phone and owner else None

    async def _moved_up(self, s: dict, agent_id: Optional[str], now: datetime) -> None:
        """A buyer who has a lead wrote here: it moves up the lists, and a closed one opens again, as on WhatsApp."""
        try:
            lead = await self._lead_of(s, agent_id)
            await botoff.buyer_wrote(self.db, lead["_id"] if lead else None, now)
        except Exception:   # the visitor's answer never fails for this
            log.exception("chat: lead not moved up")

    async def _bot_off(self, s: dict, agent_id: Optional[str]) -> bool:
        try:
            lead = await self._lead_of(s, agent_id)
        except Exception:
            log.exception("chat: lead not read for the handover")
            lead = None
        return botoff.off(lead, [s]) is not None

    async def _hand_over(self, s: dict, data: dict, t: engine.Turn, agent_id: Optional[str], page: dict, ref: dict, now: datetime,
                         new_lead: bool) -> None:
        """Once we have their number and what they want, the reply says our consultant will reach them and a person takes over
        (tracking/botoff.py). Without a number nobody could, so the chat goes on."""
        if s.get("handover_at") or not data.get("phone") or (page or {}).get("audience") != "buyer":
            return
        lead = await self._lead_of(s, agent_id)
        if not lead or lead.get("bot_on_at"):
            return
        st = data.get("booking") or {}
        booked = st.get("stage") == "booked" or bool(data.get("callback_requested"))
        said = sum(1 for m in s.get("messages") or [] if m.get("role") == "user") + 1
        asking = bool(t.follow_up) or "?" in (t.reply or "") or st.get("stage") == "when"
        if st.get("kind") == "call" and st.get("stage") == "promised" and not s.get("call_invited"):
            s["call_invited"] = asking = True   # "any preferences?": their answer is still the bot's to take
        if not botoff.initial_done(data, project=page.get("kind") == "project", booked=booked, asking=asking, turns=said):
            return
        s["handover_at"] = now
        data["needs_human"] = True
        line = team.handover_line(engine._lang(data))
        if not booked and not re.search(r"consultant|कंसल्टेंट|कन्सल्टंट", t.reply or "", re.I):
            t.reply = f"{t.reply} {line}".strip()
        t.quick = [q for q in t.quick if q == engine.WHATSAPP_LABEL]
        if new_lead:   # its own alert has just told them
            return
        who = data.get("name") or "A website visitor"
        await self._notify(agent_id, "chat_needs_you", f"{who}: the bot has their details and said our consultant will reach them. "
                           "Your reply is next.", {**ref, "lead_id": lead["_id"]}, now)

    async def _held(self, s: dict, agent_id: Optional[str], text: str, now: datetime) -> dict:
        """A person has this buyer now (tracking/botoff.py): the bot stays quiet, as on WhatsApp. The visitor's message is kept and the
        team is told; the visitor hears once that the team has it."""
        reply = team.held_reply(s)
        s["messages"] = (s.get("messages", []) + [{"role": "user", "text": text, "ts": now}]
                         + ([{"role": "bot", "text": reply, "ts": now}] if reply else []))[-MAX_MESSAGES_KEPT:]
        if reply:
            s["held_said_at"] = now
        s["updated_at"] = now
        await self._moved_up(s, agent_id, now)
        if not any(team.is_team(m) for m in s["messages"]):   # nobody has written yet: it stands in the Inbox's "Needs you"
            s["needs_human"] = True
        await self._save(s)
        who = (s.get("data") or {}).get("name") or "A website visitor"
        phone = (s.get("data") or {}).get("phone")
        lead_id = await self._contact_id(agent_id, phone) if phone else None   # so the alert reaches whoever works the lead
        await self._notify(agent_id, "chat_needs_you", f"{who} wrote in the website chat, and your reply is next: \"{text[:120]}\"",
                           {"conversation_id": s["_id"][-8:], "channel": "chat", **({"lead_id": lead_id} if lead_id else {})}, now)
        return {"reply": reply, "quick_replies": [], "lead_created": False, "cards": [], "follow_up": None, "whatsapp_url": None}

    async def _unregistered(self, s: dict, text: str, reply: str, now: datetime) -> dict:
        """A question about a project MahaRERA has not registered (areastats.upcoming): RERA bars taking interest in it, so
        the chat says so and reads nothing from the message into the buyer's requirement."""
        s["messages"] = (s.get("messages", []) + [{"role": "user", "text": text, "ts": now}, {"role": "bot", "text": reply, "ts": now}])[-MAX_MESSAGES_KEPT:]
        s["updated_at"] = now
        await self._save(s)
        return {"reply": reply, "quick_replies": [], "lead_created": False, "cards": [], "follow_up": None, "whatsapp_url": None}

    async def message(self, session_id: str, agent_slug: str, text: str, source: Optional[str] = None, context: Optional[dict] = None,
                      visit: Optional[dict] = None) -> dict:
        """`visit`: {anon_id, path, landing, referrer} from the site's tracking, so a chat lead knows where the visitor came from."""
        visit = visit or {}
        tag = source if source and source != "chat" else None  # 'chat' is the old default, not a place they came from
        if not SESSION_RX.match(session_id or ""):
            raise ChatError("Invalid session")
        text = (text or "").strip()
        if not text or len(text) > MAX_TEXT:
            raise ChatError("Please send a short message (up to 500 characters)")
        profile = await self.profiles.find_one({"slug": agent_slug, "is_public": True})
        if not profile:
            raise ChatError("Unknown site", 404)
        now = self.now()
        s = await self.sessions.find_one({"_id": session_id}) or self._new_session(session_id, agent_slug, now, tag, visit)
        waiting = s["data"].pop("nudge", None)
        if waiting:   # they answered the note: it is the first thing said in the chat
            s["messages"] = (s.get("messages") or []) + [{"role": "bot", "text": waiting, "ts": now}]
        if visit.get("path"):
            s["page_path"] = visit["path"]  # the page of the latest message
        if visit.get("anon_id"):
            s["anon_id"] = visit["anon_id"]  # the browser's site id: the lead page finds this chat by it (inbox _lead_tids)
        s["hits"] = [h for h in s.get("hits", []) if h > now - timedelta(hours=1)]
        if len(s["hits"]) >= MAX_PER_HOUR:
            return {"reply": "You have sent a lot of messages in a short time. Please try again a little later.", "quick_replies": [], "lead_created": False,
                    "cards": [], "follow_up": None, "whatsapp_url": None}
        s["hits"].append(now)
        if not engine.GREETING.match(text):
            s["said"] = s.get("said", 0) + 1   # what the visitor typed, not the widget's own "hi" (real_chat)
        if await self._bot_off(s, profile.get("agent_id")):   # a person has this buyer now (tracking/botoff.py)
            return await self._held(s, profile.get("agent_id"), text, now)
        unregistered = await upcoming.named_in(self.db, text)
        if unregistered:   # nothing is taken about it: no requirement read, no number asked, no lead
            return await self._unregistered(s, text, upcoming.no_interest(unregistered, brand.site()), now)

        grounding = await self.grounding_for(context)
        data = s["data"]
        page = await self._read_visit(data, profile, context, visit, grounding, now)
        homes_agent, homes_slug = await self.homes_agent(profile, page)
        wa_number = platform_whatsapp_number()
        had_name = bool(data.get("name"))
        finder = self.finder(homes_agent, homes_slug)
        await self._checked_for_them(data, profile.get("agent_id"))
        booked = booking.turn(data, text, engine._lang(data), now)   # the day or time for the visit or call we offered
        if booked:
            t = engine.Turn(booked[0], booked[1])
        elif self.agent:
            t = await chat_agent.turn(data, text, self.llm, grounding, finder=finder, whatsapp=bool(wa_number), history=s.get("messages") or [])
        else:
            t = await engine.turn(data, text, self.llm, grounding, finder=finder, whatsapp=bool(wa_number))
        t.quick = engine.ways_out(data, t.quick, bool(wa_number))
        plans = await plans_link.plans_line(self.db, data, text, now)   # their floor plans, when this page has them (plans_link.py)
        if plans:
            t.reply = f"{t.reply} {plans}".strip()
        agent_id = profile.get("agent_id")
        ref = {"conversation_id": session_id[-8:], "channel": "chat"}
        lead_created = False
        if t.lead:
            read = [{"label": i["label"], "path": i["path"]} for i in data.get("history") or []]
            try:
                await self.tracking.capture_inquiry(InquiryIn(
                    agent_slug=agent_slug, anon_id=visit.get("anon_id") or ("chat-" + session_id)[:64], source=tag, consent=True, channel="chat",
                    listing_id=(page or {}).get("listing_id"), path=visit.get("path"),
                    landing=(s.get("origin") or {}).get("landing") or visit.get("landing"),
                    referrer=(s.get("origin") or {}).get("referrer") or visit.get("referrer"), **t.lead),
                    **({"pages_read": read} if read else {}))
                lead_created = True
            except TrackingError as e:  # e.g. too many enquiries from this number: keep chatting, tell the visitor kindly
                log.info("chat lead not stored: %s", e)
                known = await self._contact_id(agent_id, data["phone"])
                if known:   # a buyer who also sent the form or WhatsApp: this chat is theirs, so it opens on their lead
                    s["lead_id"] = ref["lead_id"] = known
                    t.reply = "Thanks! We already have your details, and our team will be in touch soon."
                else:   # the number is only in this chat: a person must see it, or the buyer is lost
                    data["needs_human"] = True
                    t.reply = "Thanks! Our team has your message and will be in touch soon."
                    await self._notify(agent_id, "new_chat_lead", f"{data.get('name') or 'A website visitor'} shared their number in the website "
                                       "chat, but it was not saved as a lead (too many enquiries in an hour). Open the chat to see it.", ref, now)
            if lead_created:
                who = data.get("name") or "A website visitor"
                ref = {**ref, "lead_id": await self._contact_id(agent_id, data["phone"])}
                trail = visit_pages.trail(data.get("history") or [])
                await self._notify(agent_id, "new_chat_lead", f"{who} shared their number in the website chat. {engine.summary(data)}"
                                   + (f" Read: {trail}." if trail else ""), ref, now)
        elif data.get("name") and not had_name and data.get("lead_done") and data.get("phone"):
            # a name given after the number: put it on the lead if it still has the placeholder
            await self.db.get_collection("contacts").update_one(
                {"_id": await self._contact_id(agent_id, data["phone"]), "name": "Website visitor"}, {"$set": {"name": data["name"]}})
        registered = await self._interest(data, agent_id, lead_created)
        if registered and lead_created:   # the turn that brought their number: say it was registered
            t.reply = f"{say('interest_done', engine._lang(data), name=registered['name'])} {t.reply}".strip()

        if t.notify_needs_you:
            who = data.get("name") or "A website visitor"
            asked = (data.get("questions") or [text])[-1]
            await self._notify(agent_id, "chat_needs_you", f"{who} asked something in the website chat we could not answer: \"{asked[:120]}\"", ref, now)

        await self._booking(data, t, agent_id, ref, now)

        await self._hand_over(s, data, t, profile.get("agent_id"), page, ref, now, lead_created)
        await self._moved_up(s, agent_id, now)

        check = data.pop("reply_check", None)   # how the reply was checked (knowledge/review.py), counted by assistant reads.bot_quality
        s["messages"] = (s.get("messages", []) + [
            {"role": "user", "text": text, "ts": now}, {"role": "bot", "text": " ".join(x for x in (t.reply, t.follow_up) if x), "ts": now,
                                                        **({"check": check} if check else {}), **({"cards": [c["id"] for c in t.cards]} if t.cards else {})}])[-MAX_MESSAGES_KEPT:]
        s.update(updated_at=now, needs_human=bool(data.get("needs_human")), lead_created=bool(s.get("lead_created") or lead_created))
        offers_wa = wa_number and engine.WHATSAPP_LABEL in t.quick
        if offers_wa and not s.get("wa_ref"):
            s["wa_ref"] = carry.new_ref()
        await self._save(s)
        wa = await self.whatsapp_url(data, page, s.get("wa_ref")) if offers_wa else None
        quick = [q for q in t.quick if q != engine.WHATSAPP_LABEL or wa]
        return {"reply": t.reply, "quick_replies": quick, "lead_created": lead_created, "cards": t.cards, "follow_up": t.follow_up or None,
                "whatsapp_url": wa, "link": t.link}

    async def _interest(self, data: dict, agent_id: Optional[str], new_lead: bool) -> Optional[dict]:
        """Their expression of interest, kept once their lead exists: now if we have the number, else on the turn that brings it."""
        slug = data.get("interest_in")
        if not slug or not data.get("lead_done") or not data.get("phone"):
            return None
        contact_id = await self._contact_id(agent_id, data["phone"])
        project = contact_id and await self.tracking.record_interest(contact_id, slug, "chat", data.get("bhk"), alert=not new_lead)
        if project:
            data.pop("interest_in")
        return project or None

    async def _booking(self, data: dict, t: engine.Turn, agent_id: Optional[str], ref: dict, now: datetime) -> None:
        """A visit or call they asked for, once we have their number (chat/booking.py). A visit: the days they prefer, asked with
        quick replies and kept on the lead for a person to book. A call: a time they gave goes on the lead, where the reminders
        read it (inbox/appointments.py)."""
        lang = engine._lang(data)
        kind = booking.wanted(data)
        if kind:
            w = booking.from_words(data, kind, now)
            if w:
                line, quick = booking.book(data, w, lang, now), []
                t.reply = ""   # 'call me after 6 pm': the booking is the answer, not "our team can take it from here" before it
            else:
                line, quick = booking.offer(data, kind, lang, now)
            t.reply, t.quick = f"{t.reply} {line}".strip(), quick + [q for q in t.quick if q == engine.WHATSAPP and q not in quick]
        st = data.get("booking") or {}
        promised = st.get("kind") == "call" and st.get("stage") == "promised"
        if (st.get("stage") not in ("booked", "noted") and not promised) or st.get("saved") or not data.get("phone") or not agent_id:
            return
        lead_id = ref.get("lead_id") or await self._contact_id(agent_id, data["phone"])
        if not lead_id:
            return
        who = data.get("name") or "A website visitor"
        if promised:   # no time was asked, so the lead itself must say a call is owed
            try:
                marked = await callback_wanted(self.db, lead_id, now)
            except Exception:
                log.exception("chat call back not kept on the lead")
                return
            st["saved"] = True
            if marked:   # a lead made with the call back already on it has had its own alert
                await self._notify(agent_id, "chat_callback", f"{who} asked for a call back in the website chat.",
                                   {**ref, "lead_id": lead_id}, now)
            return
        if st["stage"] == "noted":   # the days they prefer for a visit; nothing booked
            project = booking.project_of(data)
            try:
                await visit_asked(self.db, lead_id, st["said"], project, now)
            except Exception:
                log.exception("chat visit days not kept on the lead")
                return
            st["saved"] = True
            await self._notify(agent_id, "chat_visit", f"{who} wants a site visit{' of ' + project if project else ''}, prefers {st['said']}. "
                               "Check with sales, then book it in Studio.", {**ref, "lead_id": lead_id}, now)
            return
        try:
            await book_time(self.db, lead_id, st["start"], st["end"], st["said"], now)
        except Exception:
            log.exception("chat booking not kept on the lead")
            return
        st["saved"] = True
        await self._notify(agent_id, "chat_callback", f"{who} booked a call back in the website chat: {st['said']}.",
                           {**ref, "lead_id": lead_id}, now)

    async def _notify(self, agent_id: Optional[str], kind: str, summary: str, ref: dict, now: datetime) -> None:
        if not agent_id:
            return
        try:
            to, text, ref = await numbers.worker_alert(self.db, agent_id, engine.PHONE_RX.sub("[number]", summary), ref)
            await notify(self.db, to, kind, text, ref, now)
        except Exception as e:  # an alert must never break the chat
            log.warning("chat notification not stored: %s", type(e).__name__)
