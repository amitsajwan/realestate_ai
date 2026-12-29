"""Website chat: a buyer telling us our price is wrong (18 Dec 2026, anonymised). The chat stopped repeating "₹17.15 Lakh to
₹19.95 Lakh (all-inclusive)" after the buyer said it was wrong twice: now a person is told, and the price is not said again."""
import pytest

from app.modules.chat import agent as chat_agent, engine

from .conversations.test_chat_replays import Scripted

pytestmark = pytest.mark.asyncio


def on_the_page() -> dict:
    d = engine.new_data()
    d.update(greeted=True, tx="buy", page={"kind": "project", "name": "Sample Heights"})
    return d


async def test_a_price_complaint_asks_a_person_to_check_and_alerts_the_team_even_after_an_earlier_hand_off():
    d = on_the_page()
    d.update(needs_you_sent=True, handed_off=True)
    t = await chat_agent.turn(d, "the costing shown by you for inventories is wrong", Scripted({"intent": "question"}))
    assert "won't guess" in t.reply and t.needs_human and t.notify_needs_you
    assert d["questions"][-1].startswith("Price complaint")
    assert "Share your mobile number" in t.reply   # no number yet: the only way the team can confirm it


async def test_after_a_price_complaint_the_model_s_price_is_not_said_again():
    d = on_the_page()
    d.update(price_doubt=True, phone="+919876543210", lead_done=True)
    llm = Scripted({"intent": "question"}, {"reply": "1 BHK here is priced ₹17.15 Lakh to ₹19.95 Lakh. The team will confirm it.",
                                            "question": "", "needs_team": False})
    t = await chat_agent.turn(d, "so is 1 bhk ₹17.15 Lakh to ₹19.95 Lakh or not?", llm)
    assert "₹" not in t.reply and "Lakh" not in t.reply


@pytest.mark.parametrize("phone, told", [("+919876543210", "Our consultant team will call you back."),
                                         (None, "Please share your mobile number and our consultant team will call you back.")])
async def test_a_direct_message_asking_for_a_call_is_never_asked_for_a_time(phone, told):
    d = engine.new_data()
    d["phone"] = phone
    t = await chat_agent.turn(d, "can someone call me", Scripted({"intent": "human"}), channel="instagram")
    assert t.reply.startswith(told) and "time" not in t.reply.lower()
