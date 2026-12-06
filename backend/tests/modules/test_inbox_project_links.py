"""Each conversation in Studio's messages names its project page (owner 2026-12-06: "messages don't have the link of projects ...
we see leads, but I never understand what it is about and how to find more"). inbox/service.py `_with_projects`."""
from datetime import datetime

import pytest

from app.modules.inbox.service import InboxService, lead_slug

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 6, 5, 30)
OWNER = "OWNER"


async def make():
    db = FakeDb()
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": OWNER, "slug": "avasetu"})
    await db.get_collection("projects").insert_one({"_id": "PR1260002500123", "name": "7 AVENUE", "locality": "wagholi",
                                                    "page_slug": "7-avenue-wagholi"})
    await db.get_collection("projects").insert_one({"_id": "P52100051661", "name": "Nivaan Legacy", "locality": "wagholi",
                                                    "page_slug": "nivaan-legacy-wagholi"})
    return db, InboxService(db, None, now=lambda: NOW)


async def test_a_whatsapp_chat_names_its_leads_project_and_a_website_chat_the_page_it_was_on():
    db, inbox = await make()
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "project_slug": "7-avenue-wagholi"})
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "w1", "agent_id": OWNER, "wa_id": "919800000001", "lead_id": "L1",
        "updated_at": NOW, "messages": [{"role": "user", "text": "Over budget", "ts": NOW}]})
    await db.get_collection("chat_sessions").insert_one({"_id": "c1", "agent_slug": "avasetu", "page_path": "/pune/wagholi/nivaan-legacy-wagholi?x=1",
        "updated_at": NOW, "messages": [{"role": "user", "text": "Price?", "ts": NOW}], "data": {}})
    await db.get_collection("chat_sessions").insert_one({"_id": "c2", "agent_slug": "avasetu", "page_path": "/projects/area/wagholi/1-bhk",
        "updated_at": NOW, "messages": [{"role": "user", "text": "Hi", "ts": NOW}], "data": {}})
    rows = {r["id"]: r for r in await inbox.threads(OWNER)}
    by_text = {r["last_text"]: r["project"] for r in rows.values()}
    assert by_text["Over budget"]["name"] == "7 Avenue" and by_text["Over budget"]["url"].endswith("/7-avenue-wagholi")
    assert by_text["Price?"]["url"].endswith("/nivaan-legacy-wagholi")
    assert by_text["Hi"] is None                                   # an area list page is not a project
    assert all("_page" not in r for r in rows.values())


def test_a_leads_project_is_the_form_page_then_the_whatsapp_ask_then_the_landing_page():
    assert lead_slug({"first_touch": {"enquiry_page": "/projects/a-wagholi?utm_source=x", "landing": "/projects/c"}, "project_slug": "b"}) == "a-wagholi"
    assert lead_slug({"first_touch": {"landing": "/projects/c"}, "project_slug": "b"}) == "b"
    assert lead_slug({"first_touch": {"landing": "/projects/c"}}) == "c"
    assert lead_slug(None) is None
