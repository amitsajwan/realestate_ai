"""Website chat repeating itself (chat/agent.py), replayed from a chat of 18 Dec 2026 (anonymised): once the number was in,
"ok" and "ok" each got "The team has your message" again, "the prices on this page were checked on 14 Dec" came twice, and
the size was asked of a buyer who had just said "1 BHK"."""
import pytest

from app.modules.chat import agent as chat_agent, engine
from app.modules.chat.phrases import say

from .test_chat_replays import Scripted

pytestmark = pytest.mark.asyncio

CHECKED = "The prices on this page were checked last week, and may have changed since."
HISTORY = [{"role": "user", "text": "the costing shown by you is wrong"},
           {"role": "bot", "text": f"{CHECKED} I can get you the current price sheet for this project."},
           {"role": "user", "text": "1 bhk"}]


def handed_with_number() -> dict:
    d = engine.new_data()
    d.update(greeted=True, tx="buy", bhk=1, phone="+919876543210", lead_done=True, consent_shown=True, handed_off=True,
             needs_human=True, needs_you_sent=True, turn_no=8)
    return d


async def test_after_the_number_ok_and_ok_get_one_short_close_then_nothing_never_the_same_line():
    d = handed_with_number()
    d["handoff_acked"] = True
    llm = Scripted({"intent": "chat"})
    first = await chat_agent.turn(d, "ok", llm, history=HISTORY)
    second = await chat_agent.turn(d, "ok", llm, history=HISTORY)
    third = await chat_agent.turn(d, "thanks", llm, history=HISTORY)
    assert first.reply == say("close", "en") and second.reply == "" and third.reply == ""
    assert llm.calls == []   # nothing to ask a model about


async def test_the_team_has_your_message_is_said_once_and_a_later_question_gets_another_sign_it_landed():
    d = handed_with_number()
    first = chat_agent._handoff(d, chat_agent.WEB, "")
    later = chat_agent._handoff(d, chat_agent.WEB, "")
    assert "has your message" in first.reply and "has your message" not in later.reply and later.reply == say("passed_on", "en")


async def test_a_sentence_already_said_in_other_words_is_not_said_again():
    d = handed_with_number()
    d["handoff_acked"] = True
    llm = Scripted({"intent": "question"},
                   {"reply": "The prices listed on this page were checked last week and may differ from the builder's site. "
                             "The builder's site is the place to confirm today's price.", "question": "", "needs_team": True})
    t = await chat_agent.turn(d, "and what does the builder say?", llm, history=HISTORY)
    assert "checked last week" not in t.reply and "confirm today's price" in t.reply


async def test_the_size_is_not_asked_again_once_they_said_it():
    d = engine.new_data()
    d.update(greeted=True, tx="buy", bhk=1, asked="budget")
    llm = Scripted({"intent": "chat"}, {"reply": "Good choice for a first home.", "question": "Which size (BHK) are you looking for?",
                                        "needs_team": False})
    t = await chat_agent.turn(d, "hmm", llm, history=HISTORY)
    assert "BHK" not in t.reply and "Which size" not in (t.follow_up or "")
