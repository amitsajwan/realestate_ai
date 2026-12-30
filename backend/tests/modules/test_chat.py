from datetime import datetime, timedelta

import pytest

from app.modules.areastats import upcoming
from app.modules.chat import engine
from app.modules.knowledge import site
from app.modules.chat.service import ChatError, ChatService
from app.modules.tracking.service import TrackingError

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio


class FakeLLM:
    def __init__(self, reply=None):
        self.reply, self.calls = reply, 0

    async def json(self, system, user):
        self.calls += 1
        return self.reply


async def say(d, text, llm=None):
    return await engine.turn(d, text, llm)


# ---- knowledge base ------------------------------------------------------------------------------------------
def test_kb_answers_the_common_questions():
    assert site.best("How do I check RERA?").id == "rera"
    assert site.best("what is carpet area").id == "carpet"
    assert site.best("is the metro running in wagholi").id in ("metro", "wagholi")
    assert site.best("tell me about upper kharadi").id == "upper_kharadi"
    assert site.best("blah blah nothing relevant") is None


def test_kb_never_states_prices_or_predictions():
    import re
    text = " ".join(e.answer for e in site.ENTRIES)
    assert not re.search(r"₹|\bRs\.?\s?\d|appreciat|will (rise|increase)|invest now|guarantee|best |dream", text, re.I)
    assert "not the same as running" in site.best("metro").answer


# ---- a whole conversation, the way a buyer would do it -----------------------------------------------------
async def test_full_journey_captures_requirement_then_phone_with_consent_and_makes_one_lead():
    d = engine.new_data()
    t = await say(d, "hi")
    assert "new projects and homes in Pune" in t.reply and "agent" not in t.reply and t.quick == ["Find a home"] and not t.lead
    t = await say(d, "Buy")
    assert d["tx"] == "buy" and "Which area" in t.reply
    t = await say(d, "Kharadi")
    assert d["locality"] == "Kharadi" and "bedrooms" in t.reply
    t = await say(d, "2 BHK")
    assert d["bhk"] == 2 and "budget" in t.reply
    t = await say(d, "80 lakh to 1.2 crore")
    assert d["budget_min"] == 8_000_000 and d["budget_max"] == 12_000_000 and "planning to move" in t.reply
    t = await say(d, "In 1-3 months")
    assert d["timeline"] == "1_3_months" and "your name" in t.reply
    t = await say(d, "Priya Sharma")
    assert d["name"] == "Priya Sharma" and "mobile number" in t.reply and engine.CONSENT in t.reply and d["consent_shown"]
    assert t.reply.startswith("Thanks, Priya.")
    assert not t.lead
    t = await say(d, "98765 43210")
    assert t.lead and t.lead["phone"] == "+919876543210" and t.lead["name"] == "Priya Sharma"
    assert t.lead["bhk"] == 2 and t.lead["budget_min_inr"] == 8_000_000 and "Kharadi" in t.lead["message"] and "1-3-months" in t.lead["message"]
    t2 = await say(d, "thanks")
    assert t2.lead is None  # one lead per conversation


async def test_a_question_in_the_middle_is_answered_and_the_same_question_is_asked_again():
    d = engine.new_data()
    await say(d, "hello")
    await say(d, "buy")
    t = await say(d, "How do I check RERA?")
    assert "MahaRERA" in t.reply and "Which area" in t.reply and d["asked"] == "locality"
    assert d["questions"] == ["How do I check RERA?"]


async def test_one_message_can_answer_several_things():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "I want to buy a 3 BHK in Wagholi under 90 lakh")
    assert (d["tx"], d["locality"], d["bhk"], d["budget_max"]) == ("buy", "Wagholi", 3, 9_000_000)
    assert "Got it" in t.reply and "planning to move" in t.reply


async def test_a_number_volunteered_early_needs_a_yes_and_never_creates_a_lead_by_itself():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "call me on 9876543210")
    assert t.lead is None and d["pending_phone"] == "+919876543210" and d["phone"] is None
    assert "Reply YES" in t.reply and engine.CONSENT in t.reply
    t = await say(d, "yes")
    assert t.lead and t.lead["phone"] == "+919876543210"


async def test_declining_the_number_is_respected_and_not_asked_again():
    d = engine.new_data()
    for m in ("hi", "buy", "Kharadi", "2 bhk", "under 1 crore", "just looking", "Rahul"):
        await say(d, m)
    t = await say(d, "not now")
    assert d["phone_snooze_until"] > d["turn_no"] + 4 and not t.lead and "mobile" not in t.reply
    t = await say(d, "what is a carpet area?")
    assert "mobile" not in t.reply and not d["phone"]


async def test_a_bad_number_is_never_accepted():
    d = engine.new_data()
    for m in ("hi", "buy", "Kharadi", "2 bhk", "1 crore", "now", "Amit"):
        await say(d, m)
    t = await say(d, "12345")
    assert t.lead is None and d["phone"] is None


# ---- unknown questions, LLM, abuse, humans -------------------------------------------------------------
async def test_unknown_questions_are_not_guessed_and_go_to_a_person():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "Which school is nearest to Sky Heights tower B?")
    assert "do not want to guess" in t.reply and d["needs_human"] is True
    assert "mobile number" in t.reply  # a person will need a way to reply


async def test_llm_answers_only_from_the_knowledge_and_unsafe_drafts_are_rejected():
    ok = FakeLLM({"answerable": True, "answer": "Bring income proofs and ID when you talk to the bank."})
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "What documents do I need for a bank loan?", ok)
    assert t.reply.startswith("Most buyers use a home loan") or "income proofs" in t.reply  # the vetted answer wins
    bad = FakeLLM({"answerable": True, "answer": "It costs ₹90 lakh, call 9876543210."})
    d2 = engine.new_data()
    await say(d2, "hi")
    t = await say(d2, "Does the builder offer a payment plan for loan on Ganga Heights?", bad)
    assert "9876543210" not in t.reply and "90" not in t.reply


async def test_asking_for_a_human_flags_the_chat():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "I want to talk to a real person")
    assert t.needs_human and "our team can take it from here" in t.reply


async def test_abuse_is_not_argued_with():
    d = engine.new_data()
    t = await say(d, "you are all fraud and liars")
    assert t.needs_human and "pass this to our team" in t.reply


# ---- service: sessions, limits, leads -------------------------------------------------------------------------
class FakeTracking:
    def __init__(self, fail=False):
        self.inquiries, self.fail = [], fail

    async def capture_inquiry(self, i):
        if self.fail:
            raise TrackingError("Too many enquiries", 429)
        self.inquiries.append(i)
        return {"received": True, "new_lead": True}


def svc(tracking=None, llm=None, clock=None):
    db = FakeDb()
    db.get_collection("agent_public_profiles").docs.append({"slug": "rahul", "is_public": True, "agent_id": "A1"})
    now = clock or (lambda: datetime(2026, 9, 30, 12, 0, 0))
    return ChatService(db, tracking or FakeTracking(), llm, now=now), db


SID = "session-abcdef123456"


async def test_service_creates_exactly_one_lead_with_consent_and_source():
    tr = FakeTracking()
    s, db = svc(tr)
    for m in ("hi", "buy", "Wagholi", "2 bhk", "50-80 lakh", "just looking", "Meera Joshi"):
        r = await s.message(SID, "rahul", m)
    assert not r["lead_created"]
    r = await s.message(SID, "rahul", "9822012345")
    assert r["lead_created"] and len(tr.inquiries) == 1
    i = tr.inquiries[0]
    # 'chat' is how they reached us (channel); source stays for where they came from (no tag here)
    assert i.consent is True and i.channel == "chat" and i.source is None and i.agent_slug == "rahul" and i.phone == "+919822012345" and i.name == "Meera Joshi"
    assert i.anon_id.startswith("chat-") and len(db.get_collection("chat_sessions").docs) == 1
    r = await s.message(SID, "rahul", "thanks a lot")
    assert not r["lead_created"] and len(tr.inquiries) == 1


async def test_a_rate_limited_lead_still_gets_a_kind_reply():
    s, db = svc(FakeTracking(fail=True))
    db.get_collection("contacts").docs.append({"_id": "L1", "agent_id": "A1", "phone": "+919822012345", "stage": "new"})
    for m in ("hi", "buy", "Wagholi", "2 bhk", "1 crore", "now", "Meera"):
        await s.message(SID, "rahul", m)
    r = await s.message(SID, "rahul", "9822012345")
    assert not r["lead_created"] and "already have your details" in r["reply"]


async def _number_refused(existing):
    s, db = svc(FakeTracking(fail=True))
    if existing:
        db.get_collection("contacts").docs.append({"_id": "L1", "agent_id": "A1", "phone": "+919822012345", "stage": "new"})
    for m in ("hi", "buy", "Wagholi", "2 bhk", "1 crore", "now", "Meera", "9822012345"):
        r = await s.message(SID, "rahul", m)
    return r, db


async def test_a_number_we_already_have_ties_the_chat_to_its_lead_when_the_enquiry_limit_refuses_it():
    """2026-12-29: a buyer who had just sent the form and WhatsApp enquiries gave the same number in the chat; the hourly limit refused
    it and the chat stood in the Inbox as if it had no lead."""
    r, db = await _number_refused(existing=True)
    chat = db.get_collection("chat_sessions").docs[0]
    assert chat["lead_id"] == "L1" and "already have your details" in r["reply"]


async def test_a_refused_number_with_no_lead_is_handed_to_a_person_and_never_called_already_ours():
    r, db = await _number_refused(existing=False)
    chat = db.get_collection("chat_sessions").docs[0]
    assert not chat.get("lead_id") and chat["needs_human"]
    assert "already have" not in r["reply"]
    [n] = [n for n in db.get_collection("notifications").docs if "not saved as a lead" in n["summary"]]
    assert "98220" not in n["summary"]   # the number itself stays in the chat


@pytest.mark.parametrize("sid,text,slug,code", [("short", "hi", "rahul", 400), (SID, "", "rahul", 400), (SID, "x" * 501, "rahul", 400), (SID, "hi", "nobody", 404)])
async def test_bad_input_is_rejected(sid, text, slug, code):
    s, _ = svc()
    with pytest.raises(ChatError) as e:
        await s.message(sid, slug, text)
    assert e.value.status_code == code


async def test_the_hourly_limit_stops_a_flood():
    t = [datetime(2026, 9, 30, 12, 0, 0)]
    s, _ = svc(clock=lambda: t[0])
    for _ in range(60):
        await s.message(SID, "rahul", "hi there")
    r = await s.message(SID, "rahul", "hi there")
    assert "try again a little later" in r["reply"]
    t[0] += timedelta(hours=2)
    assert "try again" not in (await s.message(SID, "rahul", "hello"))["reply"]


@pytest.mark.parametrize("q,expect", [("Under 50 lakh", (None, 5_000_000)), ("50-80 lakh", (5_000_000, 8_000_000)), ("80 lakh to 1.2 crore", (8_000_000, 12_000_000)),
                                      ("1.2 to 2 crore", (12_000_000, 20_000_000)), ("Above 2 crore", (20_000_000, None))])
async def test_every_budget_quick_reply_is_understood(q, expect):
    d = engine.new_data()
    d["asked"] = "budget"
    engine.extract(d, q)
    assert (d["budget_min"], d["budget_max"]) == expect


async def test_every_quick_reply_offered_is_understood_by_the_next_step():
    for field_name in ("tx", "locality", "bhk", "timeline"):
        for q in engine.PROMPTS[field_name][1]:
            d = engine.new_data()
            d["asked"] = field_name
            new = engine.extract(d, q)
            assert field_name in new or (field_name == "tx" and q == "Just exploring"), (field_name, q)


async def test_the_agent_sees_chats_that_need_them_and_never_a_phone_number():
    s, db = svc(FakeTracking())
    await s.message(SID, "rahul", "hi")
    await s.message(SID, "rahul", "Which school is nearest to Sky Heights tower B?")
    other = "other-session-1234567"
    for m in ("hi", "buy", "Wagholi", "2 bhk", "1 crore", "I am Meera", "9822012345"):
        await s.message(other, "rahul", m)
    rows = await s.conversations("A1")
    by_lead = {r["lead_created"]: r for r in rows}
    assert by_lead[False]["needs_human"] and "school" in by_lead[False]["questions"][0]
    assert by_lead[True]["name"] == "Meera" and not by_lead[True]["needs_human"]
    assert "9822012345" not in str(rows) and await s.conversations("NOBODY") == []


def test_timeline_acknowledgement_reads_naturally():
    d = engine.new_data()
    d["asked"] = "timeline"
    new = engine.extract(d, "In 1-3 months")
    assert "moving in 1-3 months" in engine._ack(new, d)


# ---- grounded answers about the page the visitor is on ------------------------------------------------------------
HOME = {"_id": "L1", "agent_id": "A1", "status": "live", "visibility": "public", "transaction": "sale", "property_type": "apartment", "price_inr": 8_500_000,
        "city": "Pune", "locality": "Kharadi", "bhk": 2, "carpet_sqft": 1100, "floor": 7, "total_floors": 20, "possession": "ready", "title": "x",
        "about": {"parking": "One covered slot", "nearby": [{"type": "school", "name": "City School", "minutes": 8}]}}


def svc_with_home(**over):
    s, db = svc(FakeTracking())
    db.get_collection("listings").docs.append({**HOME, **over})
    return s, db


async def test_chat_answers_about_the_listing_page_the_visitor_is_on():
    s, _ = svc_with_home()
    ctx = {"listing_id": "L1"}
    r = await s.message(SID, "rahul", "what is the carpet area?", context=ctx)
    assert "1,100 sq ft" in r["reply"] and "{interest_url}" not in r["reply"] and "http" not in r["reply"]
    r = await s.message(SID, "rahul", "nearby school?", context=ctx)
    assert "City School, about 8 minutes away" in r["reply"]
    r = await s.message(SID, "rahul", "parking milegi?", context=ctx)
    assert "One covered slot" in r["reply"]


async def test_chat_says_plainly_what_it_does_not_know_and_asks_a_person_with_consent_first_phone_capture():
    s, db = svc_with_home()
    r = await s.message(SID, "rahul", "what is the maintenance?", context={"listing_id": "L1"})
    assert "I do not have the maintenance figure for this home" in r["reply"] and "ask our team" in r["reply"]
    assert "share your mobile number" in r["reply"] and "may contact you" in r["reply"]  # the consent line is shown before any number is taken
    row = db.get_collection("chat_sessions").docs[0]
    assert row["needs_human"] and row["data"]["missing"] == ["the maintenance figure"] and not row["data"]["phone"]
    assert (await s.conversations("A1"))[0]["missing"] == ["the maintenance figure"]


async def test_chat_uses_the_area_when_the_visitor_is_on_a_locality_page():
    s, _ = svc()
    r = await s.message(SID, "rahul", "is the metro running?", context={"locality": "upper-kharadi"})
    assert "approved" in r["reply"] and "not the same as running" in r["reply"]
    r = await s.message(SID, "rahul", "which school is nearby?", context={"locality": "upper-kharadi"})
    assert "I do not have details of nearby schools for this area" in r["reply"]


@pytest.mark.parametrize("ctx", [{"listing_id": "NOPE"}, {"listing_id": "../etc"}, {"post_id": "missing"}, {"locality": "Mars"}, {"locality": "x" * 80}, {}])
async def test_unknown_or_hostile_context_is_ignored_and_the_normal_assistant_answers(ctx):
    s, _ = svc_with_home()
    r = await s.message(SID, "rahul", "how do I check RERA?", context=ctx)
    assert "MahaRERA" in r["reply"]


async def test_a_listing_that_is_not_public_is_never_used_for_answers():
    s, _ = svc_with_home(status="draft")
    r = await s.message(SID, "rahul", "what is the carpet area?", context={"listing_id": "L1"})
    assert "1,100" not in r["reply"]


async def test_answering_questions_does_not_change_the_consent_first_rule():
    s, _ = svc_with_home()
    r = await s.message(SID, "rahul", "price?", context={"listing_id": "L1"})
    assert "₹85 Lakh" in r["reply"]
    r = await s.message(SID, "rahul", "my number is 9822012345", context={"listing_id": "L1"})
    assert not r["lead_created"] and "Reply YES to confirm" in r["reply"]
    r = await s.message(SID, "rahul", "yes", context={"listing_id": "L1"})
    assert r["lead_created"]


# ---- what Avasetu is, for agents and buyers (the same answers on the site and under posts) --------------------
async def test_what_do_you_do_is_answered_for_both_sides_without_a_buyer_question():
    for q in ("what you do", "what is this site?", "kya karte ho aap?"):
        d = engine.new_data()
        await say(d, "hi")
        t = await say(d, q)
        assert "find a new home in Pune" in t.reply and "/agents" in t.reply and "buy or to rent" not in t.reply


async def test_an_agent_hears_joining_is_free_and_never_a_price():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "I'm an agent")
    assert "open and free" in t.reply and "/trial" in t.reply and not t.quick and "first 20" not in t.reply
    t = await say(d, "how much for agents after the trial?")
    assert "Joining is free" in t.reply and "lead board" not in t.reply and "Rs" not in t.reply and "₹" not in t.reply


async def test_find_a_home_starts_the_buyer_questions():
    d = engine.new_data()
    await say(d, "hi")
    t = await say(d, "Find a home")
    assert "buy or to rent" in t.reply


async def test_platform_and_projects_questions_from_the_live_chat_are_answered():
    d = engine.new_data()
    t = await say(d, "what all project you have")
    assert "/projects" in t.reply and "buy or to rent" not in t.reply and t.quick == ["Find a home"]
    t = await say(d, "how can i use your platform")
    assert "find a new home in Pune" in t.reply and "/agents" in t.reply and "guess" not in t.reply


async def test_a_longer_llm_answer_is_kept_but_new_numbers_are_not():
    long = "You can start by leaving your name and mobile number and our team will call you back. " * 4
    assert (await site.answer("zzz qqq?", FakeLLM({"answerable": True, "answer": long.strip()}))).answer == long.strip()
    assert await site.answer("zzz qqq?", FakeLLM({"answerable": True, "answer": "It costs 999 a month."})) is None


async def test_the_greeting_is_for_buyers_and_an_agent_who_says_so_still_gets_the_agent_answer():
    d = engine.new_data()
    t = await say(d, "hello")
    assert "agent" not in t.reply.lower() and "MahaRERA" in t.reply
    t = await say(d, "I am an agent")
    assert "/trial" in t.reply or "first month is free" in t.reply
    assert "home buyers" not in site.best("what is avasetu").answer and "find a new home in Pune" in site.best("what is avasetu").answer


def test_a_mobile_typed_with_the_leading_zero_is_taken():
    """2026-11-18: a buyer on Sai Hemant's page typed 09767971656 and the bot answered that it could reach them only on their
    mobile number. The 0 Indians dial before a mobile is part of how they write it."""
    for typed in ("09767971656", "097679-71656", "097679 71656", "my number is 09767971656"):
        assert engine._phone_in(typed) == "+919767971656", typed
    assert engine._phone_in("0019767971656") == "+19767971656"     # 00 is a number from abroad, not an Indian trunk 0
    assert engine.PHONE_RX.sub("[number]", "call 09767971656 today") == "call [number] today"


async def test_the_chat_takes_nothing_about_a_project_maharera_has_not_registered():
    tr = FakeTracking()
    s, db = svc(tr)
    await upcoming.put(db, {"slug": "esbee-wagholi", "name": "Esbee new project", "builder": "Esbee Realty", "area": "wagholi",
                            "summary": "An upcoming project the builder has announced and MahaRERA has not registered yet.",
                            "sources": [{"name": "Builder's blog", "read_on": "2026-10-23"}]}, datetime(2026, 9, 30))
    r = await s.message(SID, "rahul", "I want Esbee new project, my number is 9822012345")
    assert "not registered with MahaRERA" in r["reply"] and "/upcoming/esbee-wagholi" in r["reply"]
    assert not r["lead_created"] and not r["cards"] and not r["quick_replies"] and not tr.inquiries
    session = db.get_collection("chat_sessions").docs[0]
    assert not session["data"].get("phone")   # the number in that message is not read
