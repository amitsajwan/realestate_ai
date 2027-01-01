"""Tracking + lead capture. Owner scoping: every read/write is filtered by agent_id."""
import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Dict, Iterable, List, Optional

from app.core import areas, brand, pune_places
from app.core import paths
from app.modules.onboarding import roles, seats

from . import eoi, abroad, assigning, botoff, numbers
from .due import for_account, lead_ref, phone_hidden, reminder_ahead, reminder_at
from . import columns, comeback, duplicates, samenumber, contact as contactmod, device, importing, leadcount, merging, limits, matching, origin, outcomes, pipeline, reach
from . import requirement as reqmod, prospect, scoring, seen, stages, summary, visitor, visitresult
from .followup import Polish, build_draft, listing_label, polish_safely, whatsapp_url
from .schemas import DraftIn, EventIn, HandLeadIn, ImportIn, InquiryIn, LeadEdit, MergeIn, PingIn, StageUpdate

logger = logging.getLogger(__name__)

# (db, project page slug) -> the project's area name, or None; set by app/wiring.py (project pages sit above tracking)
_project_area: Optional[Callable[[object, str], Awaitable[Optional[str]]]] = None
# (db, the new lead) -> None: tells the agent at once that a website form brought a new lead (the Studio badge and their phone);
# set by app/wiring.py (notifications sit above tracking)
_on_new_lead: Optional[Callable[[object, dict], Awaitable[None]]] = None
# (db, project page slugs) -> {slug: {name, url}}: the full address of the page each lead asked about; set by app/wiring.py
_project_links: Optional[Callable[[object, list], Awaitable[dict]]] = None
# (db, a project page slug or MahaRERA number, now) -> None: a buyer asked for its floor plans or brochure, so the project is read
# again and its builder's brochure looked for (areastats.materials.want); set by app/wiring.py (project pages sit above tracking)
_on_materials_asked: Optional[Callable[[object, str, datetime], Awaitable[object]]] = None
# (db, from lead id, to lead id, only) -> {collection: [ids moved]}: two leads were merged, so the chats that named the removed one
# name the kept one, and back again on an undo, then only those `only` lists (tracking.merging); set by app/wiring.py (the
# conversations sit above tracking)
_on_merged: Optional[Callable[..., Awaitable[Optional[dict]]]] = None
# (db, who, kind, text, ref, now) -> an alert to one person, for what an agent does with a lead inside their team (given to a sales
# person, its number shown to them); set by app/wiring.py (notifications sit above tracking)
_tell: Optional[Callable[..., Awaitable[object]]] = None
# (db, an enquiry's message) -> {name, ...} when it names a project MahaRERA has not registered, so no interest is taken in it
# (areastats.upcoming.named_in); set by app/wiring.py (project pages sit above tracking)
_unregistered: Optional[Callable[[object, str], Awaitable[Optional[dict]]]] = None
_interest_project: Optional[Callable] = None   # areastats.pages.interest_project (wiring)
# "Floor plans of Estrella (MahaRERA PR1260002601100)": the plans form's message (frontend FloorPlansLock)
MATERIALS_ASK = re.compile(r"\b(?:floor\s*plans?|brochure)\b", re.I)
REGNO_IN = re.compile(r"MahaRERA ([A-Z]{1,2}\d{10,14})")


def configure(project_area: Optional[Callable[[object, str], Awaitable[Optional[str]]]] = None,
              on_new_lead: Optional[Callable[[object, dict], Awaitable[None]]] = None,
              project_links: Optional[Callable[[object, list], Awaitable[dict]]] = None,
              on_materials_asked: Optional[Callable[[object, str, datetime], Awaitable[object]]] = None,
              on_merged: Optional[Callable[..., Awaitable[Optional[dict]]]] = None,
              tell: Optional[Callable[..., Awaitable[object]]] = None,
              unregistered: Optional[Callable[[object, str], Awaitable[Optional[dict]]]] = None,
              interest_project: Optional[Callable[[object, str], Awaitable[Optional[dict]]]] = None) -> None:
    global _project_area, _on_new_lead, _project_links, _on_materials_asked, _on_merged, _tell, _unregistered, _interest_project
    _unregistered = unregistered
    _interest_project = interest_project
    _tell = tell
    _on_merged = on_merged
    _project_area = project_area
    _on_new_lead = on_new_lead
    _project_links = project_links
    _on_materials_asked = on_materials_asked


# A tap the browser names one way and the server keeps another: the project page's "Price sheet + plans on WhatsApp" is that
# page's WhatsApp tap (it scores, shows in the visit's story and joins the WhatsApp lead it starts, taps.py), marked with which
# button it was; its "Site visit" jump is kept for the story under a name of its own that scores nothing.
STORED_AS = {
    "whatsapp_price_sheet": ("whatsapp_click", {"cta": "price_sheet"}),
    "site_visit": ("site_visit_tap", {}),
}


def lead_project_slug(c: dict) -> Optional[str]:
    """The project page a lead is about: the page the form was on, else the one they asked about on WhatsApp, else the page they
    landed on (inbox.project_of reads the same order)."""
    ft = c.get("first_touch") or {}
    return (paths.project_slug(ft.get("enquiry_page") or "") or c.get("project_slug")
            or paths.project_slug(ft.get("landing") or ""))


BOT_MARKERS = ("bot", "crawler", "spider", "preview", "facebookexternalhit", "whatsapp/", "curl", "python-requests")
MAX_EVENTS_PER_ANON_PER_MINUTE = 60
MAX_READ_S = 30 * 60             # one page's reading time is capped: a tab left open overnight is not reading
ANOTHER_LEAD = "That number is already a buyer of your team. Ask your agent to give them to you."
PING_WINDOW = timedelta(hours=2)  # a ping only reaches a view this recent
FOLLOW_UP_DAYS = 2
REMINDER_MAX = timedelta(days=366)   # a reminder further ahead is a slip of the date picker


class TrackingError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


MAX_PAGES_READ = 10
AREA_LOOKBACK = timedelta(hours=2)    # a form on a page with no area takes the area of a place or project page read this recently


def _pages_read(items) -> List[dict]:
    """[{label, path}] as stored and shown: plain strings, clipped, at most MAX_PAGES_READ (the latest)."""
    out = []
    for it in (items or [])[-MAX_PAGES_READ:]:
        if isinstance(it, dict) and isinstance(it.get("label"), str) and it["label"].strip():
            out.append({"label": it["label"].strip()[:120], "path": str(it.get("path") or "")[:200] or None})
    return out


def is_bot(user_agent: Optional[str]) -> bool:
    ua = (user_agent or "").lower()
    return not ua or any(m in ua for m in BOT_MARKERS)

# the most leads one list holds: past it the ones quiet longest drop off, and those are mostly the ones agents already have
MAX_LIST = 1000


class TrackingService:
    def __init__(self, db, now: Callable[[], datetime] = datetime.utcnow, polish: Optional[Polish] = None,
                 geo: visitor.Lookup = visitor.default_lookup):
        self.db = db
        self.geo = geo
        self.listings = db.get_collection("listings")  # READ-ONLY here (matching); owned by the listings module
        self.polish = polish
        self.profiles = db.get_collection("agent_public_profiles")
        self.events = db.get_collection("events")
        self.contacts = db.get_collection("contacts")
        self.inquiry_log = db.get_collection("inquiry_log")
        self.now = now

    async def _agent_name(self, agent_id: str) -> str:
        return (await self._people([agent_id])).get(agent_id) or "an agent"

    async def _agent_id(self, slug: str) -> str:
        profile = await self.profiles.find_one({"slug": slug, "is_public": True})
        if not profile:
            raise TrackingError("Agent site not found", 404)
        return profile["agent_id"]

    async def _record(self, agent_id: str, e, type_: str, contact_id: Optional[str], app: Optional[str] = None,
                      who: Optional[dict] = None) -> int:
        """Store one event and return the points it earned."""
        prior = 0
        if type_ == "listing_view" and e.listing_id:
            prior = await self.events.count_documents(
                {"agent_id": agent_id, "anon_id": e.anon_id, "type": "listing_view", "listing_id": e.listing_id})
        now = self.now()
        view_id = getattr(e, "view_id", None)
        # a page view the browser named gets its reading time from later pings; last_seen says whether they are still on it
        reading = {"view_id": view_id, "read_s": 0, "last_seen": now} if view_id else {}
        # how this page was reached inside the site (page views only; an enquiry carries none)
        step = {k: getattr(e, k, None) for k in ("prev", "via", "link")}
        step = {k: v for k, v in step.items() if v}
        await self.events.insert_one({
            "agent_id": agent_id, "anon_id": e.anon_id, "contact_id": contact_id, "type": type_,
            "listing_id": e.listing_id, "source": e.source, "utm": e.utm, **origin.touch_fields(e), "in_app": app, "ts": now,
            **reading, **step, **(who or {}),
        })
        return scoring.event_points(type_, prior)

    async def track_event(self, e: EventIn, user_agent: Optional[str], ip: Optional[str] = None) -> bool:
        """Returns False when ignored (bot / rate limited); never raises for the visitor's benefit
        except for unknown agents. `ip` only finds the area and network (visitor.fields); it is not stored."""
        agent_id = await self._agent_id(e.agent_slug)
        if is_bot(user_agent) or device.is_headless(user_agent):
            return False
        minute_ago = self.now() - timedelta(minutes=1)
        if await self.events.count_documents({"anon_id": e.anon_id, "ts": {"$gte": minute_ago}}) >= MAX_EVENTS_PER_ANON_PER_MINUTE:
            return False
        contact = await self.contacts.find_one({"agent_id": agent_id, "anon_ids": e.anon_id})
        type_, marks = STORED_AS.get(e.type, (e.type, {}))
        who = visitor.fields(user_agent, ip, e.staff, self.geo, e.referrer)
        if type_ == "page_view" and not who.get("robot") and not who.get("staff"):
            await self._looking_again(agent_id, contact, e)
        points = await self._record(agent_id, e, type_, contact["_id"] if contact else None, origin.app_of(user_agent), {**who, **marks})
        if contact:
            await self.contacts.update_one(
                {"_id": contact["_id"]},
                {"$inc": {"score_base": points},
                 # our own people and machines opening a page are not the buyer coming back
                 "$set": {"last_activity_at": self.now(), **({} if who.get("staff") or who.get("robot") else {"buyer_at": self.now()})}})
        return True

    async def _looking_again(self, agent_id: str, contact: Optional[dict], e: EventIn) -> None:
        """A warm buyer back on a project page: whoever works them hears of it (comeback.py), also when the house gave them out. A
        failure never costs the visitor's page its record."""
        try:
            lead = contact or await self.contacts.find_one({"passed_by": agent_id, "anon_ids": e.anon_id})
            await comeback.check(self.db, lead, e.path, self.now(), _tell)
        except Exception:
            logger.exception("looking-again check failed")

    async def ping(self, p: PingIn, user_agent: Optional[str]) -> bool:
        """'Still reading' from an open page: raises its view's reading time (never lowers it) and marks the visitor as here
        now. Only updates a view this same browser recorded in the last PING_WINDOW; it never creates an event."""
        agent_id = await self._agent_id(p.agent_slug)
        if is_bot(user_agent):
            return False
        now = self.now()
        res = await self.events.update_one(
            {"view_id": p.view_id, "agent_id": agent_id, "anon_id": p.anon_id, "ts": {"$gte": now - PING_WINDOW}},
            {"$max": {"read_s": min(p.seconds, MAX_READ_S)}, "$set": {"last_seen": now}})
        return res.matched_count == 1

    async def capture_inquiry(self, i: InquiryIn, user_agent: Optional[str] = None, ip: Optional[str] = None,
                              pages_read: Optional[List[dict]] = None) -> dict:
        """`pages_read`: set by the website chat only (never by the public form): the checked pages this browser read in the visit that
        ended in this enquiry, [{label, path}], kept on the lead as its latest visit's reading (capped)."""
        if limits.is_honeypot(i.website):  # a bot filled the hidden field: look successful, store nothing
            return {"received": True, "new_lead": False}
        if not i.consent:
            raise TrackingError("Consent is required to contact you about this enquiry")
        unregistered = await _unregistered(self.db, i.message) if _unregistered is not None and i.channel == "form" else None
        if unregistered:   # RERA bars taking interest in a project MahaRERA has not registered (areastats.upcoming)
            raise TrackingError(f"{unregistered['name']} is not registered with MahaRERA yet, so we can't take an enquiry for it. "
                                "Leave its name out to ask about registered homes.", 422)
        agent_id = await self._agent_id(i.agent_slug)
        now = self.now()
        app = origin.app_of(user_agent)
        if await limits.over_limit(self.inquiry_log, agent_id, i.phone, i.anon_id, now):
            raise TrackingError(limits.TOO_MANY, 429)
        await limits.record_attempt(self.inquiry_log, agent_id, i.phone, i.anon_id, now)
        contact = await samenumber.find(self.db, agent_id, i.phone)
        created = contact is None
        fields, sources = await self._observe_requirement(agent_id, i)
        if created:
            # anonymous history from this browser becomes the new contact's history
            history = await self.events.find({"agent_id": agent_id, "anon_id": i.anon_id, "contact_id": None}).to_list(1000)
            base, seen = 0, {}
            for ev in sorted(history, key=lambda d: d["ts"]):
                lid = ev.get("listing_id")
                prior = seen.get(lid, 0) if ev["type"] == "listing_view" else 0
                base += scoring.event_points(ev["type"], prior)
                if ev["type"] == "listing_view":
                    seen[lid] = prior + 1
            came_from = origin.first_touch(history, i)
            # the app that opened the page: the first visit's, else this enquiry's (Instagram/Facebook links carry no referrer)
            came_from["app"] = next((ev["in_app"] for ev in sorted(history, key=lambda d: d["ts"]) if ev.get("in_app")), None) or app
            res = await self.contacts.insert_one({
                "_id": uuid.uuid4().hex,
                "agent_id": agent_id, "name": i.name, "phone": i.phone, "message": i.message,
                "anon_ids": [i.anon_id], "stage": "new",
                # a tagged link (src=) wins; else an ad's tags or an AI assistant's utm_source; else the outside site that
                # sent them (google, instagram, ...)
                "source": i.source or origin.utm_source(i.utm) or origin.referrer_source(came_from["referrer"]) or came_from["app"],
                "utm": i.utm,
                "first_touch": came_from, "channel": i.channel,
                "first_listing_id": i.listing_id,
                "callback": bool(i.callback), "callback_time": i.callback_time,
                "consent": {"given_at": now, "purpose": "enquiry follow-up", "agent_slug": i.agent_slug},
                "score_base": base, "created_at": now, "last_activity_at": now, "notes": [],
                "requirement": reqmod.merge(None, fields, sources) if fields else None,
            })
            contact_id = res.inserted_id
            await self.events.update_many(
                {"agent_id": agent_id, "anon_id": i.anon_id, "contact_id": None}, {"$set": {"contact_id": contact_id}})
        else:
            contact_id = contact["_id"]
            await self.contacts.update_one({"_id": contact_id}, {"$addToSet": {"anon_ids": i.anon_id}})
            if i.callback:
                await self.contacts.update_one({"_id": contact_id}, {"$set": {"callback": True, "message": i.message}})
            if not contact.get("first_touch"):  # leads from before page tracking learn where they came from now
                await self.contacts.update_one({"_id": contact_id}, {"$set": {"first_touch": origin.first_touch([], i)}})
            if fields:
                merged = reqmod.merge(contact.get("requirement"), fields, sources)
                await self.contacts.update_one({"_id": contact_id}, {"$set": {"requirement": merged}})
        read = _pages_read(pages_read)
        if read:
            await self.contacts.update_one({"_id": contact_id}, {"$set": {"pages_read": read, "pages_read_at": now}})
        interest = bool(i.interest_in) and await self.record_interest(
            contact_id, i.interest_in, "chat" if i.channel == "chat" else "site", i.bhk, alert=not created) is not None
        points = await self._record(agent_id, i, "inquiry", contact_id, app, visitor.fields(user_agent, ip, False, self.geo))
        await self.contacts.update_one(
            {"_id": contact_id}, {"$inc": {"score_base": points}, "$set": {"last_activity_at": now, "buyer_at": now, "last_message": i.message}})
        if i.callback_time:
            await self.contacts.update_one({"_id": contact_id}, {"$set": {"callback_time": i.callback_time}})
        if not created:
            await stages.reopen(self.db, contact_id, now)
            passed = contact.get("passed_by") and contact.get("agent_id") not in roles.desk_accounts(agent_id)
            if passed and _tell is not None:   # a buyer we passed on: whoever has them hears
                try:
                    await _tell(self.db, contact["agent_id"], "lead_update", "A buyer you were passed enquired again on the site.",
                                {"lead_id": contact_id}, now)
                except Exception:
                    logger.exception("repeat enquiry of %s not told", contact_id)
        # a new lead from the website form: the agent hears now, not when the 2-hour waiting alert comes (inbox/followups.py).
        # The website chat tells them itself (new_chat_lead), and a repeat enquiry from the same number is not a new lead.
        if created and i.channel == "form" and _on_new_lead is not None:
            try:
                await _on_new_lead(self.db, await self.contacts.find_one({"_id": contact_id}) or {})
            except Exception:
                logger.exception("new lead alert for %s failed", contact_id)
        # floor plans or a brochure asked for (2026-12-11: 35 buyers asked, 1 was sent any): the project's brochure is looked for now
        m = REGNO_IN.search(i.message or "")
        if _on_materials_asked is not None and m and MATERIALS_ASK.search(i.message or ""):
            try:
                await _on_materials_asked(self.db, m.group(1), now)
            except Exception:
                logger.exception("materials ask for %s not passed on", m.group(1))
        return {"received": True, "new_lead": created, **({"interest": True} if interest else {})}

    async def record_interest(self, contact_id: str, slug: str, via: str, bhk: Optional[float] = None, *,
                              alert: bool = True) -> Optional[dict]:
        """Keep a buyer's expression of interest on their lead (eoi.py). The project, or None when nothing was kept (no such
        page, or one that takes none). `alert` tells whoever has the lead; a new lead's own alert already does."""
        if _interest_project is None:
            return None
        try:
            project = await _interest_project(self.db, slug)
            contact = await self.contacts.find_one({"_id": contact_id}) if project else None
            if not contact:
                return None
            if await eoi.record(self.db, contact, project, via, bhk, self.now()) and alert and _tell is not None:
                text = numbers.redact(eoi.alert_text(contact, project, bhk))
                for person in dict.fromkeys(x for x in (contact.get("agent_id"), contact.get("assigned_to")) if x):
                    await _tell(self.db, person, "expression_of_interest", text,
                                {"lead_id": contact_id, "screen": f"/studio/leads/{contact_id}",
                                 **({"team": contact["agent_id"]} if person == contact.get("assigned_to") else {})}, self.now())
        except Exception:   # the enquiry or the chat reply never fails for this
            logger.exception("interest of lead %s not kept", contact_id)
            return None
        return project

    async def add_by_hand(self, agent_id: str, by: str, h: HandLeadIn, only: Optional[str] = None) -> dict:
        """A buyer the agent met outside the website (Studio's Add buyer). The same number already on this account is not added
        twice: the agent is sent to that lead instead, with the note kept on it. `by` is the signed-in person (presales add to the
        house account, roles.desk_id). `only`: the account's sales person, who gets the new buyer; a number that is another lead of
        the account changes nothing and does not say whose it is."""
        now = self.now()
        fields, sources = {}, {}
        for k in ("unit_kind", "bhk", "timeline", "financing"):
            if getattr(h, k) is not None:
                fields[k], sources[k] = getattr(h, k), "stated"
        if h.budget_min_inr is not None or h.budget_max_inr is not None:
            fields["budget_min_inr"], fields["budget_max_inr"], sources["budget"] = h.budget_min_inr, h.budget_max_inr, "stated"
        if h.locality:
            fields["localities"], sources["localities"] = [h.locality], "stated"
        note = (h.note or "").strip()
        existing = await samenumber.find(self.db, agent_id, h.phone)
        if existing and only and existing.get("assigned_to") != only:
            raise TrackingError(ANOTHER_LEAD, 409)
        if existing:
            upd: dict = {"$set": {"last_activity_at": now}}
            if fields:
                upd["$set"]["requirement"] = reqmod.merge(existing.get("requirement"), fields, sources)
            if note:
                upd["$push"] = {"notes": {"text": note, "ts": now, "stage": existing["stage"], "by": by}}
            await self.contacts.update_one({"_id": existing["_id"]}, upd)
            return {"id": existing["_id"], "created": False}
        contact_id = uuid.uuid4().hex
        await self.contacts.insert_one({
            "_id": contact_id, "agent_id": agent_id, "name": h.name, "phone": h.phone, "message": None,
            "anon_ids": [], "stage": "new", "source": h.source, "channel": "studio", "added_by": by,
            "consent": {"given_at": now, "purpose": "enquiry follow-up", "recorded_by": by},
            # a buyer met in person is as warm as one who sent an enquiry
            "score_base": scoring.event_points("inquiry"), "created_at": now, "last_activity_at": now,
            "notes": [{"text": note, "ts": now, "stage": "new", "by": by}] if note else [],
            "requirement": reqmod.merge(None, fields, sources) if fields else None,
            **({"assigned_to": only, "assigned_by": by, "assigned_at": now} if only else {}),
        })
        return {"id": contact_id, "created": True}

    async def import_buyers(self, agent_id: str, by: str, body: ImportIn) -> dict:
        """Studio's Import buyers (tracking.importing): the preview of every row, and with `save` the rows marked add written as
        leads. A number already a lead of this account, or of one it passed on, is left as it is (samenumber.py)."""
        phones = {p for p in (importing.phone_of(r.phone) for r in body.rows) if p}
        existing: dict = {}
        if phones:
            for d in await self.contacts.find({"$or": samenumber.scope(agent_id)},
                                              {"phone": 1, "other_phones": 1, "name": 1}).to_list(None):
                for raw in [d.get("phone"), *(d.get("other_phones") or [])]:
                    number = importing.phone_of(raw or "")
                    if number in phones:
                        existing.setdefault(number, d)
        results = importing.check(body.rows, existing)
        added = 0
        if body.save:
            now = self.now()
            docs = []
            for r, res in zip(body.rows, results):
                if res["status"] != "add":
                    continue
                fields, sources = {}, {}
                if r.bhk is not None:
                    fields["bhk"], sources["bhk"] = r.bhk, "stated"
                if r.budget_max_inr:
                    fields["budget_min_inr"], fields["budget_max_inr"], sources["budget"] = None, r.budget_max_inr, "stated"
                locality = (r.locality or "").strip()
                if locality:
                    fields["localities"], sources["localities"] = [locality], "stated"
                note = (r.note or "").strip()
                contact_id = uuid.uuid4().hex
                res["lead_id"] = contact_id
                docs.append({
                    "_id": contact_id, "agent_id": agent_id, "name": res["name"], "phone": res["phone"], "message": None,
                    "anon_ids": [], "stage": body.stage, "source": body.source, "channel": "studio", "added_by": by,
                    "imported_at": now,
                    "consent": {"given_at": now, "purpose": "existing client list", "recorded_by": by},
                    "score_base": scoring.event_points("inquiry"), "created_at": now, "last_activity_at": now,
                    "notes": [{"text": note, "ts": now, "stage": body.stage, "by": by}] if note else [],
                    "requirement": reqmod.merge(None, fields, sources) if fields else None,
                })
            for d in docs:
                await self.contacts.insert_one(d)
            added = len(docs)
        return {"rows": results, "counts": importing.counts(results), "saved": body.save, "added": added}

    async def edit_lead(self, agent_id: str, contact_id: str, e: LeadEdit, by: str, only: Optional[str] = None,
                        passed: bool = False) -> dict:
        """Studio's Edit buyer. A new main number that is already another lead on this account changes nothing: the answer names
        that lead (`same_number`) so the agent can merge the two instead. `passed`: the desk also edits a buyer it gave out (owner,
        25 Dec 2026: every tab and action on a passed lead); the number is checked against the account the lead is on."""
        contact = await self.contacts.find_one(for_account(agent_id, only, contact_id))
        if not contact and passed and not only:
            contact = await self.contacts.find_one(self._given_out(agent_id, contact_id))
        if not contact:
            raise TrackingError("Lead not found", 404)
        sent = e.model_fields_set
        if phone_hidden(contact, only or agent_id) and ({"phone", "other_phones"} & sent):
            # a holder who can't see the number can't read it back by changing it either (numbers.py)
            raise TrackingError("This buyer's number is hidden from you, so you can't change it. Ask the team for it on the lead.", 403)
        changes: dict = {}
        if e.name is not None and e.name != contact.get("name"):
            changes["name"] = e.name
        if e.phone is not None and e.phone != contact.get("phone"):
            # the account's own only: the sheet offers to merge the two (merge_leads); the rest are on the Duplicates screen
            same = await self.contacts.find_one({"agent_id": contact["agent_id"], "phone": {"$in": samenumber.spellings(e.phone)},
                                                 "_id": {"$ne": contact_id}})
            if same and only and same.get("assigned_to") != only:
                raise TrackingError(ANOTHER_LEAD, 409)
            if same:
                return {"saved": False, "same_number": {"id": same["_id"], "name": same.get("name") or ""}}
            changes["phone"] = e.phone
            # the old number is still theirs until the agent takes it off
            olds = [contact["phone"]] if contact.get("phone") else []
            changes["other_phones"] = list(dict.fromkeys([*olds, *(contact.get("other_phones") or [])]))[:5]
        if "other_phones" in sent:
            main = changes.get("phone") or contact.get("phone")
            changes["other_phones"] = [p for p in (e.other_phones or []) if p != main][:5]
        req_keys = [k for k in ("unit_kind", "bhk", "budget_min_inr", "budget_max_inr", "timeline", "financing", "localities") if k in sent]
        if req_keys:
            req = dict(contact.get("requirement") or {})
            srcs = dict(req.get("field_sources") or {})
            for k in req_keys:
                v = getattr(e, k)
                req[k] = (v or []) if k == "localities" else v
                name = "budget" if k.startswith("budget") else k
                if v not in (None, []):
                    srcs[name] = "stated"
                elif not (name == "budget" and (req.get("budget_min_inr") or req.get("budget_max_inr"))):
                    srcs.pop(name, None)   # cleared (a budget keeps its source while either end is still set)
            req["field_sources"] = srcs
            changes["requirement"] = req
        if not changes:
            return {"saved": True, "same_number": None}
        changes["last_activity_at"] = self.now()
        changes["edited"] = {"at": changes["last_activity_at"], "by": by}
        await self.contacts.update_one({"_id": contact_id}, {"$set": changes})
        return {"saved": True, "same_number": None}

    async def merge_leads(self, agent_id: str, keep_id: str, m: MergeIn, by: str) -> dict:
        """Two leads on this account that are the same buyer become the one in the path (tracking.merging)."""
        if keep_id == m.other_id:
            raise TrackingError("Pick a different lead to merge", 422)
        keep = await self.contacts.find_one({"_id": keep_id, "agent_id": agent_id})
        other = await self.contacts.find_one({"_id": m.other_id, "agent_id": agent_id})
        if not keep or not other:
            raise TrackingError("Lead not found", 404)
        if phone_hidden(keep, agent_id) or phone_hidden(other, agent_id):
            # merging would put the hidden number on a lead the agent can see, or the other way round
            raise TrackingError("One of these buyers' numbers is hidden from you. Ask the team to merge them.", 403)
        await self.fold(keep, other, by)
        return {"id": keep_id, "merged": other["_id"]}

    async def fold(self, keep: dict, other: dict, by: str) -> None:
        """`other` becomes part of `keep` and is removed; a copy of both is kept so `unmerge` can put them back. Who may do it is
        the caller's to check."""
        now = self.now()
        keep_id, other_id = keep["_id"], other["_id"]
        changes = merging.combine(keep, other, now, by)
        # the kept lead now holds the other's numbers too: the agent shows them again
        await self.contacts.update_one({"_id": keep_id}, {"$set": changes, "$unset": {"number_shown_to": ""}})
        seen_events = [e["_id"] for e in await self.events.find({"contact_id": other_id}).to_list(None)]
        await self.events.update_many({"contact_id": other_id}, {"$set": {"contact_id": keep_id}})
        merges = self.db.get_collection(merging.MERGES)
        repointed = [d["_id"] for d in await merges.find({"into": other_id}).to_list(None)]
        await merges.update_many({"into": other_id}, {"$set": {"into": keep_id}})
        record = {"_id": other_id, "into": keep_id, "agent_id": other.get("agent_id"), "at": now, "by": by, "name": other.get("name"),
                  "phone": other.get("phone"), "before": {"keep": keep, "other": other}, "set": changes, "events": seen_events,
                  "repointed": repointed}
        await merges.replace_one({"_id": other_id}, record, upsert=True)
        await self.contacts.delete_one({"_id": other_id})
        if _on_merged is not None:
            try:
                chats = await _on_merged(self.db, other_id, keep_id)
                if chats:
                    await merges.update_one({"_id": other_id}, {"$set": {"chats": chats}})
            except Exception:
                logger.exception("relinking chats of merged lead %s failed", other_id)

    async def unmerge(self, removed_id: str) -> dict:
        """Undo a merge: the removed lead is put back as it was and the kept one loses what came from it (merging.undone)."""
        merges = self.db.get_collection(merging.MERGES)
        record = await merges.find_one({"_id": removed_id})
        if not record or not record.get("before"):
            raise TrackingError("That merge cannot be undone", 404)
        keep = await self.contacts.find_one({"_id": record["into"]})
        if not keep:
            raise TrackingError("The lead it was merged into has itself been merged since. Undo that one first.", 409)
        back, gone = merging.undone(record, keep)
        update = {**({"$set": back} if back else {}), **({"$unset": {f: "" for f in gone}} if gone else {})}
        if update:
            await self.contacts.update_one({"_id": keep["_id"]}, update)
        if not await self.contacts.find_one({"_id": removed_id}):
            await self.contacts.insert_one(record["before"]["other"])
        if record.get("events"):
            await self.events.update_many({"_id": {"$in": record["events"]}}, {"$set": {"contact_id": removed_id}})
        if record.get("repointed"):
            await merges.update_many({"_id": {"$in": record["repointed"]}}, {"$set": {"into": removed_id}})
        if _on_merged is not None and record.get("chats"):
            await _on_merged(self.db, keep["_id"], removed_id, record["chats"])
        await merges.delete_one({"_id": removed_id})
        return {"id": keep["_id"], "restored": removed_id}

    async def duplicates(self, agent_id: str) -> dict:
        """The leads that share a number, the one that stays first, and the merges that can still be undone (duplicates.py)."""
        found = await duplicates.groups(self.db, agent_id)
        house = set(roles.desk_accounts(agent_id))
        names = await self._people({lead["agent_id"] for group in found for lead in group} - house)
        return {"groups": [duplicates.view(group, house, names) for group in found],
                "merged": await duplicates.merged(self.db, house)}

    async def merge_duplicates(self, agent_id: str, keep_id: str, other_ids: List[str], by: str) -> dict:
        """Merge leads the Duplicates screen showed together; only those that do share a number with the one kept."""
        group = next((g for g in await duplicates.groups(self.db, agent_id) if any(x["_id"] == keep_id for x in g)), [])
        ids = {x["_id"] for x in group}
        if not other_ids or keep_id in other_ids or not set(other_ids) <= ids:
            raise TrackingError("These leads no longer share a number. Open Duplicates again.", 409)
        for other_id in dict.fromkeys(other_ids):
            await self.fold(await self.contacts.find_one({"_id": keep_id}), await self.contacts.find_one({"_id": other_id}), by)
        return {"id": keep_id, "merged": list(dict.fromkeys(other_ids))}

    async def _own_listing(self, agent_id: str, listing_id: Optional[str]) -> Optional[dict]:
        if not listing_id:
            return None
        return await self.listings.find_one({"_id": listing_id, "agent_id": agent_id})

    async def _observe_requirement(self, agent_id: str, i: InquiryIn):
        """What this enquiry tells us: stated fields > parsed from message > defaults from the enquired listing."""
        fields: dict = {}
        sources: dict = {}
        stated = {"unit_kind": i.unit_kind, "bhk": i.bhk, "timeline": i.timeline, "financing": i.financing}
        for k, v in stated.items():
            if v is not None:
                fields[k], sources[k] = v, "stated"
        if i.budget_min_inr is not None or i.budget_max_inr is not None:
            fields["budget_min_inr"], fields["budget_max_inr"], sources["budget"] = i.budget_min_inr, i.budget_max_inr, "stated"
        for k, v in reqmod.infer_from_message(i.message).items():
            name = "budget" if k.startswith("budget") else k
            if sources.get(name) != "stated":  # stated always wins within one enquiry
                fields[k] = v
                sources[name] = "inferred"
        listing = await self._own_listing(agent_id, i.listing_id)
        if listing:
            # the listing's area is only a fallback: a place the buyer names in their message wins
            if listing.get("locality") and "localities" not in sources:
                fields["localities"], sources["localities"] = [listing["locality"]], "default"
            if "bhk" not in sources and listing.get("bhk"):
                fields["bhk"], sources["bhk"] = listing["bhk"], "default"
        if "localities" not in sources:
            # an enquiry on a project or area page is about that area (2026-10-30: Subhash asked for a visit at 96 Arrcade, Kharadi,
            # and our follow-up asked him which part of Pune he wanted, because his lead had no area)
            area = await self._page_area(i.path) or await self._area_read_before(i)
            if area:
                fields["localities"], sources["localities"] = [area], "default"
        # a buyer who only enquired about a listing has no requirement worth storing beyond its defaults
        return fields, sources

    async def _area_read_before(self, i: InquiryIn) -> Optional[str]:
        """For a form on a page with no area of its own (/enquire, the contact page): the area of the last place or project page this
        browser read in the AREA_LOOKBACK before it (14 Dec 2026: Shrenik read /pune/viman-nagar, tapped through to /enquire a second
        later, and his lead had no area). None when they read none."""
        if not i.anon_id:
            return None
        since = self.now() - AREA_LOOKBACK
        views = await self.events.find({"anon_id": i.anon_id, "type": "page_view", "ts": {"$gte": since}}).to_list(200)
        for ev in sorted(views, key=lambda d: d["ts"], reverse=True):
            area = await self._page_area(ev.get("path"))
            if area:
                return area
        return None

    async def _page_area(self, path: Optional[str]) -> Optional[str]:
        """The area of the page a form was on: a place page or list (/pune/<area>/..., before 2026-12-04 /projects/area/<area>/...)
        by its slug, a project page (either address, core/paths.py) by the project's area."""
        path = (path or "").split("?")[0]
        place = paths.place_of_path(path)
        if place:   # one of our areas, else any Pune place we keep (14 Dec 2026: /pune/viman-nagar is not one of the 8 areas)
            area = areas.get(place[0]) or pune_places.BY_SLUG.get(place[0])
            return area.name if area else None
        slug = paths.project_slug(path)
        if not slug or _project_area is None:
            return None
        try:   # a lookup failure never loses the enquiry
            return await _project_area(self.db, slug)
        except Exception:
            logger.exception("project area lookup failed for %s", path)
            return None

    # ---- agent-facing (owner scoped) ----

    async def _links(self, docs: list) -> dict:
        """{lead id: {name, url}} of the project page each lead is about (owner, 2026-12-05: "in leads always show the full project
        url"). A slug the register no longer knows still gets its address (/projects/<slug> redirects), without a name."""
        slugs = {c["_id"]: lead_project_slug(c) for c in docs}
        found: dict = {}
        if _project_links is not None and any(slugs.values()):
            try:   # a lookup failure never hides the leads
                found = await _project_links(self.db, [s for s in slugs.values() if s])
            except Exception:
                logger.exception("project links lookup failed")
        site = brand.site()
        return {cid: found.get(s) or {"name": None, "url": f"{site}/projects/{s}"} for cid, s in slugs.items() if s}

    @staticmethod
    def _place(c: dict, project: Optional[dict]) -> tuple:
        """(area, the known Pune place it names or None): the first area they named, else the area of the project they asked about."""
        area = next(iter((c.get("requirement") or {}).get("localities") or []), None) or (project or {}).get("area")
        return area, pune_places.in_search(area) if area else None

    def _view(self, c: dict, contact: Optional[dict] = None, project: Optional[dict] = None, viewer: Optional[str] = None,
              buyer: Optional[dict] = None, convs: Iterable[dict] = (), zones: Optional[Dict[str, str]] = None) -> dict:
        now = self.now()
        locked = bool(viewer) and phone_hidden(c, viewer)   # given to them, not approved yet (numbers.py)
        value = scoring.of(c, now)
        area, hit = self._place(c, project)
        said = visitresult.buyer_said(convs)
        req = c.get("requirement") or {}
        return {
            "id": c["_id"], "name": numbers.redact(c["name"]) if locked else c["name"], "phone": None if locked else c["phone"], "phone_locked": locked, "stage": c["stage"],
            # our WhatsApp can reach them: Studio offers the approved templates, which the server sends without showing the number
            "can_whatsapp": bool(contactmod.wa_digits(c.get("phone"))),
            "source": c.get("source"),
            "message": numbers.redact(c.get("last_message") or c.get("message")) if locked else (c.get("last_message") or c.get("message")),
            "callback_time": numbers.redact(c.get("callback_time")) if locked else c.get("callback_time"),
            "score": value, "temperature": scoring.heat(c, now), "rank": prospect.rank(c, (project or {}).get("price")),
            "column": c.get("column"),   # the pipeline column it was put in (columns.py); none: the first of its stage
            "worth_inr": prospect.value_of(c, (project or {}).get("price")),   # their budget, else the price of the size they asked about
            "budget_inr": req.get("budget_max_inr") or req.get("budget_min_inr"),
            "visit_at": visitresult.visit_at(c), "visit": visitresult.latest(c),
            "visit_said": numbers.redact(said) if locked else said,   # the buyer's own answer to "how was the visit?" on WhatsApp
            "no_visit": reach.wants_visit(c, scoring.temperature(value), now),
            "first_listing_id": c.get("first_listing_id"),
            "eoi": eoi.public(c),   # the projects they expressed interest in (eoi.py)
            "first_touch": c.get("first_touch"), "channel": origin.channel_of(c),
            "requirement_line": reqmod.requirement_line(reqmod.public(c.get("requirement"))),
            "outcome": outcomes.public(c.get("outcome")),
            "deal_value_inr": c.get("deal_value_inr"),
            "reminder_at": reminder_at(c),   # the person's own reminder, while it is still to ring
            "created_at": c["created_at"], "last_activity_at": c["last_activity_at"],
            # when the buyer last did something, a message included: what Leads is ordered by (owner, 1 Jan 2027)
            "buyer_at": max(t for t in (scoring.buyer_at(c), contactmod.last_heard(convs), c["created_at"]) if t),
            "contact": contact,
            # what the buyer last did and when, and whether they are on the site now (seen.py); never their number
            "buyer": buyer,
            "project": project,
            "area": area,
            # the known Pune place that text names and its zone ("East Pune"), so the pipeline groups and picks areas by zone
            "place": {"key": hit[0].key, "name": hit[0].name, "zone": (zones or {}).get(hit[0].key) or hit[0].region} if hit else None,
            "abroad": abroad.told(c, convs),   # with what they read, once the caller has it (abroad.py)
            "holder": None,
            # the account's sales person working it (their name is added by _assigned) and whether the agent showed them the number
            "assigned": None,
            "number_shown_to_assigned": bool(c.get("assigned_to")) and not phone_hidden(c, c["assigned_to"]),
            "follow_up": self._follow_up(c),
        }

    async def _assigned(self, docs: list) -> dict:
        """{lead id: {id, name, at}} of the sales person each lead is assigned to; a lead nobody was given is left out."""
        names = await seats.member_names(self.db, [(c["agent_id"], c.get("assigned_to")) for c in docs])
        return {c["_id"]: {"id": c["assigned_to"], "name": names.get((c["agent_id"], c["assigned_to"])) or "A sales person",
                           "at": c.get("assigned_at")} for c in docs if c.get("assigned_to")}

    @staticmethod
    def _whose(agent_id: str, passed: bool, only: Optional[str] = None) -> dict:
        """The account's leads, and with `passed` also those it passed on (the house's desk sees every buyer it gave out, with who
        holds them: docs/plan/studio-crm.md, the pipeline's holder). `only`: the ones assigned to this sales person, never more."""
        if only or not passed:
            return for_account(agent_id, only)
        ours = {"$in": roles.desk_accounts(agent_id)}
        return {"$or": [{"agent_id": ours}, {"passed_by": ours}]}

    @staticmethod
    def _given_out(agent_id: str, contact_id: str, watched: bool = False) -> dict:
        """A lead that is no longer on this account but still the desk's to follow: `_whose` with `passed`, for one lead."""
        ours = {"$in": roles.desk_accounts(agent_id)}
        return {"_id": contact_id, "$or": [{"passed_by": ours}, {"agent_id": ours}] + ([{"watched_by": agent_id}] if watched else [])}

    async def list_leads(self, agent_id: str, stage: Optional[str] = None, limit: int = 50, passed: bool = False,
                         only: Optional[str] = None) -> list:
        flt = self._whose(agent_id, passed, only)
        if stage:
            flt["stage"] = stage
        docs = await self.contacts.find(flt).sort("last_activity_at", -1).limit(min(limit, MAX_LIST)).to_list(MAX_LIST)
        convs = await contactmod.conversations_by_lead(self.db, docs)
        links = await self._links(docs)
        holders = await self._people(d["agent_id"] for d in docs if d["agent_id"] != agent_id)
        now = self.now()
        last = await seen.last_views(self.db, [d["_id"] for d in docs], now)
        assigned = await self._assigned(docs)
        away = await abroad.events_by_lead(self.db, [d["_id"] for d in docs])
        zones = await seats.regions(self.db)
        ends = {d["_id"]: d["notes"][-1] for d in docs if d.get("notes")}
        writers = await self._people((n.get("by") for n in ends.values()), team=agent_id)
        views = []
        for d in docs:   # most-recent first
            v = self._view(d, contactmod.state_of(d, convs[d["_id"]]), links.get(d["_id"]), viewer=only or agent_id,
                           buyer=seen.activity(convs[d["_id"]], last.get(d["_id"]), now), convs=convs[d["_id"]], zones=zones)
            v["assigned"] = assigned.get(d["_id"])
            v["abroad"] = v["abroad"] or abroad.by_reading(away.get(d["_id"], []))
            n = ends.get(d["_id"])
            v["last_note"] = {"text": numbers.redact(n.get("text")) if v["phone_locked"] else n.get("text"), "ts": n.get("ts"),
                              "by_name": writers.get(n.get("by"))} if n else None
            if d["agent_id"] != agent_id:   # passed on: theirs to work, shown so the desk sees who has it
                v["holder"] = {"id": d["agent_id"], "name": holders.get(d["agent_id"]) or "an agent"}
            views.append(v)
        # high value first, small budgets last (prospect.rank), then hottest; ties stay most-recent first
        return sorted(views, key=lambda v: (v["rank"], -v["score"]))

    async def pipeline(self, agent_id: str, passed: bool = False, only: Optional[str] = None) -> dict:
        """Per stage, how many buyers and the deals' worth, over every lead of the account (and those it passed on: pipeline.py)."""
        docs = await self.contacts.find(self._whose(agent_id, passed, only), pipeline.FIELDS).to_list(None)
        return pipeline.summary(docs, self.now())

    async def reach(self, agent_id: str, days: int, passed: bool = False, only: Optional[str] = None) -> dict:
        """How far the leads of the last `days` got (reach.py), for Studio's Dashboard."""
        now, mine = self.now(), self._whose(agent_id, passed, only)
        known = await leadcount.known_numbers(self.db)
        docs = await leadcount.leads(self.db, {**mine, "created_at": {"$gte": now - timedelta(days=days)}}, known)
        links = await self._links(docs)
        people = await self._people((d["agent_id"] for d in docs if d["agent_id"] != agent_id))
        sales = await self._assigned(docs)
        return reach.report(
            docs, days,
            project=lambda d: (links.get(d["_id"]) or {}).get("name"),
            agent=lambda d: people.get(d["agent_id"]) or (sales.get(d["_id"]) or {}).get("name") or "Not given yet")

    async def origins(self, agent_id: str, days: int = 7) -> dict:
        """Where people came from in the last `days`: per source, the visitors, website chats and leads. A record from before
        pages were tracked (2026-10-17) and without a src= tag counts as 'unknown', never as 'direct'."""
        since = self.now() - timedelta(days=days)
        rows: dict = {}

        def add(key: str, col: str) -> None:
            r = rows.setdefault(key, {"source": key, "visitors": 0, "chats": 0, "leads": 0})
            r[col] += 1

        def key_of(source, referrer, tracked: bool, utm=None) -> str:
            source = None if source == "chat" else source  # 'chat' is how they reached us, not where from
            return origin.source_key(source, referrer, utm) if (tracked or source) else "unknown"

        first: dict = {}  # anon_id -> its first event in the window
        async for ev in self.events.find({"agent_id": agent_id, "ts": {"$gte": since}, "type": {"$in": ["page_view", "listing_view"]}, "robot": {"$ne": True}},
                                         {"anon_id": 1, "source": 1, "referrer": 1, "landing": 1, "utm": 1, "ts": 1}).sort("ts", 1).limit(50000):
            first.setdefault(ev["anon_id"], ev)
        for ev in first.values():
            add(key_of(ev.get("source"), ev.get("referrer"), "landing" in ev, ev.get("utm")), "visitors")
        profile = await self.profiles.find_one({"agent_id": agent_id})
        if profile:
            async for s in self.db.get_collection("chat_sessions").find(
                    {"agent_slug": profile["slug"], "created_at": {"$gte": since}, "messages.0": {"$exists": True}}, {"origin": 1}):
                o = s.get("origin")
                add(key_of((o or {}).get("source"), (o or {}).get("referrer"), o is not None), "chats")
        known = await leadcount.known_numbers(self.db)   # a lead is what every report calls one (tracking.leadcount)
        async for c in self.contacts.find({"agent_id": agent_id, "created_at": {"$gte": since}}):
            if not leadcount.is_lead(c, known):
                continue
            ft = c.get("first_touch")
            add(key_of(c.get("source"), (ft or {}).get("referrer"), ft is not None, c.get("utm")), "leads")
        ordered = sorted(rows.values(), key=lambda r: (r["source"] == "unknown", -r["leads"], -r["chats"], -r["visitors"]))
        for r in ordered:
            r["posts"] = await self._posts_for_tag(agent_id, r["source"]) if r["source"] not in ("direct", "unknown") else []
        return {"days": days, "rows": ordered}

    async def _posts_for_tag(self, agent_id: str, tag: str) -> list:
        """The published posts whose caption carries this src= tag (campaign posts link the listing page with ?src=fb_<angle>),
        newest first: so a row of the origins report opens the post that brought the visitors."""
        rx = re.compile("src=" + re.escape(tag) + r"(?![\w-])")
        docs = await self.db.get_collection("content_calendar").find(
            {"caption": rx, "permalink": {"$nin": [None, ""]}, "agent_id": {"$in": [agent_id, None]}},
            {"permalink": 1, "kind": 1, "channel": 1, "status": 1, "published_at": 1}).sort("published_at", -1).limit(3).to_list(3)
        return [{"url": d["permalink"], "kind": d.get("kind") or "post", "channel": d.get("channel"), "published_at": d.get("published_at"),
                 "removed": d.get("status") == "removed"} for d in docs]

    async def _agent_listings(self, agent_id: str) -> list:
        return await self.listings.find({"agent_id": agent_id}).to_list(500)

    def _matches(self, contact: dict, req: Optional[dict], listings: list) -> list:
        transaction, ref_type = matching.match_context(contact, {l["_id"]: l for l in listings})
        return matching.top_matches(req, listings, transaction, ref_type)

    def _follow_up(self, c: dict) -> dict:
        due = c.get("follow_up_due_at")
        return {"due_at": due, "overdue": bool(due and due < self.now() and c["stage"] not in stages.CLOSED)}

    async def lead_detail(self, agent_id: str, contact_id: str, person: Optional[str] = None, only: Optional[str] = None,
                          watched: bool = True) -> dict:
        """`person`: who is signed in (presales work the house's leads), for the record of who saw which number (numbers.py).
        `only`: the account's sales person, for whom only a lead assigned to them exists.
        `watched`: False for root presales, who do not open an enquiry made on an agent's own site."""
        contact = await self.contacts.find_one(for_account(agent_id, only, contact_id))
        # the owner who passed a buyer still opens the lead to see it went (2026-10-26: Saket's link said "not found" after the pass);
        # it is read only for them: every change goes through the agent's own lead (update_stage reads agent_id)
        # and an enquiry on an agent's own site that the owner watches (inbox/followups.agent_site_enquiries) opens the same way
        passed_away = contact is None and not only and await self.contacts.find_one(
            self._given_out(agent_id, contact_id, watched)) is not None
        if passed_away:
            contact = await self.contacts.find_one({"_id": contact_id})
        if not contact:
            # a lead merged into another: its old links and alerts open the one it became (tracking.merging)
            gone = await self.db.get_collection(merging.MERGES).find_one({"_id": contact_id, "agent_id": agent_id})
            if gone and gone.get("into") != contact_id:
                return await self.lead_detail(agent_id, gone["into"], person, only, watched)
            raise TrackingError("Lead not found", 404)
        events = await self.events.find({"contact_id": contact_id}).sort("ts", 1).to_list(500)
        listings = await self._agent_listings(agent_id)
        convs = await contactmod.conversations_by_lead(self.db, [contact])
        last = await seen.last_views(self.db, [contact_id], self.now())
        view = self._view(contact, contactmod.state_of(contact, convs[contact_id]), (await self._links([contact])).get(contact_id),
                          viewer=only or agent_id, buyer=seen.activity(convs[contact_id], last.get(contact_id), self.now()),
                          convs=convs[contact_id])
        view["assigned"] = (await self._assigned([contact])).get(contact_id)
        view["abroad"] = view["abroad"] or abroad.by_reading(events)
        req = reqmod.public(contact.get("requirement"))
        titles = {l["_id"]: l.get("title") for l in listings if l.get("title")}
        counts = summary.event_counts(events, titles)
        locked = view["phone_locked"]
        notes = await self._named_notes(contact.get("notes", []), contact["agent_id"])
        if locked:   # the number is hidden from them: not in anyone's words on the lead either (numbers.py)
            notes = [{**n, "text": numbers.redact(n.get("text"))} for n in notes]
        else:
            await numbers.shown(self.db, contact, person or agent_id, self.now(), "lead_page")
        off = botoff.off(contact, [c["doc"] for c in convs[contact_id]])
        return {
            **view, "notes": notes, "bot_off": {"why": off["why"], "at": off["at"]} if off else None,
            "consent": contact.get("consent"),
            "other_phones": [] if locked else list(contact.get("other_phones") or []),
            # the card the agent got when this buyer was passed to them (inbox/handover.py): everything known at the time
            "handover": {"text": numbers.redact(h["text"]) if locked else h["text"], "at": h.get("at")}
            if (h := contact.get("handover") or {}).get("text") else None,
            "number": await numbers.state(self.db, contact, only or agent_id),
            "passed_to": await self._agent_name(contact["agent_id"]) if passed_away else None,
            "timeline": sorted([{"type": e["type"], "listing_id": e.get("listing_id"), "source": e.get("source"),
                                 "path": e.get("path"), "ts": e["ts"]} for e in events]
                               + [{"type": f"call_{k['outcome']}", "listing_id": None, "source": None, "path": None, "ts": k["ts"]}
                                  for k in contact.get("calls") or []], key=lambda t: t["ts"]),
            "requirement": req,
            "pages_read": _pages_read(contact.get("pages_read")),
            "ai_summary": summary.ai_summary(req, counts, contact.get("source"), contact["stage"], view["temperature"]),
            "next_action": summary.next_action(contact, view["temperature"], req, self.now()),
            "matches": self._matches(contact, req, listings),
        }

    async def _people(self, ids, team: Optional[str] = None) -> dict:
        """{id: name} by their agent page's name or their account's (presales and sales may have no page). `team`: an account's own
        sales people are called what their agent called them."""
        ids = {i for i in ids if i}
        names: dict = {}
        if ids:
            names = {str(p["agent_id"]): ((p.get("branding_data") or {}).get("business_name") or p.get("agent_name") or p.get("slug") or "").strip()
                     for p in await self.profiles.find({"agent_id": {"$in": list(ids)}}).to_list(len(ids) + 5)}
            names = {k: v for k, v in names.items() if v}
            rest = [i for i in ids if i not in names]
            if rest:
                names.update(await roles.names(self.db, rest))
            if team:
                names.update({p: n for (_, p), n in (await seats.member_names(self.db, [(team, i) for i in ids])).items()})
        return names

    async def _named_notes(self, notes: list, team: Optional[str] = None) -> list:
        """Each note with `by_name`: who wrote it; None for notes from before 5 Dec 2026, which did not keep who."""
        names = await self._people((n.get("by") for n in notes), team)
        return [{**n, "by_name": names.get(n.get("by"))} for n in notes]

    # ---- an agent's team (assigning.py, numbers.show_to_team) -------------------------------------------------------------------

    async def assign(self, agent_id: str, contact_id: str, to: Optional[str], by: str) -> dict:
        """The agent gives a lead to one of their sales people, or takes it back; the new person hears of it."""
        now = self.now()
        try:
            given = await assigning.assign(self.db, agent_id, contact_id, to, by, now)
        except assigning.AssignError as e:
            raise TrackingError(str(e), e.status_code)
        if given:
            await self._tell_given([given], "", now)
        return await self.lead_detail(agent_id, contact_id, person=by)

    async def assign_many(self, agent_id: str, lead_ids: Iterable[str], to: str, by: str) -> dict:
        """Several leads to one sales person at once, with one alert for all of them. `skipped`: theirs already, or no longer the agent's."""
        now, ids, given = self.now(), list(dict.fromkeys(lead_ids)), []
        for lead_id in ids:
            try:
                lead = await assigning.assign(self.db, agent_id, lead_id, to, by, now)
            except assigning.AssignError as e:
                if e.status_code != 404:   # nobody to give them to: the same for every lead
                    raise TrackingError(str(e), e.status_code)
                continue
            if lead:
                given.append(lead)
        await self._tell_given(given, f"{len(given)} buyers are yours to work now.", now)
        return {"assigned": len(given), "skipped": len(ids) - len(given)}

    async def show_number_to_team(self, agent_id: str, contact_id: str, show: bool, by: str) -> dict:
        now = self.now()
        try:
            lead = await numbers.show_to_team(self.db, agent_id, contact_id, show, by, now)
        except numbers.NumberError as e:
            raise TrackingError(str(e), e.status_code)
        if show and phone_hidden(lead, lead["assigned_to"]):
            await self._tell_worker(lead, "number_decided", f"You can now see {lead.get('name') or 'the buyer'}'s number on the lead.", now)
        return await self.lead_detail(agent_id, contact_id, person=by)

    async def assign_by_area(self) -> int:
        """The new leads of agents whose sales people handle areas go to them (assigning.by_area). -> how many. One alert a person,
        however many came at once."""
        async def place_of(leads: list) -> dict:
            links = await self._links(leads)
            hits = {c["_id"]: self._place(c, links.get(c["_id"]))[1] for c in leads}
            return {k: hit[0].key for k, hit in hits.items() if hit}

        now, given = self.now(), {}
        for lead in await assigning.by_area(self.db, now, place_of):
            given.setdefault((lead["agent_id"], lead["assigned_to"]), []).append(lead)
        for leads in given.values():
            await self._tell_given(leads, f"{len(leads)} buyers in your areas are yours to work now.", now)
        return sum(len(leads) for leads in given.values())

    async def _tell_given(self, leads: List[dict], several: str, now: datetime) -> None:
        """One alert to the person these leads went to: about the lead when it is one, else `several`."""
        if len(leads) == 1:
            await self._tell_worker(leads[0], "lead_assigned", f"{leads[0].get('name') or 'A buyer'} is yours to work now. "
                                    "Open the lead and message them from Studio.", now)
        elif leads:
            await self._tell_worker(leads[0], "lead_assigned", several, now, "/studio/leads")

    async def _tell_worker(self, lead: dict, kind: str, text: str, now: datetime, path: Optional[str] = None) -> None:
        """An alert never stops what the agent did."""
        if _tell is None:
            return
        try:
            await _tell(self.db, lead["assigned_to"], kind, numbers.redact(text), lead_ref(lead, path), now)
        except Exception:
            logger.exception("team alert for lead %s failed", lead.get("_id"))

    async def update_stage(self, agent_id: str, contact_id: str, u: StageUpdate, by: Optional[str] = None,
                           only: Optional[str] = None, passed: bool = False) -> dict:
        """`agent_id` is the account the lead is on (presales work the house's, roles.desk_id); `by` the person signed in, recorded
        on the note, the call and the stage change (docs/plan/studio-crm.md step 6). Without it, the account.
        `passed`: the desk may also move a buyer it gave out (owner, 22 Dec 2026: 66 leads stood in New and only their agents could
        move them), and since 25 Dec 2026 log a call and set the follow-up too (owner: "all tabs and functionality needs to be there").
        A reminder the desk sets rings for the person who set it, not the agent (inbox/reminders.who)."""
        by = by or agent_id
        mine = for_account(agent_id, only, contact_id)
        contact = await self.contacts.find_one(mine)
        away = None
        if not contact and passed and not only:
            away = contact = await self.contacts.find_one(self._given_out(agent_id, contact_id))
            if away:
                mine = {"_id": contact_id, "agent_id": away["agent_id"]}
        if not contact:
            raise TrackingError("Lead not found", 404)
        now = self.now()
        changes = {"last_activity_at": now}
        unset: dict = {}
        won_listing = None
        sent_reminder = "reminder_at" in u.model_fields_set
        if u.reminder_at is not None:
            if u.reminder_at <= now:
                raise TrackingError("That time has passed. Pick a later one.", 422)
            if u.reminder_at > now + REMINDER_MAX:
                raise TrackingError("Pick a time within a year", 422)
            if not u.stage and contact["stage"] in stages.CLOSED:
                raise TrackingError("This lead is closed. Move it back to an open stage to set a follow-up.", 422)
        # a time the person picked stands: what we work out ourselves below never takes the follow-up away from it
        ahead = None if sent_reminder else reminder_ahead(contact, now)
        to = stages.settle(u.stage, u.outcome.lost_reason if u.outcome else None, contact)
        if to != u.stage:   # the stage already says why
            u = u.model_copy(update={"stage": to, "outcome": None})
        if u.stage:
            changes["stage"] = u.stage
            if u.stage in stages.CLOSED:
                lid = None
                if u.stage == "won":
                    lid = (u.outcome.listing_id if u.outcome and u.outcome.listing_id else None) or contact.get("first_listing_id")
                    if lid:
                        won_listing = await self._own_listing(contact["agent_id"], lid)
                        if won_listing is None:
                            if u.outcome and u.outcome.listing_id:
                                raise TrackingError("Listing not found", 422)
                            lid = None  # the enquired listing no longer exists: record the deal without it
                changes["outcome"] = outcomes.build_outcome(u.stage, u.outcome, lid, now)
            else:
                changes["outcome"] = None  # opening it again clears the result
            if u.stage == "contacted" and (contact["stage"] != "contacted" or not contact.get("follow_up_due_at")):
                changes["contacted_at"] = now
                changes["follow_up_due_at"] = ahead or now + timedelta(days=FOLLOW_UP_DAYS)
        if u.call:
            # a logged call is contact: a New lead moves to Contacted; nobody picked up -> try again tomorrow unless a date is set
            if not u.stage and contact["stage"] == "new":
                changes.update(stage="contacted", contacted_at=now, follow_up_due_at=ahead or now + timedelta(days=FOLLOW_UP_DAYS))
            if u.call == "no_answer" and u.follow_up_at is None:
                changes["follow_up_due_at"] = ahead or now + timedelta(days=1)
            # they picked up: an overdue follow-up is done, the next one is the usual days on (it kept them on top of the call list)
            due = contact.get("follow_up_due_at")
            if u.call == "answered" and u.follow_up_at is None and "follow_up_due_at" not in changes and due and due <= now:
                changes["follow_up_due_at"] = ahead or now + timedelta(days=FOLLOW_UP_DAYS)
        elif (not u.stage and u.column is None and contact["stage"] == "new"
              and contactmod.worked_note({"by": by, "text": u.note})):
            # a note of a contact ("Not received call", "Talk done") is one: notes left 19 leads the team had worked in New (27 Dec 2026)
            due = contact.get("follow_up_due_at")
            changes.update(stage="contacted", contacted_at=now, follow_up_due_at=ahead or (due if due and due > now else now + timedelta(days=FOLLOW_UP_DAYS)))
        if u.follow_up_at is not None:
            # with a no answer it is our own next try (inbox/desk.outcome), not a date someone picked
            changes["follow_up_due_at"] = ahead if ahead and u.call == "no_answer" else u.follow_up_at
        if u.stage in stages.CLOSED:
            unset["reminder"] = ""
        elif u.reminder_at is not None:
            changes["reminder"] = {"at": u.reminder_at, "by": by, "set_at": now, "alerted_at": None}
            changes["follow_up_due_at"] = u.reminder_at
        elif sent_reminder:
            unset["reminder"] = ""
            due = contact.get("follow_up_due_at")
            if due and due == (contact.get("reminder") or {}).get("at") and "follow_up_due_at" not in changes:
                unset["follow_up_due_at"] = ""   # the date came with the reminder; one the system moved since stays
        if u.column is not None:
            stands_for = await columns.stage_of(self.db, u.column)
            if stands_for != (changes.get("stage") or contact["stage"]):
                raise TrackingError("That column has changed. Refresh the board and move the buyer again.", 409)
            changes["column"] = u.column
        elif changes.get("stage", contact["stage"]) != contact["stage"]:
            unset["column"] = ""   # a move that named no column: the first of the new stage
        if u.bot == "on":
            changes["bot_on_at"] = now   # after a note or a reply the bot stays quiet until this (botoff.py)
        if u.visit_at is not None:
            changes["visit_at"] = u.visit_at
        if u.deal_value_inr is not None:
            changes["deal_value_inr"] = u.deal_value_inr or None
        upd = {"$set": changes}
        push = {}
        # who logged it: the signed-in Studio account (5 Dec 2026: a call note stored only its outcome and time, so nobody could
        # tell who made the call once a lead had been passed on). Every status change and call carries its note (schemas.StageUpdate
        # asks for one); a closed lead without one gets it from its outcome.
        note = (u.note or "").strip() or (outcomes.note(u.stage, u.outcome) if u.stage in stages.CLOSED else "")
        if u.visit:
            push["visit_results"] = {**u.visit.model_dump(), "at": now, "by": by}
            note = "\n".join(x for x in (visitresult.note(u.visit.result, u.visit.stopping), note) if x)
        if note:
            push["notes"] = {"text": note, "ts": now, "stage": u.stage or changes.get("stage") or contact["stage"], "by": by}
        if u.call:
            push["calls"] = {"outcome": u.call, "ts": now, "by": by, "note": note or None}
        if changes.get("stage") and changes["stage"] != contact["stage"]:
            push["stage_changes"] = {"from": contact["stage"], "to": changes["stage"], "at": now, "by": by,
                                     "why": None if u.stage else "call logged" if u.call else "noted a contact", "note": note or None}
        if push:
            upd["$push"] = push
        if unset:
            upd["$unset"] = unset
        await self.contacts.update_one(mine, upd)
        detail = await self.lead_detail(agent_id, contact_id, person=by, only=only)
        if won_listing is not None and not only and not away:   # the listing is the agent's to change
            detail["suggest_listing_status"] = {
                "listing_id": won_listing["_id"], "status": "rented" if won_listing.get("transaction") == "rent" else "sold"}
        return detail

    async def followup_draft(self, agent_id: str, contact_id: str, body: Optional[DraftIn] = None, only: Optional[str] = None,
                             passed: bool = False) -> dict:
        """`passed`: also for a buyer the desk gave out (edit_lead)."""
        contact = await self.contacts.find_one(for_account(agent_id, only, contact_id))
        if not contact and passed and not only:
            contact = await self.contacts.find_one(self._given_out(agent_id, contact_id))
        if not contact:
            raise TrackingError("Lead not found", 404)
        listings = await self._agent_listings(agent_id)
        req = reqmod.public(contact.get("requirement"))
        first = next((l for l in listings if l["_id"] == contact.get("first_listing_id")), None)
        others = [m for m in self._matches(contact, req, listings) if m["listing_id"] != contact.get("first_listing_id")]
        draft = build_draft(contact, req, listing_label(first), others[0] if others else None,
                            (body.language if body else "en"), self.now())
        message = await polish_safely(draft, self.polish)
        if phone_hidden(contact, only or agent_id):
            raise TrackingError("This buyer's number is hidden from you. Message them from Studio, or ask the team for the number.", 409)
        return {"message": message, "whatsapp_url": whatsapp_url(contact["phone"], message),
                "language": draft["language"], "based_on": draft["based_on"]}

    async def today(self, agent_id: str, only: Optional[str] = None) -> dict:
        from .today import build_today
        return await build_today(self, agent_id, only)

    async def performance(self, agent_id: str) -> dict:
        from .performance import build_performance
        return await build_performance(self, agent_id)

    async def listing_activity(self, agent_id: str, listing_id: str, limit: int = 50) -> dict:
        from .activity import build_activity
        return await build_activity(self, agent_id, listing_id, limit)
