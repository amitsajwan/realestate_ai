"""A site visit or call back booked at a real time in the website chat (chat/booking.py; docs/plan/buyer-asks.md). The 7-14 Dec
2026 chats: a visitor who asked for a visit or a call left their number and was told only "our team will contact you". The clock is
Thursday 29 Oct 2026, 5:30 pm in Pune."""
from datetime import datetime

import pytest

from app.modules.chat import booking

from .test_chat_pages import IVARA, NOW, service, talk

pytestmark = pytest.mark.asyncio

PAGE = {"page": "project", "project": "godrej-ivara-kharadi"}


async def lead(s):
    return await s.db.get_collection("contacts").find_one({"phone": "+919876543210"})


async def test_a_visit_asked_for_is_offered_two_days_once_we_have_the_number_and_a_tap_books_it_on_the_lead():
    s = await service(agent=True, projects=[IVARA])
    r = (await talk(s, ["hi", "Site visit", "9876543210"], context=PAGE))[-1]
    assert r["lead_created"]
    assert r["reply"].endswith("Which day suits you for the visit? Pick one, or write a day and time.")
    assert r["quick_replies"] == ["Sat 11 am", "Sun 11 am", "Another day"]
    r = (await talk(s, ["Sat 11 am"], context=PAGE))[0]
    assert r["reply"] == "Noted: a site visit to Godrej Ivara, Sat 31 Oct at 11 am. Our team will call you to confirm."
    doc = await lead(s)
    assert doc["visit_request"]["start"] == datetime(2026, 10, 31, 5, 30) and doc["visit_request"]["project"] == "Godrej Ivara"
    assert doc["follow_up_due_at"] <= datetime(2026, 10, 31, 5, 30)
    kinds = [n["kind"] for n in s.db.get_collection("notifications").docs]
    assert "chat_visit" in kinds


async def test_another_day_asks_for_words_and_a_typed_day_without_a_time_is_kept_as_the_day():
    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "Site visit", "9876543210"], context=PAGE)
    r = (await talk(s, ["Another day"], context=PAGE))[0]
    assert r["reply"].startswith("Please write the day and time")
    r = (await talk(s, ["next tuesday"], context=PAGE))[0]
    assert r["reply"] == "Noted: a site visit to Godrej Ivara on Tue 3 Nov. Our team will call you to fix the time."


async def test_a_question_instead_of_a_day_drops_the_offer_and_is_answered():
    d = {"booking": {"kind": "visit", "stage": "when"}}
    assert booking.turn(d, "is there a clubhouse and what is the maintenance?", "en", NOW) is None
    assert d["booking"]["stage"] == "dropped"


def test_a_call_time_in_words_is_booked_at_once():
    d = {"phone": "+919876543210", "callback_requested": True, "call_time": "tomorrow after 4 pm"}
    kind = booking.wanted(d)
    w = booking.from_words(d, kind, NOW)
    assert kind == "call" and w is not None
    assert booking.book(d, kind, w, "en", NOW) == "Done. We'll call you tomorrow between 4 and 6 pm." 


async def test_a_visit_booked_in_the_website_chat_reminds_the_person_that_morning_to_call_and_confirm():
    from app.modules.inbox import appointments
    from app.modules.inbox.service import InboxService

    s = await service(agent=True, projects=[IVARA])
    await talk(s, ["hi", "Site visit", "9876543210", "Sat 11 am"], context=PAGE)
    told = []

    async def notify(db, agent_id, kind, summary, ref=None, now=None):
        told.append((agent_id, kind, summary))
    inbox = InboxService(s.db, None, now=lambda: NOW)
    r = await appointments.run(s.db, inbox, "OWNER", datetime(2026, 10, 31, 3, 30), notify=notify)   # 9 am IST, Saturday
    assert r["visits"] == 1
    [(to, kind, text)] = told
    assert to == "HOUSE" and kind == "visit_today"
    assert text.startswith("Site visit today at 11 am: Website visitor at Godrej Ivara")
    assert "they have no WhatsApp chat with us (a website lead), so please call to confirm" in text
