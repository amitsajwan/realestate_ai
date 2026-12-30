"""A person on our side writes into a website chat (owner, 2026-12-18: "we need in studio, way to reply back using app itself").

The widget used to be request and answer only: a visitor who left a half-written number could not be answered at all. Now a team
member's message is kept on the chat session like any other (role "agent", sent_by "person", by_id = who sent it), and the widget
asks GET /chat/team every half minute while the page is in view, and once when the site opens again, for team messages it has not
shown yet. The session id lives in the visitor's browser (localStorage), so the message reaches them on the same phone or computer,
now or the next time they open the site; never anywhere else.

Each ask also stamps `seen_at` on the session (at most every SEEN_EVERY), so Studio can say plainly whether the visitor is on the site
now, was last there an hour ago, or has not been back since the message. This module is the only writer of these fields
(chat_sessions belongs to chat, ARCHITECTURE §4); the Inbox calls post_team_reply.
"""
import logging
from datetime import datetime, timedelta
from typing import List, Optional

log = logging.getLogger(__name__)

COLLECTION = "chat_sessions"
TEAM_ROLE = "agent"
MAX_TEXT = 1000
MAX_MESSAGES_KEPT = 40          # the same cap as a bot turn (chat.service)
SEEN_EVERY = timedelta(seconds=30)
HERE_FOR = timedelta(minutes=2)   # asked within this: the page is open in front of them now (the widget asks every 30 s in view)
MAX_RETURNED = 10


class TeamReplyError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def is_team(m: dict) -> bool:
    return m.get("role") == TEAM_ROLE and m.get("sent_by") == "person"


async def post_team_reply(db, session_id: str, text: str, by_id: Optional[str], now: datetime) -> dict:
    """Adds one team message to the chat and returns it. The caller (inbox) has already checked the person may answer this chat."""
    text = (text or "").strip()
    if not text:
        raise TeamReplyError("Write a message first", 422)
    if len(text) > MAX_TEXT:
        raise TeamReplyError(f"Keep it under {MAX_TEXT} characters", 422)
    sessions = db.get_collection(COLLECTION)
    s = await sessions.find_one({"_id": session_id})
    if not s:
        raise TeamReplyError("Conversation not found", 404)
    msg = {"role": TEAM_ROLE, "sent_by": "person", "by_id": by_id, "text": text, "ts": now, "status": "posted"}
    msgs = ((s.get("messages") or []) + [msg])[-MAX_MESSAGES_KEPT:]
    await sessions.update_one({"_id": session_id}, {"$set": {"messages": msgs, "team_at": now, "updated_at": now}})
    return msg


async def team_messages(db, session_id: str, agent_slug: str, after: Optional[datetime], now: datetime) -> List[dict]:
    """The team's messages in this chat newer than `after` (all of them when None), oldest first: [{text, at}]. Never the visitor's or the
    bot's words, never who sent it. Stamps `seen_at`. An unknown session, or one of another site, has none."""
    sessions = db.get_collection(COLLECTION)
    s = await sessions.find_one({"_id": session_id})
    if not s or s.get("agent_slug") != agent_slug:
        return []
    if not s.get("seen_at") or now - s["seen_at"] >= SEEN_EVERY:
        await sessions.update_one({"_id": session_id}, {"$set": {"seen_at": now}})
    out = [{"text": m.get("text") or "", "at": m["ts"]} for m in s.get("messages") or []
           if is_team(m) and isinstance(m.get("ts"), datetime) and (after is None or m["ts"] > after)]
    return out[-MAX_RETURNED:]


def presence(s: dict, now: datetime) -> dict:
    """Whether a website visitor can see a team message now: {here, seen_at, since_reply}.
    here: the chat's page asked within HERE_FOR. seen_at: the last time it asked (None for a visitor whose page never asked: an older
    widget, or they have not opened the site since this was built). since_reply: they opened the site after our latest message, so
    it has been shown to them."""
    seen = s.get("seen_at")
    team = s.get("team_at")
    return {"here": bool(seen) and now - seen < HERE_FOR, "seen_at": seen,
            "since_reply": bool(seen and team and seen >= team)}


#: What the visitor is told once a person has this buyer (tracking/botoff.py), and once when the bot hands them over.
HELD_REPLY = "Thank you. Our team has your message and will reply here."
HANDOVER_LINE = {
    "en": "Our consultant will reach you shortly.",
    "hi": "हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "hinglish": "Hamare consultant jald hi aapse contact karenge.",
    "mr": "आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क करतील.",
    "mr_latn": "Aamche consultant lavkarach tumchyashi contact kartil.",
}


def handover_line(lang: str) -> str:
    return HANDOVER_LINE.get(lang, HANDOVER_LINE["en"])


def held_reply(s: dict) -> str:
    """Said once after each team message (or once, when the team has not written yet), then nothing, so it is not repeated."""
    said, team = s.get("held_said_at"), s.get("team_at")
    return "" if said and (team is None or said >= team) else HELD_REPLY
