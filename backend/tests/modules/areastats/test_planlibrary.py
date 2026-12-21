"""The plan library: the floor plans an agent uploads with a live listing wait for the owner beside the ones found on the web, and an
approved one is the page's with the agent named as its source (owner, 2026-12-21)."""
import asyncio
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.modules.areastats import planlibrary
from app.modules.listings.schemas import ListingUpdate
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)
PRIMARY, TOWER = "P52100011111", "P52100022222"


def run(coro):
    return asyncio.run(coro)


async def seeded(*listings) -> FakeDb:
    db = FakeDb()
    store = Store(db)
    await store.projects.insert_one({"_id": PRIMARY, "regno": PRIMARY, "name": "Camelot Phase 1", "promoter": "Some Builder"})
    await store.projects.insert_one({"_id": TOWER, "regno": TOWER, "name": "Camelot Phase 2", "cluster_primary": PRIMARY})
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": "a1", "branding_data": {"business_name": "House Deal"}})
    for x in listings:
        await db.get_collection("listings").insert_one(x)
    return db


def listing(_id="L1", rera_no=PRIMARY, status="live", plans=(("2 BHK", "plan-2bhk.jpg"),)):
    return {"_id": _id, "agent_id": "a1", "rera_no": rera_no, "status": status, "updated_at": NOW,
            "floor_plans": [{"url": f"https://avasetu.in/uploads/images/{f}", "label": label, "order": i}
                            for i, (label, f) in enumerate(plans)]}


def test_an_agents_floor_plan_on_a_live_listing_waits_for_the_owner_with_its_home_and_the_agent_named():
    db = run(seeded(listing(plans=(("2 BHK", "plan-2bhk.jpg"), ("Master plan", "master.jpg")))))
    items = run(planlibrary.pending(db))
    assert [(i["regno"], i["path"], i["label"], i["source"], i["site"], i["listing_id"]) for i in items] == [
        (PRIMARY, "images/plan-2bhk.jpg", "2 BHK floor plan", "agent", "House Deal", "L1"),
        (PRIMARY, "images/master.jpg", "Master plan", "agent", "House Deal", "L1"),
    ]


def test_a_draft_listings_floor_plans_do_not_wait_for_the_owner():
    db = run(seeded(listing(status="draft")))
    assert run(planlibrary.pending(db)) == []


def test_an_approved_agents_plan_is_on_the_page_as_the_agents_and_leaves_the_queue():
    db = run(seeded(listing()))
    run(planlibrary.decide(db, PRIMARY, "images/plan-2bhk.jpg", True, "owner", NOW))
    doc = run(Store(db).project(PRIMARY))
    shown = planlibrary.public(doc)
    assert [(p["url"], p["alt"], p["source"], p["site"]) for p in shown] == [
        ("/uploads/images/plan-2bhk.jpg", "2 BHK floor plan", "agent", "House Deal")]
    assert run(planlibrary.pending(db)) == []


def test_a_plan_on_a_towers_listing_waits_under_the_project_page_and_can_be_approved_there():
    db = run(seeded(listing(rera_no=TOWER)))
    assert [(i["regno"], i["path"]) for i in run(planlibrary.pending(db))] == [(PRIMARY, "images/plan-2bhk.jpg")]
    run(planlibrary.decide(db, PRIMARY, "images/plan-2bhk.jpg", True, "owner", NOW))
    assert [p["url"] for p in planlibrary.public(run(Store(db).project(PRIMARY)))] == ["/uploads/images/plan-2bhk.jpg"]


def test_a_rejected_agents_plan_is_not_offered_again():
    db = run(seeded(listing()))
    run(planlibrary.decide(db, PRIMARY, "images/plan-2bhk.jpg", False, "owner", NOW))
    assert run(planlibrary.pending(db)) == []
    assert planlibrary.public(run(Store(db).project(PRIMARY))) == []


def test_a_plan_no_live_listing_of_the_project_carries_cannot_be_approved():
    db = run(seeded(listing(status="paused")))
    with pytest.raises(ValueError):
        run(planlibrary.decide(db, PRIMARY, "images/plan-2bhk.jpg", True, "owner", NOW))


def test_a_listings_floor_plan_must_be_one_of_our_image_uploads():
    ok = ListingUpdate(floor_plans=[{"url": "/uploads/images/p.jpg", "label": "  3   BHK ", "order": 0}])
    assert ok.floor_plans[0].label == "3 BHK"
    with pytest.raises(ValidationError):
        ListingUpdate(floor_plans=[{"url": "https://example.com/plan.jpg", "label": "2 BHK", "order": 0}])


def test_approving_a_plan_dates_the_page_so_its_saved_copy_is_remade():
    from app.modules.areastats.pages import page_updated
    db = run(seeded(listing()))
    run(planlibrary.decide(db, PRIMARY, "images/plan-2bhk.jpg", True, "owner", NOW))
    assert page_updated(run(Store(db).project(PRIMARY))) == NOW.isoformat()
