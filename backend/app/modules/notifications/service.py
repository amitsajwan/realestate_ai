"""In-app notifications for agents (collection `notifications`). A row: {_id, agent_id, kind, summary, ref, created_at, read, read_at}.

Any module may call `notify(db, agent_id, kind, summary, ref)`; Studio reads them (agent scoped) to show a badge. No phone numbers in
summaries: the lead itself holds those. The kinds in push.TITLES also ring the agent's phones that have alerts on (push.py).
"""
import logging
import uuid
from datetime import datetime
from typing import Callable, Optional

from app.modules.tracking.due import phone_hidden
from app.modules.tracking.numbers import redact

from . import push

log = logging.getLogger(__name__)

KINDS = ("new_lead", "new_whatsapp_lead", "whatsapp_needs_you", "new_chat_lead", "chat_needs_you", "new_dm_lead", "dm_needs_you", "invite_request",
         "content_needs_you", "answer_gap", "comment_needs_you", "seo_week", "upcoming_registered", "followup_due",
         "expression_of_interest")  # content_needs_you: the system cannot fix it alone (e.g. a missing Meta permission);
#                                              answer_gap: buyers keep asking something about a home that its details do not answer
#                                              seo_week: the owner's weekly SEO note (seo/note.py)
#                                              upcoming_registered: a coming-soon project looks registered (wiring.py)
#                                              followup_due: the time a person picked to follow up a lead (inbox/reminders.py)
MAX_SUMMARY = 300


async def notify(db, agent_id: str, kind: str, summary: str, ref: Optional[dict] = None, now: Optional[datetime] = None) -> Optional[str]:
    if not agent_id or not kind:
        return None
    doc = {"_id": uuid.uuid4().hex, "agent_id": agent_id, "kind": kind[:40], "summary": (summary or "")[:MAX_SUMMARY],
           "ref": ref or {}, "created_at": now or datetime.utcnow(), "read": False, "read_at": None}
    await db.get_collection("notifications").insert_one(doc)
    try:   # after the save: a push that fails or hangs never loses the alert, which is on the Studio badge either way
        await push.alert(db, agent_id, doc["kind"], doc["summary"], doc["ref"], doc["created_at"])
    except Exception:
        log.exception("push for notification %s failed", doc["_id"])
    # TODO(paid alerts): when the owner adds a payment method, also send the agent a WhatsApp *utility template* here (e.g. "new_lead_alert"),
    # because the agent has not messaged us in the last 24 hours, so a free-form message is not allowed. Keep it behind a NOTIFY_WHATSAPP_TEMPLATE flag.
    return doc["_id"]


class NotificationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class NotificationService:
    def __init__(self, db, now: Callable[[], datetime] = datetime.utcnow):
        self.db, self.col = db, db.get_collection("notifications")
        self.now = now

    @staticmethod
    def view(d: dict) -> dict:
        return {"id": d["_id"], "kind": d["kind"], "summary": d.get("summary") or "", "ref": d.get("ref") or {},
                "created_at": d["created_at"], "read": bool(d.get("read"))}

    async def list(self, agent_id: str, unread_only: bool = False, limit: int = 30) -> dict:
        flt = {"agent_id": agent_id}
        if unread_only:
            flt["read"] = False
        docs = await self.col.find(flt).sort("created_at", -1).limit(min(max(limit, 1), 100)).to_list(100)
        docs = await self._hide_numbers(docs, agent_id)
        unread = await self.col.count_documents({"agent_id": agent_id, "read": False})
        return {"items": [self.view(d) for d in docs], "unread": unread}

    async def mark_read(self, agent_id: str, notification_id: str) -> dict:
        doc = await self.col.find_one({"_id": notification_id, "agent_id": agent_id})
        if not doc:
            raise NotificationError("Notification not found", 404)
        await self.col.update_one({"_id": notification_id, "agent_id": agent_id}, {"$set": {"read": True, "read_at": self.now()}})
        doc.update(read=True)
        return self.view((await self._hide_numbers([doc], agent_id))[0])

    async def _hide_numbers(self, docs: list, viewer: str) -> list:
        """An alert about a buyer whose number is hidden from this person says it nowhere: not in the words, nor in a WhatsApp chat's
        id, whose key ends in it. The senders see to this too; here it also covers alerts saved before the number was hidden, or
        before the senders did."""
        ids = list({(d.get("ref") or {}).get("lead_id") for d in docs} - {None})
        leads = await self.db.get_collection("contacts").find({"_id": {"$in": ids}}).to_list(len(ids)) if ids else []
        hidden = {l["_id"] for l in leads if phone_hidden(l, viewer)}
        out = []
        for d in docs:
            ref = d.get("ref") or {}
            if ref.get("lead_id") in hidden:
                ref = {k: v for k, v in ref.items() if k != "conversation_id"}
                if str(ref.get("screen") or "").startswith("/studio/inbox/"):
                    ref["screen"] = f"/studio/leads/{ref['lead_id']}"
                d = {**d, "summary": redact(d.get("summary")), "ref": ref}
            out.append(d)
        return out
