"""The chat says a project page's own prices, and finds out the size and budget before it hands a buyer to the team (owner
2026-11-30, after reading the chats: "finding what user needs, budget etc"). On 18 Nov the chat answered "What are the prices?"
beside Kohinoor Riverdale's page, which showed 2 BHK from ₹97.5 L, with "the prices are not listed here"; on 26 Nov "ongoing
projects in Chinchwad" went to the team with nothing known of what the buyer wanted."""
from datetime import datetime

import pytest

from app.modules.areastats import prices as area_prices
from app.modules.chat import phrases

from .test_chat_pages import IVARA, NOW, PromptLLM, service, talk

pytestmark = pytest.mark.asyncio
PAGE = {"page": "project", "project": "godrej-ivara-kharadi"}
PRICED = {**IVARA, "prices": {"at": datetime(2026, 10, 27, 13, 0), "rows": [
    {"bhk": "2 BHK", "from_inr": 9_750_000, "sources": [{"site": "a property site", "url": "https://example.test/a", "quote": "2 BHK ₹97.5 L onwards"}]},
    {"bhk": "3 BHK", "from_inr": 12_000_000, "sources": [{"site": "a property site", "url": "https://example.test/a", "quote": "3 BHK ₹1.2 Cr onwards"}]}]}}
SHEET_LINE = "Share your mobile number and the Avasetu team will WhatsApp you today's price sheet and floor plans."


async def test_a_project_page_s_prices_reach_the_chat_as_the_page_shows_them():
    s = await service(projects=[PRICED])
    got = await area_prices.for_chat(s.db, "godrej-ivara-kharadi", NOW)
    # the sites quoted ₹97.5 L and ₹1.2 Cr before taxes; the page and the chat say them all inclusive (2026-12-11), and the
    # chat says the taxes are ours, not the site's (2026-12-18: it called a bare agreement price "all-inclusive")
    assert got == {"lines": ["2 BHK from ₹1.09 Cr", "3 BHK from ₹1.35 Cr"],
                   "said": "all-inclusive with GST and stamp duty added by us to the sites' prices, checked on 27 Oct 2026"}


async def test_an_agent_s_price_sheet_for_the_project_leads_over_the_sites_prices():
    s = await service(projects=[PRICED])
    s.db.get_collection("listings").docs.append({"_id": "L1", "rera_no": "P52100000001", "status": "live", "transaction": "sale",
                                                 "configurations": [{"bhk": 3, "price_inr": 22_500_000}, {"bhk": 4, "price_inr": 31_000_000}]})
    got = await area_prices.for_chat(s.db, "godrej-ivara-kharadi", NOW)
    assert got == {"lines": ["3 BHK from ₹2.25 Cr", "4 BHK from ₹3.1 Cr"], "said": "from the price sheet on this page"}


async def test_an_all_inclusive_price_sheet_tells_the_chat_the_taxes_are_in_it():
    s = await service(projects=[PRICED])
    s.db.get_collection("listings").docs.append({"_id": "L1", "rera_no": "P52100000001", "status": "live", "transaction": "sale",
                                                 "price_all_in": True, "configurations": [{"bhk": 2, "price_inr": 8_400_000}]})
    got = await area_prices.for_chat(s.db, "godrej-ivara-kharadi", NOW)
    assert got["said"].startswith("all-inclusive (GST, stamp duty and registration included)")


async def test_a_page_with_no_prices_gives_the_chat_none():
    s = await service(projects=[IVARA])
    assert await area_prices.for_chat(s.db, "godrej-ivara-kharadi", NOW) is None


async def test_the_model_is_given_the_page_s_prices_when_a_buyer_asks_what_it_costs():
    llm = PromptLLM({"intent": "question"}, {"reply": "2 BHK starts at ₹1.09 Cr here.", "question": "", "needs_team": False})
    s = await service(llm=llm, agent=True, projects=[PRICED])
    r = (await talk(s, ["hi", "What are the prices?"], context=PAGE))[-1]
    told = llm.calls[-1][1]
    assert "Prices shown on this page (all-inclusive with GST and stamp duty added by us to the sites' prices, checked on 27 Oct 2026; today's price can differ): 2 BHK from ₹1.09 Cr; 3 BHK from ₹1.35 Cr." in told
    assert r["reply"].startswith("2 BHK starts at ₹1.09 Cr here.")   # an answer, not "not listed here" and a hand-off
    assert "Share your mobile number" not in r["reply"]


async def test_tapping_price_sheet_says_the_page_s_prices_and_asks_the_size_and_budget_before_the_number():
    s = await service(agent=True, projects=[PRICED])
    r = (await talk(s, ["hi", "Price sheet & floor plans"], context=PAGE))[-1]
    assert r["reply"] == ("Godrej Ivara on this page: 2 BHK from ₹1.09 Cr; 3 BHK from ₹1.35 Cr "
                          "(all-inclusive with GST and stamp duty added by us to the sites' prices, checked on 27 Oct 2026; today's price can differ). "
                          + phrases.say("need_size_budget"))
    assert "Share your mobile number" not in r["reply"]
    assert r["quick_replies"][:2] == ["1 BHK", "2 BHK"] and r["quick_replies"][-1] == "Not now"


async def test_the_answer_to_the_size_question_hands_off_with_the_price_sheet_line_and_keeps_the_size_and_budget():
    s = await service(agent=True, projects=[PRICED])
    r = (await talk(s, ["hi", "Price sheet & floor plans", "2 BHK, around 1 crore"], context=PAGE))[-1]
    assert r["reply"].startswith(SHEET_LINE) and phrases.say("consent") in r["reply"]
    data = (await s.sessions.find_one({"_id": "session-pages-abcdef12"}))["data"]
    assert data["bhk"] == 2 and data["budget_max"] == 10_000_000 and data["handed_off"]


async def test_skipping_the_size_question_still_hands_off_once():
    s = await service(agent=True, projects=[PRICED])
    replies = [r["reply"] for r in await talk(s, ["hi", "Price sheet & floor plans", "Not now"], context=PAGE)]
    assert replies[-1].startswith(SHEET_LINE)
    assert sum(phrases.say("need_size_budget") in x for x in replies) == 1


async def test_a_question_the_model_cannot_answer_asks_the_size_and_budget_once_then_goes_to_the_team():
    llm = PromptLLM({"intent": "question"}, {"reply": "I do not have the list of ongoing projects in Chinchwad.", "question": "", "needs_team": True})
    s = await service(llm=llm, agent=True)
    first, second = (await talk(s, ["hi", "i need the data of ongoing projects in chinchwad", "2 BHK under 80 lakh"]))[1:]
    assert first["reply"] == "I do not have the list of ongoing projects in Chinchwad. " + phrases.say("need_size_budget")
    assert "Share your mobile number" not in first["reply"]
    assert "Share your mobile number" in second["reply"]


async def test_a_buyer_who_asks_for_a_call_is_handed_off_at_once():
    llm = PromptLLM({"intent": "human"}, {"reply": "Sure.", "question": "", "needs_team": True})
    s = await service(llm=llm, agent=True, projects=[PRICED])
    r = (await talk(s, ["hi", "Pls call me right now"], context=PAGE))[-1]
    assert "Share your mobile number" in r["reply"] and phrases.say("need_size_budget") not in r["reply"]


def test_the_new_sentences_are_written_in_all_five_languages():
    for key in ("page_prices", "need_size_budget", "need_bhk", "need_budget"):
        assert set(phrases.P[key]) == set(phrases.LANGS), key


async def test_asking_for_the_floor_plans_on_a_page_that_has_them_links_them_once():
    # 5 Dec 2026 review: buyers were promised the plans by the team while the page held them
    with_plans = {**IVARA, "profile": {"at": NOW, "highlights": [], "photos": [],
                                       "plans": [{"path": "profiles/ivara/plan.jpg", "source": "builder", "alt": "2 BHK plan"}]}}
    s = await service(projects=[with_plans])
    path = "/pune/kharadi/godrej-ivara-kharadi"
    r = (await talk(s, ["hi", "Please send the floor plans"], context=PAGE, path=path))[-1]
    assert "The floor plans of Godrej Ivara are on this page:" in r["reply"] and r["reply"].endswith("/godrej-ivara-kharadi#floor-plans")
    again = (await talk(s, ["floor plans please"], context=PAGE, path=path))[-1]
    assert "are on this page" not in again["reply"]


async def test_a_page_without_plans_gets_no_link():
    s = await service(projects=[IVARA])
    r = (await talk(s, ["hi", "Please send the floor plans"], context=PAGE, path="/pune/kharadi/godrej-ivara-kharadi"))[-1]
    assert "are on this page" not in r["reply"]


async def test_a_size_sites_price_far_apart_is_not_quoted_and_the_chat_says_the_team_will_confirm_it():
    # Namrata Vasudha (2026-12-18): one site's 1 BHK at half another's was told to buyers as the all-inclusive price
    disputed = {**IVARA, "prices": {**PRICED["prices"], "seen": [
        {"bhk": "2 BHK", "from_inr": 16_500_000, "site": "another site", "url": "https://example.test/b",
         "quote": "2 BHK ₹1.65 Cr all inclusive"}]}}
    s = await service(projects=[disputed])
    got = await area_prices.for_chat(s.db, "godrej-ivara-kharadi", NOW)
    assert got["lines"] == ["3 BHK from ₹1.35 Cr"]
    assert got["disputed"] == ["2 BHK"]
    assert got["said"].endswith("; sites list very different prices for the 2 BHK, so the team will confirm that price")
