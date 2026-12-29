"""Answering buyers from Studio (owner, 2026-12-18: "we need in studio, way to reply back using app itself.. and AI helping in drafting
and suggesting"). A website buyer who left a half-written number could not be answered at all: the chat had no way for the team to
write. Now a person's reply is kept on the website chat and the visitor's page picks it up (chat/team.py), every message we send
keeps who sent it, and Suggest reply offers drafts held to the bot's fact checks (inbox/suggest.py)."""
from datetime import datetime, timedelta

import pytest
from bson import ObjectId

from app.modules.chat import team
from app.modules.inbox import suggest as suggestions
from app.modules.inbox.service import InboxError, InboxService, _enc, team_tid
from app.modules.knowledge import Grounding

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 18, 9, 0)
OWNER = "OWNER"
AMIT = ObjectId()


class FakeWhatsApp:
    class cfg:
        phone_number_id = "P"
        dry_run = False

    def __init__(self):
        self.texts = []

    async def _send(self, conv, text, now):
        self.texts.append((conv["wa_id"], text))
        return {"_id": f"x{len(self.texts)}", "status": "sent"}

    async def send_template(self, conv, name, lang, params, text, now):
        return {"_id": "t1", "status": "sent"}


class FakeLLM:
    def __init__(self, replies):
        self.replies, self.calls = replies, 0

    async def json(self, system, user, temperature=0):
        self.calls += 1
        return {"replies": self.replies}


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


async def make(clock=None, llm=None, whatsapp=None):
    db = FakeDb()
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": OWNER, "slug": "avasetu"})
    await db.get_collection("users").insert_one({"_id": AMIT, "first_name": "Amit", "last_name": "S"})
    return db, InboxService(db, whatsapp, now=clock or (lambda: NOW), llm=llm)


def web_chat(sid="sess1234567890", **kw):
    return {"_id": sid, "agent_slug": "avasetu", "updated_at": NOW - timedelta(hours=1), "said": 2, "data": {"name": "Ravi", "phone": "98765"},
            "messages": [{"role": "user", "text": "Is the 2 BHK still there? My number 98765", "ts": NOW - timedelta(hours=1)},
                         {"role": "bot", "text": "Thanks! Please share your full 10-digit number.", "ts": NOW - timedelta(hours=1)}], **kw}


async def test_a_person_can_answer_a_website_chat_and_the_message_keeps_who_sent_it():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat())
    tid = _enc("web", "sess1234567890")
    assert (await inbox.thread(OWNER, tid))["can_reply"] is True
    doc = await inbox.reply(OWNER, tid, "  Hi Ravi, your number looks short. Could you send all 10 digits?  ", "person", by_id=str(AMIT))
    last = doc["thread"][-1]
    assert last["from"] == "you" and last["by_name"] == "Amit S" and last["text"].startswith("Hi Ravi, your number")
    stored = (await db.get_collection("chat_sessions").find_one({"_id": "sess1234567890"}))["messages"][-1]
    assert stored["by_id"] == str(AMIT) and stored["role"] == "agent" and stored["sent_by"] == "person"


async def test_the_visitors_page_gets_only_our_teams_new_messages_and_only_on_its_own_site():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat())
    await team.post_team_reply(db, "sess1234567890", "First note", "u1", NOW)
    await team.post_team_reply(db, "sess1234567890", "Second note", "u1", NOW + timedelta(minutes=1))
    got = await team.team_messages(db, "sess1234567890", "avasetu", None, NOW + timedelta(minutes=2))
    assert [m["text"] for m in got] == ["First note", "Second note"]          # never the visitor's words or the bot's
    assert "by_id" not in got[0]                                               # the visitor is not told who in the team wrote
    newer = await team.team_messages(db, "sess1234567890", "avasetu", NOW, NOW + timedelta(minutes=2))
    assert [m["text"] for m in newer] == ["Second note"]
    assert await team.team_messages(db, "sess1234567890", "another-site", None, NOW) == []
    assert await team.team_messages(db, "nosuchsession00", "avasetu", None, NOW) == []


async def test_studio_says_whether_the_website_visitor_is_on_the_site_now_or_has_left():
    clock = Clock(NOW)
    db, inbox = await make(clock=clock)
    await db.get_collection("chat_sessions").insert_one(web_chat())
    tid = _enc("web", "sess1234567890")
    v = (await inbox.thread(OWNER, tid))["visitor"]
    assert v == {"here": False, "seen_at": None, "since_reply": False}       # their page has not asked since this was built
    await team.team_messages(db, "sess1234567890", "avasetu", None, NOW)      # the open page asks
    clock.at = NOW + timedelta(seconds=40)
    assert (await inbox.thread(OWNER, tid))["visitor"]["here"] is True
    await inbox.reply(OWNER, tid, "Hello again", "person", by_id=str(AMIT))
    clock.at = NOW + timedelta(minutes=30)
    v = (await inbox.thread(OWNER, tid))["visitor"]
    assert v["here"] is False and v["since_reply"] is False                   # gone, and has not seen our message yet
    await team.team_messages(db, "sess1234567890", "avasetu", None, NOW + timedelta(hours=3))   # came back later
    clock.at = NOW + timedelta(hours=3)
    assert (await inbox.thread(OWNER, tid))["visitor"]["since_reply"] is True


async def test_a_page_asking_every_few_seconds_stamps_the_visit_at_most_every_half_minute():
    db, _ = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat())
    await team.team_messages(db, "sess1234567890", "avasetu", None, NOW)
    await team.team_messages(db, "sess1234567890", "avasetu", None, NOW + timedelta(seconds=10))
    assert (await db.get_collection("chat_sessions").find_one({"_id": "sess1234567890"}))["seen_at"] == NOW


async def test_a_whatsapp_reply_keeps_who_sent_it():
    wa = FakeWhatsApp()
    db, inbox = await make(whatsapp=wa)
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919800000001", "wa_id": "919800000001", "phone_number_id": "P",
        "agent_id": OWNER, "last_inbound_at": NOW - timedelta(hours=1), "messages": [{"role": "user", "text": "Price?", "ts": NOW - timedelta(hours=1)}]})
    await db.get_collection("whatsapp_messages").insert_one({"_id": "in1", "wa_id": "919800000001", "phone_number_id": "P", "direction": "in",
                                                             "text": "Price?", "ts": NOW - timedelta(hours=1)})
    await db.get_collection("whatsapp_messages").insert_one({"_id": "x1", "wa_id": "919800000001", "phone_number_id": "P", "direction": "out",
                                                             "text": "I will call you in 10 minutes.", "ts": NOW, "status": "sent"})
    await inbox.reply(OWNER, _enc("wa", "P:919800000001"), "I will call you in 10 minutes.", "person", by_id=str(AMIT))
    assert wa.texts == [("919800000001", "I will call you in 10 minutes.")]
    doc = await inbox.thread(OWNER, _enc("wa", "P:919800000001"))
    assert doc["thread"][-1]["by_name"] == "Amit S"


async def test_messenger_chats_are_still_answered_from_facebook():
    db, inbox = await make()
    await db.get_collection("dm_conversations").insert_one({"_id": "d1", "agent_id": OWNER, "platform": "messenger",
                                                            "messages": [{"role": "user", "text": "Hi", "ts": NOW}]})
    with pytest.raises(InboxError) as e:
        await inbox.reply(OWNER, _enc("dm", "d1"), "Hello", "person")
    assert e.value.status_code == 409


async def test_a_lead_from_a_chat_finds_that_chat_even_when_its_number_does_not_match():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat())
    await db.get_collection("chat_sessions").insert_one(web_chat("other123456789", said=0))   # the widget's own "hi": no chat
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "name": "Ravi", "phone": "+919876500000",
                                                    "anon_ids": ["chat-sess1234567890", "other123456789"]})
    threads = await inbox.for_lead(OWNER, "L1")
    assert [t["id"] for t in threads] == [_enc("web", "sess1234567890")]


FACTS = Grounding(subject="Pristine Aurum", kind="project", locality="Wakad",
                  facts=["The buyer asked about the page of Pristine Aurum in Wakad, Pune, MahaRERA P52100012345.",
                         "Prices shown on this page (from the builder's list; today's price can differ): 2 BHK from ₹85 L; 3 BHK from ₹1.2 Cr."])
CHAT = [{"from": "them", "text": "What is the price of 2 BHK?"}, {"from": "bot", "text": "It is ₹72 L."}]


async def test_suggested_replies_never_carry_a_price_the_project_page_does_not_show():
    llm = FakeLLM(["The 2 BHK at Pristine Aurum starts at ₹72 L.",                      # the bot's old wrong figure: dropped
                   "The 2 BHK at Pristine Aurum starts from ₹85 L on the builder's list. Shall I call you?",
                   "It is the best deal in Wakad, call 9876543210."])                     # hype and a phone: dropped
    out = await suggestions.suggest(CHAT, FACTS, llm, "whatsapp", "Ravi", True)
    texts = [r["text"] for r in out["replies"]]
    assert all("72" not in t for t in texts) and all("9876543210" not in t for t in texts)
    assert any("₹85 L" in t for t in texts)
    assert 1 <= len(texts) <= 3 and out["about"] == "Pristine Aurum"


async def test_suggested_replies_still_come_when_the_model_is_down():
    out = await suggestions.suggest(CHAT, None, None, "website", None, False)
    texts = [r["text"] for r in out["replies"]]
    assert len(texts) == 3 and "10-digit mobile number" in texts[0]                # a website chat with no number asks for one
    assert all(r["why"] == "Ready line" for r in out["replies"])


async def test_a_suggestion_in_studio_sends_nothing():
    llm = FakeLLM(["Could you share a good time to call?"])
    db, inbox = await make(llm=llm)
    await db.get_collection("chat_sessions").insert_one(web_chat())
    tid = _enc("web", "sess1234567890")
    out = await inbox.suggest(OWNER, tid)
    assert out["replies"][0]["text"] == "Could you share a good time to call?" and llm.calls == 1
    assert len((await db.get_collection("chat_sessions").find_one({"_id": "sess1234567890"}))["messages"]) == 2


def test_money_must_come_from_the_facts():
    assert suggestions.money_ok("From ₹85 L", FACTS.corpus())
    assert not suggestions.money_ok("Rs 90 lakh", FACTS.corpus())
    assert suggestions.money_ok("Visit at 11 on Sunday", "")                         # a time is no price


async def test_a_one_tap_change_reworks_the_reply_in_the_box_and_keeps_the_price_rule():
    llm = FakeLLM(["The 2 BHK at Pristine Aurum starts from ₹85 L on the builder's list.", "It starts at ₹79 L."])
    out = await suggestions.rework(CHAT, FACTS, llm, "Ravi", "Thanks for asking about Pristine Aurum.", "price", "")
    assert [r["text"] for r in out["replies"]] == ["The 2 BHK at Pristine Aurum starts from ₹85 L on the builder's list."]
    assert out["replies"][0]["why"].startswith("With the price")


async def test_a_rough_note_becomes_a_full_reply_using_the_persons_own_day_and_time():
    llm = FakeLLM(["Hi Ravi, the site visit is on Saturday at 11. Will your parents join us?"])
    out = await suggestions.rework(CHAT, FACTS, llm, "Ravi", "", None, "visit sat 11, ask if parents come")
    assert out["replies"][0]["text"].startswith("Hi Ravi, the site visit is on Saturday at 11")
    assert out["replies"][0]["why"].startswith("From your note")


async def test_without_the_model_the_plain_changes_still_work_and_the_rest_says_nothing():
    out = await suggestions.rework(CHAT, None, None, None, "Hi Ravi. Could you share your full number?", "shorter", "")
    assert [r["text"] for r in out["replies"]] == ["Hi Ravi."]
    out = await suggestions.rework(CHAT, None, None, None, "Hi Ravi.", "call_time", "")
    assert out["replies"][0]["text"] == "Hi Ravi. Our consultant team will call you back. Any preferences we should know?"
    assert (await suggestions.rework(CHAT, None, None, None, "Hi", "formal", ""))["replies"] == []


async def test_studio_sends_the_box_and_the_change_and_still_sends_nothing():
    llm = FakeLLM(["What time suits you for a short call, Ravi?"])
    db, inbox = await make(llm=llm)
    await db.get_collection("chat_sessions").insert_one(web_chat())
    out = await inbox.suggest(OWNER, _enc("web", "sess1234567890"), "Hi Ravi.", "call_time", "")
    assert out["replies"][0]["text"] == "What time suits you for a short call, Ravi?"
    assert len((await db.get_collection("chat_sessions").find_one({"_id": "sess1234567890"}))["messages"]) == 2


async def test_a_website_chat_the_bot_handed_to_a_person_waits_for_us_until_someone_replies():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat(needs_human=True))
    rows = await inbox.threads(OWNER)
    assert rows[0]["needs_you"] is True and rows[0]["last_from"] == "bot"
    await inbox.reply(OWNER, _enc("web", "sess1234567890"), "Hi Ravi, I am looking into it.", "person", by_id=str(AMIT))
    assert (await inbox.threads(OWNER))[0]["needs_you"] is False


def visitor_chat(**kw):
    """A website visitor who never gave a number: the bot asked, they went quiet."""
    return {"_id": "sessnonumber0001", "agent_slug": "avasetu", "updated_at": NOW - timedelta(days=2), "said": 2, "needs_human": True,
            "data": {"bhk": 3, "locality": "moshi"},
            "messages": [{"role": "user", "text": "3 BHK price?", "ts": NOW - timedelta(days=2)},
                         {"role": "bot", "text": "Share your mobile number and we will send the price sheet.", "ts": NOW - timedelta(days=2)}],
            **kw}


async def test_a_website_visitor_who_left_without_a_number_is_not_needs_you():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(visitor_chat())
    row = (await inbox.threads(OWNER))[0]
    assert row["needs_you"] is False and row["unreachable"] is True
    assert row["can_reply"] is True   # a message still waits in the chat for them, in case they come back


async def test_a_website_visitor_still_on_the_site_needs_you_even_without_a_number():
    clock = Clock(NOW)
    db, inbox = await make(clock)
    await db.get_collection("chat_sessions").insert_one(visitor_chat())
    await team.team_messages(db, "sessnonumber0001", "avasetu", None, NOW)   # their open page asks for our replies
    row = (await inbox.threads(OWNER))[0]
    assert row["needs_you"] is True and row["unreachable"] is False
    clock.at = NOW + timedelta(minutes=30)    # page closed, but they were here half an hour ago
    assert (await inbox.threads(OWNER))[0]["needs_you"] is True
    clock.at = NOW + timedelta(hours=2)       # gone
    assert (await inbox.threads(OWNER))[0]["unreachable"] is True


async def test_a_website_visitor_who_just_wrote_needs_you_and_one_with_a_number_always_does():
    db, inbox = await make()
    fresh = visitor_chat(_id="sessjustwrote0001", messages=[{"role": "user", "text": "Price?", "ts": NOW - timedelta(minutes=5)}])
    await db.get_collection("chat_sessions").insert_one(fresh)
    await db.get_collection("chat_sessions").insert_one(visitor_chat(_id="sesswithemail0001", data={"email": "a@b.in"}))
    rows = {r["id"]: r for r in await inbox.threads(OWNER)}
    assert rows[_enc("web", "sessjustwrote0001")]["needs_you"] is True
    assert rows[_enc("web", "sesswithemail0001")]["needs_you"] is True
    assert rows[_enc("web", "sesswithemail0001")]["unreachable"] is False


def buyer(**kw):
    return {"_id": "L1", "agent_id": OWNER, "name": "Ravi", "phone": "+919876500000", "stage": "new", "last_activity_at": NOW - timedelta(days=2),
            "created_at": NOW - timedelta(days=2), "message": "Is a 2 BHK available?",
            "requirement": {"bhk": 2, "budget_min_inr": 8000000, "budget_max_inr": 9500000}, **kw}


async def test_a_change_to_a_leads_follow_up_keeps_their_budget_but_no_other_price():
    # owner, 22 Dec 2026: Draft follow-up had no suggestions or one-tap AI changes
    llm = FakeLLM(["Hi Ravi, shall we look at 2 BHK homes within ₹80 L - ₹95 L?", "Hi Ravi, I have one at ₹72 L."])
    db, inbox = await make(llm=llm)
    await db.get_collection("contacts").insert_one(buyer())
    draft = (await inbox.suggest_for_lead(OWNER, "L1", "Hi Ravi, your budget of ₹72 L is noted.", "formal"))["replies"]
    assert [r["text"] for r in draft] == ["Hi Ravi, shall we look at 2 BHK homes within ₹80 L - ₹95 L?"]


async def test_a_lead_with_no_chat_still_gets_other_messages_in_the_language_picked_and_nothing_is_sent():
    llm = FakeLLM(["रवि जी, क्या हम बात कर सकते हैं?"])
    wa = FakeWhatsApp()
    db, inbox = await make(llm=llm, whatsapp=wa)
    await db.get_collection("contacts").insert_one(buyer())
    out = await inbox.suggest_for_lead(OWNER, "L1", language="hi")
    assert out["replies"][0]["text"] == "रवि जी, क्या हम बात कर सकते हैं?" and out["language"] == "hi"
    assert wa.texts == []
    with pytest.raises(InboxError):
        await inbox.suggest_for_lead("someone-else", "L1")


async def photo_chat(hidden=False):
    class Graph:
        async def photo(self, media_id):
            return b"jpeg:" + media_id.encode(), "image/jpeg"

    wa = FakeWhatsApp()
    wa.graph = Graph()
    db, inbox = await make(whatsapp=wa)
    if hidden:
        await db.get_collection("contacts").insert_one(buyer(phone="+919800000001", phone_locked={"for": OWNER, "at": NOW}))
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919800000001", "wa_id": "919800000001", "phone_number_id": "P",
        "agent_id": OWNER, "last_inbound_at": NOW, "messages": [{"role": "user", "text": "[image]", "ts": NOW}]})
    base = {"wa_id": "919800000001", "phone_number_id": "P"}
    for m in ({"_id": "wamid.1", "direction": "in", "type": "image", "text": "", "caption": "This one, call 9800000001", "media_id": "77", "ts": NOW - timedelta(minutes=3)},
              {"_id": "o1", "direction": "out", "type": "image", "text": "Floor plan", "link": "https://avasetu.in/plan.jpg", "status": "sent", "delivery": "read",
               "ts": NOW - timedelta(minutes=2)},
              {"_id": "o2", "direction": "out", "type": "text", "text": "Hello", "status": "sent", "delivery": "failed", "error": "131000", "ts": NOW}):
        await db.get_collection("whatsapp_messages").insert_one({**base, **m})
    return inbox, _enc("wa", "P:919800000001")


async def test_a_whatsapp_chat_shows_the_photos_both_sides_sent_and_what_became_of_ours():
    inbox, tid = await photo_chat()
    theirs, plan, failed = (await inbox.thread(OWNER, tid))["thread"]
    assert theirs["text"].startswith("This one") and "wamid" not in theirs["file"]
    assert await inbox.photo(OWNER, tid, theirs["file"]) == (b"jpeg:77", "image/jpeg")
    assert plan["link"] == "https://avasetu.in/plan.jpg" and plan["status"] == "read" and plan["error"] is None
    assert failed["status"] == "failed" and failed["error"] == "131000"
    for who, key in ((OWNER, "nothing"), ("someone-else", theirs["file"])):
        with pytest.raises(InboxError) as e:
            await inbox.photo(who, tid, key)
        assert e.value.status_code == 404


async def test_a_buyers_photo_stays_hidden_with_their_number():
    open_box, tid = await photo_chat()
    key = (await open_box.thread(OWNER, tid))["thread"][0]["file"]
    inbox, _ = await photo_chat(hidden=True)
    tid = team_tid("L1", "P:919800000001")   # the address the Inbox gives a chat whose number is hidden
    doc = await inbox.thread(OWNER, tid)
    assert "file" not in doc["thread"][0] and doc["thread"][0]["file_hidden"] and "9800000001" not in doc["thread"][0]["text"]
    with pytest.raises(InboxError) as e:
        await inbox.photo(OWNER, tid, key)
    assert e.value.status_code == 404


async def test_a_change_keeps_the_messages_own_language_when_none_was_picked():
    db, inbox = await make(llm=FakeLLM(["रवि जी, शनिवार को मिलें?"]))
    await db.get_collection("contacts").insert_one(buyer())
    assert (await inbox.suggest_for_lead(OWNER, "L1", "रवि जी, क्या हम शनिवार को साइट पर मिल सकते हैं?", "shorter"))["language"] == "hi"


async def test_an_opened_website_chat_leads_to_the_lead_with_its_number():
    """The owner opened a chat whose buyer had left a number and saw no lead (2026-12-29): it was found, but not sent to the screen."""
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat(data={"name": "Ravi", "phone": "+919876500001"}))
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "phone": "+919876500001", "stage": "new"})
    t = await inbox.thread(OWNER, _enc("web", "sess1234567890"))
    assert t["lead_id"] == "L1" and t["lead_saved"] and t["lead_whatsapp"]


async def test_a_website_chat_does_not_show_another_accounts_lead():
    db, inbox = await make()
    await db.get_collection("chat_sessions").insert_one(web_chat(data={"phone": "+919876500001"}))
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": "SOMEONE", "phone": "+919876500001", "stage": "new"})
    t = await inbox.thread(OWNER, _enc("web", "sess1234567890"))
    assert t["lead_id"] is None and not t["lead_saved"] and not t["lead_whatsapp"]
