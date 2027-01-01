"""A site visit or call back asked for in the website chat (chat/booking.py; docs/plan/buyer-asks.md). The 7-14 Dec
2026 chats: a visitor who asked for a visit or a call left their number and was told only "our team will contact you". The clock is
Thursday 29 Oct 2026, 5:30 pm in Pune. Since 1 Jan 2027 a visit is never booked by the bot: it asks which days suit them."""
from datetime import datetime

import pytest

from app.modules.chat import booking
from app.modules.tracking.due import call_by

from .test_chat_pages import IVARA, NOW, service, talk

pytestmark = pytest.mark.asyncio

PAGE = {"page": "project", "project": "godrej-ivara-kharadi"}
ASKS_DAYS = "Which days suit you for a visit? Pick one, or write the days that suit you."
NOTED = "Noted. Our consultant will reach you shortly."


async def lead(s):
    return await s.db.get_collection("contacts").find_one({"phone": "+919876543210"})


async def test_a_visit_asked_for_takes_the_days_they_prefer_and_books_nothing():
    s = await service(agent=True, projects=[IVARA])
    r = (await talk(s, ["hi", "Site visit", "9876543210"], context=PAGE))[-1]
    assert r["lead_created"]
    assert r["reply"].endswith(ASKS_DAYS)
    assert r["quick_replies"] == ["Sat 31 Oct", "Sun 1 Nov", "Another day"]
    r = (await talk(s, ["Sat 31 Oct"], context=PAGE))[0]
    assert r["reply"] == NOTED
    doc = await lead(s)
    assert doc["visit_request"]["when"] == "Sat 31 Oct" and doc["visit_request"]["project"] == "Godrej Ivara"
    assert doc["visit_request"]["start"] is None and not doc.get("visit_at")
    assert doc["follow_up_due_at"] <= call_by(NOW)
    assert "prefers Sat 31 Oct" in doc["notes"][-1]["text"]
    alert = [n for n in s.db.get_collection("notifications").docs if n["kind"] == "chat_visit"]
    assert len(alert) == 1 and "Check with sales" in alert[0]["summary"]


@pytest.mark.parametrize("said, kept", [("weekends", "weekends"), ("next tuesday", "next tuesday (Tue 3 Nov)")])
async def test_another_day_asks_for_words_and_keeps_them_with_the_date(said, kept):
    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "Site visit", "9876543210"], context=PAGE)
    r = (await talk(s, ["Another day"], context=PAGE))[0]
    assert r["reply"].startswith("Please write the days that suit you")
    r = (await talk(s, [said], context=PAGE))[0]
    assert r["reply"] == NOTED and not r["quick_replies"][:1] == ["Morning"]
    assert (await lead(s))["visit_request"]["when"] == kept


async def test_a_question_instead_of_a_day_drops_the_offer_and_is_answered():
    d = {"booking": {"kind": "visit", "stage": "when"}}
    assert booking.turn(d, "is there a clubhouse and what is the maintenance?", "en", NOW) is None
    assert d["booking"]["stage"] == "dropped"


def test_a_call_time_in_words_is_booked_at_once():
    d = {"phone": "+919876543210", "callback_requested": True, "call_time": "tomorrow after 4 pm"}
    kind = booking.wanted(d)
    w = booking.from_words(d, kind, NOW)
    assert kind == "call" and w is not None
    assert booking.book(d, w, "en", NOW) == "Noted: tomorrow between 4 and 6 pm. Our consultant team will call you back."


async def test_days_preferred_in_the_website_chat_set_no_reminder_for_anyone():
    from app.modules.inbox import appointments
    from app.modules.inbox.service import InboxService

    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "Site visit", "9876543210", "Sat 31 Oct"], context=PAGE)
    told = []

    async def notify(db, agent_id, kind, summary, ref=None, now=None):
        told.append((agent_id, kind, summary))
    inbox = InboxService(s.db, None, now=lambda: NOW)
    r = await appointments.run(s.db, inbox, "OWNER", datetime(2026, 10, 31, 3, 30), notify=notify)   # 9 am IST, Saturday
    assert r["visits"] == 0 and told == []


# ---- 29 Dec 2026, owner: we never arrange a call time; our consultant team calls back, preferences if they have any ------------
PROMISE = "Our consultant team will call you back. If you have any preferences, tell me here."


async def test_a_lead_that_asked_for_no_call_is_not_asked_when_to_call():
    s = await service(agent=True, projects=[IVARA])
    r = (await talk(s, ["hi", "2 bhk", "9876543210", "yes"], context=PAGE))[-1]
    assert r["lead_created"] and "When should we call" not in r["reply"] and "Any time" not in r["quick_replies"]


async def test_a_call_asked_for_is_promised_with_no_times_and_the_lead_says_a_call_is_owed():
    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "2 bhk", "9876543210", "yes", "ok"], context=PAGE)
    r = (await talk(s, ["please call me"], context=PAGE))[0]
    assert r["reply"].endswith(PROMISE) and "Another time" not in r["quick_replies"]
    doc = await lead(s)
    assert doc["callback"] and doc["follow_up_due_at"] <= call_by(NOW) and not doc.get("callback_at")
    assert "chat_callback" in [n["kind"] for n in s.db.get_collection("notifications").docs]


async def test_a_call_time_they_give_themselves_is_noted_on_the_lead():
    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "2 bhk", "9876543210", "yes", "ok", "please call me"], context=PAGE)
    r = (await talk(s, ["call me after 6 pm"], context=PAGE))[0]
    assert r["reply"] == "Noted: today between 6 and 7:30 pm. Our consultant team will call you back."
    assert (await lead(s))["callback_time"] == "today between 6 and 7:30 pm"


async def test_a_visit_asked_for_after_the_number_is_offered_its_day_and_time():
    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "2 bhk", "9876543210", "yes", "ok"], context=PAGE)
    r = (await talk(s, ["I want a site visit"], context=PAGE))[0]
    assert r["reply"].endswith(ASKS_DAYS)
