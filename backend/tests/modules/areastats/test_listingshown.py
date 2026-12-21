"""A project page is dated when what it shows from an agent's listing changes, so the rebuild loop remakes it within minutes
instead of at night (areastats.listingshown)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.areastats import listingshown
from app.modules.areastats.pages import page_updated

from ..fakes import FakeDb

NOW = datetime(2026, 12, 21, 10, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(minutes=10)
REGNO = "P52100012345"


def _db(*listings):
    db = FakeDb()
    db.get_collection("projects").docs.append({"_id": REGNO, "page_text_at": NOW - timedelta(days=5)})
    db.get_collection("listings").docs.extend(listings)
    return db


def _listing(**over):
    return {"_id": "L1", "agent_id": "a1", "rera_no": REGNO, "status": "live", "price_inr": 9_000_000,
            "configurations": [{"bhk": 2, "price_inr": 9_000_000}], "media": [], **over}


def _project(db):
    return db.get_collection("projects").docs[0]


@pytest.mark.asyncio
async def test_the_first_run_records_what_pages_show_without_dating_them():
    db = _db(_listing())
    out = await listingshown.stamp(db, NOW)
    assert out == {"dated": 0, "seen": 1}
    assert _project(db).get("listing_shown_key")
    assert "listing_shown_at" not in _project(db)


@pytest.mark.asyncio
async def test_a_new_price_dates_the_project_page():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs[0]["configurations"] = [{"bhk": 2, "price_inr": 8_500_000}]
    assert (await listingshown.stamp(db, LATER))["dated"] == 1
    assert _project(db)["listing_shown_at"] == LATER
    assert page_updated(_project(db)) == LATER.isoformat()


@pytest.mark.asyncio
async def test_a_round_with_nothing_new_dates_nothing():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    assert (await listingshown.stamp(db, LATER))["dated"] == 0
    assert "listing_shown_at" not in _project(db)


@pytest.mark.asyncio
async def test_a_field_the_page_does_not_show_dates_nothing():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs[0]["marketing_note"] = "post on Sunday"
    db.get_collection("listings").docs[0]["selling_points"] = ["near metro"]
    assert (await listingshown.stamp(db, LATER))["dated"] == 0


@pytest.mark.asyncio
async def test_the_agents_note_dates_the_page():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs[0]["page_note"] = "The site office is open on Sundays."
    assert (await listingshown.stamp(db, LATER))["dated"] == 1


@pytest.mark.asyncio
async def test_the_last_live_listing_going_dates_the_page():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs[0]["status"] = "paused"
    assert (await listingshown.stamp(db, LATER))["dated"] == 1
    assert _project(db)["listing_shown_key"] is None


@pytest.mark.asyncio
async def test_a_new_listing_on_a_project_dates_its_page():
    db = _db()
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs.append(_listing())
    assert (await listingshown.stamp(db, LATER))["dated"] == 1


@pytest.mark.asyncio
async def test_a_less_complete_second_listing_does_not_date_the_page():
    db = _db(_listing())
    await listingshown.stamp(db, NOW)
    db.get_collection("listings").docs.append(_listing(_id="L2", agent_id="a2", configurations=[], price_inr=None))
    assert (await listingshown.stamp(db, LATER))["dated"] == 0
