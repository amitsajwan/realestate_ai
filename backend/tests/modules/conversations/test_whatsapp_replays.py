"""WhatsApp replays from the 5 Dec 2026 chat review (anonymised). Each test is one way a real chat went wrong."""
import pytest

from app.modules.whatsapp.brain import NOT_IN_POST, PERSON_WILL_ANSWER

from .replay import GUIDE_PLANS, conv_of, make, say

pytestmark = pytest.mark.asyncio


# ---- 1.2 the wrong fallback -----------------------------------------------------------------------------------------------------
async def test_a_question_a_loosely_matched_guide_cannot_answer_gets_a_person_and_no_guide_link():
    """'Maitri Meadows floor plan' shared two words with a guide, and got "Our post does not cover that" with the guide's link."""
    svc, db, _, _ = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    r = await say(svc, "Maitri Meadows floor plan please")
    assert NOT_IN_POST["en"] not in r["reply"]
    assert PERSON_WILL_ANSWER["en"] in r["reply"]
    assert "guides/upper-kharadi" not in r["reply"]
    conv = await conv_of(db)
    assert conv["needs_human"] is True and "tasks" not in conv
    lead = db.get_collection("contacts").docs[0]
    assert lead["follow_up_due_at"] == svc.now() and "Maitri Meadows floor plan" in lead["notes"][-1]["text"]


async def test_every_later_question_we_cannot_answer_tells_the_agent_again():
    svc, db, _, clock = make()
    db.get_collection("content_calendar").docs.append(dict(GUIDE_PLANS))
    await say(svc, "Maitri Meadows floor plan please")
    await say(svc, "And the floor plan of the corner flat, with balcony?")
    kinds = [n["kind"] for n in db.get_collection("notifications").docs]
    assert kinds.count("whatsapp_needs_you") == 2
