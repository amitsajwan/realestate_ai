"""The project conversation on WhatsApp (whatsapp/sales.py, callback_flow.py, visit_flow.py; docs/plan/buyer-asks.md), replaying the
7-14 Dec 2026 chats, anonymised: the opener got a menu, size and budget were never asked, "Contact after 4 p.m" went to nobody, and
"Address" got only the area. The clock is Thursday 1 Oct 2026, 3:30 pm in Pune (helpers.NOW, held as UTC)."""
import json
from datetime import datetime

import pytest

from app.modules.newsroom.store import Store

from .helpers import BUYER, NOW, PID, GraphRecorder, cfg, make, say

pytestmark = pytest.mark.asyncio

OPENER = "Hi, I am looking at Euphoric Blossom (page euphoric-blossom-wagholi, src google, v 1a2b3c4d5e6f)"


def project(**kw):
    src = [{"site": "a.test", "quote": "price"}]
    return {"_id": "P52100000002", "regno": "P52100000002", "name": "EUPHORIC BLOSSOM", "promoter": "Euphoric", "locality": "wagholi",
            "page_slug": "euphoric-blossom-wagholi", "completion_now": "2030-08-30", "units_total": 200, "units_booked": 60,
            "prices": {"at": NOW, "rows": [{"bhk": "1 BHK", "from_inr": 2_400_000, "to_inr": 3_000_000, "sources": src},
                                           {"bhk": "2 BHK", "from_inr": 3_800_000, "to_inr": 4_400_000, "sources": src}]},
            "profile": {"at": NOW, "highlights": [], "photos": [],
                        "plans": [{"path": "profiles/eb/plan-2bhk.jpg", "source": "builder", "alt": "2 BHK plan"}]},
            "map_pin": {"status": "auto", "lat": 18.5793, "lon": 73.9855, "place_id": "g1", "name": "Euphoric Blossom"}, **kw}


async def setup(doc=None, **kw):
    svc, db, rec, clock = make(**kw)
    await Store(db).projects.insert_one(doc or project())
    return svc, db, rec, clock


def out(db, kind):
    return [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("type") == kind]


async def conv_of(db):
    return await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})


async def test_the_opener_gets_the_whole_project_then_one_question_with_its_sizes_as_buttons():
    svc, db, _, _ = await setup()
    r = await say(svc, OPENER)
    reply = r["reply"]
    assert reply.startswith("Euphoric Blossom, Wagholi")
    assert "• 1 BHK ₹" in reply and "• 2 BHK ₹" in reply and "Prices all-inclusive" in reply
    assert "Possession date filed with MahaRERA: Aug 2030." in reply
    assert "Our project sheet with the floor plans is above." in reply and "The location pin is above" in reply
    assert "/pune/wagholi/euphoric-blossom-wagholi" in reply
    assert reply.index("Which size are you looking at, and roughly what budget?") > reply.index("Possession")
    assert "What would you like to know" not in reply and "shortly" not in reply
    assert r["buttons"] == ["1 BHK", "2 BHK"]
    assert [m["link"].rsplit("/", 1)[-1] for m in out(db, "document")] == ["euphoric-blossom-wagholi.pdf"]
    assert out(db, "location")[0]["location"] == {"lat": 18.5793, "lon": 73.9855}
    conv = await conv_of(db)
    assert conv["sales"]["stage"] == "need" and not conv["data"]["needs_human"]   # nothing owed: no person needed yet


async def test_size_and_budget_in_one_reply_get_the_fit_and_the_visit_offered_on_the_weekend():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    r = await say(svc, "2 BHK, 80 L")
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"] and "within your budget of ₹80 Lakh" in r["reply"]
    assert "Would you like to see Euphoric Blossom in person?" in r["reply"]
    assert r["buttons"] == ["Sat 11 am", "Sun 11 am", "Another day"]
    data = (await conv_of(db))["data"]
    assert data["bhk"] == 2 and data["budget_max"] == 8_000_000


async def test_a_size_alone_gets_its_price_and_one_budget_question_then_an_honest_above_budget():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    r = await say(svc, "2 bhk")
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"] and r["reply"].endswith("And roughly what budget are you working with?")
    r = await say(svc, "20")   # a bare number after the budget question is lakh
    assert "A 2 BHK at Euphoric Blossom starts at ₹" in r["reply"] and "above your budget of ₹20 Lakh" in r["reply"]
    assert "Would you like to see Euphoric Blossom in person?" in r["reply"]


async def test_a_tapped_visit_day_is_booked_at_that_time_with_the_map_pin():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "Upto 45 lakh 2 bhk")
    r = await say(svc, "Sat 11 am", mtype="interactive", extra={"interactive": {"type": "button_reply", "button_reply": {"id": "b0", "title": "Sat 11 am"}}})
    assert "Noted: a site visit to Euphoric Blossom, Sat 3 Oct at 11 am." in r["reply"] and "The location pin is above" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert lead["visit_request"]["start"] == datetime(2026, 10, 3, 5, 30) and lead["visit_request"]["project"] == "Euphoric Blossom"
    assert len(out(db, "location")) == 2   # with the card, and again with the booking


async def test_a_question_after_the_offered_visit_is_answered_and_the_visit_is_not_pressed():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "2 BHK 80 lakh")
    r = await say(svc, "Is parking included?")
    assert "Please write the day and time" not in r["reply"]
    assert (await conv_of(db))["visit"]["stage"] == "waiting"


async def test_contact_after_4_pm_is_a_call_back_booked_today_between_4_and_6():
    """14 Dec: "Contact after 4 p.m" got "I'll get a person from our team to answer this here." """
    svc, db, _, _ = await setup()
    r = await say(svc, "Contact after 4 p.m")
    assert r["reply"].startswith("Noted: today between 4 and 6 pm. Our consultant team will call you back on this number.")
    lead = db.get_collection("contacts").docs[0]
    assert lead["callback_at"] == datetime(2026, 10, 1, 10, 30) and lead["follow_up_due_at"] == datetime(2026, 10, 1, 10, 30)
    assert [n for n in db.get_collection("notifications").docs if n["kind"] == "whatsapp_callback"]


async def test_call_me_is_promised_with_no_times_to_pick_and_the_team_is_told_now():
    svc, db, _, _ = await setup()
    r = await say(svc, "Please call me")
    assert r["reply"].startswith("Our consultant team will call you back on this number. If you have any preferences, just write them here.") and not r.get("buttons")
    lead = db.get_collection("contacts").docs[0]
    assert lead["callback"] and not lead.get("callback_at") and lead["follow_up_due_at"] <= datetime(2026, 10, 1, 23, 59)
    [told] = [n for n in db.get_collection("notifications").docs if n["kind"] == "whatsapp_callback"]
    assert "asked for a call back" in str(told)
    r = await say(svc, "after 6 pm")   # their own preference, never asked for
    assert r["reply"].startswith("Noted: today between 6 and 7:30 pm.")
    assert db.get_collection("contacts").docs[0]["callback_at"] == datetime(2026, 10, 1, 12, 30)


async def test_a_call_asked_for_at_night_is_moved_to_our_next_morning_and_says_so():
    svc, db, _, _ = await setup()
    r = await say(svc, "call me at 10 pm")
    assert "We call between 10 am and 7:30 pm. Our consultant team will call you back on this number." in r["reply"]


async def test_address_gets_the_map_pin_not_only_the_area():
    """14 Dec: "Address" was told "Vishwanath Apartment C WING is situated in Bavdhan, Pune."."""
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    r = await say(svc, "Address")
    assert r["reply"].startswith("Euphoric Blossom is in Wagholi, Pune.") and "The location pin is above" in r["reply"]
    assert len(out(db, "location")) == 2


async def test_with_no_checked_position_the_location_is_owed_with_a_time():
    doc = project()
    doc.pop("map_pin")
    svc, db, _, _ = await setup(doc)
    await say(svc, OPENER)
    r = await say(svc, "location?")
    assert "our consultant will share the location here shortly" in r["reply"] and not out(db, "location")


async def test_the_card_and_its_buttons_go_to_whatsapp_as_reply_buttons_and_a_map_pin():
    rec = GraphRecorder()
    svc, db, _, _ = await setup(c=cfg(dry_run=False), recorder=rec)
    await say(svc, OPENER)
    posted = [json.loads(r.content) for r in rec.requests if r.method == "POST" and json.loads(r.content).get("type")]
    kinds = [p["type"] for p in posted]
    assert kinds == ["document", "location", "interactive"]
    buttons = posted[-1]["interactive"]["action"]["buttons"]
    assert [b["reply"]["title"] for b in buttons] == ["1 BHK", "2 BHK"]
    assert posted[1]["location"]["latitude"] == 18.5793


# ---- 15 Dec 2026 (a ChatGPT buyer at My Home Upper Kharadi, passed to House Deal), anonymised -----------------------------------
# "I want to talk with broker" after the visit offer got "I'll get a person from our team to answer this here.", and "Yes please"
# and "Alright" after it got the same line twice more, each a new hand-off with a note on the lead.

def handoffs(db):
    return [n for lead in db.get_collection("contacts").docs for n in lead.get("notes") or [] if "could not answer" in n["text"]]


async def test_talk_with_broker_is_a_call_back_not_a_question_handed_on():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "2 BHK 80 lakh")   # the fit, then the visit offered
    r = await say(svc, "I want to talk with broker")
    assert "Our consultant team will call you back on this number. If you have any preferences, just write them here." in r["reply"] and not r.get("buttons")
    assert "get a person" not in r["reply"]


async def test_a_bare_yes_to_the_call_back_gets_no_reply():
    svc, db, _, _ = await setup()
    await say(svc, "Please call me")
    r = await say(svc, "Yes please")
    assert not r["reply"]
    assert not handoffs(db)


async def test_yes_please_to_the_visit_offer_asks_its_day_with_the_day_buttons():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "2 BHK 80 lakh")
    r = await say(svc, "Yes please")
    assert "Which day and time suit you?" in r["reply"] and r["buttons"] == ["Sat 11 am", "Sun 11 am", "Another day"]
    r = await say(svc, "Alright")
    assert not r["reply"]
    r = await say(svc, "Sun 11 am")
    assert "Noted: a site visit to Euphoric Blossom, Sun 4 Oct at 11 am." in r["reply"]
    assert not handoffs(db)


async def test_the_next_projects_card_asks_only_the_size_when_the_budget_is_known():
    svc, db, _, _ = await setup()
    await Store(db).projects.insert_one(project(_id="P52100000003", regno="P52100000003", name="OTHER HOMES", page_slug="other-homes-wagholi",
                                                map_pin=None))
    await say(svc, OPENER)
    await say(svc, "1.1 cr")
    r = await say(svc, "Hi, I am looking at Other Homes (page other-homes-wagholi, src direct, v 5d55828b3e08)")
    assert "Which size are you looking at? Your budget of ₹1.1 Cr is noted." in r["reply"]
    assert "roughly what budget" not in r["reply"]


async def test_the_next_projects_card_asks_nothing_when_the_size_and_budget_are_known():
    # owner, 29 Dec 2026: a detail already given is not asked again, on the next project too
    svc, db, _, _ = await setup()
    await Store(db).projects.insert_one(project(_id="P52100000003", regno="P52100000003", name="OTHER HOMES", page_slug="other-homes-wagholi",
                                                map_pin=None))
    await say(svc, OPENER)
    await say(svc, "2 BHK, 1.1 cr")
    r = await say(svc, "Hi, I am looking at Other Homes (page other-homes-wagholi, src direct, v 5d55828b3e08)")
    assert "Which size" not in r["reply"] and "what budget" not in r["reply"]
    assert "A 2 BHK at Other Homes is ₹" in r["reply"] and "within your budget of ₹1.1 Cr" in r["reply"]


async def test_a_project_of_shops_and_offices_is_never_asked_for_a_bhk():
    shops = project(project_type="Commercial", building_totals={"units_residential": 0, "units_other": 17}, prices=None)
    svc, db, _, _ = await setup(shops)
    r = await say(svc, OPENER)
    assert r["buttons"] == ["Shop", "Office"] and "BHK" not in r["reply"]
    r = await say(svc, "Office")
    assert "BHK" not in r["reply"] and "budget" in r["reply"]
    assert (await conv_of(db))["data"]["unit_kind"] == "office"


# ---- only what is missing is asked (owner, 29 Dec 2026) ------------------------------------------------------------------------
async def website_lead(db, **requirement):
    await db.get_collection("contacts").insert_one({
        "_id": "lead1", "agent_id": "OWNER", "name": "Priya", "phone": "+" + BUYER, "anon_ids": [], "last_activity_at": NOW,
        "requirement": {"localities": [], **requirement}})


async def test_the_size_and_budget_given_on_the_website_are_not_asked_again_on_the_project_card():
    svc, db, _, _ = await setup()
    await website_lead(db, bhk=2, budget_min_inr=None, budget_max_inr=8_000_000)
    r = await say(svc, OPENER)
    assert "Which size" not in r["reply"] and "what budget" not in r["reply"]
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"] and "within your budget of ₹80 Lakh" in r["reply"]
    assert r["buttons"] == ["Sat 11 am", "Sun 11 am", "Another day"]


async def test_a_size_given_on_the_website_leaves_only_the_budget_to_ask():
    svc, db, _, _ = await setup()
    await website_lead(db, bhk=2)
    r = await say(svc, OPENER)
    assert "Which size" not in r["reply"]
    # the first reply also carries the buyer notice after the question
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"] and "And roughly what budget are you working with?" in r["reply"]
    r = await say(svc, "80 L")
    assert "within your budget of ₹80 Lakh" in r["reply"]


async def test_the_area_of_the_project_page_wins_over_the_one_on_the_website_lead():
    svc, db, _, _ = await setup()
    await website_lead(db, localities=["Ravet"])
    await say(svc, OPENER)
    assert (await conv_of(db))["data"]["locality"] == "Wagholi"


async def test_a_shortlist_sent_from_an_area_list_is_not_asked_which_area():
    svc, db, _, _ = make()
    r = await say(svc, "Hi Avasetu, please send me this shortlist: 2 BHK in Deccan, Pune (budget up to ₹2 Cr all inclusive). "
                       "EKA Sattva. https://avasetu.in/pune/deccan/2-bhk?budget=2cr (src chatgpt, v 1a2b3c4d5e6f)")
    data = (await conv_of(db))["data"]
    assert (data["locality"], data["bhk"], data["budget_max"]) == ("Deccan", 2, 20_000_000)
    assert "Which area" not in r["reply"]


async def test_after_another_day_an_answer_with_no_day_books_the_visit_and_is_not_asked_again():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "2 BHK, 80 L")
    r = await say(svc, "Another day")
    assert "Please write the day and time" in r["reply"]
    r = await say(svc, "In next month")
    assert "Please write" not in r["reply"] and "to fix a day and time" in r["reply"]


# ---- the GT Pride chat of 29 Dec 2026: a page with one price for all its homes -------------------------------------------------
def one_price():
    src = [{"site": "a.test", "quote": "price, all inclusive"}]   # else the page adds GST and stamp duty to it
    return project(prices={"at": NOW, "rows": [{"bhk": "All homes", "from_inr": 5_966_000, "to_inr": 8_766_000, "sources": src}]})


async def test_replay_an_unpriced_size_is_said_once_the_start_is_held_against_the_budget_and_next_month_is_taken():
    svc, db, _, _ = await setup(one_price())
    await say(svc, OPENER)
    # with a size and a budget the bot would hand over (takeover.py); this replay is the bot's words, so it was turned back on
    await db.get_collection("contacts").update_one({"_id": db.get_collection("contacts").docs[0]["_id"]}, {"$set": {"bot_on_at": NOW}})
    r = await say(svc, "I want 2bhk")
    assert "does not have the 2 BHK price" in r["reply"]
    r = await say(svc, "Maximum 60 lakhs")
    assert "does not have the 2 BHK price" not in r["reply"]   # not the same line again
    assert "start at ₹59.66 Lakh, within your budget of ₹60 Lakh." in r["reply"]
    assert "We don't have the 2 BHK price yet" in r["reply"]
    assert "in person" not in r["reply"] and not r.get("buttons")   # no visit pushed before the price
    r = await say(svc, "I want to visit")
    assert "Which day and time suit you?" in r["reply"]
    r = await say(svc, "Another day")
    r = await say(svc, "In next month")
    assert "Please write" not in r["reply"] and "to fix a day and time" in r["reply"]
    conv = await conv_of(db)
    assert 'they said "In next month"' in conv["data"]["questions"][-1]


async def test_a_size_and_budget_in_one_message_on_an_unpriced_size_says_the_start_without_a_second_promise_line():
    svc, db, _, _ = await setup(one_price())
    await say(svc, OPENER)
    r = await say(svc, "2 BHK, 50 L")
    assert "does not have the 2 BHK price" in r["reply"] and "start at ₹59.66 Lakh, above your budget of ₹50 Lakh." in r["reply"]
    assert "We don't have the 2 BHK price yet" not in r["reply"] and "in person" not in r["reply"]


@pytest.mark.parametrize("answer", ["next month", "after 2 months", "after 15 days", "agle mahine"])
async def test_a_vague_answer_to_the_visit_offer_is_noted_for_a_person_not_booked_at_a_made_up_hour(answer):
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await say(svc, "2 BHK, 80 L")   # the price is known: the visit is offered
    r = await say(svc, answer)
    assert "to fix a day and time" in r["reply"]
    lead = db.get_collection("contacts").docs[0]
    assert not lead["visit_request"].get("start")
