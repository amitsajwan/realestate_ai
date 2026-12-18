"""Junk in the website chat (18 Dec 2026 review): a made-up number is no lead, and a crawler gets no reply worth a model call."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.chat import router as chat_router
from app.platform.text import made_up_mobile

from .test_chat_booking import IVARA, PAGE, lead, service, talk


def test_a_number_of_one_digit_repeated_is_made_up_and_a_real_series_number_is_not():
    assert made_up_mobile("9999999999") and made_up_mobile("+919000000000")
    assert not made_up_mobile("+919800000001") and not made_up_mobile("9822012345")


async def test_a_made_up_number_is_asked_again_and_makes_no_lead():
    s = await service(agent=True, projects=[IVARA])
    r = (await talk(s, ["hi", "price sheet", "9999999999"], context=PAGE))[-1]
    assert r["reply"].startswith("That number doesn't look complete.")
    assert await lead(s) is None


class Counting:
    calls = 0

    async def message(self, *a, **k):
        Counting.calls += 1
        return {"reply": "hello"}


def test_a_crawler_gets_an_empty_reply_and_the_chat_is_never_asked():
    app = FastAPI()
    app.include_router(chat_router.router, prefix="/chat")
    app.dependency_overrides[chat_router.get_service] = Counting
    client = TestClient(app)
    body = {"session_id": "session-junk-abcdef1234", "agent_slug": "avasetu", "message": "hi"}
    r = client.post("/chat/message", json=body, headers={"user-agent": "facebookexternalhit/1.1"})
    assert r.status_code == 200 and r.json()["reply"] == "" and Counting.calls == 0
    r = client.post("/chat/message", json=body, headers={"user-agent": "Mozilla/5.0 (Linux; Android 14) Chrome/131"})
    assert r.json()["reply"] == "hello" and Counting.calls == 1
