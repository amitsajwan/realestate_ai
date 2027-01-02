"""Once a person on our team answers a website chat from Studio, the bot stays quiet in it for 12 hours, as on WhatsApp (owner,
2026-12-18: the reply box is for "once automated bot has done its job, and we are waiting for human in loop"). The visitor's messages
are kept for the team, the team is told, and the visitor hears once that the team has their message."""
from datetime import datetime, timedelta

import pytest

from app.modules.chat import engine, team
from app.modules.chat.service import ChatService
from app.modules.tracking.service import TrackingService

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 12, 18, 9, 0)
SID = "session-hold-abcdef12"


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


async def service(clock):
    db = FakeDb()
    db.get_collection("agent_public_profiles").docs += [{"slug": "avasetu", "is_public": True, "agent_id": "HOUSE"}]
    return ChatService(db, TrackingService(db, now=clock), None, now=clock), db


async def test_after_a_team_reply_the_bot_stays_quiet_and_the_team_hears_each_message():
    clock = Clock(NOW)
    s, db = await service(clock)
    first = await s.message(SID, "avasetu", "Is the 2 BHK available?")
    assert first["reply"]                                                   # the bot answers until a person writes
    before = len(db.get_collection("notifications").docs)
    await team.post_team_reply(db, SID, "Hi, I am checking with the builder now.", "u1", NOW + timedelta(minutes=1))
    clock.at = NOW + timedelta(minutes=2)
    held = await s.message(SID, "avasetu", "Ok, also is there parking?")
    assert held["reply"] == team.HELD_REPLY and held["quick_replies"] == []
    clock.at = NOW + timedelta(minutes=3)
    again = await s.message(SID, "avasetu", "And the floor?")
    assert again["reply"] == ""                                             # told once, not after every message
    doc = await db.get_collection("chat_sessions").find_one({"_id": SID})
    assert [m["text"] for m in doc["messages"] if m["role"] == "user"][-2:] == ["Ok, also is there parking?", "And the floor?"]
    kinds = [n.get("type") or n.get("kind") for n in db.get_collection("notifications").docs[before:]]
    assert kinds.count("chat_needs_you") == 2


async def test_the_bot_stays_quiet_after_a_team_reply_until_a_person_turns_it_back_on():
    clock = Clock(NOW)
    s, db = await service(clock)
    await s.message(SID, "avasetu", "Is the 2 BHK available?")
    await team.post_team_reply(db, SID, "Hi, checking now.", "u1", NOW)
    clock.at = NOW + timedelta(hours=13)
    assert (await s.message(SID, "avasetu", "Any update?"))["reply"] == team.HELD_REPLY   # hours later it is still the person's


async def test_a_closed_buyer_who_writes_in_the_website_chat_again_is_a_new_lead():
    """Owner, 1 Jan 2027: a buyer who writes goes up Act now and the recent list, as on WhatsApp."""
    clock = Clock(NOW)
    s, db = await service(clock)
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": "HOUSE", "phone": "+919822012345", "stage": "lost",
                                                    "name": "Asha", "created_at": NOW - timedelta(days=90),
                                                    "last_activity_at": NOW - timedelta(days=60)})
    await db.get_collection("chat_sessions").insert_one({"_id": SID, "agent_slug": "avasetu", "lead_id": "L1",
                                                         "data": engine.new_data(localise=True), "messages": [],
                                                         "hits": [], "created_at": NOW, "team_at": NOW - timedelta(minutes=5)})
    assert (await s.message(SID, "avasetu", "Is it still available?"))["reply"] == team.HELD_REPLY
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["stage"] == "new" and lead["last_activity_at"] == NOW
