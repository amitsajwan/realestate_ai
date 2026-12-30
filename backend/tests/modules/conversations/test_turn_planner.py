"""The WhatsApp turn planner (review item 1.1): the model reads each turn and picks answer / ask / visit / handoff / number; the
fixed questions only fill the gaps. When it fails, or WHATSAPP_TURN_PLANNER is off, the turn goes the old way."""
import pytest

from app.modules.tracking.due import call_by
from app.modules.whatsapp.brain import PLAN, UNDERSTAND

from ..whatsapp.helpers import cfg
from .replay import conv_of, make, say

pytestmark = pytest.mark.asyncio


class Planner:
    """The WhatsApp understanding call returns `plan`; the chat agent's two calls return `intent` and `reply`; anything else fails."""
    def __init__(self, plan, intent=None, reply=None):
        self.plan, self.intent, self.reply, self.calls = plan, intent or {"intent": "question"}, reply, []

    async def json(self, system, user):
        self.calls.append((system, user))
        if system.startswith(UNDERSTAND):
            return self.plan
        if system.startswith("You read one message from a visitor"):
            return self.intent
        if system.startswith("You are the") and self.reply is not None:
            return self.reply
        return None


async def test_a_question_the_planner_reads_as_answer_gets_its_answer_and_no_fixed_question():
    llm = Planner({"who": "buyer", "need": "question", "about": "families", "action": "answer"},
                  reply={"reply": "Wagholi has schools and a growing market.", "question": "Which area of Pune?", "needs_team": False})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "Is Pune east good for families with kids?")
    assert r["reply"].startswith("Wagholi has schools") and "Which area" not in r["reply"]
    told = [u for s, u in llm.calls if s.startswith("You are the")][-1]
    assert "NEXT: none" in told
    assert "no_ask" not in (await conv_of(db))["data"]


async def test_a_visit_in_words_the_rules_do_not_know_is_booked_by_the_plan():
    llm = Planner({"who": "buyer", "need": "person", "about": "seeing the flat", "action": "visit"})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "Can I come and see the flat on Sunday?")
    assert r["reply"].startswith("What time on Sun 4 Oct suits you?")   # a day alone: its hour asked once (18 Dec 2026)
    assert db.get_collection("contacts").docs[0]["visit_request"]["when"] == "Sun 4 Oct"   # and the day is on the lead meanwhile


async def test_a_plan_to_hand_off_goes_to_a_person_with_a_follow_up():
    llm = Planner({"who": "buyer", "need": "person", "about": "negotiation", "action": "handoff"})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "Can you get me a discount from the builder?")
    assert "get a person" in r["reply"]
    assert db.get_collection("contacts").docs[0]["follow_up_due_at"] == call_by(svc.now())


async def test_with_the_planner_off_the_model_is_not_asked_to_plan_and_the_old_turn_runs():
    llm = Planner({"who": "buyer", "need": "person", "about": "seeing the flat", "action": "visit"})
    svc, db, _, _ = make(cfg(turn_planner=False), llm=llm)
    r = await say(svc, "Can I come and see the flat on Sunday?")
    assert all(PLAN.format(actions="x")[:40] not in s for s, _ in llm.calls)
    assert "visit_request" not in (db.get_collection("contacts").docs[0])
    assert r["reply"]


async def test_a_plan_the_model_gets_wrong_is_ignored():
    llm = Planner({"who": "buyer", "need": "homes", "about": "x", "action": "dance"})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "I want to buy a 2 BHK in Wagholi")
    assert r["reply"] and (await conv_of(db))["last_understood"]["action"] is None


def test_the_planner_is_on_by_default_and_can_be_turned_off(monkeypatch):
    from app.modules.whatsapp.config import load
    monkeypatch.delenv("WHATSAPP_TURN_PLANNER", raising=False)
    assert load().turn_planner is True
    monkeypatch.setenv("WHATSAPP_TURN_PLANNER", "false")
    assert load().turn_planner is False


async def test_a_yes_or_ok_while_a_person_is_to_answer_is_not_handed_on_again():
    """15 Dec 2026: "Yes please" and "Alright" after "I'll get a person from our team to answer this here." were each handed on again:
    the same line three times, three notes and three alerts for one ask."""
    llm = Planner({"who": "buyer", "need": "person", "about": "negotiation", "action": "handoff"})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "Can you get me a discount from the builder?")
    assert "get a person" in r["reply"]
    for said in ("Yes please", "Alright", "Thanks"):
        r = await say(svc, said)
        assert not r["reply"]
    notes = [n["text"] for n in db.get_collection("contacts").docs[0].get("notes") or [] if "could not answer" in n["text"]]
    assert len(notes) == 1
    conv = await conv_of(db)
    assert conv["data"]["questions"] == ["Can you get me a discount from the builder?"]


async def test_a_new_question_while_a_person_is_to_answer_is_still_handed_on():
    llm = Planner({"who": "buyer", "need": "person", "about": "negotiation", "action": "handoff"})
    svc, db, _, _ = make(llm=llm)
    await say(svc, "Can you get me a discount from the builder?")
    r = await say(svc, "And can the builder waive the floor rise charges?")
    assert "get a person" in r["reply"]
