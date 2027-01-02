"""Booked times kept (inbox/appointments.py, whatsapp/appointments.py; docs/plan/buyer-asks.md step 4). 14 Dec 2026 review: three
buyers told our check-in "nobody called". The clock is Thursday 1 Oct 2026, 3:30 pm in Pune (helpers.NOW, held as UTC)."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import appointments
from app.modules.inbox.service import InboxService
from app.modules.newsroom.store import Store

from .helpers import BUYER, NOW, PID, make, say
from .test_sales import OPENER, project

pytestmark = pytest.mark.asyncio

OWNER = "OWNER"


class Told:
    def __init__(self):
        self.rows = []

    async def __call__(self, db, agent_id, kind, summary, ref=None, now=None):
        self.rows.append((agent_id, kind, summary))

    def kinds(self):
        return [(a, k) for a, k, _ in self.rows]


async def setup(doc=None):
    svc, db, rec, clock = make()
    await Store(db).projects.insert_one(doc or project())
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": OWNER, "slug": "avasetu", "phone": "+919767971656"})
    inbox = InboxService(db, svc, now=lambda: clock["now"])

    async def none(lead):
        return None
    inbox.project_of = none
    return svc, db, inbox, clock


def bot_texts(db):
    return [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("wa_id") == BUYER]


async def lead_of(db):
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})
    return await db.get_collection("contacts").find_one({"_id": conv["lead_id"]}), conv


async def book_call(svc):
    await say(svc, OPENER)
    r = await say(svc, "Contact after 4 p.m")
    assert "today between 4 and 6 pm" in r["reply"]


async def test_a_booked_call_reminds_the_person_ten_minutes_before_and_the_lead_is_due_at_its_start():
    svc, db, inbox, _ = await setup()
    await book_call(svc)
    told = Told()
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 15), notify=told)   # 3:45 pm IST: too early
    assert r["reminded"] == 0 and told.rows == []
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 21), notify=told)   # 3:51 pm IST
    assert r["reminded"] == 1 and told.kinds() == [(OWNER, "callback_due")]
    assert "they asked us to call today between 4 and 6 pm" in told.rows[0][2]
    lead, _ = await lead_of(db)
    assert lead["follow_up_due_at"] == datetime(2026, 10, 1, 10, 30)
    await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 26), notify=told)
    assert len(told.rows) == 1   # once


async def test_a_call_nobody_made_gets_the_buyer_an_apology_and_no_new_time_is_asked():
    svc, db, inbox, clock = await setup()
    await book_call(svc)
    told = Told()
    late = datetime(2026, 10, 1, 13, 1)    # 6:31 pm IST: the window ended at 6
    r = await appointments.run(db, inbox, OWNER, late, notify=told)
    assert r["missed"] == 1
    assert (OWNER, "callback_missed") in told.kinds() and "the buyer got a WhatsApp about it" in told.rows[-1][2]
    sorry = bot_texts(db)[-1]
    assert sorry["text"] == "Sorry, we couldn't call you today between 4 and 6 pm. Our consultant team will call you back."
    assert not sorry.get("buttons")
    lead, conv = await lead_of(db)
    assert conv["callback"]["stage"] == "promised" and lead["follow_up_due_at"] <= late
    assert await appointments.run(db, inbox, OWNER, late + timedelta(minutes=10), notify=told) == {
        "reminded": 0, "missed": 0, "visits": 0, "feedback": 0, "promised": 0, "late": 0, "delivered": 0}


async def test_a_call_that_connected_closes_the_booking_and_a_call_that_did_not_says_we_tried():
    svc, db, inbox, _ = await setup()
    await book_call(svc)
    lead, _ = await lead_of(db)
    contacts = db.get_collection("contacts")
    await contacts.update_one({"_id": lead["_id"]}, {"$set": {"calls": [{"ts": datetime(2026, 10, 1, 11, 0), "outcome": "answered"}]}})
    told = Told()
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 13, 1), notify=told)
    assert r["missed"] == 0 and (OWNER, "callback_missed") not in told.kinds()
    assert not any("Sorry" in m["text"] for m in bot_texts(db))

    svc, db, inbox, _ = await setup()
    await book_call(svc)
    lead, _ = await lead_of(db)
    await db.get_collection("contacts").update_one({"_id": lead["_id"]}, {"$set": {"calls": [{"ts": datetime(2026, 10, 1, 11, 0), "outcome": "no_answer"}]}})
    await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 13, 1), notify=Told())
    assert bot_texts(db)[-1]["text"].startswith("We tried calling you today between 4 and 6 pm but couldn't get through.")


async def test_a_missed_call_outside_the_24_hours_goes_as_the_template_and_its_button_books_a_new_time():
    svc, db, inbox, clock = await setup()
    await book_call(svc)
    lead, _ = await lead_of(db)
    told = Told()
    when = datetime(2026, 10, 2, 10, 5)   # the next afternoon, 24 hours after their last message
    await db.get_collection("contacts").update_one({"_id": lead["_id"]}, {"$set": {"callback_at": datetime(2026, 10, 2, 8, 30),
                                                                                  "callback_end": datetime(2026, 10, 2, 9, 30)}})
    await appointments.run(db, inbox, OWNER, when, notify=told)
    assert "the buyer got a WhatsApp about it" in told.rows[-1][2]
    out = bot_texts(db)[-1]
    assert out["type"] == "template" and out["template"] == "callback_missed_v1"
    assert out["text"].startswith("Hi Priya, this is Avasetu. We could not reach you at the time you asked us to call "
                                  "(today at 2 pm) about Euphoric Blossom, Wagholi.")
    clock["now"] = when + timedelta(minutes=10)
    r = await say(svc, "Call me tomorrow", mtype="button", extra={"button": {"text": "Call me tomorrow", "payload": "Call me tomorrow"}})
    assert r["reply"].startswith("Noted: tomorrow")
    lead, _ = await lead_of(db)
    assert lead["callback_at"] > when


async def test_a_buyer_who_said_stop_gets_no_reminder():
    svc, db, inbox, _ = await setup()
    await book_call(svc)
    await db.get_collection("whatsapp_conversations").update_one({"_id": f"{PID}:{BUYER}"}, {"$set": {"opted_out": True}})
    before = len(bot_texts(db))
    told = Told()
    await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 13, 1), notify=told)
    assert len(bot_texts(db)) == before and "so please call them" in told.rows[-1][2]


async def booked_before(db):
    """A visit with a slot, tomorrow 11 am to noon. The bot books none since 1 Jan 2027: these are the ones booked before, whose
    reminder and "how was it?" still go."""
    lead, _ = await lead_of(db)
    await db.get_collection("contacts").update_one({"_id": lead["_id"]}, {"$set": {"visit_request": {
        **lead["visit_request"], "start": datetime(2026, 10, 2, 5, 30), "end": datetime(2026, 10, 2, 6, 30)}}})


async def test_a_visit_tomorrow_reminds_the_buyer_that_morning_with_the_pin_and_asks_how_it_went_after():
    svc, db, inbox, clock = await setup()
    await say(svc, OPENER)
    await say(svc, "can I visit tomorrow 11 am")
    await booked_before(db)
    told = Told()
    assert (await appointments.run(db, inbox, OWNER, datetime(2026, 10, 2, 2, 0), notify=told))["visits"] == 0   # 7:30 am IST
    morning = datetime(2026, 10, 2, 3, 30)   # 9 am IST
    r = await appointments.run(db, inbox, OWNER, morning, notify=told)
    assert r["visits"] == 1 and told.kinds() == [(OWNER, "visit_today")]
    assert "they were reminded on WhatsApp with the location" in told.rows[0][2]
    out = bot_texts(db)
    assert out[-2]["type"] == "location"
    assert out[-1]["text"].startswith("Reminder: your visit to Euphoric Blossom is today at 11 am. The location is above.")
    assert out[-1]["buttons"] == ["Confirmed", "Change time"]
    clock["now"] = morning + timedelta(minutes=3)
    r = await say(svc, "Confirmed")
    assert r["reply"] == "Great, see you then."
    after = datetime(2026, 10, 2, 8, 31)     # 2:01 pm IST: the visit ended at noon
    r = await appointments.run(db, inbox, OWNER, after, notify=told)
    assert r["feedback"] == 1
    ask = bot_texts(db)[-1]
    assert ask["text"].startswith("How was your visit to Euphoric Blossom?") and ask["buttons"] == ["Liked it", "Not for me", "Couldn't go"]
    clock["now"] = after + timedelta(minutes=5)
    r = await say(svc, "Liked it")
    assert r["reply"].startswith("Glad you liked it. Our consultant will reach you shortly about the price")
    lead, conv = await lead_of(db)
    # a call is owed, with no slot: the buyer is told no time, so no "we couldn't call you at ..." can follow
    assert conv["data"]["visit_feedback"] == "liked" and lead["callback"] and not lead.get("callback_at")
    assert conv["callback"]["stage"] == "promised"


async def test_change_time_on_the_reminder_and_couldnt_go_after_it_offer_new_days():
    svc, db, inbox, clock = await setup()
    await say(svc, OPENER)
    await say(svc, "can I visit tomorrow 11 am")
    await booked_before(db)
    morning = datetime(2026, 10, 2, 3, 30)
    await appointments.run(db, inbox, OWNER, morning, notify=Told())
    clock["now"] = morning + timedelta(minutes=2)
    r = await say(svc, "Change time")
    assert r["reply"] == "No problem. Which day suits you instead?" and r["buttons"][-1] == "Another day"
    r = await say(svc, r["buttons"][0])
    assert "Noted. Our consultant will reach you shortly." in r["reply"]


async def test_a_promised_price_sheet_reminds_the_person_before_its_time_and_tells_the_owner_when_late():
    svc, db, inbox, _ = await setup(project(prices=None))
    r = await say(svc, OPENER)
    assert "price sheet here shortly" in r["reply"]
    told = Told()
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 11, 31), notify=told)    # 5:01 pm IST
    assert r["promised"] == 1 and told.kinds() == [(OWNER, "promise_due")] and "price sheet" in told.rows[0][2].lower()
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 12, 31), notify=told)   # 6:01 pm IST
    assert r["late"] == 1 and told.kinds()[-1] == (OWNER, "promise_late")


async def test_a_booking_first_seen_long_after_its_time_is_only_marked():
    svc, db, inbox, _ = await setup()
    await book_call(svc)
    told = Told()
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 23, 0), notify=told)
    assert told.rows == [] and r["missed"] == 0
    assert not any("Sorry" in m["text"] for m in bot_texts(db))


async def test_a_promised_price_sheet_goes_to_the_buyer_by_itself_once_the_page_has_prices():
    svc, db, inbox, _ = await setup(project(prices=None))
    await say(svc, OPENER)
    told = Told()
    assert (await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 30), notify=told))["delivered"] == 0
    full = project()
    await Store(db).projects.update_one({"_id": full["_id"]}, {"$set": {"prices": full["prices"]}})
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 40), notify=told)
    assert r["delivered"] == 1 and told.rows == []
    last = bot_texts(db)[-1]["text"]
    assert last.startswith("Here is what we promised you:") and "• 1 BHK ₹" in last
    _, conv = await lead_of(db)
    assert conv["promise"] is None and conv["promise_kept"]["kept_at"] == datetime(2026, 10, 1, 10, 40)
    assert (await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 12, 31), notify=told))["late"] == 0


async def test_one_sizes_price_owed_is_never_delivered_as_a_bare_page_link():
    svc, db, inbox, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "4 BHK")   # the page prices 1 and 2 BHK only: that price is a person's to send
    said = len(bot_texts(db))
    r = await appointments.run(db, inbox, OWNER, datetime(2026, 10, 1, 10, 30), notify=Told())
    assert r["delivered"] == 0 and len(bot_texts(db)) == said
    _, conv = await lead_of(db)
    assert conv["promise"]["what"] == "Send the 4 BHK price of Euphoric Blossom"


async def test_a_visit_day_alone_is_noted_with_no_hour_asked():
    svc, db, inbox, clock = await setup()
    await say(svc, OPENER)
    await say(svc, "site visit")
    r = await say(svc, "Saturday")
    assert r["reply"].startswith("Noted. Our consultant will reach you shortly.")
    lead, _ = await lead_of(db)
    assert lead["visit_request"]["when"] == "Saturday (Sat 3 Oct)" and lead["visit_request"]["start"] is None
