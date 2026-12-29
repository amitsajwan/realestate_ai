"""Replays of the chats the 23 Dec 2026 review read (fifteen days, anonymised): what we hold is answered, not handed to a person or
taken for a visit; and the messages of one burst are each answered. The clock is Thursday 1 Oct 2026, 3:30 pm in Pune."""
import pytest

from app.modules.newsroom.store import Store
from app.modules.whatsapp import project_asks, turns
from app.modules.whatsapp.brain import PERSON_WILL_ANSWER

from ..whatsapp.test_sales import OPENER, out, project, setup
from .replay import conv_of, later, say

pytestmark = pytest.mark.asyncio
PERSON = tuple(PERSON_WILL_ANSWER.values())


def visits(conv):
    return (conv.get("visit") or {}).get("stage")


async def opened(**kw):
    svc, db, rec, clock = await setup(**kw)
    await say(svc, OPENER)
    return svc, db, rec, clock


@pytest.mark.parametrize("text", ["passion kdhi bhetnar ahe", "Possession?", "possesion kab milega", "taba kadhi milnar", "ताबा कधी मिळेल?", "पजेशन कब है"])
async def test_when_possession_is_given_is_the_filed_date_and_never_a_visit(text):
    svc, db, _, _ = await opened()
    r = await say(svc, text)
    assert "Aug 2030" in r["reply"] and not r["reply"].startswith(PERSON)
    assert visits(await conv_of(db)) != "booked"


async def test_ok_after_the_possession_date_does_not_book_the_visit_we_had_offered():
    svc, db, _, _ = await opened()
    await say(svc, "2 BHK, 80 L")                  # the fit, and our offer of a visit
    assert visits(await conv_of(db)) == "when"
    await say(svc, "passion kdhi bhetnar ahe")
    await say(svc, "Ho")
    conv = await conv_of(db)
    assert visits(conv) == "waiting" and not conv["data"].get("visit_wanted")


async def test_a_visit_the_planner_reads_into_a_possession_question_is_not_started():
    class Misread:
        async def json(self, system, user):
            return {"who": "buyer", "need": "question", "about": "visit", "action": "visit"} if "Also plan this turn" in system else None
    svc, db, _, _ = await setup(project(completion_now=None), llm=Misread())
    await say(svc, OPENER)
    await say(svc, "passion kdhi bhetnar ahe")      # no date held: a person's to answer, still no visit
    assert visits(await conv_of(db)) is None


@pytest.mark.parametrize("text", ["possession delay why?", "possession certificate milega?", "site visit and possession"])
async def test_what_is_not_about_the_date_is_not_answered_with_the_date(text):
    assert not project_asks.asks_possession(text)


async def test_a_date_that_has_passed_is_not_said_as_the_answer():
    svc, db, _, _ = await setup(project(completion_now="2026-03-31"))
    await say(svc, OPENER)
    conv = await conv_of(db)
    assert await project_asks.possession(svc, conv, "possession?", "en") is None


@pytest.mark.parametrize("text", ["Please send all details", "Can you send me full details and of this flat", "Details please", "mala sampurna mahiti pathva"])
async def test_all_details_is_the_project_card_not_a_person(text):
    svc, db, _, _ = await opened()
    r = await say(svc, text)
    assert "• 1 BHK ₹" in r["reply"] and "Aug 2030" in r["reply"] and not r["reply"].startswith(PERSON)
    assert len(out(db, "document")) == 1            # the sheet is in the chat already


async def test_all_details_after_size_and_budget_does_not_ask_for_them_again():
    svc, _, _, _ = await opened()
    await say(svc, "2 BHK, 80 L")
    r = await say(svc, "send full details")
    assert "Which size" not in r["reply"] and "within your budget of ₹80 Lakh" in r["reply"]


@pytest.mark.parametrize("text", ["Euphoric blossom", "Euforic Blossom", "euphoric blosom"])
async def test_a_project_s_name_alone_a_letter_out_opens_that_project(text):
    svc, db, _, _ = await setup()
    r = await say(svc, text)
    assert r["reply"].startswith("Euphoric Blossom, Wagholi") and (await conv_of(db))["context"]["slug"] == "euphoric-blossom-wagholi"


async def test_a_name_two_projects_share_or_no_project_has_opens_neither():
    svc, db, _, _ = await setup()
    await Store(db).projects.insert_one(project(_id="P2", regno="P2", name="EUPHORIC BLOSSOMS", page_slug="euphoric-blossoms-kharadi"))
    conv = {"data": {}, "context": None}
    for text in ("Euphoric Blossomz", "good morning sir", "upper kharadi"):
        assert await project_asks.named(svc, conv, text, "en") is None, text


async def test_when_after_a_person_will_answer_gets_a_new_line_with_no_deadline():
    svc, db, _, _ = await opened()
    await say(svc, "is there a temple inside the society?")
    r = await say(svc, "When")
    assert r["reply"] == "Our consultant will reach you here shortly."
    assert (await say(svc, "ok"))["reply"] in (None, "")


# ---- several messages, one answer to all of them -------------------------------------------------------------------------------------
async def test_three_asks_sent_one_after_the_other_are_all_answered_in_one_reply():
    svc, db, _, _ = await opened()
    r = await say(svc, turns.joined(["Hi", "2 bhk price", "Location?", "Possession", "?"]))
    assert "2 BHK ₹" in r["reply"] and "Euphoric Blossom is in Wagholi" in r["reply"] and "Aug 2030" in r["reply"]


async def test_size_and_budget_in_two_lines_are_read_together():
    svc, db, _, _ = await opened()
    r = await say(svc, turns.joined(["2 bhk", "80 lakh"]))
    assert "within your budget of ₹80 Lakh" in r["reply"]
