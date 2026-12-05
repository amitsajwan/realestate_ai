"""WhatsApp replays from the 5 Dec 2026 chat review (anonymised). Each test is one way a real chat went wrong."""
import pytest

from app.modules.whatsapp.brain import NOT_IN_POST, PERSON_WILL_ANSWER

from .replay import GUIDE_PLANS, conv_of, make, say

pytestmark = pytest.mark.asyncio


# ---- 1.2 the wrong fallback -----------------------------------------------------------------------------------------------------
async def test_a_question_a_loosely_matched_guide_cannot_answer_gets_a_person_and_no_guide_link():
    """'Maitri Meadows floor plan' shared two words with a guide, and got "Our post does not cover that" with the guide's link."""
    svc, db, _, _ = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    r = await say(svc, "Maitri Meadows floor plan please")
    assert NOT_IN_POST["en"] not in r["reply"]
    assert PERSON_WILL_ANSWER["en"] in r["reply"]
    assert "guides/upper-kharadi" not in r["reply"]
    conv = await conv_of(db)
    assert conv["needs_human"] is True and "tasks" not in conv
    lead = db.get_collection("contacts").docs[0]
    assert lead["follow_up_due_at"] == svc.now() and "Maitri Meadows floor plan" in lead["notes"][-1]["text"]


async def test_every_later_question_we_cannot_answer_tells_the_agent_again():
    svc, db, _, clock = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    await say(svc, "Maitri Meadows floor plan please")
    await say(svc, "And the floor plan of the corner flat, with balcony?")
    kinds = [n["kind"] for n in db.get_collection("notifications").docs]
    assert kinds.count("whatsapp_needs_you") == 2


# ---- 1.3 VISIT ---------------------------------------------------------------------------------------------------------------------
PAGE_MSG = "Hi, please send today's price sheet and floor plans for Forisaqua (page forisaqua-kamshet)"


async def test_visit_after_a_project_page_asks_the_day_and_time_then_books_it_for_the_team():
    """The bot said "reply VISIT to book a site visit"; "Visit" then started the buy-or-rent questions."""
    svc, db, _, _ = make()
    await say(svc, PAGE_MSG)
    r = await say(svc, "Visit")
    assert "Which day and time" in r["reply"] and "Forisaqua" in r["reply"]
    assert "buy or rent" not in r["reply"].lower() and "buy or to rent" not in r["reply"].lower()
    r = await say(svc, "Sunday 11 am")
    assert "Sunday 11 am" in r["reply"] and "call you" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert lead["visit_request"]["when"] == "Sunday 11 am" and lead["visit_request"]["project"] == "Forisaqua"
    assert lead["follow_up_due_at"] == svc.now()
    alerts = [n for n in db.get_collection("notifications").docs if n["kind"] == "whatsapp_visit"]
    assert len(alerts) == 1 and "Forisaqua" in alerts[0]["summary"] and "Sunday 11 am" in alerts[0]["summary"]
    conv = await conv_of(db)
    assert conv["data"]["visit_wanted"] is True and conv["visit"]["stage"] == "booked"


async def test_a_visit_question_with_its_time_is_booked_at_once_and_gets_no_guide():
    """'Visit timing tomorrow morning' got "Our post does not cover that" and the Upper Kharadi guide's link."""
    svc, db, _, _ = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    r = await say(svc, "Visit timing tomorrow morning")
    assert "tomorrow morning" in r["reply"] and "call you" in r["reply"]
    assert "guides/" not in r["reply"] and "does not cover" not in r["reply"]
    assert db.get_collection("contacts").docs[0]["visit_request"]["when"] == "tomorrow morning"


async def test_an_answer_without_a_day_is_asked_once_more_then_left_to_the_team():
    svc, db, _, _ = make()
    await say(svc, "I want a site visit")
    r = await say(svc, "ok")
    assert "Please write the day and time" in r["reply"]
    r = await say(svc, "sure")
    assert "fix a day and time" in r["reply"]
    assert db.get_collection("contacts").docs[0]["visit_request"]["when"] is None


async def test_no_to_the_visit_question_drops_it_and_a_question_is_answered_instead():
    svc, db, _, _ = make()
    await say(svc, "visit")
    r = await say(svc, "not now")
    assert "VISIT any time" in r["reply"]
    assert "visit_request" not in db.get_collection("contacts").docs[0]
