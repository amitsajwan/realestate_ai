"""Website chat and the LLM-led turn (chat/agent.py), replayed from the 5 Dec 2026 review (anonymised)."""
import pytest

from app.modules.chat import agent as chat_agent, engine

from ..fakes import reviewing

pytestmark = pytest.mark.asyncio


class Scripted:
    """The two agent.py calls in turn: what the model 'understood', then its reply. Keeps what each was told."""
    def __init__(self, understand, reply=None):
        self.understand, self.reply, self.calls = understand, reply or {"reply": "Okay.", "question": "Which area?", "needs_team": False}, []

    async def json(self, system, user):
        if reviewing(system):
            return None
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


# ---- 1.11 website chats that are chats ----------------------------------------------------------------------------------------------
async def test_opening_the_widget_is_not_a_chat_until_the_visitor_types_something():
    """53 sessions in a week held 3 chats: the widget sends "hi" on opening, and the note beside the button saves a session."""
    from ..test_chat_pages import service, talk
    s = await service(projects=[])
    await talk(s, ["hi"], sid="session-opened-only-0001")
    await talk(s, ["hi", "2 BHK in Kharadi under 80 lakh"], sid="session-real-chat-00002")
    listed = await s.conversations("HOUSE")
    assert [c["id"] for c in listed] == ["at-00002"]


async def test_a_project_page_says_what_it_knows_before_it_asks_for_the_number():
    """All 3 real chats stopped at "share your mobile number", asked before the chat had said anything of use."""
    from ..test_chat_pages import IVARA, IVARA_SAYS, service, talk
    s = await service(agent=True, projects=[IVARA])
    r = (await talk(s, ["hi", "Site visit"], context={"page": "project", "project": "godrej-ivara-kharadi"}))[-1]
    assert r["reply"].index(IVARA_SAYS) < r["reply"].index("Share your mobile number")


async def test_messages_the_website_chat_joined_reach_the_model_whole_and_are_read_together():
    """The page sends what was written within five seconds as one message, a line each (frontend lib/site/chatWait.ts)."""
    d, llm = engine.new_data(), Scripted({"intent": "homes"})
    d["greeted"] = True
    await chat_agent.turn(d, "2 bhk\n80 lakh\nWakad", llm)
    assert (d["bhk"], d["budget_max"], d["locality"]) == (2, 8000000, "Wakad")
    assert "MESSAGE:\n2 bhk\n80 lakh\nWakad" in llm.calls[0][1] and "a line each" in llm.calls[0][0]


async def test_a_number_sent_right_after_a_question_is_still_the_lead_s_number():
    from ..test_chat_pages import service, talk
    s = await service(projects=[])
    r = (await talk(s, ["hi", "2 bhk price in Wakad\n98765 40012"], sid="session-joined-number-1"))[-1]
    assert r["reply"] and "98765" in str((await s.sessions.find_one({"_id": "session-joined-number-1"}))["data"])
