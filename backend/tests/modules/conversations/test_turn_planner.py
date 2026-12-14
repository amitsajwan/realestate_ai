"""The WhatsApp turn planner (review item 1.1): the model reads each turn and picks answer / ask / visit / handoff / number; the
fixed questions only fill the gaps. When it fails, or WHATSAPP_TURN_PLANNER is off, the turn goes the old way."""
import pytest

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
    assert "on Sun 4 Oct" in r["reply"] and "call you" in r["reply"] and "fix the time" in r["reply"]
    assert db.get_collection("contacts").docs[0]["visit_request"]["when"] == "Sun 4 Oct"


async def test_a_plan_to_hand_off_goes_to_a_person_with_a_follow_up():
    llm = Planner({"who": "buyer", "need": "person", "about": "negotiation", "action": "handoff"})
    svc, db, _, _ = make(llm=llm)
    r = await say(svc, "Can you get me a discount from the builder?")
    assert "get a person" in r["reply"]
    assert db.get_collection("contacts").docs[0]["follow_up_due_at"] == svc.now()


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
