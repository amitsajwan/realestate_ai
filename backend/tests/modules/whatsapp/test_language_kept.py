"""The chat's language holds for every reply (18 Dec 2026 review): a short 'loan?' after Marathi was answered in English, because a
few replies read the language of that one message rather than the chat's."""
import pytest

from app.modules.knowledge.reply import detect_language

from .helpers import make, say

pytestmark = pytest.mark.asyncio


async def test_a_short_question_in_a_marathi_chat_is_answered_in_marathi():
    svc, db, _, clock = make()
    await say(svc, "Kharadi madhe 2 bhk flat aahe ka?")
    r = await say(svc, "loan?")
    assert r["reply"].startswith("Aamhi loan det nahi.")


def test_english_with_a_word_hindi_also_uses_is_still_english():
    assert detect_language("Is it near the door of the station?") == "en"
    assert detect_language("I want 2 bhk ka flat") == "en"
    assert detect_language("kitna hai") == "hinglish"
