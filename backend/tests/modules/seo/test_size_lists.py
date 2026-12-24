"""What a size list's cards say about the size asked for, and when a list has nothing to show (owner's SEO list, 2026-12-24)."""
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException, Response

from app.modules.newsroom.store import Store
from app.modules.seo import facets, grow, router
from app.modules.seo.facets import Facet

from ..fakes import FakeDb
from .test_bhk_facets import NOW, _doc


def _sized(i, *sizes, **more):
    return {**_doc(i, [("2 BHK", 7_800_000, None)], **more), "home_sizes": [
        {"bhk": b, "low": lo, "high": hi, "kind": kind, "one_site": one} for b, lo, hi, kind, one in sizes]}


def test_a_card_says_the_area_of_the_size_listed_only():
    d = _sized(1, ("2 BHK", 650, 720, "carpet area", False), ("3 BHK", 980, 1100, "carpet area", False))
    assert facets.size_area(d, 2, NOW) == {"low": 650, "high": 720, "kind": "carpet area"}


def test_carpet_and_saleable_areas_are_never_one_range():
    d = _sized(1, ("2 BHK", 650, 720, "carpet area", False), ("2.5 BHK", 1000, 1100, "saleable area", False))
    assert facets.size_area(d, 2, NOW) == {"low": 650, "high": 720, "kind": "carpet area"}


def test_an_unconfirmed_size_is_not_stated():
    assert facets.size_area(_sized(1, ("2 BHK", 650, 720, "carpet area", True)), 2, NOW) is None
    assert facets.size_area(_doc(1, [("2 BHK", 7_800_000, None)]), 2, NOW) is None


def test_the_list_says_the_possession_dates_of_all_its_projects():
    docs = [_sized(1, completion="2027-12-31"), _sized(2, completion="2030-06-30"), _sized(3, completion="2028-06-30")]
    v = facets.facet_view(Facet("lohegaon", "all", bhk=2), docs, NOW)
    assert v["possession_range"] == {"from": "2027-12-31", "to": "2030-06-30"}
    assert v["rows"][0]["price_cmp"] == 7_800_000


async def test_a_list_nothing_matches_is_not_found_and_not_linked():
    db = FakeDb()
    # the route reads the clock itself, and a price over 45 days old is not shown
    d = _doc(1, [("2 BHK", 7_800_000, None)], completion=f"{datetime.now(timezone.utc).year + 2}-06-30")
    await Store(db).projects.insert_one({**d, "prices": {**d["prices"], "at": datetime.now(timezone.utc)}})
    for key in ("lohegaon|all|bhk=2", "lohegaon|all|bhk=4"):
        await db.get_collection(grow.PAGES).insert_one({"_id": key, "status": "live"})
    assert (await router.public_facet("lohegaon", "2-bhk", Response(), db))["count"] == 1
    with pytest.raises(HTTPException) as gone:
        await router.public_facet("lohegaon", "4-bhk", Response(), db)
    assert gone.value.status_code == 404
    assert [p["key"] for p in await grow.live_pages(db, NOW)] == ["lohegaon|all|bhk=2"]
