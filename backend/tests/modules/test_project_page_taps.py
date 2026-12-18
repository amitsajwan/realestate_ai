"""The project page's own buttons (since 17 Dec 2026, frontend StickyJoinBar and AskPrompt) report `whatsapp_price_sheet` for
"Price sheet + plans on WhatsApp" and `site_visit` for "Site visit" to /t/event. The server has to keep both: the price-sheet tap
is the page's WhatsApp tap, so it scores, shows in the visit's story and joins the WhatsApp lead it starts (tracking/taps.py),
and the Site visit tap is kept for the story without points of its own."""
from datetime import datetime, timedelta

import pytest

from app.modules.tracking import live, scoring
from app.modules.tracking.schemas import EventIn
from app.modules.tracking.service import TrackingService
from app.modules.tracking.taps import link_whatsapp_tap

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio
BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15 Mobile Safari/604.1"
NOW = datetime(2026, 12, 18, 10, 0, 0)
PAGE = "/pune/kharadi/the-strand-kharadi"


async def make():
    db = FakeDb()
    await db.get_collection("agent_public_profiles").insert_one({"slug": "avasetu", "agent_id": "A1", "is_public": True})
    return TrackingService(db, now=lambda: NOW), db


def tap(type_: str, anon: str = "anon-buyer-0001") -> EventIn:
    return EventIn(agent_slug="avasetu", anon_id=anon, type=type_, listing_id="the-strand-kharadi", path=PAGE)


def test_the_project_pages_two_button_names_are_accepted_events():
    assert tap("whatsapp_price_sheet").type == "whatsapp_price_sheet"
    assert tap("site_visit").type == "site_visit"


async def test_a_price_sheet_tap_is_stored_as_the_pages_whatsapp_tap():
    svc, db = await make()
    assert await svc.track_event(tap("whatsapp_price_sheet"), BROWSER) is True
    stored = await db.get_collection("events").find_one({})
    assert stored["type"] == "whatsapp_click" and stored["cta"] == "price_sheet"
    assert stored["path"] == PAGE and stored["listing_id"] == "the-strand-kharadi"


async def test_a_site_visit_tap_is_kept_and_scores_nothing():
    svc, db = await make()
    assert await svc.track_event(tap("site_visit"), BROWSER) is True
    stored = await db.get_collection("events").find_one({})
    assert stored["type"] == "site_visit_tap" and "cta" not in stored
    assert scoring.event_points("site_visit_tap") == 0
    assert live.ACTIONS["site_visit_tap"]


async def test_a_price_sheet_tap_scores_as_a_whatsapp_tap_on_a_known_lead():
    svc, db = await make()
    await db.get_collection("contacts").insert_one({"_id": "C1", "agent_id": "A1", "anon_ids": ["anon-buyer-0001"],
                                                     "score_base": 0, "last_activity_at": NOW - timedelta(days=1)})
    await svc.track_event(tap("whatsapp_price_sheet"), BROWSER)
    contact = await db.get_collection("contacts").find_one({"_id": "C1"})
    assert contact["score_base"] == scoring.POINTS["whatsapp_click"]


async def test_a_price_sheet_tap_joins_the_whatsapp_lead_it_starts():
    svc, db = await make()
    await svc.track_event(tap("whatsapp_price_sheet"), BROWSER)
    await db.get_collection("contacts").insert_one({"_id": "C9", "agent_id": "A1", "anon_ids": ["whatsapp:919800000000"]})
    joined = await link_whatsapp_tap(db, "A1", "C9", "the-strand-kharadi", NOW + timedelta(minutes=2))
    assert joined == "anon-buyer-0001"
    assert (await db.get_collection("events").find_one({}))["contact_id"] == "C9"
