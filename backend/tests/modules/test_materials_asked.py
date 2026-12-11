"""A buyer who asks for floor plans or a brochure we do not keep sends that project's brochure search to the front
(owner 2026-12-11: of 35 buyers who asked, 1 was sent anything)."""
from datetime import datetime, timezone

import pytest

from app.modules.areastats import materials, profile
from app.modules.tracking import service as tracking

from .fakes import FakeDb
from .qual_helpers import inquiry, make

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)
REGNO = "PR1260002601100"


async def test_the_plans_form_passes_the_project_on():
    asked = []

    async def on_ask(db, key, now):
        asked.append(key)
    before = (tracking._project_area, tracking._on_new_lead, tracking._project_links, tracking._on_materials_asked)
    tracking.configure(*before[:3], on_materials_asked=on_ask)
    try:
        svc, _, _ = await make()
        await svc.capture_inquiry(inquiry(message=f"Floor plans of Estrella (MahaRERA {REGNO})"))
        await svc.capture_inquiry(inquiry(message="Call back please", phone="9123456780"))
    finally:
        tracking.configure(*before)
    assert asked == [REGNO]


async def project(db, **kw):
    doc = {"_id": REGNO, "regno": REGNO, "name": "Estrella", "page_slug": "estrella-vadgaon-sheri", "completion_now": "2027-10-14", **kw}
    await db.get_collection("projects").insert_one(doc)
    return doc


async def test_a_project_with_nothing_to_send_is_marked_wanted_and_queued_once_a_day():
    db = FakeDb()
    await project(db)
    assert await materials.want(db, "estrella-vadgaon-sheri", NOW)
    doc = await db.get_collection("projects").find_one({"_id": REGNO})
    assert doc["brochure_wanted_at"] == NOW
    assert (await db.get_collection("enrich_requests").find_one({"_id": REGNO}))["by"] == "buyer_asked"
    await db.get_collection("enrich_requests").delete_one({"_id": REGNO})
    assert await materials.want(db, REGNO, NOW)   # the same day: marked again, not queued again
    assert await db.get_collection("enrich_requests").find_one({"_id": REGNO}) is None


async def test_a_project_whose_page_shows_plans_is_not_marked():
    db = FakeDb()
    await project(db, profile={"at": NOW, "highlights": [], "photos": [], "plans": [{"path": "p/a.webp", "source": "builder"}]})
    assert not await materials.want(db, REGNO, NOW)


def test_a_wanted_project_gets_the_brochure_search_whatever_its_price():
    cheap = {"hot_score": 0, "completion_now": "2026-12-31", "prices": {"rows": [{"bhk": "1 BHK", "from_inr": 3_000_000}]}}
    assert not profile.brochure_target(cheap, NOW)
    assert profile.brochure_target({**cheap, "brochure_wanted_at": NOW.replace(tzinfo=None)}, NOW)
    assert not profile.brochure_target({**cheap, "brochure_wanted_at": datetime(2026, 10, 1)}, NOW)


def test_a_page_with_only_the_brochure_still_offers_it():
    shown = profile.public({"at": NOW, "highlights": [], "photos": [], "plans": [],
                            "brochure": {"path": "project_media/x-brochure/estrella-brochure-1.pdf", "pages": 12}})
    assert shown["brochure"] == {"url": "/uploads/project_media/x-brochure/estrella-brochure-1.pdf", "pages": 12}
