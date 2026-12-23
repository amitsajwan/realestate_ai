"""The second look at a written reply (knowledge/review.py; owner, 23 Dec 2026: "have we checked facts, also evaluated them")."""
from types import SimpleNamespace

import pytest

from app.modules.chat import agent as chat_agent, engine
from app.modules.knowledge import review
from app.modules.whatsapp import adapters
from app.platform.text import model_text

from ..fakes import reviewing

GOOD = {"supported": True, "answers": True, "why": ""}
OFF = {"supported": True, "answers": False, "why": "they asked about possession, the reply is about parking"}
FACTS = ["Green Park is in Wagholi.", "1 BHK ₹24 Lakh to ₹30 Lakh, 2 BHK ₹38 Lakh to ₹44 Lakh.", "Possession is filed for August 2030.",
         "Covered parking is included."]


class Model:
    """Gives `drafts` in turn to whoever writes and `verdicts` in turn to whoever reviews."""
    def __init__(self, drafts, verdicts=(), understand=None):
        self.drafts, self.verdicts, self.understand = list(drafts), list(verdicts), understand
        self.wrote, self.reviewed = [], []

    async def json(self, system, user):
        if reviewing(system):
            self.reviewed.append(user)
            return self.verdicts.pop(0) if self.verdicts else None
        if system.startswith("You read one message"):
            return self.understand
        self.wrote.append(user)
        return self.drafts.pop(0) if self.drafts else None


def ground():
    return SimpleNamespace(subject="Green Park", facts=FACTS, faq=[], links={})


async def ask(model, text="When is possession?", checks=None):
    return await adapters.facts_reply(text, ground(), "en", model, "", checks)


async def test_a_reply_the_reviewer_passes_is_sent_and_the_reviewer_saw_question_facts_and_draft():
    checks, m = [], Model([{"reply": "Possession is filed for August 2030."}], [GOOD])
    assert await ask(m, checks=checks) == "Possession is filed for August 2030."
    assert checks == [{"status": "ok"}]
    assert "When is possession?" in m.reviewed[0] and "Covered parking" in m.reviewed[0] and "August 2030" in m.reviewed[0]


async def test_a_reply_that_does_not_answer_is_written_once_more_with_the_reason():
    checks, m = [], Model([{"reply": "Covered parking is included."}, {"reply": "Possession is filed for August 2030."}], [OFF, GOOD])
    assert await ask(m, checks=checks) == "Possession is filed for August 2030."
    assert checks[0]["status"] == "rewritten" and "possession" in checks[0]["why"]
    assert "WHAT WAS WRONG: they asked about possession" in m.wrote[1]


async def test_a_reply_refused_twice_is_never_sent():
    checks, m = [], Model([{"reply": "Covered parking is included."}] * 3, [OFF, OFF, OFF])
    assert await ask(m, checks=checks) is None
    assert checks[0]["status"] == "held" and len(m.wrote) == 2


@pytest.mark.parametrize("verdict", [None, {}, {"supported": "yes", "answers": True}])
async def test_without_a_readable_verdict_the_code_checks_stand_alone(verdict):
    checks, m = [], Model([{"reply": "Possession is filed for August 2030."}], [verdict])
    assert await ask(m, checks=checks) and checks == [{"status": "unchecked"}]


async def test_a_refused_reply_is_not_sent_because_the_reviewer_went_away():
    m = Model([{"reply": "Covered parking is included."}, {"reply": "Parking is included, covered."}], [OFF])
    assert await ask(m) is None


async def test_a_real_price_said_of_the_wrong_size_is_refused_by_code_and_put_right():
    m = Model([{"reply": "A 1 BHK here is ₹38 Lakh to ₹44 Lakh."}, {"reply": "A 1 BHK here is ₹24 Lakh to ₹30 Lakh."}], [GOOD])
    assert await ask(m, "1 bhk price?") == "A 1 BHK here is ₹24 Lakh to ₹30 Lakh."
    assert "2 BHK price in the facts, not the 1 BHK price" in m.wrote[1] and len(m.reviewed) == 1


@pytest.mark.parametrize("said", [
    "A 2 BHK is ₹38 Lakh to ₹44 Lakh.",
    "₹24 Lakh for a 1 BHK and ₹38 Lakh for a 2 BHK.",
    "1 and 2 BHK homes start from ₹24 Lakh.",
    "1 BHK and 2 BHK homes start from ₹24 Lakh.",
    "Prices go from ₹24 Lakh to ₹44 Lakh.",
    "1 BHK से ₹24 लाख, 2 BHK ₹38 लाख.",
    "A 1 BHK fits your ₹44 Lakh.",            # their own budget, see below
    "A 2 BHK is ₹41 Lakh.",                    # not a figure of ours: valid_text's to refuse
])
def test_a_price_said_of_its_own_size_is_fine(said):
    assert review.wrong_size_price(said, "\n".join(FACTS), "my budget is 44 lakh") == ""


def test_the_other_way_round_is_not():
    for said in ("₹24 Lakh for a 2 BHK.", "2 BHK from ₹24 Lakh", "2 BHK ₹24 लाख"):
        assert "1 BHK price" in review.wrong_size_price(said, "\n".join(FACTS))


async def test_a_reply_given_as_a_list_is_never_sent_with_its_brackets():
    """Dec 2026: a buyer was sent "['2 chi site visit karaycha aahe, ...']"."""
    assert model_text(["Possession is filed for August 2030.", " Parking is included."]) == "Possession is filed for August 2030. Parking is included."
    assert model_text({"a": 1}) == model_text(None) == ""
    got = await ask(Model([{"reply": ["Possession is filed for", "August 2030."]}], [GOOD]))
    assert got == "Possession is filed for August 2030."


# ---- the buyer conversation (chat/agent.py) ----------------------------------------------------------------------------------------
async def say(model, text, channel="message"):
    d = engine.new_data()
    d.update(greeted=True, phone="+919800000000", lead_done=True)
    t = await chat_agent.turn(d, text, model, None, history=[], channel=channel)
    return t, d


async def test_a_buyer_reply_refused_twice_becomes_a_hand_off_with_nothing_of_it_said():
    m = Model([{"reply": "You can check any project on MahaRERA.", "question": "", "needs_team": False}] * 2, [OFF, OFF], {"intent": "question"})
    t, d = await say(m, "Is there a school near the site?")
    assert "MahaRERA" not in t.reply and t.needs_human and d["reply_check"]["status"] == "held"
    assert d["missing"] == ["Is there a school near the site?"]


async def test_saying_we_do_not_have_it_is_an_honest_answer():
    m = Model([{"reply": "We do not have that yet.", "question": "", "needs_team": True}], [OFF], {"intent": "question"})
    t, d = await say(m, "Is there a school near the site?")
    assert "We do not have that yet." in t.reply and d["reply_check"]["status"] == "ok"


async def test_a_reply_that_states_nothing_is_not_reviewed():
    m = Model([{"reply": "No problem.", "question": "", "needs_team": False}], [OFF], {"intent": "skip"})
    t, d = await say(m, "leave it")
    assert m.reviewed == [] and d["reply_check"]["status"] == "no_claim" and "No problem." in t.reply


async def test_a_fact_that_only_shares_words_with_the_question_is_not_given_as_the_answer():
    from app.modules.knowledge.grounding import Grounding
    g = Grounding(subject="Green Park", facts=FACTS)
    checks = []
    r = await adapters.grounded_answer("Is parking included?", g, Model([], [OFF]), checks=checks)
    assert not r.confident and "Covered" not in r.text and checks[0]["status"] == "held"
    assert (await adapters.grounded_answer("Is parking included?", g, None)).confident
