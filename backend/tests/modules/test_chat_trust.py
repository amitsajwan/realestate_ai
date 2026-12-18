"""Website chat (chat/engine.py, chat/agent.py): asking whether a project is genuine is a fair question, not abuse (18 Dec 2026)."""
import pytest

from app.modules.chat import engine
from app.modules.chat.phrases import say

pytestmark = pytest.mark.asyncio


async def test_asking_if_a_project_is_fake_gets_the_trust_answer_and_a_person_not_the_rude_message_reply():
    d = engine.new_data()
    d.update(greeted=True)
    t = await engine.turn(d, "is this project fake? is the builder genuine?", None)
    assert t.reply.startswith(say("trust", "en")[:30]) and t.needs_human
    assert say("abuse", "en")[:30] not in t.reply


async def test_an_insult_still_gets_the_calm_reply():
    d = engine.new_data()
    d.update(greeted=True)
    t = await engine.turn(d, "you are a liar", None)
    assert t.reply.startswith(say("abuse", "en")[:30])
