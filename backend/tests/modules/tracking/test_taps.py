"""A WhatsApp lead is joined to the browser that tapped WhatsApp on the project's page, at the page's address under its place."""
from datetime import datetime, timedelta, timezone

from app.modules.tracking import taps

from ..fakes import FakeDb

NOW = datetime(2026, 12, 17, 9, 0, tzinfo=timezone.utc)


async def tapped(path: str) -> FakeDb:
    db = FakeDb()
    await db.get_collection("events").insert_one({"_id": "e1", "agent_id": "A", "type": "whatsapp_click", "anon_id": "anon-1",
                                                  "path": path, "ts": NOW - timedelta(minutes=2)})
    await db.get_collection("contacts").insert_one({"_id": "C1", "agent_id": "A", "anon_ids": []})
    return db


async def test_a_tap_on_a_pune_address_joins_its_lead():
    db = await tapped("/pune/kharadi/camelot-kharadi?src=hot")
    assert await taps.link_whatsapp_tap(db, "A", "C1", "camelot-kharadi", NOW) == "anon-1"
    assert (await db.get_collection("events").find_one({"_id": "e1"}))["contact_id"] == "C1"


async def test_a_tap_on_the_old_address_still_joins():
    db = await tapped("/projects/camelot-kharadi")
    assert await taps.link_whatsapp_tap(db, "A", "C1", "camelot-kharadi", NOW) == "anon-1"


async def test_a_tap_on_another_projects_page_is_not_joined():
    db = await tapped("/pune/kharadi/other-kharadi")
    assert await taps.link_whatsapp_tap(db, "A", "C1", "camelot-kharadi", NOW) is None
