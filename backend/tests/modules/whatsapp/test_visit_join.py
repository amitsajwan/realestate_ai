"""A buyer who taps WhatsApp on a project page: the site visit before it becomes their WhatsApp lead's, so Visits shows them as a
lead (tracking/taps.py; owner, 5 Dec 2026: "I am not seeing in visits if it became a lead ... when the person clicks WhatsApp")."""
from datetime import timedelta

import pytest

from .helpers import NOW, make, say

pytestmark = pytest.mark.asyncio

ASK = "Hi, please send today's price sheet and floor plans for Gera Island (page gera-island-kharadi)"
PAGE = "/projects/gera-island-kharadi"


def ev(anon, type_="page_view", path=PAGE, ago=timedelta(minutes=3), **kw):
    return {"agent_id": "OWNER", "anon_id": anon, "contact_id": None, "type": type_, "path": path, "ts": NOW - ago, **kw}


async def run(*events):
    svc, db, _, _ = make()
    for e in events:
        await db.get_collection("events").insert_one(e)
    await say(svc, ASK)
    lead = await db.get_collection("contacts").find_one({"source": "whatsapp"})
    joined = {e["anon_id"] for e in await db.get_collection("events").find({"contact_id": lead["_id"]}).to_list(100)}
    return lead, joined


async def test_the_browser_that_tapped_whatsapp_on_the_page_becomes_the_whatsapp_leads_visit():
    lead, joined = await run(ev("a1", ago=timedelta(minutes=6)), ev("a1", "whatsapp_click", PAGE + "?x=1"), ev("other", path="/projects/elsewhere"))
    assert joined == {"a1"} and "a1" in lead["anon_ids"]


async def test_two_browsers_tapping_the_same_page_join_neither():
    _, joined = await run(ev("a1", "whatsapp_click"), ev("a2", "whatsapp_click", ago=timedelta(minutes=5)))
    assert joined == set()


async def test_an_old_tap_a_robot_or_our_own_browser_is_not_the_buyer():
    _, joined = await run(ev("old", "whatsapp_click", ago=timedelta(minutes=40)), ev("bot", "whatsapp_click", robot=True),
                          ev("us", "whatsapp_click", staff=True))
    assert joined == set()


async def test_a_browser_that_is_already_another_leads_stays_theirs():
    svc, db, _, _ = make()
    await db.get_collection("contacts").insert_one({"_id": "form", "agent_id": "OWNER", "anon_ids": ["a1"], "phone": "+919800000001",
                                                    "created_at": NOW - timedelta(days=2), "stage": "new"})
    await db.get_collection("events").insert_one(ev("a1", "whatsapp_click"))
    await say(svc, ASK)
    assert (await db.get_collection("events").find_one({"anon_id": "a1"}))["contact_id"] is None


async def test_a_tap_on_the_projects_pune_address_joins_its_whatsapp_lead():
    """Project pages live at /pune/<place>/<slug> since 4 Dec 2026; a tap there joins as one on the old /projects/<slug> does
    (taps.py reads the page through core/paths.project_slug)."""
    lead, joined = await run(ev("a1", ago=timedelta(minutes=6), path="/pune/kharadi/gera-island-kharadi"),
                             ev("a1", "whatsapp_click", "/pune/kharadi/gera-island-kharadi?utm_source=google"))
    assert joined == {"a1"} and "a1" in lead["anon_ids"]


async def test_a_price_sheet_tap_on_the_pune_address_joins_its_whatsapp_lead():
    """The project page's "Price sheet + plans on WhatsApp" tap is stored as its whatsapp_click (tracking/service.STORED_AS)."""
    lead, joined = await run(ev("a1", "whatsapp_click", "/pune/kharadi/gera-island-kharadi", cta="price_sheet"))
    assert joined == {"a1"}
