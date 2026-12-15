"""Every lead in Studio carries the full address of the project page it is about (owner, 2026-12-05: "in leads always show the
full project url"; a WhatsApp lead for Meridian Business Bay read "Need not known yet" with no project)."""
from datetime import datetime, timedelta

import pytest

from app.modules.areastats import leadlinks
from app.modules.tracking import service as tracking

from .fakes import FakeDb
from .reverse_helpers import add_lead, make

pytestmark = pytest.mark.asyncio


async def test_leads_carry_the_project_page_they_are_about_with_its_full_address(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.in")
    svc, db, clock = await make()
    await add_lead(db, clock, "wa", phone="98765 00001")
    await add_lead(db, clock, "form", phone="98765 00002")
    await add_lead(db, clock, "gone", phone="98765 00003")
    await add_lead(db, clock, "none", phone="98765 00004")
    c = db.get_collection("contacts")
    await c.update_one({"_id": "wa"}, {"$set": {"project_slug": "meridian-business-bay-kharadi"}})
    await c.update_one({"_id": "form"}, {"$set": {"first_touch": {"enquiry_page": "/pune/wagholi/mansha-phase-ii?src=x"}}})
    await c.update_one({"_id": "gone"}, {"$set": {"project_slug": "renamed-long-ago"}})

    async def links(_db, slugs):
        assert set(slugs) <= {"meridian-business-bay-kharadi", "mansha-phase-ii", "renamed-long-ago"}
        return {"meridian-business-bay-kharadi": {"name": "Meridian Business Bay", "url": "https://avasetu.in/pune/kharadi/meridian-business-bay-kharadi"},
                "mansha-phase-ii": {"name": "Mansha Phase-II", "url": "https://avasetu.in/pune/wagholi/mansha-phase-ii"}}
    monkeypatch.setattr(tracking, "_project_links", links)
    got = {v["id"]: v["project"] for v in await svc.list_leads("A1")}
    assert got["wa"] == {"name": "Meridian Business Bay", "url": "https://avasetu.in/pune/kharadi/meridian-business-bay-kharadi"}
    assert got["form"]["name"] == "Mansha Phase-II"
    assert got["gone"] == {"name": None, "url": "https://avasetu.in/projects/renamed-long-ago"}   # the old address redirects
    assert got["none"] is None
    assert (await svc.lead_detail("A1", "wa"))["project"]["name"] == "Meridian Business Bay"


async def test_page_links_reads_names_and_addresses_in_one_go_even_for_a_renamed_page(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.in")
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": "P1", "regno": "P1", "name": "MERIDIAN BUSINESS BAY", "locality": "kharadi",
                                                    "page_slug": "meridian-business-bay-kharadi", "old_slugs": ["meridian-bay"]})
    out = await leadlinks.page_links(db, ["meridian-bay", "meridian-business-bay-kharadi", "nothing-here", None])
    assert set(out) == {"meridian-bay", "meridian-business-bay-kharadi"}
    assert out["meridian-bay"]["url"].startswith("https://avasetu.in/") and out["meridian-bay"]["url"].endswith("/meridian-business-bay-kharadi")
    assert out["meridian-bay"]["name"].lower().startswith("meridian business bay")
    assert out["meridian-bay"]["area"] == "Kharadi"   # the pipeline card says where the project is


NOW = datetime(2026, 12, 5, 6, 0)


def priced(rows=None, seen=None):
    return {"at": NOW - timedelta(days=2), "rows": rows or [], "seen": seen or []}


def test_the_lead_shows_the_checked_prices_as_a_range_and_per_size():
    doc = {"prices": priced([{"bhk": "2 BHK", "from_inr": 6_200_000, "to_inr": 6_900_000, "sources": [{"site": "b.test", "quote": "2 BHK 650 sq ft Rs 62 L onwards"}]},
                             {"bhk": "3 BHK", "from_inr": 8_800_000, "sources": [{"site": "b.test", "quote": "3 BHK 900 sq ft Rs 88 L onwards"}]}])}
    r = leadlinks.price_range(doc, NOW)
    # the page's figures, all inclusive (before-taxes lines get GST, stamp duty and registration, 2026-12-11)
    assert r["kind"] == "checked" and (r["low"], r["high"]) == (6_200_000 + 744_000 + 30_000, 8_800_000 + 1_056_000 + 30_000)
    assert [x["bhk"] for x in r["rows"]] == ["2 BHK", "3 BHK"]


def test_with_no_checked_price_the_lead_shows_the_rounded_band_the_page_shows():
    doc = {"prices": priced(seen=[{"bhk": "2 BHK", "from_inr": 6_340_000, "quote": "2 BHK from 63.4 L", "site": "a.test"}])}
    r = leadlinks.price_range(doc, NOW)
    assert r is not None and r["kind"] == "idea"
    all_in = 6_340_000 + 760_800 + 30_000                        # the reading all inclusive, as the page's band
    assert r["low"] <= all_in <= r["high"] and r["low"] % 500_000 == 0 and r["high"] % 500_000 == 0
    assert leadlinks.price_range({}, NOW) is None


async def test_the_lead_shows_the_agents_price_sheet_first_as_the_page_and_the_bot_do(monkeypatch):
    """15 Dec 2026: the lead's header said "Expected ₹1.02 Cr (2 BHK)" from the sites while the bot told the buyer the page's
    "2 BHK from ₹97 Lakh", from House Deal's listing of the project."""
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.in")
    db = FakeDb()
    src = [{"site": "b.test", "quote": "2 BHK Rs 1.02 Cr"}]
    await db.get_collection("projects").insert_one({"_id": "P2", "regno": "P2", "name": "MY HOME", "locality": "upper_kharadi",
                                                    "page_slug": "my-home-upper-kharadi",
                                                    "prices": priced([{"bhk": "2 BHK", "from_inr": 10_200_000, "sources": src}])})
    await db.get_collection("listings").insert_one({"_id": "L1", "rera_no": "P2", "status": "live", "transaction": "sale",
                                                    "configurations": [{"bhk": 2, "price_inr": 9_700_000}, {"bhk": 2, "price_inr": 9_900_000},
                                                                       {"bhk": 3, "price_inr": 9_799_000}]})
    price = (await leadlinks.page_links(db, ["my-home-upper-kharadi"], NOW))["my-home-upper-kharadi"]["price"]
    assert price["kind"] == "checked" and price["rows"][0] == {"bhk": "2 BHK", "low": 9_700_000, "high": 9_900_000}
    await db.get_collection("listings").update_one({"_id": "L1"}, {"$set": {"status": "sold"}})
    price = (await leadlinks.page_links(db, ["my-home-upper-kharadi"], NOW))["my-home-upper-kharadi"]["price"]
    assert price["low"] > 9_900_000   # no live sheet: the sites' price, as before
