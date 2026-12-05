"""Website chat and the LLM-led turn (chat/agent.py), replayed from the 5 Dec 2026 review (anonymised)."""
import pytest

from app.modules.chat import agent as chat_agent, engine

pytestmark = pytest.mark.asyncio


class Scripted:
    """The two agent.py calls in turn: what the model 'understood', then its reply. Keeps what each was told."""
    def __init__(self, understand, reply=None):
        self.understand, self.reply, self.calls = understand, reply or {"reply": "Okay.", "question": "Which area?", "needs_team": False}, []

    async def json(self, system, user):
        self.calls.append((system, user))
        return self.understand if len(self.calls) % 2 == 1 else self.reply


def asked_area() -> dict:
    d = engine.new_data()
    d.update(greeted=True, tx="buy", asked="locality", asks={"locality": 1})
    return d


async def test_the_model_s_area_is_kept_only_as_a_pune_place_spelt_our_way():
    d = asked_area()
    await chat_agent.turn(d, "Kamshey Na Plots", Scripted({"intent": "answer", "locality": "Kamshey Na Plots"}), channel="message")
    assert d["locality"] == "Kamshet"


async def test_words_that_are_no_place_are_not_an_area_and_the_question_comes_again():
    d = asked_area()
    llm = Scripted({"intent": "answer", "locality": "I Think This Is A Wrong Number Sorry"})
    await chat_agent.turn(d, "I think this is a wrong number sorry", llm, channel="message")
    assert d["locality"] is None
    told = llm.calls[-1][1]
    assert "could not find the place they wrote" in told
