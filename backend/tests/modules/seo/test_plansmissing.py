"""The missing-plans list follows the area pages' order, whoever asked for what (docs/plan/project-pages.md, "Floor plans")."""
from datetime import datetime, timezone

import pytest

from app.modules.newsroom.store import PROJECTS
from app.modules.notifications.service import MAX_SUMMARY
from app.modules.projectphotos import service as photos
from app.modules.seo import plansmissing

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)


def _project(n: int, name: str, booked: int, **kw) -> dict:
    return {"_id": f"P5210000{n:04d}", "regno": f"P5210000{n:04d}", "name": name, "page_slug": name.lower().replace(" ", "-"), "promoter": "Sample Developers",
            "completion_now": "2029-06-30", "registered_on": datetime(2025, 12, 1), "units_total": 200, "units_booked": booked,
            "pune_place": "wagholi", "pune_place_name": "Wagholi", "locality": "wagholi", "page_text": "Written.",
            "booked_history": [], "apartment_types": ["2BHK"], **kw}


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(photos, "gone", lambda url: False)
    db = FakeDb()
    db.get_collection(PROJECTS).docs = [
        _project(1, "Aster Park", 10, brochure_wanted_at=NOW),
        _project(2, "Zen Heights", 150, profile={"read": [
            {"site": "portal.example", "url": "https://portal.example/x", "official": False},
            {"site": "sample.example", "url": "https://sample.example/zen", "official": True}],
            "pictures": "no builder page for the project: the address is for sale or parked"}),
        _project(3, "Birch Court", 60)]
    db.get_collection(photos.SETTINGS).docs = [{"_id": "P52100000003", "curated": True}]
    db.get_collection(photos.PHOTOS).docs = [
        {"_id": "a", "id": "a", "regno": "P52100000003", "url": "/uploads/a.webp", "kind": "floor_plan", "status": "live", "order": 0},
        {"_id": "b", "id": "b", "regno": "P52100000003", "url": "/uploads/b.webp", "kind": "real", "status": "live", "order": 1, "main": True}]
    return db


async def test_the_fastest_seller_leads_and_a_buyers_ask_is_shown_but_does_not_move_a_row(db):
    got = await plansmissing.missing(db, NOW, "wagholi")
    assert (got["projects"], got["no_plans"], got["no_photos"]) == (3, 2, 2)
    assert [(r["name"], r["rank"]) for r in got["rows"]] == [("Zen Heights", 1), ("Aster Park", 3)]   # Birch Court has both
    zen, aster = got["rows"]
    assert zen["builder"] == "Sample Developers" and zen["builder_site"] == "sample.example" and zen["asked_on"] is None
    assert zen["missing"] == ["plans", "photos"]
    assert aster["asked_on"] == "2026-12-25" and aster["builder_site"] is None
    # why the pipeline has no pictures, so whoever picks the row up knows what to do by hand
    assert zen["why"] == "no builder page for the project: the address is for sale or parked" and aster["why"] is None


async def test_a_master_plan_alone_still_leaves_the_floor_plans_missing(db):
    db.get_collection(photos.PHOTOS).docs[0]["kind"] = "master_plan"
    rows = {r["name"]: r["missing"] for r in (await plansmissing.missing(db, NOW, "wagholi"))["rows"]}
    assert rows["Birch Court"] == ["plans"]


async def test_the_weekly_line_counts_our_areas_and_names_the_first_to_get(db):
    line = plansmissing.week_line(await plansmissing.missing(db, NOW))
    assert line.startswith("Floor plans: 2 of 3 projects in our areas have none; 2 have no photo. First to get: Zen Heights (Wagholi)")
    assert len(line) <= MAX_SUMMARY
    assert plansmissing.week_line({"projects": 0, "rows": []}) == ""


def test_the_daily_plan_finder_takes_each_areas_first_project_before_any_areas_second(db):
    docs = db.get_collection(PROJECTS).docs + [_project(4, "Kite Towers", 100, pune_place="kharadi", locality="kharadi")]
    order = plansmissing.ranked(docs, NOW)
    first_two = sorted(order, key=order.get)[:2]
    assert set(first_two) == {"P52100000002", "P52100000004"}
