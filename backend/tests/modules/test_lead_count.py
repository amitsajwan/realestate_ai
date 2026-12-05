"""One definition of a lead for every report (tracking/leadcount.py; 5 Dec 2026 review: one week read 19 leads on Health, 3 WhatsApp
leads by source and 18 new on the lead board)."""
from datetime import datetime, timedelta

import pytest

from app.modules.admin.service import AdminService
from app.modules.inbox.board import LeadBoard
from app.modules.inbox.service import InboxService
from app.modules.tracking import leadcount
from app.modules.tracking.service import TrackingService

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 12, 5, 6, 0)
OWNER = "OWNER"


def c(_id, **kw):
    return {"_id": _id, "agent_id": OWNER, "stage": "new", "created_at": NOW - timedelta(days=2), "last_activity_at": NOW - timedelta(days=2),
            "name": _id.title(), **kw}


WEEK = [
    c("form", phone="+919800000001", channel="form", source="google"),
    c("whatsapp", phone="+919800000002", source="whatsapp", whatsapp={"wa_id": "919800000002"}),   # WhatsApp leads carry no channel
    c("chat", phone="+919800000003", channel="chat", anon_ids=["chat-s1"]),
    c("comment_with_wish", requirement={"bhk": 2, "localities": ["Ravet"]}, source="facebook_comment"),
    c("hello", source="facebook_comment"),                                  # a hello with nothing more: a conversation
    c("tester", phone="+919800000005", name="test buyer", channel="form"),  # one of us trying the form
    c("ours", phone="+91 97679 71656", channel="form"),                     # the owner's own mobile
    c("agentnum", phone="+919800000006", channel="form"),                   # an agent's Studio sign-in
]


async def seeded():
    db = FakeDb()
    for row in WEEK:
        await db.get_collection("contacts").insert_one(dict(row))
    await db.get_collection("users").insert_one({"_id": "u1", "phone": "+919800000006"})
    return db


async def test_a_hello_a_test_and_our_own_numbers_are_not_leads_and_whatsapp_leads_read_as_whatsapp():
    db = await seeded()
    known = await leadcount.known_numbers(db)
    got = [x["_id"] for x in WEEK if leadcount.is_lead(x, known)]
    assert got == ["form", "whatsapp", "chat", "comment_with_wish"]
    assert [leadcount.channel_of(x) for x in WEEK[:3]] == ["form", "whatsapp", "chat"]


async def test_health_by_source_and_the_lead_board_count_the_same_weeks_leads():
    db = await seeded()
    health = (await AdminService(db, now=lambda: NOW).counts())["week"]
    by_source = await TrackingService(db, now=lambda: NOW).origins(OWNER, 7)
    board = await LeadBoard(db, InboxService(db, None, now=lambda: NOW), [OWNER], now=lambda: NOW).cards(OWNER)
    assert health["leads"] == 4 and health["whatsapp_leads"] == 1 and health["chat_leads"] == 1
    assert sum(r["leads"] for r in by_source["rows"]) == 4
    assert board["demand"]["new_leads"] == 4
