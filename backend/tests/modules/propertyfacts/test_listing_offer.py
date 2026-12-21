"""The offer on a project page (propertyfacts.router.with_sheet): a listing's own page shows its own sheet and photos.

2026-10-30: a listing of a MahaRERA project now renders the whole project page; with two live listings of the same project the
offer was always the latest one's, so one agent's page would show the other agent's prices and pictures."""
from datetime import datetime

from app.modules.propertyfacts.router import listing_videos, with_sheet

from ..fakes import FakeDb

REG = "PR1260002502426"


async def setup():
    db = FakeDb()
    for agent, slug in (("HD", "house-deal"), ("AV", "avasetu")):
        await db.get_collection("agent_public_profiles").insert_one(
            {"agent_id": agent, "slug": slug, "is_public": True, "phone": "+919921900001", "branding_data": {"business_name": slug}})
    for doc in (
        {"_id": "hd", "agent_id": "HD", "rera_no": REG, "status": "live", "price_inr": 12000000, "updated_at": datetime(2026, 10, 1),
         "media": []},
        {"_id": "av", "agent_id": "AV", "rera_no": REG, "status": "live", "price_inr": 12900000, "updated_at": datetime(2026, 10, 20),
         "media": []},
    ):
        await db.get_collection("listings").insert_one(doc)
    return db


def facts():
    return {"maharera": {"rera_no": REG}, "offer": {"price_inr": 1}}


async def test_a_listings_page_shows_its_own_agent_not_the_projects_latest_listing():
    db = await setup()
    assert (await with_sheet(db, facts(), "hd"))["offer"]["agent"]["slug"] == "house-deal"
    assert (await with_sheet(db, facts()))["offer"]["agent"]["slug"] == "avasetu"          # the project page: the latest
    assert (await with_sheet(db, facts(), "gone"))["offer"]["agent"]["slug"] == "avasetu"  # an unknown id falls back


async def test_the_offer_names_the_agent_but_never_carries_their_number():
    db = await setup()
    await db.get_collection("agent_public_profiles").update_one(
        {"agent_id": "HD"}, {"$set": {"branding_data": {"business_name": "House Deal", "office_phone": "+917447212121"}}})
    agent = (await with_sheet(db, facts(), "hd"))["offer"]["agent"]
    assert agent["name"] == "House Deal" and "phone" not in agent and "7447212121" not in str(agent)


def test_videos_play_only_from_the_agents_own_website():
    site = "https://house-deal.com"
    vids = [{"url": "https://house-deal.com/wp-content/uploads/2026/10/3bhk-sample-flat.mp4", "label": "3 BHK sample flat"},
            {"url": "http://house-deal.com/x.mp4"}, {"url": "https://evil.example/x.mp4"},
            {"url": "https://house-deal.com/page.html"}, {"url": "https://www.house-deal.com/y.mp4"}]
    assert [v["url"].rsplit("/", 1)[1] for v in listing_videos(vids, site)] == ["3bhk-sample-flat.mp4", "y.mp4"]
    assert listing_videos(vids, None) == []


async def test_an_all_inclusive_listing_says_so_on_the_page_offer():
    """House Deal's prices already hold GST, stamp duty and registration (2026-11-30); the page added them a second time."""
    db = await setup()
    assert "all_in" not in (await with_sheet(db, facts(), "hd"))["offer"]
    await db.get_collection("listings").update_one({"_id": "hd"}, {"$set": {"price_all_in": True}})
    assert (await with_sheet(db, facts(), "hd"))["offer"]["all_in"] is True


def test_studio_can_mark_a_listings_prices_all_inclusive_and_clear_it():
    from app.modules.listings.schemas import ListingUpdate
    assert ListingUpdate(price_all_in=True).model_dump(exclude_unset=True) == {"price_all_in": True}
    assert ListingUpdate(price_all_in=None).model_dump(exclude_unset=True) == {"price_all_in": None}


async def test_the_agents_note_reaches_the_project_page_without_the_sentences_the_guards_leave_out():
    """Owner 2026-12-21: "let agent text also show on project page". The page prints the agent's own words, under their name."""
    db = await setup()
    await db.get_collection("listings").update_one({"_id": "av"}, {"$set": {"page_note": (
        "Tower B faces the hills and is nearly sold. The approach road was widened in November. "
        "Call me on 98342 56406 for a visit.")}})
    offer = (await with_sheet(db, facts()))["offer"]
    assert offer["agent"]["slug"] == "avasetu"
    assert offer["agent_note"] == "Tower B faces the hills and is nearly sold. The approach road was widened in November."


async def test_a_listing_without_a_note_puts_none_on_the_page():
    db = await setup()
    assert "agent_note" not in (await with_sheet(db, facts()))["offer"]
