"""Our project sheet: one PDF of what a project page says, for buyers who ask for plans or a brochure we do not hold (owner
2026-12-11: "we create floor plans and PDF out of them"; 34 of 35 such buyers had been sent nothing)."""
from datetime import datetime

import pytest
from PIL import Image

from app.modules.areastats import projectsheet
from app.modules.newsroom.store import Store

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 12, 11, 9, 0)


def tower(regno, wing, units, booked, done, **kw):
    return {"_id": regno, "regno": regno, "name": f"AURUM HEIGHTS {wing}", "promoter": "Aurum Developers LLP",
            "locality": "kharadi", "pune_place_name": "Kharadi", "page_slug": f"aurum-heights-{wing.lower()}-kharadi",
            "units_total": units, "units_booked": booked, "completion_now": done, "status": "registered", **kw}


def plan_file(tmp_path):
    f = tmp_path / "project_media" / "p1" / "plan.png"
    f.parent.mkdir(parents=True)
    Image.new("RGB", (800, 600), "white").save(f)
    return f


async def db_with(*docs):
    db = FakeDb()
    for d in docs:
        await Store(db).projects.insert_one(d)
    return db


async def test_a_page_of_several_registrations_says_the_whole_projects_homes_and_dates(tmp_path):
    a = tower("P52100000001", "A", 200, 150, "2028-06-30", cluster_id="c1", page_slug="aurum-heights-kharadi",
              booked_history=[{"at": datetime(2026, 10, 4), "booked": 140}, {"at": datetime(2026, 11, 3), "booked": 150}])
    b = tower("P52100000002", "B", 120, 30, "2029-12-31", cluster_id="c1", cluster_primary="P52100000001",
              booked_history=[{"at": datetime(2026, 10, 4), "booked": 30}])
    c = await projectsheet.content(await db_with(a, b), "aurum-heights-kharadi", NOW, tmp_path)
    assert "320 homes, 180 of 320 booked (the builder's own count on MahaRERA, last changed 3 Nov 2026)" in c["facts"]
    assert "MahaRERA completion dates: Jun 2028 to Dec 2029" in c["facts"]
    assert c["regnos"] == ["P52100000001", "P52100000002"]


async def test_the_sheet_carries_only_the_builders_plans_with_where_each_came_from(tmp_path):
    f = plan_file(tmp_path)
    doc = tower("P52100000001", "A", 200, 150, "2028-06-30", page_slug="aurum-heights-kharadi", profile={"at": NOW, "highlights": [], "photos": [],
                "plans": [{"path": "project_media/p1/plan.png", "source": "builder", "alt": "2 BHK plan", "site": "aurum.test"},
                          {"path": "project_media/p1/ai.png", "source": "ai", "alt": "never"}]})
    c = await projectsheet.content(await db_with(doc), "aurum-heights-kharadi", NOW, tmp_path)
    assert c["plans"] == [{"file": str(f), "caption": "2 BHK plan", "from": "the builder's website (aurum.test)"}]


async def test_a_sheet_is_drawn_once_for_the_same_facts_and_again_when_they_change(tmp_path):
    plan_file(tmp_path)
    doc = tower("P52100000001", "A", 200, 150, "2028-06-30", page_slug="aurum-heights-kharadi", profile={"at": NOW, "highlights": [], "photos": [],
                "plans": [{"path": "project_media/p1/plan.png", "source": "builder", "alt": "2 BHK plan"}]})
    db = await db_with(doc)
    first = await projectsheet.build(db, "aurum-heights-kharadi", NOW, tmp_path)
    assert first.read_bytes().startswith(b"%PDF") and first.parent.name == "p52100000001-sheet"
    assert await projectsheet.build(db, "aurum-heights-kharadi", NOW, tmp_path) == first
    await Store(db).projects.update_one({"_id": "P52100000001"}, {"$set": {"units_booked": 160}})
    second = await projectsheet.build(db, "aurum-heights-kharadi", NOW, tmp_path)
    assert second != first and not first.exists() and list(second.parent.glob("*.pdf")) == [second]


async def test_no_project_page_gives_no_sheet(tmp_path):
    assert await projectsheet.build(await db_with(), "nowhere", NOW, tmp_path) is None


def test_a_sheet_with_no_plans_or_prices_says_so_and_names_itself_ours():
    c = {"name": "Aurum Heights", "place": "Kharadi", "promoter": "", "regnos": ["P52100000001"], "facts": [], "prices": [],
         "prices_said": "", "amenities": [], "specs": [], "plans": [], "page": "https://avasetu.in/x", "checked": "2026-12-11",
         "whatsapp": "+91 98342 56406"}
    assert len(projectsheet.draw(c)) == 1


def test_a_count_that_never_moved_is_dated_from_our_first_read_not_today():
    assert projectsheet.booked_note({"on": "2026-10-04", "changed": False}) == (
        "the builder's own count on MahaRERA, unchanged since we first read it on 4 Oct 2026")


async def test_a_project_of_offices_says_units_not_homes(tmp_path):
    doc = tower("P52100000009", "A", 24, 0, "2028-12-31", page_slug="meridian-business-bay-wagholi", project_type="Commercial",
                booked_history=[{"at": datetime(2026, 11, 22), "booked": 0}])
    c = await projectsheet.content(await db_with(doc), "meridian-business-bay-wagholi", NOW, tmp_path)
    assert c["facts"][0].startswith("24 units (offices or shops), 0 of 24 booked")


async def test_a_page_without_the_builders_plans_gets_no_sheet(tmp_path):
    # owner 2026-12-11: "without floor plans sheet makes no sense"
    doc = tower("P52100000001", "A", 200, 150, "2028-06-30", page_slug="aurum-heights-kharadi")
    assert await projectsheet.build(await db_with(doc), "aurum-heights-kharadi", NOW, tmp_path) is None
    assert not list(tmp_path.rglob("*.pdf"))

