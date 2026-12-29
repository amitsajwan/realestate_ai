"""WhatsApp replays from the 5 Dec 2026 chat review (anonymised). Each test is one way a real chat went wrong."""
from datetime import datetime

import pytest

from app.modules.tracking.due import call_by
from app.modules.whatsapp.brain import NOT_IN_POST, PERSON_WILL_ANSWER

from .replay import GUIDE_PLANS, PAGE_MSG, conv_of, make, say, with_project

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
    assert lead["follow_up_due_at"] == call_by(svc.now()) and "Maitri Meadows floor plan" in lead["notes"][-1]["text"]


async def test_every_later_question_we_cannot_answer_is_a_new_follow_up_on_the_lead():
    """Each is a note on the lead and a new question on the chat, which inbox.waiting chases as a new wait."""
    svc, db, _, clock = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    await say(svc, "Maitri Meadows floor plan please")
    await say(svc, "And the floor plan of the corner flat, with balcony?")
    notes = db.get_collection("contacts").docs[0]["notes"]
    assert len(notes) == 2 and "corner flat" in notes[-1]["text"]
    assert (await conv_of(db))["data"]["questions"][-1].startswith("And the floor plan of the corner flat")


# ---- 1.3 VISIT ---------------------------------------------------------------------------------------------------------------------


async def test_visit_after_a_project_page_asks_the_day_and_time_then_books_it_for_the_team():
    """The bot said "reply VISIT to book a site visit"; "Visit" then started the buy-or-rent questions."""
    svc, db, _, _ = make()
    await say(svc, PAGE_MSG)
    r = await say(svc, "Visit")
    assert "Which day and time" in r["reply"] and "Forisaqua" in r["reply"]
    assert "buy or rent" not in r["reply"].lower() and "buy or to rent" not in r["reply"].lower()
    r = await say(svc, "Sunday 11 am")
    assert "Sun 4 Oct at 11 am" in r["reply"] and "call you" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert lead["visit_request"]["when"] == "Sun 4 Oct at 11 am" and lead["visit_request"]["project"] == "Forisaqua"
    assert lead["visit_request"]["start"] == datetime(2026, 10, 4, 5, 30)   # 11 am in Pune, as the clock holds it (UTC)
    assert lead["follow_up_due_at"] == call_by(svc.now())
    alerts = [n for n in db.get_collection("notifications").docs if n["kind"] == "whatsapp_visit"]
    assert len(alerts) == 1 and "Forisaqua" in alerts[0]["summary"] and "Sun 4 Oct at 11 am" in alerts[0]["summary"]
    conv = await conv_of(db)
    assert conv["data"]["visit_wanted"] is True and conv["visit"]["stage"] == "booked"


async def test_a_visit_question_with_its_time_is_booked_at_once_and_gets_no_guide():
    """'Visit timing tomorrow morning' got "Our post does not cover that" and the Upper Kharadi guide's link."""
    svc, db, _, _ = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    r = await say(svc, "Visit timing tomorrow morning")
    assert "tomorrow between 10:30 am and 12 pm" in r["reply"] and "call you" in r["reply"]
    assert "guides/" not in r["reply"] and "does not cover" not in r["reply"]
    assert db.get_collection("contacts").docs[0]["visit_request"]["when"] == "tomorrow between 10:30 am and 12 pm"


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


# ---- 1.5 area answers --------------------------------------------------------------------------------------------------------------
async def test_an_area_answer_is_read_as_a_pune_place_with_its_spelling_and_nonsense_is_asked_again():
    """"Kamshey Na Plots", "I Think This Is A Wrong Number Sorry" and "Haa" were saved word for word as the buyer's area."""
    svc, db, _, _ = make()
    await say(svc, "I want to buy a flat")
    r = await say(svc, "Haa")
    assert "could not find that place" in r["reply"] and "Which area" in r["reply"]
    assert (await conv_of(db))["data"]["locality"] is None
    await say(svc, "Kamshey Na Plots")
    assert (await conv_of(db))["data"]["locality"] == "Kamshet"
    assert db.get_collection("contacts").docs[0]["requirement"]["localities"] == ["Kamshet"]


async def test_an_area_answer_that_names_no_place_is_never_stored():
    svc, db, _, _ = make()
    await say(svc, "I want to buy a flat")
    await say(svc, "Hmm Ok")
    await say(svc, "fine")
    data = (await conv_of(db))["data"]
    assert data["locality"] is None
    assert not (db.get_collection("contacts").docs[0].get("requirement") or {}).get("localities")


# ---- 1.6 the page they came from ----------------------------------------------------------------------------------------------------
async def test_a_buyer_from_a_project_page_keeps_its_area_and_is_never_offered_east_pune():
    """A buyer from the Forisaqua (Kamshet) page was offered Kharadi / Upper Kharadi / Wagholi, then told we had nothing."""
    svc, db, _, _ = make()
    await with_project(db)
    await say(svc, PAGE_MSG)
    conv = await conv_of(db)
    assert conv["data"]["locality"] == "Kamshet" and conv["data"]["project"] == "Forisaqua"
    r = await say(svc, "I want to buy")
    assert "Which area" not in r["reply"] and "Wagholi" not in r["reply"]
    assert db.get_collection("contacts").docs[0]["requirement"]["localities"] == ["Kamshet"]


async def test_project_page_whatsapp_opener_gets_the_project_at_once_then_one_question_not_a_menu():
    """14 Dec review: the opener got "What would you like to know? Reply with prices, floor plans..." and 5 of 13 buyers left there."""
    svc, db, _, _ = make()
    await with_project(db)
    r = await say(svc, "Hi, I am looking at Forisaqua (page forisaqua-kamshet)")
    assert r["reply"].startswith("Forisaqua, Kamshet")
    assert "What would you like to know" not in r["reply"] and "Reply with prices" not in r["reply"]
    assert "Possession date filed with MahaRERA: Dec 2028." in r["reply"]
    # no prices on the page: owed by the team, and the buyer is given no deadline
    assert "Our consultant will send today's price sheet here shortly." in r["reply"] and " pm " not in r["reply"]
    assert "Which size are you looking at, and roughly what budget?" in r["reply"]
    assert r["buttons"] == ["1 BHK", "2 BHK", "3 BHK"]
    conv = await conv_of(db)
    assert conv["context"]["slug"] == "forisaqua-kamshet" and conv["sales"]["stage"] == "need"
    assert conv["promise"]["what"] == "Send the price sheet of Forisaqua"


async def test_asking_again_for_what_the_card_already_owes_is_one_follow_up_not_two():
    svc, db, _, _ = make()
    await with_project(db)
    await say(svc, "Hi, I am looking at Forisaqua (page forisaqua-kamshet)")
    r = await say(svc, "Price sheet please")
    assert "price sheet here shortly" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert len(lead["notes"]) == 1 and "price sheet" in lead["notes"][0]["text"]


async def test_the_area_question_offers_the_area_they_came_from_and_its_neighbours():
    from app.modules.chat import engine
    d = engine.new_data()
    d["area_hint"] = "Kamshet"
    _, quick = engine._prompt(d, "locality")
    assert quick[0] == "Kamshet" and "Lonavala and Khandala" in quick and "Wagholi" not in quick and quick[-1] == "Somewhere else"


# ---- 1.7 our number ------------------------------------------------------------------------------------------------------------------
async def test_contact_number_asks_for_ours_and_gets_it_with_a_call_from_the_team(monkeypatch):
    """"Contact number?" got "We've got your number"."""
    monkeypatch.setenv("WHATSAPP_PUBLIC_NUMBER", "9834256406")
    svc, db, _, _ = make()
    await say(svc, "I want a 2 BHK in Kharadi")
    r = await say(svc, "Contact number?")
    assert "+91 98342 56406" in r["reply"] and "got your number" not in r["reply"].lower()
    lead = db.get_collection("contacts").docs[0]
    assert lead["follow_up_due_at"] == call_by(svc.now()) and "contact number" in lead["notes"][-1]["text"]


async def test_without_a_public_number_the_chat_itself_is_our_number(monkeypatch):
    monkeypatch.delenv("WHATSAPP_PUBLIC_NUMBER", raising=False)
    svc, _, _, _ = make()
    r = await say(svc, "Aapka number?")
    assert "WhatsApp" in r["reply"] and "number" in r["reply"]


# ---- 1.8 wrong number, not interested -----------------------------------------------------------------------------------------------
async def test_a_wrong_number_gets_an_apology_silence_and_no_lead():
    svc, db, _, _ = make()
    r = await say(svc, "I Think This Is A Wrong Number Sorry")
    assert r["reply"].startswith("Sorry for the trouble") and r["status"] == "not_a_lead"
    assert not db.get_collection("contacts").docs
    r = await say(svc, "ok")
    assert r["reply"] is None
    conv = await conv_of(db)
    assert conv["opted_out"] is True and conv["not_a_lead"]["reason"] == "wrong_number"


async def test_not_interested_marks_the_existing_lead_not_a_lead_and_stops_messages():
    svc, db, _, _ = make()
    await say(svc, "2 BHK in Wagholi")
    r = await say(svc, "Not interested")
    assert "will not message you again" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert lead["not_a_lead"]["reason"] == "not_interested" and lead["whatsapp"]["opted_out"] is True


async def test_not_interested_in_one_area_is_a_requirement_not_an_ending():
    svc, db, _, _ = make()
    r = await say(svc, "not interested in wagholi, kharadi 2 bhk")
    assert r["status"] == "answered" and not (await conv_of(db)).get("not_a_lead")


# ---- 1.9 budgets as typed -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("said,top", [("25 lak h", 2_500_000), ("30 lakhs", 3_000_000), ("28L", 2_800_000), ("35 lacs", 3_500_000),
                                      ("1 crore", 10_000_000), ("1.2 cr", 12_000_000), ("40", 4_000_000), ("Under 30 lakh", 3_000_000)])
async def test_a_budget_typed_the_way_buyers_type_it_is_read(said, top):
    svc, db, _, _ = make()
    await say(svc, "I want to buy a 2 BHK in Wagholi")
    r = await say(svc, said)
    data = (await conv_of(db))["data"]
    assert data["budget_max"] == top and data["tx"] == "buy"
    assert "What budget" not in r["reply"]


async def test_the_budget_question_offers_under_30_lakh_first():
    svc, _, _, _ = make()
    r = await say(svc, "I want to buy a 2 BHK in Wagholi")
    assert "Reply with: Under 30 lakh / 30-50 lakh" in r["reply"]


async def test_under_30_lakh_is_answered_with_the_projects_that_fit(monkeypatch):
    from datetime import datetime, timedelta
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.test")
    svc, db, _, _ = make()
    db.get_collection("agent_public_profiles").docs.append({"agent_id": "OWNER", "slug": "avasetu", "is_public": True})
    at = datetime.utcnow() - timedelta(days=2)   # the project cards read published prices against the clock
    cheap = {"_id": "P52100000011", "regno": "P52100000011", "name": "SUNRISE NEST", "promoter": "Sunrise Homes", "locality": "wagholi",
             "page_slug": "sunrise-nest-wagholi", "completion_now": "2028-06-30", "units_total": 200, "units_booked": 50,
             "prices": {"at": at, "rows": [{"bhk": "2 BHK", "from_inr": 2_600_000, "sources": [{"site": "a property site", "url": "https://x.test/a", "quote": "2 BHK 26 L"}]}]}}
    dear = {**cheap, "_id": "P52100000012", "regno": "P52100000012", "name": "GRAND HEIGHTS", "page_slug": "grand-heights-wagholi",
            "prices": {"at": at, "rows": [{"bhk": "2 BHK", "from_inr": 6_500_000, "sources": [{"site": "a property site", "url": "https://x.test/b", "quote": "2 BHK 65 L"}]}]}}
    for doc in (cheap, dear):
        await with_project(db, doc)
    await say(svc, "I want to buy a 2 BHK in Wagholi")
    r = await say(svc, "Under 30 lakh")
    assert "Sunrise Nest" in r["reply"] and "Grand Heights" not in r["reply"]


# ---- 1.10 greeting by name ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("profile,greeted", [("A", None), (".", None), ("A K", None), ("Priya Sharma", "Priya")])
async def test_a_whatsapp_profile_name_is_used_only_with_two_letters_or_more(profile, greeted):
    from app.modules.inbox.service import _first_name
    from app.modules.whatsapp import adapters
    assert adapters.new_chat_state("+919876543210", profile)["name"] == (None if greeted is None else "Priya Sharma")
    assert _first_name({"name": profile}) == (greeted or "Sir")


def test_a_comment_reply_thanks_by_name_only_with_two_letters_or_more():
    from app.modules.engage.brain import first_name
    assert first_name("A") == "" and first_name("Priya Sharma") == " Priya"
