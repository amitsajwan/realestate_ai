"""The website chat's reply may say what the buyer mind checked for the lead, as WhatsApp's does (18 Dec 2026 review)."""
import pytest

from app.modules.chat import service as chat_service

from .test_chat_pages import IVARA, REPLY_OK, PromptLLM, service, talk

pytestmark = pytest.mark.asyncio

PAGE = {"page": "project", "project": "godrej-ivara-kharadi"}
FACT = "Published prices (indicative, not a quote): 2 BHK from 85 lakh on the builder's website, 10 Dec"


@pytest.fixture
def facts():
    asked = []

    async def chat_facts(db, lead_id):
        asked.append(lead_id)
        return [FACT] if lead_id else []
    chat_service.configure(brief_facts=chat_facts)
    yield asked
    chat_service.configure(brief_facts=None)


async def test_a_website_lead_asking_again_gets_a_reply_told_what_was_checked_for_them(facts):
    llm = PromptLLM({"intent": "chat"}, REPLY_OK)
    s = await service(llm, agent=True, projects=[IVARA])
    await talk(s, ["hi", "price sheet", "9876543210", "yes"], context=PAGE)
    r = (await talk(s, ["what is the price for 2 bhk now?"], context=PAGE))[0]
    assert not r["reply"].startswith("Done.")   # a question after the unasked call offer books no call
    reply_prompts = [sys + user for sys, user in llm.calls[1::2]]
    assert FACT in reply_prompts[-1]


async def test_a_visitor_without_a_number_is_never_looked_up(facts):
    llm = PromptLLM({"intent": "chat"}, REPLY_OK)
    s = await service(llm, agent=True, projects=[IVARA])
    await talk(s, ["what is the price for 2 bhk now?"], context=PAGE)
    assert facts == [] and all(FACT not in sys + user for sys, user in llm.calls)
