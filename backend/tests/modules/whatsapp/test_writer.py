"""The AI writes the WhatsApp buyer's reply when the owner's switch is on (whatsapp/writer.py), and the code keeps what must be
true. Replays the 29 Dec 2026 chat: the same "no price" line twice, then "In next month" asked for a day again until they typed
Stop. The clock is Thursday 1 Oct 2026, 3:30 pm in Pune (helpers.NOW, held as UTC)."""
from datetime import datetime, timedelta

import pytest

from app.modules.whatsapp import adapters, writer, writer_replay

from .helpers import NOW, say
from .test_sales import OPENER, conv_of, out, setup

pytestmark = pytest.mark.asyncio

GOOD = {"supported": True, "answers": True, "why": ""}


class Writer:
    """The writer's calls take `drafts` in order (the last one stays); the reviewer answers `verdict`; other calls get nothing."""
    def __init__(self, *drafts, verdict=None):
        self.drafts, self.verdict = list(drafts), verdict or GOOD
        self.asked, self.systems = [], []

    async def json(self, system, user, temperature=0):
        if system.startswith("You check a reply"):
            return self.verdict
        if "assistant on WhatsApp, helping one home buyer" not in system:
            return None
        self.systems.append(system)
        self.asked.append(user)
        return self.drafts.pop(0) if len(self.drafts) > 1 else (self.drafts[0] if self.drafts else None)


def draft(reply, **kw):
    return {"reply": reply, "who": "buyer", **kw}


async def started(llm, on=True):
    """The buyer has the project's card (written by the rules, as always); then the switch."""
    svc, db, rec, clock = await setup(llm=llm)
    if on:
        await db.get_collection("admin_settings").insert_one({"_id": "controls", "whatsapp_ai_on": True})
    await say(svc, OPENER)
    return svc, db


def lead(db):
    return db.get_collection("contacts").docs[0]


async def test_switched_off_the_rules_answer_and_the_writer_is_not_asked():
    llm = Writer(draft("Sure."))
    svc, _ = await started(llm, on=False)
    r = await say(svc, "2 bhk")
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"] and llm.asked == []


async def test_the_projects_first_message_stays_the_card():
    llm = Writer(draft("Sure."))
    svc, _ = await started(llm)
    assert llm.asked == []


async def test_a_size_without_a_price_is_answered_once_and_the_team_gets_it():
    llm = Writer(draft("Our page shows no 3 BHK price for Euphoric Blossom. What budget do you have in mind?", bhk=3,
                       team="3 BHK price of Euphoric Blossom"),
                 draft("Understood, ₹60 Lakh. Our consultant will reach you shortly with the 3 BHK figure.", budget_max_inr=6_000_000,
                       team="3 BHK price of Euphoric Blossom"))
    svc, db = await started(llm)
    first = await say(svc, "I want 3 bhk")
    assert first["reply"].startswith("Our page shows no 3 BHK price")
    second = await say(svc, "Maximum 60 lakhs")
    assert second["reply"].startswith("Understood, ₹60 Lakh.") and "Would you like to see" not in second["reply"]
    data = (await conv_of(db))["data"]
    assert data["bhk"] == 3 and data["budget_max"] == 6_000_000
    assert len([t for t in lead(db).get("follow_ups") or [] if "3 BHK price" in str(t)]) <= 1
    assert data["questions"].count("3 BHK price of Euphoric Blossom") == 1
    # the writer was given the page's figures and the chat so far
    assert "2 BHK ₹" in llm.asked[-1] and "I want 3 bhk" in llm.asked[-1]


async def test_next_month_is_an_answer_the_visit_is_noted_and_no_day_is_asked_again():
    llm = Writer(draft("Sure, next month is fine. Our consultant will arrange the visit with you shortly.", visit="book",
                       when="next month"))
    svc, db = await started(llm)
    r = await say(svc, "In next month")
    assert r["reply"].startswith("Sure, next month is fine.") and "write the day and time" not in r["reply"]
    assert not r["buttons"]
    conv = await conv_of(db)
    assert conv["visit"]["stage"] == "booked" and conv["visit"]["when"] is None
    assert 'they said "next month"' in conv["data"]["questions"][-1]
    assert lead(db)["visit_request"]


async def test_a_day_and_time_is_booked_by_the_code_with_the_map_pin():
    llm = Writer(draft("Sure, Sun 4 Oct at 11 am. Our consultant will confirm the slot with you shortly.", visit="book",
                       when="Sunday 11 am"))
    svc, db = await started(llm)
    r = await say(svc, "Sunday 11 am")
    assert "Sun 4 Oct at 11 am" in r["reply"] and "The location pin is above" in r["reply"]
    assert lead(db)["visit_request"]["start"] == datetime(2026, 10, 4, 5, 30)
    assert "TIME THEY NAMED: Sun 4 Oct at 11 am" in llm.asked[-1]


async def test_an_offered_visit_gets_the_day_buttons():
    llm = Writer(draft("A 2 BHK fits your ₹80 Lakh. Would you like to see it in person?", visit="offer"))
    svc, _ = await started(llm)
    r = await say(svc, "2 BHK, 80 L")
    assert r["buttons"] == ["Sat 11 am", "Sun 11 am", "Another day"]


async def test_floor_plans_asked_for_are_sent_by_the_code():
    llm = Writer(draft("Sending the floor plans here.", send=["floor_plans"]))
    svc, db = await started(llm)
    r = await say(svc, "floor plans please")
    assert r["reply"].startswith("Sending the floor plans here.")
    assert [m["link"].rsplit("/", 1)[-1] for m in out(db, "image")] == ["plan-2bhk.jpg"]


async def test_a_deadline_is_written_again_without_one():
    llm = Writer(draft("Our consultant will send it by 12 pm tomorrow."), draft("Our consultant will send it shortly."))
    svc, db = await started(llm)
    r = await say(svc, "send me the payment plan")
    assert r["reply"].startswith("Our consultant will send it shortly.")
    assert "gives a time or day" in llm.asked[-1]
    assert (await conv_of(db))["data"]["needs_human"]   # no promise without a task


@pytest.mark.parametrize("bad", [
    "A 2 BHK is ₹31.5 Lakh all in.",                        # a price we do not hold
    "A 1 BHK is ₹38 Lakh.",                                 # the 2 BHK's price said of the 1 BHK
    "Call us on 9876501234.",                               # a phone number
    "Details: https://example.com/offer",                   # a link that is not ours
    "Your visit is booked for the weekend.",                # said, but no booking asked
])
async def test_a_reply_that_fails_the_checks_twice_is_not_sent_and_the_rules_answer(bad):
    llm = Writer(draft(bad))
    svc, _ = await started(llm)
    r = await say(svc, "2 bhk")
    assert bad not in r["reply"] and "A 2 BHK at Euphoric Blossom is ₹" in r["reply"]
    assert len(llm.asked) == 2


async def test_what_was_already_said_is_not_sent_again():
    llm = Writer(draft("Our consultant will reach you shortly about the parking."))
    svc, _ = await started(llm)
    first = await say(svc, "need parking details")
    second = await say(svc, "ok and parking")
    assert first["reply"].startswith("Our consultant will reach you shortly")
    assert second["reply"] != first["reply"] and "repeats" in llm.asked[-1]


async def test_the_reviewer_turning_it_down_leaves_the_rules_to_answer():
    llm = Writer(draft("It is ready to move."), verdict={"supported": False, "answers": True, "why": "not in the facts"})
    svc, _ = await started(llm)
    r = await say(svc, "is it ready to move in yet?")
    assert "It is ready to move." not in r["reply"]


async def test_no_model_answer_leaves_the_rules_to_answer():
    svc, _ = await started(Writer())
    r = await say(svc, "2 bhk")
    assert "A 2 BHK at Euphoric Blossom is ₹" in r["reply"]


async def test_the_chosen_language_is_kept():
    llm = Writer(draft("कीमत अभी हमारे पेज पर नहीं है, हम जल्द बताएंगे।"), draft("आमच्या पेजवर 1 BHK आणि 2 BHK च्या किंमती आहेत."))
    svc, _ = await started(llm)
    await say(svc, "मराठी")
    r = await say(svc, "2 BHK price?")
    assert r["reply"].startswith("आमच्या पेजवर")
    assert "Write in Marathi" in llm.systems[0] and "not in Hindi" in llm.asked[-1]


async def test_stop_is_obeyed_without_the_writer():
    llm = Writer(draft("Sure."))
    svc, db = await started(llm)
    r = await say(svc, "Stop")
    assert llm.asked == [] and (await conv_of(db))["opted_out"] and "START" in r["reply"]


async def test_an_agent_is_left_to_the_rules_for_agents():
    llm = Writer(draft("Sure, here are the details.", who="agent"))
    svc, db = await started(llm)
    r = await say(svc, "I am a channel partner, share the details for my client")
    assert "Sure, here are the details." not in r["reply"] and (await conv_of(db))["role"] == "agent"


async def test_a_real_chat_is_replayed_without_sending_or_storing_anything():
    svc, db = await started(Writer(), on=False)
    await say(svc, "2 bhk")
    before = (len(db.get_collection("whatsapp_messages").docs), len(db.get_collection("contacts").docs), await conv_of(db))
    llm = Writer(draft("A 2 BHK fits well. What budget do you have in mind?"))
    got = await writer_replay.replay(db, await conv_of(db), llm)
    assert [t["new"] for t in got["turns"]] == [writer_replay.UNCHANGED, "A 2 BHK fits well. What budget do you have in mind?"]
    assert got["turns"][1]["old"].startswith("A 2 BHK at Euphoric Blossom is ₹")
    assert got["summary"]["asked"] == 1 and got["summary"]["fell_back"] == 0
    assert (len(db.get_collection("whatsapp_messages").docs), len(db.get_collection("contacts").docs), await conv_of(db)) == before


async def saw(db, path, kind="page_view", **kw):
    """One thing the buyer's browser did yesterday, joined to their lead."""
    events = db.get_collection("events")
    await events.insert_one({"_id": f"ev{len(events.docs)}", "contact_id": (await conv_of(db))["lead_id"], "anon_id": "a1b2c3", "type": kind,
                             "path": path, "ts": NOW - timedelta(days=1), "read_s": 120, **kw})


async def test_the_writer_knows_the_project_its_surroundings_and_what_they_did_on_the_site():
    async def around(db, slug, now):
        return ["Schools on the official board lists, straight line from the project: Lexicon School (CBSE) 1.2 km."]
    llm = Writer(draft("Would you like the floor plans of the 2 BHK?"))
    svc, db = await started(llm)
    page = "/pune/wagholi/euphoric-blossom-wagholi"
    await saw(db, page + "?src=google")
    await saw(db, page, kind="site_visit_tap")
    await saw(db, "/pune/baner/seen-by-studio", staff=True)
    adapters.configure_surroundings(lines=around)
    try:
        await say(svc, "schools nearby?")
    finally:
        adapters.configure_surroundings()
    facts = llm.asked[0]
    assert "PROJECT DETAILS" in facts and "Builder: Euphoric" in facts and "60 of 200 homes booked" in facts
    assert "SURROUNDINGS (straight-line distances from the project" in facts and "Lexicon School (CBSE) 1.2 km" in facts
    assert "Hospital: " in facts and "NOT IN OUR DATA:" in facts and "water supply" in facts
    missing = facts.split("NOT IN OUR DATA:")[1].split(". If they ask")[0]
    assert "schools" not in missing and "the project's amenities" in missing
    assert "PRIVATE, WHAT THEY DID ON OUR SITE" in facts
    assert "opened 1 time(s), about 2 min of reading, Tapped Site visit; last yesterday" in facts
    assert "seen by studio" not in facts


async def test_a_reply_never_shows_that_we_watched_them_on_the_site():
    llm = Writer(draft("I saw you were looking at the 2 BHK. Would you like the floor plans?"),
                 draft("Would you like the floor plans of the 2 BHK?"))
    svc, db = await started(llm)
    await saw(db, "/pune/wagholi/euphoric-blossom-wagholi")
    r = await say(svc, "tell me more")
    assert r["reply"].startswith("Would you like the floor plans of the 2 BHK?")
    assert "never say or hint" in llm.asked[-1]


@pytest.mark.parametrize("reply, watching", [
    ("You viewed this project yesterday.", True), ("आपने वाघोली के घर देखे थे।", True), ("तुम्ही हे पान पाहिले होते.", True),
    ("Which size are you looking for?", False), ("Would you like to visit on Saturday?", False), ("आप साइट देखना चाहेंगे?", False),
])
def test_what_counts_as_showing_we_watched(reply, watching):
    assert bool(writer.WATCHING.search(reply)) is watching


async def test_asking_for_our_number_books_no_call():
    llm = Writer(draft("Our number is below.", give_number=True, call="book"))
    svc, db = await started(llm)
    r = await say(svc, "Share me team contact number")
    assert r["reply"].startswith("Our number is below.")
    conv = await conv_of(db)
    assert not conv.get("callback") and not conv["data"].get("callback_requested") and conv["data"]["needs_human"]


def test_a_replay_keeps_each_turn_on_the_project_it_was_about():
    second = "Hi, I am looking at Green Court (page green-court-wagholi, src direct, v 1a2b3c4d5e6f)"
    said = [("user", "1 bhk"), ("bot", "A 1 BHK is ₹24 Lakh."), ("user", second), ("bot", "Green Court, Wagholi"), ("user", "price?"),
            ("bot", "We have no price.")]
    doc = {"context": {"kind": "register", "slug": "green-court-wagholi"}, "pages_asked": ["euphoric-blossom-wagholi", "green-court-wagholi"],
           "messages": [{"role": r, "text": t, "ts": NOW} for r, t in said]}
    shots = writer_replay._snapshots(doc)
    assert [s["conv"]["context"]["slug"] for s in shots] == ["euphoric-blossom-wagholi", "green-court-wagholi", "green-court-wagholi"]


def test_a_price_of_todays_sheet_is_no_deadline():
    conv = {"data": {}, "messages": []}
    facts = writer.Facts("Our consultant")
    assert writer.problem("Our consultant will send today's price sheet shortly.", {}, conv, facts, "price sheet?", "en") == ""
    assert "time or day" in writer.problem("Our consultant will call you today.", {}, conv, facts, "call me", "en")


@pytest.mark.parametrize("reply", ["Our consultant will reach you this evening.", "Our consultant will call you in the morning.",
                                   "Our consultant will send it by Sunday.", "Our consultant will call you at 11 am.",
                                   "आमचे कन्सल्टंट सकाळी कॉल करतील.", "Hamare consultant shaam ko call karenge."])
def test_a_part_of_a_day_is_a_deadline_too(reply):
    conv = {"data": {}, "messages": []}
    assert "time or day" in writer.problem(reply, {}, conv, writer.Facts("Our consultant"), "ok?", "en")


@pytest.mark.parametrize("text", ["Sunday 11 am", "after 2 months", "Sat 11 am"])
def test_a_day_or_an_hour_is_never_read_as_a_budget_or_a_size(text):
    assert writer.need({"visit": {"stage": "when"}}, text, datetime(2026, 10, 1, 10)) == (None, None)


def test_a_size_and_budget_said_with_a_time_are_still_read():
    assert writer.need({}, "2 bhk 45 lakh, Sunday 11 am", datetime(2026, 10, 1, 10)) == (2.0, 4_500_000)
