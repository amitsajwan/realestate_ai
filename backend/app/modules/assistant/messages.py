"""WhatsApp messages the owner's assistant sends for the owner (owner, 14 Dec 2026: "what we need is an MCP tool that can send
messages to agents and buyers; our Claude Desktop will do it for us"). This replaces the plan's old "never send anything to a
person" for these two routes only; publishing, deleting and the rest stay out.

Two steps, so nothing goes out that nobody looked at:
  POST /assistant/messages/preview  {to_kind, to, text?}: who it goes to, what WhatsApp allows now and the exact message, with a
                                    `confirm` code. Changes nothing.
  POST /assistant/messages/send     the same body + `confirm`: sends only when the code matches what preview showed today.

Who (`to_kind`, `to`):
  buyer    a lead by the board's ref. The assistant never sees their name or number: `{name}` in the text is filled with their
           first name on the server, and the preview keeps `{name}` as written.
  agent    an agent of ours by agent_id (the number their pass cards go to).
  partner  an agent we invite to be an area partner (inbox/partners.py), by their WhatsApp digits.
What goes:
  - Inside 24 hours of their last message: the assistant's text, as written.
  - Outside it WhatsApp allows only an approved template: a buyer gets our follow-up template (InboxService.start, at most one a
    day), a partner the next invitation or buyer message their plan holds; an agent nothing (we have no general agent template).
Never: anyone who sent STOP, a partner who said not interested, more than DAY_CAP messages a day from the assistant, or more
than PER_PERSON a day to one number. Every send is marked `sent_by: assistant:<device>` and logged by the gate.
"""
import hashlib
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.models.user import User
from app.modules.concierge import config as concierge_config
from app.modules.inbox import followups, partners as partners_mod
from app.modules.inbox.board import LeadBoard
from app.modules.inbox.service import InboxError, InboxService, _lead_digits, _wa_digits
from app.modules.whatsapp.router import build_service
from app.platform.text import greeting_name

from .desk import _lead_by_ref
from .reads import get_db
from .router import caller, owner_only

log = logging.getLogger(__name__)

router = APIRouter()
DAY_CAP = 40
PER_PERSON = 3
WINDOW = timedelta(hours=24)
IST = timedelta(hours=5, minutes=30)
MAX_TEXT = 1000


class MessageIn(BaseModel):
    to_kind: Literal["buyer", "agent", "partner"]
    to: str = Field(..., min_length=3, max_length=64)
    text: Optional[str] = Field(None, max_length=MAX_TEXT)
    confirm: Optional[str] = Field(None, max_length=20)


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _day(now: datetime) -> str:
    return (now + IST).date().isoformat()


def code(kind: str, to: str, mode: str, text: str, now: datetime) -> str:
    return hashlib.sha256(f"{kind}|{to}|{mode}|{text}|{_day(now)}".encode()).hexdigest()[:10]


def _fill(text: str, name: Optional[str]) -> str:
    first = greeting_name(name)
    return text.replace("{name}", first or "").replace("  ", " ").replace(" ,", ",").strip()


class Outbox:
    def __init__(self, db, inbox: InboxService, owner: str, now=None):
        self.db, self.inbox, self.owner = db, inbox, owner
        self.now = now or _now

    def c(self, name: str):
        return self.db.get_collection(name)

    async def _sent_today(self, digits: Optional[str] = None) -> int:
        now = self.now()
        start = datetime.combine((now + IST).date(), datetime.min.time()) - IST
        q = {"direction": "out", "sent_by": {"$regex": "^assistant"}, "ts": {"$gte": start}, "status": {"$in": ["sent", "dry_run"]}}
        if digits:
            q["wa_id"] = digits
        return await self.c("whatsapp_messages").count_documents(q)

    async def plan(self, body: MessageIn) -> dict:
        """What would go: {who, mode, text, window_open, refused?, ...internal keys starting with _}."""
        now = self.now()
        pid = str(self.inbox.whatsapp.cfg.phone_number_id)
        text = (body.text or "").strip()
        if body.to_kind == "buyer":
            lead = await _lead_by_ref(self.db, body.to)
            digits = _wa_digits(lead.get("phone"))
            who, name = f"buyer {body.to}", lead.get("name")
        elif body.to_kind == "agent":
            prof = await self.c("agent_public_profiles").find_one({"agent_id": body.to})
            if not prof:
                raise HTTPException(404, "No agent with that agent_id")
            digits, lead = _lead_digits(prof), None
            name = prof.get("agent_name") or ""
            who = f"agent {name or body.to}"
        else:
            doc = await self.c(partners_mod.COLLECTION).find_one({"_id": body.to})
            if not doc:
                raise HTTPException(404, "No partner prospect with that number; add them with partners_add")
            digits, lead, name = doc["_id"], None, doc.get("name") or ""
            who = f"partner prospect {name or body.to} ({', '.join(doc.get('areas') or [])}; {doc.get('status')})"
            if doc.get("status") in ("declined", "stopped", "do_not_contact"):
                return {"who": who, "refused": f"They are marked {doc['status']}: no more messages."}
        if not digits:
            return {"who": who, "refused": "No Indian mobile number to message."}
        conv = await self.c("whatsapp_conversations").find_one({"_id": f"{pid}:{digits}"})
        if conv and conv.get("opted_out"):
            return {"who": who, "refused": "They sent STOP (or were blocked as not a buyer). Do not message them."}
        if await self._sent_today() >= DAY_CAP:
            return {"who": who, "refused": f"The assistant has sent {DAY_CAP} messages today, the daily limit."}
        if await self._sent_today(digits) >= PER_PERSON:
            return {"who": who, "refused": f"Already {PER_PERSON} messages to them today."}
        open_ = bool(conv and conv.get("last_inbound_at") and now - conv["last_inbound_at"] < WINDOW)
        base = {"who": who, "window_open": open_, "_digits": digits, "_conv": conv, "_lead": lead, "_name": name}
        if open_ and text:
            return {**base, "mode": "text", "text": text}
        if open_:
            return {**base, "refused": "Their 24 hours are open: write the message (text). {name} is filled with their first name."}
        if body.to_kind == "buyer":
            return {**base, "mode": "followup_template",
                    "text": "Outside their 24 hours WhatsApp allows only our approved follow-up template (the project enquiry "
                            "or the requirement questions). Your own words can go once they reply."}
        if body.to_kind == "partner":
            item = await self._partners().next_for(digits)
            if not item:
                return {**base, "refused": "Outside their 24 hours, and nothing new is due for them (no new buyer in their areas "
                                           "since the last message, already messaged today, or 3 left unanswered)."}
            return {**base, "mode": f"partner_{item['kind']}", "text": item["text"], "_item": item}
        return {**base, "refused": "Outside their 24 hours, and we have no approved general template for agents. Message them "
                                   "after they write, or pass them a lead (lead_assign)."}

    def _partners(self) -> partners_mod.Partners:
        owners = concierge_config.owner_ids() or (self.owner,)
        return partners_mod.Partners(self.db, self.inbox, LeadBoard(self.db, self.inbox, owners), self.owner, now=self.now)

    @staticmethod
    def shown(p: dict, body: MessageIn, now: datetime) -> dict:
        out = {k: v for k, v in p.items() if not k.startswith("_")}
        if "mode" in out and not out.get("refused"):
            out["confirm"] = code(body.to_kind, body.to, out["mode"], out["text"], now)
            out["note"] = "Show the owner who and the message; send only on their yes, with this confirm code."
        return out

    async def preview(self, body: MessageIn) -> dict:
        return self.shown(await self.plan(body), body, self.now())

    async def send(self, body: MessageIn, by: str) -> dict:
        now = self.now()
        p = await self.plan(body)
        if p.get("refused"):
            raise HTTPException(409, p["refused"])
        if not body.confirm or body.confirm != code(body.to_kind, body.to, p["mode"], p["text"], now):
            raise HTTPException(409, "The message or what WhatsApp allows changed since the preview: preview again and show the owner.")
        if p["mode"] == "text":
            text = _fill(p["text"], p["_name"]) if body.to_kind == "buyer" else p["text"].replace("{name}", greeting_name(p["_name"]) or "")
            conv = p["_conv"]
            try:
                account = conv.get("agent_id") or conv.get("passed_by") or self.owner
                await self.inbox.reply(account, await self.inbox.tid_of(account, conv), text, by)
            except InboxError as e:
                raise HTTPException(e.status_code, str(e))
        elif p["mode"] == "followup_template":
            lead = p["_lead"]
            try:
                await self.inbox.start(lead["agent_id"], lead["_id"], by)
            except InboxError as e:
                raise HTTPException(e.status_code, str(e))
        else:
            rec = await self._partners().send_planned(p["_item"])
            if rec is None:
                raise HTTPException(409, "Meta has not approved the partner templates yet.")
            await self.c("whatsapp_messages").update_one({"_id": rec["_id"]}, {"$set": {"sent_by": by}})
            if rec["status"] not in ("sent", "dry_run"):
                raise HTTPException(502, f"Not sent: {rec.get('error') or rec['status']}")
        log.info("assistant message: %s to %s (%s)", p["mode"], body.to_kind, by)
        return {"sent": True, "who": p["who"], "mode": p["mode"], "sent_today": await self._sent_today(), "day_cap": DAY_CAP}


def get_outbox() -> Outbox:
    db = get_db()
    return Outbox(db, InboxService(db, build_service(db=db)), followups._owner())


@router.post("/messages/preview")
async def preview(body: MessageIn, user: User = Depends(owner_only), box: Outbox = Depends(get_outbox)) -> dict:
    return await box.preview(body)


@router.post("/messages/send")
async def send(body: MessageIn, request: Request, user: User = Depends(owner_only), box: Outbox = Depends(get_outbox)) -> dict:
    return await box.send(body, f"assistant:{caller(request)}")
