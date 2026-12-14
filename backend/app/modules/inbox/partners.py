"""Area partner invitations: agents hear about our buyers before they join (owner, 14 Dec 2026: "instead of agents actually
joining, let's start sending them join messages every time we get leads", from the last 2 weeks' leads on).

The message is an invitation to be our one partner agent for an area, and the buyers are its proof. Everything goes from our
WhatsApp number as two approved MARKETING templates with three quick-reply buttons (Join as partner / Thinking about it / Not
interested):
  - INVITE (once per agent): how many buyers asked about their area in the last 14 days, the area's page on our site and one of
    those buyers as a sample line (where they found us, the page they landed on, what they read, size, budget, when).
  - BUYER (then, as buyers come in): the newest buyer in their area and how many asked in the last 30 days. At most one a day;
    an agent "thinking" for two weeks gets one a week.
A buyer is never named: no name, number or their own words reach an agent here (the lead board's card is the only source,
board.card). Every figure comes from our records, and a lead without a number or wanting nothing we can say is never a sample.

Who is asked (`partner_prospects`, written only here, _id = the agent's WhatsApp digits): the numbers the owner adds in Studio >
Agents > Partners, with the areas each one covers. An area that has its partner already (PARTNER_TAKEN_AREAS, Kharadi by default,
and the areas of any prospect marked partner) is never offered.

What protects our number (the same number buyers use; a drop in its quality rating would limit the buyer side too):
  - Not interested, STOP, or a person on our side marking "do not contact" ends it for good.
  - Three messages with no tap at all and they get no more ("silent").
  - At most PARTNER_INVITES_PER_DAY new agents a day, in working hours (IST), and none at all while Meta rates the number's
    quality below green. Agents who already tapped keep hearing from us.
  - Until Meta approves a template its sends fail with 132001: nothing is marked sent and the step waits an hour.

The taps (whatsapp/service.py asks `answer` first, through the callback app.wiring passes in, for every message from a number
here):
  - Join as partner: we ask for their MahaRERA agent number; when they send it, the owner is told to check it and call.
  - Thinking about it: three more buttons, How does it work? / What does it cost? / Call me, each answered here.
  - Not interested: one polite line, then never again.
Anything else they write tells the owner and gets "our team will reply here" at most every 12 hours. Never a buyer lead.
"""
import logging
import re
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from app.core import brand
from app.modules.notifications.service import notify
from app.modules.tracking import contact as contactmod

from . import config as inbox_config

log = logging.getLogger(__name__)

COLLECTION = "partner_prospects"
IST = timedelta(hours=5, minutes=30)
HOURS = (10, 19)                      # IST hours messages go out in
INVITE_DAYS = 14
COUNT_DAYS = 30
MAX_UNANSWERED = 3
THINKING_SLOW_AFTER = timedelta(days=14)
THINKING_GAP = timedelta(days=7)
ACK_EVERY = timedelta(hours=12)
MAX_TOLD = 300
MAX_PROSPECTS = 2000
NOT_APPROVED = "132001"
NOT_APPROVED_WAIT = timedelta(hours=1)
_not_approved_until: Optional[datetime] = None
RUN_EVERY = timedelta(minutes=30)     # the board's cards are a heavy read; buyers are told within the half hour
_last_run: Optional[datetime] = None
QUALITY_OK = ("GREEN", "HIGH", "UNKNOWN", "")   # Meta's ratings: GREEN/YELLOW/RED (older: HIGH/MEDIUM/LOW); a new number has none

# The bodies must match Meta's copy word for word ({{n}} filled in order). Meta allows no line breaks inside a parameter.
INVITE_TEMPLATE = "partner_invite_v1"   # MARKETING, buttons JOIN / THINKING / NOT_INTERESTED
INVITE_BODY = ("Namaste {}, this is the Avasetu team (avasetu.in). We are new: a Pune property website where every project is "
               "checked against MahaRERA.\n\n"
               "Buyers find us on Google, ChatGPT and Instagram and ask us to call them. In the last 2 weeks, {} asked about {}, "
               "and we are looking for one partner agent there to take them forward.\n\n"
               "Area page: {}\n"
               "One of the buyers: {}\n\n"
               "Would you like to be our partner agent for this area?")
BUYER_TEMPLATE = "partner_buyer_v1"     # MARKETING, the same three buttons
BUYER_BODY = ("A new buyer asked about {} on avasetu.in ({} in the last 30 days).\n"
              "{}\n\n"
              "Area page: {}\n\n"
              "We are still choosing our partner agent for this area.")

JOIN, THINKING, NOT_INTERESTED = "Join as partner", "Thinking about it", "Not interested"
HOW, COST, CALL = "How does it work?", "What does it cost?", "Call me"
TAPS = {JOIN: "join", THINKING: "thinking", NOT_INTERESTED: "no", HOW: "how", COST: "cost", CALL: "call"}
TYPED_YES = re.compile(r"^\W*(yes|ok|okay|join|interested|i am interested|haan|ha|ho)\W*$", re.I)
TYPED_NO = re.compile(r"^\W*(no|nahi|nako|not interested|no thanks)\W*$", re.I)
RERA_RX = re.compile(r"\b(A\s*\d{10,12})\b", re.I)

STOPPED = ("declined", "stopped", "silent", "do_not_contact", "partner")
STATUSES = ("new", "invited", "thinking", "joining", "applied", "wants_call") + STOPPED
OWNER_STATUSES = ("new", "partner", "do_not_contact")
SCREEN = "/studio/agents?tab=partners"

REPLIES = {
    "join": ("Thank you! To pass buyers to you we need your MahaRERA agent registration number (it starts with A, for example "
             "A51800012345). Please send it here, and our team will call you to set things up."),
    "applied": ("Thank you, we have your MahaRERA number {}. Our team will check it on the register and call you on this number "
                "within a day, between 10 am and 7 pm."),
    "thinking": "No problem. What would help you decide?",
    "how": ("How it works:\n"
            "1. Buyers find our pages on Google, ChatGPT and Instagram and ask us to call them.\n"
            "2. We find out what they want: size, budget, when they want to move.\n"
            "3. Our partner agent for the area gets the buyer's name and number, with everything they read on our site, here on "
            "WhatsApp.\n"
            "4. The partner calls within 2 hours and tells us how it went.\n\n"
            "One partner agent per area. More: {}/for-agents"),
    "cost": ("Nothing while we start. If we bring in a fee later, we will agree it with you first, and you can stop any time."),
    "call": "Our team will call you on this number within a day, between 10 am and 7 pm.",
    "no": "Noted, we will not message you again. If that changes, everything is at {}/for-agents",
    "ack": "Thank you. Our team will reply here soon.",
}


def ist(at: datetime) -> datetime:
    return at + IST


def area_key(area: str) -> str:
    return re.sub(r"\s+", " ", str(area or "")).strip().casefold()


def area_url(area: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(area or "").lower()).strip("-")
    return f"{brand.SITE}/pune/{slug}"


def _one_line(text: str) -> str:
    """A template parameter: Meta refuses line breaks, tabs and runs of spaces inside one."""
    return re.sub(r"\s+", " ", str(text or "")).strip()


def sample_line(card: dict) -> str:
    """One buyer as an agent may read them: where they found us, what they read, what they want, when. Only what we recorded."""
    bits = []
    came = card.get("came_from") if card.get("came_from") not in (None, "", "Not known") else None
    landed = f"our {card['project']} page" if card.get("project") else None
    if came and landed:
        bits.append(f"{came} → {landed}")
    elif came or landed:
        bits.append(came or landed)
    act = card.get("activity") or {}
    if act.get("page_count", 0) > 1:
        bits.append(f"read {act['page_count']} pages" + (f" in {act['read_min']} min" if act.get("read_min") else ""))
    for k in ("bhk", "budget", "paying", "when"):
        if card.get(k):
            bits.append(str(card[k]))
    if card.get("age"):
        bits.append(card["age"][0].lower() + card["age"][1:])
    return _one_line(" · ".join(bits))[:400]


def buyers_word(n: int) -> str:
    return "1 buyer" if n == 1 else f"{n} buyers"


def parse_rows(text: str) -> List[dict]:
    """Rows pasted by the owner, one agent a line: 'Name, 98765 43210, Wagholi; Kharadi' in any order of name and number; areas
    after the number, split by , ; / or |. Lines without an Indian mobile are returned with `error`."""
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.search(r"(\+?\d[\d\s-]{8,16}\d)", line)
        digits = contactmod.wa_digits(m.group(1)) if m else None
        if not digits:
            out.append({"line": line[:120], "error": "no Indian mobile number"})
            continue
        before, after = line[:m.start()], line[m.end():]
        name = _one_line(re.sub(r"[,;|/:-]+\s*$", "", before.strip())).strip(" ,;|/:-")[:80]
        areas = [_one_line(a).strip(" .-")[:40] for a in re.split(r"[,;/|]+", after)]
        out.append({"line": line[:120], "id": digits, "name": name, "areas": [a for a in areas if a]})
    return out


def _tapped(text: str) -> Optional[str]:
    t = (text or "").strip()
    if t in TAPS:
        return TAPS[t]
    if TYPED_YES.match(t):
        return "join"
    if TYPED_NO.match(t):
        return "no"
    return None


class Partners:
    def __init__(self, db, inbox=None, board=None, owner: str = "", now=None):
        """`inbox`: InboxService (its WhatsApp sends); `board`: LeadBoard (the anonymised cards); `owner`: who is told."""
        self.db, self.inbox, self.board, self.owner = db, inbox, board, owner
        self.now = now or datetime.utcnow
        self.cfg = inbox_config.load_partners()

    def c(self, name: str):
        return self.db.get_collection(name)

    # ---- the owner's list ------------------------------------------------------------------------------------------
    async def add(self, text: str, by: str) -> dict:
        """Add or update agents from pasted rows. A known number keeps its status and gains any new areas."""
        now, added, updated = self.now(), 0, 0
        rows = parse_rows(text)
        for r in rows:
            if r.get("error"):
                continue
            doc = await self.c(COLLECTION).find_one({"_id": r["id"]})
            if doc:
                areas = list(dict.fromkeys((doc.get("areas") or []) + r["areas"]))
                await self.c(COLLECTION).update_one({"_id": r["id"]}, {"$set": {"areas": areas, "name": r["name"] or doc.get("name") or "",
                                                                                 "updated_at": now}})
                updated += 1
            else:
                await self.c(COLLECTION).insert_one({"_id": r["id"], "name": r["name"], "areas": r["areas"], "status": "new",
                                                     "added_by": by, "added_at": now, "unanswered": 0, "told": [], "sends": [],
                                                     "answers": []})
                added += 1
        return {"added": added, "updated": updated, "skipped": [r for r in rows if r.get("error")]}

    async def set_status(self, pid: str, status: str, by: str) -> dict:
        """The owner marks an agent: partner (their areas are taken from now on), do_not_contact, or new again."""
        if status not in OWNER_STATUSES:
            raise ValueError(f"status must be one of {', '.join(OWNER_STATUSES)}")
        doc = await self.c(COLLECTION).find_one({"_id": pid})
        if not doc:
            raise LookupError("No such agent in the list")
        now = self.now()
        changes = {"status": status, "status_by": by, "status_at": now}
        if status == "new":
            changes.update(unanswered=0)
        await self.c(COLLECTION).update_one({"_id": pid}, {"$set": changes})
        return {**doc, **changes}

    async def overview(self) -> dict:
        """The list, the areas with their buyers and whether each is taken, and what would go out now."""
        now = self.now()
        prospects = await self.c(COLLECTION).find({}).to_list(MAX_PROSPECTS)
        cards = await self.buyers()
        taken = self.taken(prospects)
        areas: Dict[str, dict] = {}
        for card in cards:
            for a in card["areas"]:
                row = areas.setdefault(area_key(a), {"area": a, "buyers_14d": 0, "buyers_30d": 0, "taken": area_key(a) in taken,
                                                     "url": area_url(a)})
                row["buyers_30d"] += 1
                row["buyers_14d"] += card["created_at"] >= now - timedelta(days=INVITE_DAYS)
        plan = await self.plan(prospects, cards, now, ignore_hours=True)
        return {
            "switch": self.cfg.mode, "invites_per_day": self.cfg.invites_per_day, "taken": sorted(self.cfg.taken),
            "areas": sorted(areas.values(), key=lambda r: (-r["buyers_14d"], r["area"])),
            "prospects": [self._view(p) for p in sorted(prospects, key=lambda p: p.get("added_at") or now, reverse=True)],
            "next": [{k: s[k] for k in ("id", "name", "kind", "area", "text")} for s in plan],
        }

    @staticmethod
    def _view(p: dict) -> dict:
        return {"id": p["_id"], "phone": "+" + p["_id"], "name": p.get("name") or "", "areas": p.get("areas") or [],
                "status": p.get("status") or "new", "invited_at": p.get("invited_at"), "last_sent_at": p.get("last_sent_at"),
                "sent": len(p.get("sends") or []), "unanswered": p.get("unanswered") or 0, "rera_no": p.get("rera_no"),
                "last_answer": (p.get("answers") or [None])[-1]}

    # ---- the buyers -------------------------------------------------------------------------------------------------
    async def buyers(self) -> List[dict]:
        """The last COUNT_DAYS' real buyers with an area, newest first: the board's cards (no name, number or words), with a
        number to call, not closed, and not someone who also read our pages for agents."""
        now = self.now()
        owner = self.board.owners[0] if self.board and self.board.owners else self.owner
        rows = (await self.board.cards(owner))["items"] if self.board else []
        out = [r for r in rows if r.get("areas") and not r.get("contact_only") and not r.get("caution")
               and r.get("genuine") in ("number", "replied", "called") and r.get("stage") != "closed"
               and isinstance(r.get("created_at"), datetime) and r["created_at"] >= now - timedelta(days=COUNT_DAYS)]
        return sorted(out, key=lambda r: r["created_at"], reverse=True)

    def taken(self, prospects: Iterable[dict]) -> set:
        keys = {area_key(a) for a in self.cfg.taken}
        for p in prospects:
            if p.get("status") == "partner":
                keys |= {area_key(a) for a in p.get("areas") or []}
        return keys

    # ---- who gets what, now -----------------------------------------------------------------------------------------
    async def plan(self, prospects: List[dict], cards: List[dict], now: datetime, ignore_hours: bool = False,
                   invites_ok: bool = True) -> List[dict]:
        """The messages due now, one per agent at most: an invitation to a new agent, or the newest buyer to one already invited."""
        h = ist(now).hour
        if not ignore_hours and not HOURS[0] <= h < HOURS[1]:
            return []
        taken = self.taken(prospects)
        by_area: Dict[str, List[dict]] = {}
        for card in cards:
            for a in card["areas"]:
                if area_key(a) not in taken:
                    by_area.setdefault(area_key(a), []).append(card)
        today = ist(now).date()
        invited_today = sum(1 for p in prospects if isinstance(p.get("invited_at"), datetime) and ist(p["invited_at"]).date() == today)
        out = []
        for p in sorted(prospects, key=lambda p: p.get("added_at") or now):
            status = p.get("status") or "new"
            if status in STOPPED:
                continue
            keys = [area_key(a) for a in p.get("areas") or [] if area_key(a) in by_area]
            if not keys:
                continue
            if status == "new":
                if not invites_ok or invited_today >= self.cfg.invites_per_day:
                    continue
                recent = {k: [c for c in by_area[k] if c["created_at"] >= now - timedelta(days=INVITE_DAYS)] for k in keys}
                best = max(keys, key=lambda k: len(recent[k]))
                if not recent[best]:
                    continue
                sample = recent[best][0]
                area = next(a for a in sample["areas"] if area_key(a) == best)
                params = [_one_line(p.get("name") or "ji")[:60], buyers_word(len(recent[best])), area, area_url(area), sample_line(sample)]
                out.append({"id": p["_id"], "name": p.get("name") or "", "kind": "invite", "area": area, "template": INVITE_TEMPLATE,
                            "params": params, "text": INVITE_BODY.format(*params), "refs": [c["ref"] for c in recent[best]]})
                invited_today += 1
                continue
            if (p.get("unanswered") or 0) >= MAX_UNANSWERED:
                continue
            last = p.get("last_sent_at")
            slow = status == "thinking" and isinstance(p.get("thinking_since"), datetime) and now - p["thinking_since"] >= THINKING_SLOW_AFTER
            if isinstance(last, datetime) and (ist(last).date() == today or (slow and now - last < THINKING_GAP)):
                continue
            told = set(p.get("told") or [])
            since = p.get("invited_at") or now
            new = [(k, c) for k in keys for c in by_area[k] if c["ref"] not in told and c["created_at"] > since]
            if not new:
                continue
            k, newest = max(new, key=lambda kc: kc[1]["created_at"])
            area = next(a for a in newest["areas"] if area_key(a) == k)
            params = [area, buyers_word(len(by_area[k])), sample_line(newest), area_url(area)]
            out.append({"id": p["_id"], "name": p.get("name") or "", "kind": "buyer", "area": area, "template": BUYER_TEMPLATE,
                        "params": params, "text": BUYER_BODY.format(*params), "refs": [c["ref"] for _, c in new]})
        return out

    async def _quality_ok(self) -> bool:
        """Meta's quality rating of our number is green (or not rated yet). In dry run nothing is read."""
        wa = getattr(self.inbox, "whatsapp", None)
        if wa is None or wa.cfg.dry_run or wa.graph is None:
            return True
        try:
            info = await wa.graph.phone_info(wa.cfg.phone_number_id)
        except Exception as e:
            log.warning("partners: quality rating not read (%s); no new invitations this time", type(e).__name__)
            return False
        return str(info.get("quality_rating") or "").upper() in QUALITY_OK

    async def run(self) -> dict:
        """Send what is due (PARTNER_OUTREACH=on). Each agent is marked before the send, so a crash never sends twice."""
        global _not_approved_until, _last_run
        now = self.now()
        if not self.cfg.live or self.inbox is None or self.inbox.whatsapp is None:
            return {"sent": 0, "why": "off"}
        if _not_approved_until and now < _not_approved_until:
            return {"sent": 0, "why": "waiting for Meta to approve the templates"}
        if not HOURS[0] <= ist(now).hour < HOURS[1]:
            return {"sent": 0, "why": "outside working hours"}
        if _last_run and now - _last_run < RUN_EVERY:
            return {"sent": 0, "why": "ran lately"}
        _last_run = now
        prospects = await self.c(COLLECTION).find({"status": {"$nin": list(STOPPED)}}).to_list(MAX_PROSPECTS)
        if not prospects:
            return {"sent": 0, "why": "nobody to ask"}
        prospects = [p for p in prospects if await self._still_reachable(p, now)]
        cards = await self.buyers()
        plan = await self.plan(prospects + await self.c(COLLECTION).find({"status": "partner"}).to_list(MAX_PROSPECTS), cards, now,
                               invites_ok=await self._quality_ok())
        sent = 0
        for s in plan:
            rec = await self._send(s, now)
            if rec is None:
                _not_approved_until = now + NOT_APPROVED_WAIT
                log.info("partners: %s is not approved yet; waiting", s["template"])
                break
            sent += rec["status"] in ("sent", "dry_run")
        return {"sent": sent, "why": None}

    async def next_for(self, pid: str) -> Optional[dict]:
        """What would go to this one agent now (the owner's assistant sends it by hand, any hour): the same plan and limits as
        `run`, without the switch or working hours. None when nothing is due for them."""
        now = self.now()
        prospects = await self.c(COLLECTION).find({}).to_list(MAX_PROSPECTS)
        mine = next((p for p in prospects if p["_id"] == pid), None)
        if mine is None or not await self._still_reachable(mine, now):
            return None
        plan = await self.plan(prospects, await self.buyers(), now, ignore_hours=True, invites_ok=await self._quality_ok())
        return next((s for s in plan if s["id"] == pid), None)

    async def send_planned(self, item: dict) -> Optional[dict]:
        """Send one planned message (from next_for). None while Meta has not approved its template."""
        return await self._send(item, self.now())

    async def _still_reachable(self, p: dict, now: datetime) -> bool:
        """STOP on our number (the WhatsApp chat's opt-out) ends it here too."""
        conv = await self.c("whatsapp_conversations").find_one({"wa_id": p["_id"], "opted_out": True})
        if conv:
            await self.c(COLLECTION).update_one({"_id": p["_id"]}, {"$set": {"status": "stopped", "status_at": now}})
            return False
        return True

    async def _send(self, s: dict, now: datetime) -> Optional[dict]:
        wa = self.inbox.whatsapp
        conv = {"wa_id": s["id"], "phone_number_id": str(wa.cfg.phone_number_id), "agent_id": self.owner or None}
        rec = await wa.send_template(conv, s["template"], "en", s["params"], s["text"], now)
        if rec["status"] == "failed" and NOT_APPROVED in str(rec.get("error")):
            await self.c("whatsapp_messages").delete_one({"_id": rec["_id"]})   # not a message anyone got
            return None
        await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {"sent_by": "auto", "partner_prospect": s["id"],
                                                                                    "partner_area": s["area"]}})
        sets = {"last_sent_at": now}
        if s["kind"] == "invite":
            sets.update(status="invited", invited_at=now, invite_area=s["area"])
        await self.c(COLLECTION).update_one({"_id": s["id"]}, {
            "$set": sets, "$inc": {"unanswered": 1},
            "$push": {"sends": {"$each": [{"at": now, "kind": s["kind"], "area": s["area"], "record": rec["_id"], "status": rec["status"]}],
                                "$slice": -100},
                      "told": {"$each": s["refs"], "$slice": -MAX_TOLD}}})
        if rec["status"] not in ("sent", "dry_run"):
            log.warning("partners: %s to ...%s not sent: %s", s["kind"], s["id"][-4:], rec.get("error"))
        return rec

    # ---- their answers ----------------------------------------------------------------------------------------------
    async def answer(self, wa_id: str, text: str, name: str = "") -> Optional[dict]:
        """The reply to a message from an agent we invited ({reply, buttons}), or None when the number is not one of them (or we
        never wrote to them): then it goes on as any message does."""
        p = await self.c(COLLECTION).find_one({"_id": wa_id})
        if not p or not p.get("sends") or p.get("status") == "do_not_contact":
            return None
        now = self.now()
        who = p.get("name") or name or "An agent"
        area = p.get("invite_area") or ", ".join(p.get("areas") or []) or "their area"
        key = _tapped(text)
        rera = RERA_RX.search(text or "") if p.get("status") == "joining" else None
        sets: dict = {"unanswered": 0, "last_heard_at": now}
        push = {"answers": {"$each": [{"at": now, "answer": key or ("rera" if rera else "text"), "text": (text or "")[:200]}], "$slice": -50}}
        reply, buttons, alert = None, None, None
        if rera:
            no = re.sub(r"\s+", "", rera.group(1)).upper()
            sets.update(status="applied", rera_no=no, applied_at=now)
            reply = REPLIES["applied"].format(no)
            alert = (f"{who} wants to be our partner agent for {area} and sent MahaRERA number {no}. Check it on the register and "
                     f"call them on +{wa_id}.")
        elif key == "join":
            sets.update(status="joining", join_at=now)
            reply = REPLIES["join"]
            alert = f"{who} tapped Join as partner for {area} (+{wa_id}). We asked for their MahaRERA number."
        elif key == "thinking":
            sets["status"] = "thinking"
            if not p.get("thinking_since"):
                sets["thinking_since"] = now
            reply, buttons = REPLIES["thinking"], [HOW, COST, CALL]
        elif key == "how":
            reply, buttons = REPLIES["how"].format(brand.SITE), [JOIN, CALL]
        elif key == "cost":
            reply, buttons = REPLIES["cost"], [JOIN, CALL]
            alert = f"{who} asked what being our {area} partner costs (+{wa_id}). They were told nothing while we start."
        elif key == "call":
            sets["status"] = "wants_call" if p.get("status") not in ("applied", "joining") else p["status"]
            sets["call_asked_at"] = now
            reply = REPLIES["call"]
            alert = f"{who} asked for a call about being our {area} partner agent. Call them on +{wa_id}."
        elif key == "no":
            sets.update(status="declined", declined_at=now)
            reply = REPLIES["no"].format(brand.SITE)
        else:
            alert = f"{who} (agent we invited for {area}) wrote on WhatsApp: \"{(text or '[media]')[:120]}\""
            if not isinstance(p.get("ack_at"), datetime) or now - p["ack_at"] >= ACK_EVERY:
                reply, sets["ack_at"] = REPLIES["ack"], now
        await self.c(COLLECTION).update_one({"_id": wa_id}, {"$set": sets, "$push": push})
        if alert and self.owner:
            try:
                await notify(self.db, self.owner, "partner_answer", alert, {"screen": SCREEN}, now)
            except Exception:
                log.exception("partner alert failed for ...%s", wa_id[-4:])
        return {"reply": reply, "buttons": buttons, "name": p.get("name") or ""}
