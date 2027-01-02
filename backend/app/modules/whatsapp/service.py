"""WhatsApp buyer assistant: one incoming message in, at most one reply out (free, inside the 24-hour window the buyer opened).

Collections
  whatsapp_messages       _id = Meta message id (inbound, the idempotency key) or the sent message id / out-<uuid> (outbound)
  whatsapp_conversations  _id = "<phone_number_id>:<wa_id>": agent, engine state, last 20 messages, last inbound time, opt-out, lead id

Rules
  - Routing: the receiving number's agent (WHATSAPP_NUMBER_AGENTS) > the agent behind an interest code in the text > the owner agent.
  - Answers come from the website chat engine and grounded knowledge (no invented facts or prices, sample homes labelled), in the buyer's language.
  - The buyer started the chat, so we may reply and keep a lead: consent is recorded as that, and they are told once how to stop (STOP).
  - An agent (an account, or a sign-up code sent to this number) is never a buyer: no lead, no buyer greeting; the owner is told and
    the agent gets one 'our team will reply here' every 12 hours. TRIAL claims tell the owner too.
  - The bot has the first conversation only (takeover.py): once a person replies or notes the lead, or the bot has what it needs, it
    stays quiet with that buyer and the person is told of each message, until someone turns it back on in Studio.
  - Another business's auto-reply bot (the same text again and again, or a burst of messages) gets no more replies for a day, so two bots
    never talk to each other (2026-10-18: 84 messages in 6 minutes); the owner is told once.
  - An agent we invited to be an area partner (inbox/partners.py, through adapters.partner_answer) is answered there: Join,
    Thinking, Not interested and the rest; never a lead.
  - STOP / UNSUBSCRIBE: opted out, one confirmation, then silence until START.
  - Replies only inside 24 hours of the buyer's last message; otherwise refused and logged. Outside it a person can only start a chat
    from Studio with an approved template (send_template; InboxService.start, 2026-10-21).
  - Dry run records the reply and sends nothing. Tokens never reach logs or stored errors.
  - A message Meta reports undelivered is marked failed in the chat too, and a lead it moved to Contacted goes back to New
    (tracking/delivery.py), so Studio says WhatsApp did not reach them.
"""
import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Callable, Optional

from app.modules.tracking import delivery

from . import adapters, agentreport, alerts, checkin, intents, lang as L, takeover, turns
from .brain import ChatBrain
from .config import WhatsAppConfig
from .graph import MAX_BUTTON_BODY, WhatsAppGraphError

log = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)
MAX_KEPT = 20
MAX_TEXT = 1000                       # a few messages read together (turns.py) make one text; it was 500 for one message
MAX_REPLIES_PER_HOUR = 30
AGENT_REMINDER_TEMPLATES = frozenset({"lead_report_v1", "agent_post_results_v1"})
AGENT_REMINDER_COOLDOWN = timedelta(hours=24)
AGENT_ACK_EVERY = timedelta(hours=12)
AUTO_QUIET = timedelta(hours=24)      # kept on old chats as auto_until; since 2026-10-20 a flagged chat stays quiet for good (auto_sender)
AUTO_SAME = 3                         # the same text (AUTO_MIN_CHARS or longer) this many times within AUTO_SPAN ...
AUTO_MIN_CHARS = 12                   # "ok" three times is a person
AUTO_BURST = 8                        # ... or this many messages within BURST_SPAN: a bot, not a person
AUTO_SPAN = timedelta(minutes=15)
BURST_SPAN = timedelta(minutes=1)
STOP_RX = re.compile(r"^\W*(stop|stop all|unsubscribe|opt ?out|band karo|बंद करो|बंद|थांबवा)\W*$", re.I)
# "cancel", "end" and "quit" stop us only when nothing is being booked: while a visit or a call is being fixed or is booked they answer
# that booking (18 Dec 2026 review: a buyer's "cancel" to the visit question, which visit_flow reads as not now, opted them out for good)
PREFILLED_RX = re.compile(r"\((?:page|chat|ref)\s+[\w-]+|\bHi Avasetu, please send\b", re.I)
SOFT_STOP_RX = re.compile(r"^\W*(cancel|end|quit)\W*$", re.I)
START_RX = re.compile(r"^\W*(start|unstop|resume|subscribe)\W*$", re.I)
# An agent claiming the free trial ("TRIAL", "free trial", "claim my free trial", ट्रायल): answered with his sign-up code, never as a buyer
TRIAL_RX = re.compile(r"^\W*(?:i\s+want\s+(?:a|the|my)?\s*|claim\s+(?:my\s+|your\s+|the\s+|a\s+)?)?(?:free\s+)?trial\b[\w\s.!]{0,40}$|^\W*(?:फ्री\s+)?ट्रायल", re.I)
MEDIA_TYPES = ("image", "audio", "video", "document", "sticker", "voice")


def _ts(value) -> Optional[datetime]:
    try:
        return datetime.utcfromtimestamp(int(value))
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def mask(phone: str) -> str:
    digits = "".join(ch for ch in phone or "" if ch.isdigit())
    return f"+{digits[:2]} {digits[2:4]}******{digits[-2:]}" if len(digits) >= 8 else "******"


def _booking_open(conv: dict) -> bool:
    """A visit or a call being fixed, or booked, in this chat (visit_flow, callback_flow): its "cancel" answers that booking."""
    return any((conv.get(k) or {}).get("stage") in ("when", "booked") for k in ("visit", "callback"))


# an agent who is not signed up yet joins right here, free, by sending TRIAL (the word stays: old posts and QR codes say it)
TRIAL_HERE = {
    "en": "For agents anywhere in Pune, open and free to join: reply TRIAL here and we send your sign-up code. Details: {url}",
    "hi": "पुणे के एजेंट्स के लिए जुड़ना फ्री है: यहीं TRIAL लिखकर भेजें, हम आपका साइन-अप कोड भेज देंगे। जानकारी: {url}",
    "hinglish": "Pune ke agents ke liye judna free hai: yahin TRIAL likh kar bhejein, hum aapka sign-up code bhej denge. Details: {url}",
    "mr": "पुण्यातील एजंटसाठी सामील होणं फ्री आहे: इथेच TRIAL लिहून पाठवा, आम्ही तुमचा साइन-अप कोड पाठवू. माहिती: {url}",
    "mr_latn": "Punyatil agents sathi samil hona free aahe: ithech TRIAL lihun pathva, aamhi tumcha sign-up code pathvu. Mahiti: {url}",
}



def error_text(err: dict) -> str:
    """'131000 Something went wrong: <Meta's details>' from one entry of a status webhook's errors."""
    head = f"{err.get('code', '')} {err.get('title') or err.get('message') or ''}".strip()
    details = str((err.get("error_data") or {}).get("details") or "").strip()
    return f"{head}: {details}"[:500] if details and details != head else head[:500]


def pricing_of(st: dict) -> Optional[dict]:
    """The status webhook's pricing block, kept small: {billable, category, type, model}; None when Meta sent none."""
    p = st.get("pricing")
    if not isinstance(p, dict):
        return None
    out = {"billable": p.get("billable"), "category": p.get("category"), "type": p.get("type"), "model": p.get("pricing_model")}
    return {k: v for k, v in out.items() if v is not None} or None

class WhatsAppService(ChatBrain):
    trial_line = TRIAL_HERE
    channel = "whatsapp"
    writer_model = None   # the model that writes replies (writer.py); None: self.llm
    def __init__(self, db, cfg: WhatsAppConfig, graph=None, llm=None, now: Callable[[], datetime] = datetime.utcnow):
        self.db, self.cfg, self.graph, self.llm, self.now = db, cfg, graph, llm, now
        self.messages = db.get_collection("whatsapp_messages")
        self.convs = db.get_collection("whatsapp_conversations")

    def _clean(self, text) -> str:
        from app.platform.meta_graph.publisher import sanitize
        return sanitize(text, self.cfg.secrets)

    # ---- webhook intake (called in the request: fast, no network) -------------------------------------------------
    async def claim(self, msg: dict, value: dict) -> bool:
        """Store the inbound message once. False when it was already seen (Meta retries) or has no id."""
        mid = str(msg.get("id") or "")
        if not mid or await self.messages.find_one({"_id": mid}):
            return False
        pid = str(((value.get("metadata") or {}).get("phone_number_id")) or "")
        try:
            await self.messages.insert_one({"_id": mid, "direction": "in", "wa_id": str(msg.get("from") or ""), "phone_number_id": pid,
                                            "type": msg.get("type"), "text": self._text_of(msg)[:1000], "ts": _ts(msg.get("timestamp")) or self.now(),
                                            "received_at": self.now(), "status": "received", **self._file_of(msg)})
        except Exception:  # a duplicate key from a concurrent retry
            return False
        return True

    # ---- which messages wait, and which are read together (turns.py, jobs.py) ---------------------------------------
    def at_once(self, msg: dict, value: dict) -> bool:
        """STOP is obeyed the moment it comes; a reaction gets no reply, so it has nothing to wait for."""
        return msg.get("type") == "reaction" or bool(STOP_RX.match(self._text_of(msg).strip()))

    async def unanswered(self, msg: dict, value: dict) -> bool:
        mid = str(msg.get("id") or "")
        seen = await self.messages.find_one({"_id": mid}) if mid else None
        return bool(mid) and (seen is None or seen.get("status") == "received")

    def for_turn(self, msg: dict, value: dict) -> tuple:
        """(message id, the chat it belongs to, when they sent it, what handle_turn needs of it)."""
        pid = str((value.get("metadata") or {}).get("phone_number_id") or self.cfg.phone_number_id)
        kept = {k: value[k] for k in ("metadata", "contacts") if k in value}
        return str(msg.get("id") or ""), f"whatsapp:{pid}:{msg.get('from')}", _ts(msg.get("timestamp")), {"message": msg, "value": kept}

    def _alone(self, item: dict) -> bool:
        """Read by itself: a photo or file, a tap on a template (it answers that template), and the texts a rule reads whole (the page's
        and the codes' own words, TRIAL, ALERT, START, CANCEL)."""
        msg = item["payload"]["message"]
        text = self._text_of(msg).strip()
        return msg.get("type") not in ("text", "interactive") or bool(
            PREFILLED_RX.search(text) or TRIAL_RX.match(text) or START_RX.match(text) or SOFT_STOP_RX.match(text) or alerts.asked(text))

    async def handle_turn(self, items: list) -> list:
        """What a buyer wrote before they went quiet, oldest first: pieces of one thought get one answer."""
        waiting = [i for i in sorted(items, key=lambda i: i["at"]) if await self.unanswered(i["payload"]["message"], {})]
        out = []
        for group in turns.groups(waiting, self._alone):
            msg, value = group[-1]["payload"]["message"], group[-1]["payload"]["value"]
            parts = [{"mid": i["mid"], "text": self._text_of(i["payload"]["message"]).strip(), "at": i["at"]} for i in group]
            if len(group) > 1:
                referral = next((i["payload"]["message"]["referral"] for i in group if i["payload"]["message"].get("referral")), None)
                msg = {k: v for k, v in msg.items() if k != "interactive"} | {"type": "text", "text": {"body": turns.joined([p["text"] for p in parts])}}
                if referral:
                    msg["referral"] = referral
            out.append(await self.handle(msg, value, parts))
        return out

    async def status_update(self, st: dict) -> None:
        """Delivery receipts for what we sent (sent / delivered / read / failed). A failure keeps Meta's own explanation
        (error_data.details) and is logged: on 14 Dec 2026, 17 alerts failed with "131000 Something went wrong" and nothing said why,
        because only the code and title were kept. The pricing block says whether Meta bills the message and in which category,
        so paid messages can be counted per template."""
        mid = str(st.get("id") or "")
        rec = await self.messages.find_one({"_id": mid, "direction": "out"}) if mid else None
        if rec:
            err = (st.get("errors") or [{}])[0] if st.get("errors") else None
            changes = {"delivery": str(st.get("status") or "")[:20], "delivery_at": self.now()}
            if err:
                changes["error"] = self._clean(error_text(err))
                log.warning("whatsapp: %s to ...%s failed on delivery: %s", rec.get("template") or rec.get("type"),
                            str(rec.get("wa_id") or "")[-4:], changes["error"])
            price = pricing_of(st)
            if price:
                changes["pricing"] = price
            await self.messages.update_one({"_id": mid}, {"$set": changes})
            if changes["delivery"] == "failed" and isinstance(rec.get("ts"), datetime):
                await self._undelivered(rec, changes.get("error") or "not delivered")

    async def _undelivered(self, rec: dict, error: str) -> None:
        """The chat's copy of a message Meta could not deliver says so, and a lead it moved to Contacted goes back to New
        (tracking/delivery.py). Studio reads the contact status from the chat's copy, which still said "sent" (18 Dec 2026)."""
        conv = await self.convs.find_one({"_id": f"{rec.get('phone_number_id')}:{rec.get('wa_id')}"})
        if not conv:
            return
        msgs = conv.get("messages") or []
        ours = [m for m in msgs if m.get("role") != "user" and isinstance(m.get("ts"), datetime)
                and abs(m["ts"] - rec["ts"]) <= delivery.SAME_SEND]
        if ours:
            m = min(ours, key=lambda m: abs(m["ts"] - rec["ts"]))
            m["status"], m["error"] = "failed", error[:160]
            await self.convs.update_one({"_id": conv["_id"]}, {"$set": {"messages": msgs}})
        if conv.get("lead_id"):
            await delivery.undelivered(self.db, conv["lead_id"], rec["ts"], error, self.now())

    @staticmethod
    def _file_of(msg: dict) -> dict:
        """A photo or file they sent: Meta's id for it (Studio reads the photo by it) and the words under it."""
        f = msg.get(msg.get("type") or "")
        if msg.get("type") not in MEDIA_TYPES or not isinstance(f, dict):
            return {}
        out = {"media_id": str(f.get("id") or "")[:64], "caption": str(f.get("caption") or "").strip()[:1000]}
        return {k: v for k, v in out.items() if v}

    @staticmethod
    def _text_of(msg: dict) -> str:
        t = msg.get("type")
        if t == "text":
            return str((msg.get("text") or {}).get("body") or "")
        if t == "button":
            return str((msg.get("button") or {}).get("text") or "")
        if t == "interactive":
            i = msg.get("interactive") or {}
            r = i.get("button_reply") or i.get("list_reply") or {}
            return str(r.get("title") or "")
        return ""

    # ---- routing ----------------------------------------------------------------------------------------------------
    async def _route(self, conv: dict, pid: str, text: str, now: datetime, referral: Optional[dict] = None) -> None:
        mapped = self.cfg.number_agents.get(pid)
        if mapped:
            conv["agent_id"], conv["routed_by"] = mapped, "number"
        if referral:  # they tapped "Send message" on one of our ads or posts: that post is what they ask about
            origin = await adapters.dm_origin(self.db, "whatsapp", conv["wa_id"], {"media_ids": [referral.get("source_id")],
                                                                                   "urls": [referral.get("source_url")]})
            if origin:
                conv["context"] = origin
        link = await adapters.find_interest_link(self.db, text) if text else None
        if link:
            conv["context"] = adapters.link_context(link, "wrote the code of")
            if not mapped and conv.get("routed_by") in (None, "owner"):
                conv["agent_id"], conv["routed_by"] = adapters.interest_target_agent(link, self.cfg.owner_agent_id), "interest_code"
            await adapters.record_interest_event(self.db, link["code"], f"whatsapp:{conv['wa_id']}", now)
        if not conv.get("agent_id"):
            conv["agent_id"], conv["routed_by"] = self.cfg.owner_agent_id or None, "owner"

    # ---- one message (background task) ------------------------------------------------------------------------------
    async def handle(self, msg: dict, value: dict, parts: Optional[list] = None) -> dict:
        """`parts`: the messages `msg` was joined from ([{mid, text, at}]), each kept in the chat and marked handled on its own."""
        try:
            return await self._handle(msg, value, parts)
        except Exception as e:
            log.error("whatsapp: could not handle message: %s", self._clean(f"{type(e).__name__}: {e}"))
            for mid in [p["mid"] for p in parts or []] or [str(msg.get("id") or "")]:
                await self.messages.update_one({"_id": mid}, {"$set": {"status": "error", "error": self._clean(str(e))}})
            return {"status": "error"}

    async def _handle(self, msg: dict, value: dict, parts: Optional[list] = None) -> dict:
        now = self.now()
        pid = str((value.get("metadata") or {}).get("phone_number_id") or self.cfg.phone_number_id)
        wa_id = "".join(ch for ch in str(msg.get("from") or "") if ch.isdigit())
        mid = str(msg.get("id") or "")
        if not wa_id:
            return {"status": "ignored"}
        profile = next((c.get("profile") or {} for c in value.get("contacts") or [] if str(c.get("wa_id")) == str(msg.get("from"))), {})
        mtype = msg.get("type") or "unknown"
        text = self._text_of(msg).strip()[:MAX_TEXT]
        sent_at = _ts(msg.get("timestamp")) or now
        asked = None
        if mtype == "button":   # a tap on a template's button: say which listing it answers
            asked = await self.messages.find_one({"_id": str((msg.get("context") or {}).get("id") or "")})
            if asked and asked.get("about") and not asked.get("checkin_lead") and not asked.get("report_lead"):
                text = f"{text} ({asked['about']})"

        cid = f"{pid}:{wa_id}"
        conv = await self.convs.find_one({"_id": cid})
        is_new = conv is None
        if is_new:
            conv = {"_id": cid, "wa_id": wa_id, "phone_number_id": pid, "agent_id": None, "routed_by": None, "name": (profile.get("name") or "")[:60],
                    "data": adapters.new_chat_state("+" + wa_id, profile.get("name")), "messages": [], "created_at": now, "opted_out": False,
                    "notice_sent_at": None, "lead_id": None, "context": None, "language": None, "needs_human_notified": False, "replies": []}
        conv["_parts"] = parts   # _finish keeps each message they sent
        last_in = conv.get("last_inbound_at")
        conv["last_inbound_at"] = max(sent_at, last_in) if last_in else sent_at
        await self._route(conv, pid, text, now, msg.get("referral"))
        if mtype == "reaction":  # a thumbs-up on our message: nothing to say
            return await self._finish(conv, mid, None, "ignored", now, text, mtype)

        detected = adapters.detect_language(text) if text else "en"
        lang = adapters.asked_language(text) or L.sticky(conv.get("language"), detected, text)
        conv["language"] = lang

        # STOP / START first: respected even before anything else
        if text and (STOP_RX.match(text) or (SOFT_STOP_RX.match(text) and not _booking_open(conv))):
            conv["opted_out"], conv["opted_out_at"] = True, now
            await adapters.mark_lead_opt_out(self.db, conv.get("lead_id"), True, now)
            await self._mark_read(pid, mid)
            return await self._finish(conv, mid, L.pick(L.STOPPED, lang), "stopped", now, text, mtype)
        if conv.get("opted_out"):
            if text and START_RX.match(text):
                conv["opted_out"], conv["opted_out_at"], conv["not_a_lead"] = False, None, None
                await adapters.mark_lead_opt_out(self.db, conv.get("lead_id"), False, now)
                await self._mark_read(pid, mid)
                return await self._finish(conv, mid, L.pick(L.RESTARTED, lang), "restarted", now, text, mtype)
            log.info("whatsapp: buyer %s has opted out; message stored, no reply", mask(wa_id))
            return await self._finish(conv, mid, None, "opted_out", now, text, mtype)

        off = await takeover.bot_off(self.db, conv)   # a person has this buyer now (takeover.py): no reply of the bot's
        quiet = bool(off) or bool(conv.get("auto_sender") or conv.get("auto_until"))
        await self._mark_read(pid, mid, typing=not quiet)
        if turns.says_nothing(text) and conv.get("messages"):   # "." in the middle of a chat: nothing was asked, nothing is answered
            return await self._finish(conv, mid, None, "ignored", now, text, mtype)
        # an agent we invited to be an area partner (inbox/partners.py): their taps and words are answered there, never a buyer lead
        partner = await adapters.partner_answer(self.db, wa_id, text, conv.get("name") or "")
        if partner is not None:
            conv["role"] = "agent"
            if partner.get("name"):
                conv["name"] = partner["name"][:60]
            if partner.get("reply") and partner.get("buttons"):
                conv["_buttons"] = partner["buttons"]
            return await self._finish(conv, mid, partner.get("reply"), "partner", now, text, mtype)
        if text and TRIAL_RX.match(text) and adapters.trial_claims_on():
            conv["trial_claimed_at"] = now   # an agent, not a buyer: no lead, no buyer notice
            reply, status = await adapters.claim_trial(self.db, "+" + wa_id, lang, now)
            if status in ("issued", "full") and self.cfg.owner_agent_id:
                who = conv.get("name") or "An agent"
                await adapters.notify(self.db, self.cfg.owner_agent_id, "trial_claimed",
                                      f"{who} claimed the free trial on WhatsApp" + ("" if status == "issued" else " (today's trials are full, request saved)"),
                                      {"conversation_id": cid, "screen": "/studio/agents?tab=signedup"}, now)
            return await self._finish(conv, mid, reply, "trial", now, text, mtype)
        if asked and asked.get("checkin_lead"):   # an answer to the week's check-in (checkin.py): recorded even while a person answers here
            reply = await checkin.answer(self.db, conv, asked, text, lang, self.cfg.owner_agent_id, now)
            if reply:
                return await self._finish(conv, mid, reply, "checkin", now, text, mtype)
        if asked and asked.get("report_lead"):   # an agent's answer to the report on a lead we passed them (agentreport.py)
            reply = await agentreport.answer(self.db, conv, asked, text, now)
            if reply:
                return await self._finish(conv, mid, reply, "agent_report", now, text, mtype)
        if asked and asked.get("template"):   # an agent's Boost / Keep / Remove on the post results (propertyfacts.run_news)
            reply = await adapters.button_answer(self.db, asked, self._text_of(msg).strip(), wa_id, now)
            if reply:
                return await self._finish(conv, mid, reply, "button_answer", now, text, mtype)
        if text and intents.promotion(text):   # another business selling to us: no reply, never a lead, nothing more from us (intents.py)
            return await self._block(conv, mid, "promotion", f"sent a sales pitch (\"{text[:80]}\")", now, text, mtype)
        if off and not takeover.our_question(conv):
            return await self._held(conv, mid, text, lang, now, mtype)
        # another business's bot never turns into a person: once flagged the chat stays quiet (2026-10-20: after each 24-hour pause
        # +91 80100 00535's bot started the loop again); a person can still answer it from the Studio inbox
        if conv.get("auto_sender") or conv.get("auto_until"):
            return await self._finish(conv, mid, None, "auto_sender", now, text, mtype)
        if self._auto_sender(conv, text, now, parts):
            conv["auto_sender"], conv["auto_until"] = True, now + AUTO_QUIET
            return await self._block(conv, mid, "auto_reply_bot", f"looks like an auto-reply bot (\"{(text or '')[:80]}\")", now, text, mtype)
        ending = intents.not_a_lead(text, adapters.states_requirement(text)) if text else None
        if ending:   # "wrong number", "not interested": sorry or thanks, then silence (as STOP), and not a lead (intents.py)
            conv["opted_out"], conv["opted_out_at"] = True, now
            conv["not_a_lead"] = {"reason": ending, "at": now}
            await adapters.mark_not_a_lead(self.db, conv.get("lead_id"), ending, now)
            return await self._finish(conv, mid, intents.ending_reply(ending, lang), "not_a_lead", now, text, mtype)
        agent = await adapters.agent_for_phone(self.db, "+" + wa_id, exclude=self.cfg.owner_agent_id)
        if agent:
            return await self._agent_chat(conv, mid, agent, text, lang, now, mtype)
        agent_id = conv.get("agent_id")
        # a project MahaRERA has not registered: they are told so, and nothing about it is read or kept as a lead
        unregistered = await adapters.unregistered_answer(self.db, text) if text else None
        if unregistered:
            reply = unregistered
        elif mtype == "location":
            reply = L.pick(L.LOCATION, lang)
        elif mtype in MEDIA_TYPES or not text:
            reply = L.pick(L.MEDIA, lang)
        elif alerts.asked(text):   # "ALERT Kharadi 2BHK": the week's new projects there, from here on
            reply = alerts.turn(conv, text, lang, now)
        elif intents.asks_our_number(text):   # "Contact number?" asks for ours (it got "We've got your number", 2026-12-05)
            reply = intents.our_number_reply(lang)
            conv["data"]["needs_human"] = True
            conv["data"].setdefault("questions", []).append(f"Asked for our contact number ({text[:60]}): please call them")
            conv.setdefault("tasks", []).append({"kind": "handoff", "text": text[:60],
                                                 "note": "WhatsApp bot: they asked for our contact number, please call them"})
        else:
            reply = await self._answer(conv, text, lang)
        agent_id = conv.get("agent_id")   # the answer may route the chat (a project's word names its listing's agent)

        if not agent_id:
            log.warning("whatsapp: no agent for this chat (set WHATSAPP_OWNER_AGENT_ID); replying without saving a lead")
        elif conv.get("role") == "agent":
            if not conv.get("agent_notified") and self.cfg.owner_agent_id:
                conv["agent_notified"] = True
                await adapters.notify(self.db, self.cfg.owner_agent_id, "agent_whatsapp",
                                      f"{conv.get('name') or 'An agent'} (agent, not signed up) wrote on WhatsApp: \"{(text or '')[:120]}\"",
                                      {"conversation_id": cid, "screen": "/studio/inbox"}, now)
        elif not unregistered:
            known = conv.get("lead_id")
            await self._lead(conv, agent_id, wa_id, pid, text or f"[{mtype}]", now)
            await self._tasks(conv, agent_id, now)
            said = sum(1 for m in conv.get("messages") or [] if m.get("role") == "user") + len(parts or [text])
            handed = conv.get("handover_at")
            reply = await takeover.hand_over(self.db, conv, reply, lang, said, now)
            if conv.get("handover_at") != handed and known:   # a new lead has its own alert
                await adapters.notify(self.db, agent_id, "whatsapp_needs_you",
                                      f"{conv.get('name') or 'A buyer'}: the bot has their details and said our consultant will reach them. "
                                      "Your reply is next.", {"lead_id": conv.get("lead_id"), "conversation_id": cid}, now)
        conv.pop("tasks", None)
        if reply and not conv.get("notice_sent_at") and agent_id and conv.get("role") != "agent":   # the buyer notice is not for agents
            reply = f"{reply}\n\n{L.pick(L.NOTICE, lang, agent=await adapters.agent_name(self.db, agent_id) or L.pick(L.TEAM, lang))}"
            conv["notice_sent_at"] = now
        return await self._finish(conv, mid, reply, "answered", now, text, mtype)

    async def _held(self, conv: dict, mid: str, text: str, lang: str, now: datetime, mtype: str) -> dict:
        """A message from a buyer a person has now: kept, and the person told. The bot says nothing. "Wrong number" and "not
        interested" still end it, as STOP does."""
        ending = intents.not_a_lead(text, adapters.states_requirement(text)) if text else None
        if ending:
            conv["opted_out"], conv["opted_out_at"] = True, now
            conv["not_a_lead"] = {"reason": ending, "at": now}
            await adapters.mark_not_a_lead(self.db, conv.get("lead_id"), ending, now)
            return await self._finish(conv, mid, intents.ending_reply(ending, lang), "not_a_lead", now, text, mtype)
        await adapters.buyer_wrote(self.db, conv.get("lead_id"), now)
        to = conv.get("agent_id") or self.cfg.owner_agent_id
        if to:
            await adapters.notify(self.db, to, "whatsapp_reply", f"{conv.get('name') or 'Someone'} replied on WhatsApp: \"{(text or f'[{mtype}]')[:120]}\"",
                                  {"conversation_id": conv["_id"], "screen": "/studio/inbox",
                                   **({"lead_id": conv["lead_id"]} if conv.get("lead_id") else {})}, now)
        return await self._finish(conv, mid, None, "held", now, text, mtype)

    @staticmethod
    def _auto_sender(conv: dict, text: str, now: datetime, parts: Optional[list] = None) -> bool:
        """True when this message (with the kept history) reads like another business's auto-reply bot: the same text AUTO_SAME times
        within AUTO_SPAN, or AUTO_BURST messages within BURST_SPAN. A person saying 'ok' again and again is not one. The burst is
        counted by when they sent each message (`at`): two waits' worth of a buyer's short lines, answered together, is no burst."""
        said = [m for m in conv.get("messages") or [] if m.get("role") == "user" and m.get("ts") and m["ts"] > now - AUTO_SPAN]
        norm = lambda t: re.sub(r"\W+", " ", (t or "").lower()).strip()
        # the site's own pre-filled WhatsApp text, sent again by a buyer tapping the page's button again, is a person (18 Dec 2026 review)
        if len(norm(text)) >= AUTO_MIN_CHARS and not PREFILLED_RX.search(text or "") and sum(1 for m in said if norm(m.get("text")) == norm(text)) + sum(1 for p in parts or [{"text": text}] if norm(p["text"]) == norm(text)) >= AUTO_SAME:
            return True
        sent = [m.get("at") or m["ts"] for m in said] + [p["at"] for p in parts or [{"at": now}]]
        return any(sum(1 for x in sent if end - BURST_SPAN < x <= end) >= AUTO_BURST for end in sent)

    async def _block(self, conv: dict, mid: str, reason: str, what: str, now: datetime, text: str, mtype: str) -> dict:
        """Not a buyer (a sales pitch, another business's bot): no reply, and from now on nothing from us either, templates and check-ins
        included (as STOP), and its lead marked not a lead. The owner is told once, quietly; a person can still answer from Studio, and
        START undoes it."""
        first = not conv.get("not_a_lead")
        conv["opted_out"], conv["opted_out_at"] = True, now
        conv["not_a_lead"] = {"reason": reason, "at": now}
        conv["data"]["needs_human"] = False
        await adapters.mark_not_a_lead(self.db, conv.get("lead_id"), reason, now)
        if first and self.cfg.owner_agent_id:
            await adapters.notify(self.db, self.cfg.owner_agent_id, "whatsapp_auto_sender",
                                  f"{conv.get('name') or mask(conv['wa_id'])} {what}: blocked, and not a lead",
                                  {"conversation_id": conv["_id"], "screen": "/studio/inbox"}, now)
        log.warning("whatsapp: %s blocked (%s)", mask(conv["wa_id"]), reason)
        return await self._finish(conv, mid, None, reason, now, text, mtype)

    async def _agent_chat(self, conv: dict, mid: str, agent: dict, text: str, lang: str, now: datetime, mtype: str) -> dict:
        """An agent wrote (an account or a sign-up code on this number): never a buyer lead or the buyer greeting. The owner is told
        every message; the agent gets one short 'our team will reply here' at most every AGENT_ACK_EVERY, so a person answers him."""
        conv["role"], conv["agent_user_id"] = "agent", agent.get("user_id")
        if agent.get("name"):
            conv["name"] = agent["name"]
        if self.cfg.owner_agent_id:
            said = (text or f"[{mtype}]")[:120]
            await adapters.notify(self.db, self.cfg.owner_agent_id, "agent_whatsapp", f"{agent.get('name') or 'An agent'} (agent) wrote on WhatsApp: \"{said}\"",
                                  {"conversation_id": conv["_id"], "screen": "/studio/inbox"}, now)
        reply = None
        last = conv.get("agent_ack_at")
        if not last or now - last >= AGENT_ACK_EVERY:
            reply, conv["agent_ack_at"] = adapters.agent_ack(agent, "+" + conv["wa_id"], lang), now
        return await self._finish(conv, mid, reply, "agent", now, text, mtype)

    async def _lead(self, conv: dict, agent_id: str, wa_id: str, pid: str, text: str, now: datetime) -> None:
        try:
            contact_id, created = await adapters.upsert_lead(
                self.db, agent_id=agent_id, phone="+" + wa_id, wa_id=wa_id, name=conv.get("name") or None, data=conv["data"],
                message=f"WhatsApp: {text}", now=now, phone_number_id=pid, interest=conv.get("context"))
        except Exception as e:  # a lead problem must never stop the reply
            log.warning("whatsapp: lead not stored: %s", self._clean(type(e).__name__))
            return
        conv["lead_id"] = contact_id
        await adapters.record_interest(self.db, contact_id, conv["data"], "whatsapp", created)
        ref = {"lead_id": contact_id, "conversation_id": conv["_id"]}
        who = conv.get("name") or "A buyer"
        if created:
            await adapters.notify(self.db, agent_id, "new_whatsapp_lead", f"{who} messaged on WhatsApp. {adapters.summary(conv['data'])}", ref, now)
        if conv["data"].get("needs_human") and not conv.get("needs_human_notified"):
            conv["needs_human_notified"] = True
            asked = (conv["data"].get("questions") or [""])[-1]
            await adapters.notify(self.db, agent_id, "whatsapp_needs_you", f"{who} asked something on WhatsApp we could not answer: \"{asked[:120]}\"", ref, now)

    async def _tasks(self, conv: dict, agent_id: str, now: datetime) -> None:
        """What this message left for a person (brain.py `tasks`), put on the lead as a follow-up due now: a question we handed to a
        person ("handoff") or a site visit they asked for ("visit"). A hand-off is announced by _lead (whatsapp_needs_you, the first
        time) and chased by inbox.waiting (every new question); a visit request also tells the agent at once, with the days they prefer."""
        tasks = conv.get("tasks") or []
        if not tasks or not conv.get("lead_id"):
            return
        who = conv.get("name") or "A buyer"
        ref = {"lead_id": conv["lead_id"], "conversation_id": conv["_id"]}
        for t in tasks:
            try:
                await adapters.add_lead_task(self.db, conv["lead_id"], t, now)
            except Exception as e:   # a task problem must never stop the reply
                log.warning("whatsapp: task not stored: %s", self._clean(type(e).__name__))
                continue
            if t["kind"] == "visit":
                about = f" of {t['project']}" if t.get("project") else ""
                await adapters.notify(self.db, agent_id, "whatsapp_visit",
                                      f"{who} wants a site visit{about} on WhatsApp{', prefers ' + t['when'][:100] if t.get('when') else ''}. "
                                      "Check with sales, then book it in Studio.",
                                      ref, now)
            elif t["kind"] == "callback":
                await adapters.notify(self.db, agent_id, "whatsapp_callback",
                                      f"{who} asked for a call on WhatsApp at: {t['when'][:100]}." if t.get("when")
                                      else f"{who} asked for a call back on WhatsApp.", ref, now)

    # ---- sending ----------------------------------------------------------------------------------------------------
    async def _mark_read(self, pid: str, mid: str, typing: bool = False) -> None:
        if self.cfg.dry_run or not mid or self.graph is None or not self.cfg.can_send:
            return
        try:
            await self.graph.mark_read(pid, mid, typing)
        except WhatsAppGraphError as e:
            log.info("whatsapp: mark read failed: %s", self._clean(e))

    def in_window(self, conv: dict, now: datetime) -> bool:
        last = conv.get("last_inbound_at")
        return bool(last) and now - last < WINDOW

    async def _send(self, conv: dict, reply: str, now: datetime, buttons: Optional[list] = None) -> dict:
        """Returns the outbound record. Never sends outside the 24-hour window, when opted out (except the STOP confirmation, which the caller
        decides), over the hourly cap, or in dry run. `buttons` (at most three) go as reply buttons under the text; a text too long to
        carry them says them as a 'Reply with' line instead."""
        if buttons and len(reply) > MAX_BUTTON_BODY:
            reply, buttons = f"{reply}\n{L.options_line(buttons, conv.get('language') or 'en')}", None
        rec = {"direction": "out", "wa_id": conv["wa_id"], "phone_number_id": conv["phone_number_id"], "agent_id": conv.get("agent_id"),
               "type": "interactive" if buttons else "text", "text": reply, "ts": now, "error": None, "dry_run": self.cfg.dry_run}
        if buttons:
            rec["buttons"] = list(buttons[:3])
        recent = [r for r in conv.get("replies", []) if r > now - timedelta(hours=1)]
        if not self.in_window(conv, now):
            rec.update(status="refused", error="outside the 24-hour customer service window (would need a paid template)")
            log.warning("whatsapp: reply to %s refused: outside the 24-hour window", mask(conv["wa_id"]))
        elif len(recent) >= MAX_REPLIES_PER_HOUR:
            rec.update(status="refused", error="hourly reply cap for this buyer")
            log.warning("whatsapp: reply to %s refused: hourly cap", mask(conv["wa_id"]))
        elif self.cfg.dry_run:
            rec["status"] = "dry_run"
        elif self.graph is None or not self.cfg.can_send:
            rec.update(status="failed", error="WhatsApp is not connected (no access token)")
        else:
            try:
                if buttons:
                    rec["_id"] = await self.graph.send_buttons(conv["phone_number_id"], conv["wa_id"], reply, buttons) or None
                else:
                    rec["_id"] = await self.graph.send_text(conv["phone_number_id"], conv["wa_id"], reply) or None
                rec["status"] = "sent"
            except WhatsAppGraphError as e:
                rec.update(status="failed", error=self._clean(e))
                log.warning("whatsapp: send failed: %s", rec["error"])
        if rec["status"] in ("sent", "dry_run"):
            conv["replies"] = recent + [now]
        rec["_id"] = rec.get("_id") or f"out-{uuid.uuid4().hex}"
        await self.messages.insert_one(rec)
        return rec

    async def tell_agent(self, wa_id: str, name: str, template: str, params: list, text: str, about: str, now: datetime) -> dict:
        """A message to an agent from our number, kept like any other so it shows in their Inbox thread (owner, 2026-11-07: "we
        should know the messages we passed to agents"). `about`: the listing a tap on its buttons is about."""
        pid = str(self.cfg.phone_number_id)
        cid = f"{pid}:{wa_id}"
        conv = await self.convs.find_one({"_id": cid})
        if conv is None:
            conv = {"_id": cid, "wa_id": wa_id, "phone_number_id": pid, "agent_id": self.cfg.owner_agent_id, "routed_by": "owner",
                    "name": name, "role": "agent", "data": adapters.new_chat_state("+" + wa_id, name), "messages": [], "created_at": now,
                    "opted_out": False, "notice_sent_at": None, "lead_id": None, "context": None, "language": None,
                    "needs_human_notified": False}
            await self.convs.insert_one(conv)
        rec = await self.send_template(conv, template, "en", params, text, now)
        if rec["status"] == "rate_limited":
            return rec
        await self.messages.update_one({"_id": rec["_id"]}, {"$set": {"sent_by": "auto", "about": about}})
        msgs = (conv.get("messages") or []) + [{"role": "agent", "sent_by": "auto", "text": text, "ts": now, "status": rec["status"]}]
        await self.convs.update_one({"_id": cid}, {"$set": {"messages": msgs[-MAX_KEPT:], "updated_at": now}})
        return rec

    async def send_template(self, conv: dict, name: str, language: str, params: list, text: str, now: datetime) -> dict:
        """A person starts a chat with an approved template (allowed outside the 24-hour window). `text` is the filled-in body,
        kept so the thread shows what went out. Same records, dry run and connection checks as _send."""
        rec = {"direction": "out", "wa_id": conv["wa_id"], "phone_number_id": conv["phone_number_id"], "agent_id": conv.get("agent_id"),
               "type": "template", "template": name, "text": text, "ts": now, "error": None, "dry_run": self.cfg.dry_run}
        if name in AGENT_REMINDER_TEMPLATES and not self.cfg.dry_run:
            recent = await self.messages.find_one({
                "direction": "out", "phone_number_id": conv["phone_number_id"], "wa_id": conv["wa_id"],
                "template": {"$in": list(AGENT_REMINDER_TEMPLATES)}, "status": "sent",
                "ts": {"$gte": now - AGENT_REMINDER_COOLDOWN},
            })
            if recent:
                rec.update(status="rate_limited", error="An agent reminder was already sent in the last 24 hours")
                rec["_id"] = f"out-{uuid.uuid4().hex}"
                await self.messages.insert_one(rec)
                return rec
        if self.cfg.dry_run:
            rec["status"] = "dry_run"
        elif self.graph is None or not self.cfg.can_send:
            rec.update(status="failed", error="WhatsApp is not connected (no access token)")
        else:
            try:
                rec["_id"] = await self.graph.send_template(conv["phone_number_id"], conv["wa_id"], name, language, params) or None
                rec["status"] = "sent"
            except WhatsAppGraphError as e:
                rec.update(status="failed", error=self._clean(e))
                log.warning("whatsapp: template send failed: %s", rec["error"])
        rec["_id"] = rec.get("_id") or f"out-{uuid.uuid4().hex}"
        await self.messages.insert_one(rec)
        return rec

    async def _finish(self, conv: dict, mid: str, reply: Optional[str], outcome: str, now: datetime, text: str, mtype: str) -> dict:
        parts = conv.pop("_parts", None) or []
        said = [{"role": "user", "text": p["text"][:MAX_TEXT] or f"[{mtype}]", "ts": now, "at": p["at"]} for p in parts] if len(parts) > 1 else \
            [{"role": "user", "text": text or f"[{mtype}]", "ts": now, **({"at": parts[0]["at"]} if parts else {})}]
        conv["messages"] = conv.get("messages", []) + said
        buttons = conv.pop("_buttons", None) if reply else None   # what this reply offers to tap (brain, sales.py, the flows)
        conv.pop("_buttons", None)
        check = self._take_check(conv)
        status = None
        if reply:
            rec = await self._send(conv, reply, now, buttons)
            status = rec["status"]
            reply, buttons = rec["text"], rec.get("buttons")
            conv["messages"].append({"role": "bot", "text": reply, "ts": now, "status": status, **check, **({"buttons": buttons} if buttons else {})})
        conv["messages"] = conv["messages"][-MAX_KEPT:]
        conv["updated_at"] = now
        conv["needs_human"] = bool(conv["data"].get("needs_human"))
        if await self.convs.find_one({"_id": conv["_id"]}):
            await self.convs.update_one({"_id": conv["_id"]}, {"$set": {k: v for k, v in conv.items() if k != "_id"}})
        else:
            await self.convs.insert_one(conv)
        for m in [p["mid"] for p in parts] or ([mid] if mid else []):
            await self.messages.update_one({"_id": m}, {"$set": {"status": outcome, "agent_id": conv.get("agent_id"), "processed_at": now}})
        return {"status": outcome, "reply": reply, "buttons": buttons, "send_status": status, "agent_id": conv.get("agent_id"),
                "lead_id": conv.get("lead_id")}

    # ---- Studio -------------------------------------------------------------------------------------------------------
    async def conversations(self, agent_id: str, limit: int = 30) -> list:
        docs = await self.convs.find({"agent_id": agent_id}).sort("updated_at", -1).limit(min(max(limit, 1), 100)).to_list(100)
        out = []
        for d in docs:
            msgs = d.get("messages") or []
            out.append({
                "id": d["_id"].split(":")[-1][-4:] + "-" + uuid.uuid5(uuid.NAMESPACE_URL, d["_id"]).hex[:8], "channel": "whatsapp",
                "name": d.get("name") or None, "phone": mask(d.get("wa_id", "")), "lead_id": d.get("lead_id"),
                "summary": adapters.summary(d["data"]), "needs_human": bool(d.get("needs_human")), "opted_out": bool(d.get("opted_out")),
                "updated_at": d.get("updated_at"), "language": d.get("language") or "en",
                "interest_title": (d.get("context") or {}).get("title") or None,
                "window_open": self.in_window(d, self.now()), "role": d.get("role") or "buyer",
                "messages": [{"role": m["role"], "text": m["text"][:600], "ts": m["ts"], "status": m.get("status")} for m in msgs[-6:]],
            })
        return out
