"""Expression of interest (owner, 30 Dec 2026): the site form, the website chat and WhatsApp keep it on the lead, only for a
registered project still on sale, and Studio's lead shows it (tracking/eoi.py)."""
from datetime import datetime

import pytest

from app.modules.areastats import pages
from app.modules.chat import interest
from app.modules.chat.service import ChatService
from app.modules.newsroom.store import Store
from app.modules.tracking import eoi, service as tracking_service
from app.modules.tracking.schemas import InquiryIn
from app.modules.tracking.service import TrackingService

from .fakes import FakeDb
from .whatsapp.helpers import BUYER, PID, make, say

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 10, 1, 10, 0, 0)
SLUG = "euphoric-blossom-wagholi"
PROJECT = {"_id": "P52100000002", "regno": "P52100000002", "name": "EUPHORIC BLOSSOM", "promoter": "Euphoric", "locality": "wagholi",
           "page_slug": SLUG, "completion_now": "2030-08-30", "units_total": 200, "units_booked": 60}


@pytest.fixture
def told(monkeypatch):
    """The project lookup as wiring gives it, and the alerts sent."""
    sent = []

    async def tell(db, person, kind, text, ref, now):
        sent.append((person, kind, text))

    monkeypatch.setattr(tracking_service, "_interest_project", pages.interest_project)
    monkeypatch.setattr(tracking_service, "_tell", tell)
    return sent


async def database(**kw):
    db = FakeDb()
    db.get_collection("agent_public_profiles").docs += [{"slug": "avasetu", "is_public": True, "agent_id": "HOUSE"}]
    await Store(db).projects.insert_one({**PROJECT, **kw})
    return db


def form(**kw) -> InquiryIn:
    return InquiryIn(**{"agent_slug": "avasetu", "anon_id": "anon-visitor-0001", "name": "Asha Rao", "phone": "9822012345",
                        "consent": True, "interest_in": SLUG, "bhk": 2, **kw})


async def lead(db):
    return await db.get_collection("contacts").find_one({})


async def test_the_form_keeps_the_interest_on_the_new_lead_and_studio_sees_it(told):
    db = await database()
    svc = TrackingService(db, now=lambda: NOW)
    assert (await svc.capture_inquiry(form()))["interest"] is True
    kept = await lead(db)
    assert kept["eoi"] == [{"slug": SLUG, "name": "Euphoric Blossom", "regno": "P52100000002", "bhk": 2, "via": "site", "at": NOW}]
    assert eoi.public(kept)[0]["name"] == "Euphoric Blossom"
    assert told == []   # a new lead's own alert already tells the agent


async def test_a_buyer_we_already_have_is_told_to_the_agent_once(told):
    db = await database()
    svc = TrackingService(db, now=lambda: NOW)
    await svc.capture_inquiry(form(interest_in=None))
    await svc.capture_inquiry(form())
    await svc.capture_inquiry(form())
    assert len((await lead(db))["eoi"]) == 1
    assert told == [("HOUSE", "expression_of_interest", "Asha Rao expressed interest in Euphoric Blossom (2 BHK).")]


@pytest.mark.parametrize("flag", [{"maharera_status": "Lapsed"}, {"maharera_abeyance": True}, {"completion_now": "2015-01-01"}])
async def test_a_project_that_takes_none_keeps_the_enquiry_without_an_interest(told, flag):
    db = await database(**flag)
    r = await TrackingService(db, now=lambda: NOW).capture_inquiry(form())
    assert r["received"] and "interest" not in r
    assert not (await lead(db)).get("eoi")


async def test_two_leads_made_one_keep_every_project_and_the_earlier_date():
    a = {"slug": "a", "name": "A", "at": datetime(2026, 1, 2), "bhk": None}
    b = {"slug": "a", "name": "A", "at": datetime(2026, 1, 1), "bhk": 2}
    c = {"slug": "c", "name": "C", "at": datetime(2026, 1, 3), "bhk": None}
    assert eoi.combine([a, c], [b]) == [b, c]


@pytest.mark.parametrize("text", ["Express interest", "I want to register my interest", "EOI", "interest", "expression of interest for 2 BHK",
                                  "इंटरेस्ट दर्ज करें", "Interest nondva"])
async def test_words_that_register_interest(text):
    assert interest.asks(text)


@pytest.mark.parametrize("text", ["Hi, I am interested in Euphoric Blossom (ref AB12)", "interested", "yes", "not interested",
                                  "What is the EOI amount?", "is expression of interest refundable", "don't register my interest"])
async def test_words_that_do_not(text):
    assert not interest.asks(text)


async def test_the_website_chat_offers_it_and_keeps_it_once_the_number_comes(told):
    db = await database()
    svc = ChatService(db, TrackingService(db, now=lambda: NOW), None, now=lambda: NOW, agent=True)

    async def talk(message):
        return await svc.message("session-interest-0001", "avasetu", message, context={"page": "project", "project": SLUG},
                                 visit={"anon_id": "anon-visitor-0001", "path": f"/projects/{SLUG}"})

    assert "Express interest" in (await talk("hi"))["quick_replies"]
    asked = await talk("Express interest")
    assert asked["reply"].startswith("Share your mobile number to register your interest in Euphoric Blossom.")
    done = await talk("9822012345")
    assert done["lead_created"] and done["reply"].startswith("Your interest in Euphoric Blossom is registered.")
    kept = await lead(db)
    assert [(e["slug"], e["via"]) for e in kept["eoi"]] == [(SLUG, "chat")]


async def test_whatsapp_offers_it_on_the_project_card_and_keeps_it_on_the_lead(told):
    svc, db, _, _ = make()
    await Store(db).projects.insert_one(dict(PROJECT))
    card = await say(svc, f"Hi, I am looking at Euphoric Blossom (page {SLUG}, src google, v 1a2b3c4d5e6f)")
    assert "reply INTEREST" in card["reply"]
    r = await say(svc, "INTEREST")
    assert r["reply"].startswith("Your interest in Euphoric Blossom is registered.")
    assert " by " not in r["reply"] and "today" not in r["reply"]   # no time is promised
    kept = await lead(db)
    assert [(e["slug"], e["via"]) for e in kept["eoi"]] == [(SLUG, "whatsapp")]
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})
    assert "interest_in" not in conv["data"]
