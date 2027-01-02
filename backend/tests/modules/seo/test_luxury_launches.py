"""The new launches the buying-from-abroad page shows: major builders, larger homes from Rs 1.5 crore, with pictures and a price
(owner, 2027-01-02)."""
from app.modules.newsroom.store import Store
from app.modules.seo import facets, router

from fastapi import Response

from ..fakes import FakeDb
from .test_bhk_facets import NOW, _doc

PICTURE = {"photos": [{"path": "pictures/tower.jpg", "source": "builder", "alt": "Tower"}]}


def _launch(i, rows=(("3 BHK", 19_000_000, None),), **more):
    return {**_doc(i, list(rows), registered="2026-05-01"), "promoter": "Godrej Projects Development", "profile": PICTURE, **more}


async def _shown(*docs, now=NOW):
    db = FakeDb()
    for d in docs:
        await Store(db).projects.insert_one(d)
    return [r["slug"] for r in await facets.luxury_launches(db, now)]


async def test_shows_new_launches_of_major_builders_newest_first():
    assert await _shown(_launch(1), _launch(2, registered_on="2026-09-01")) == ["project-2", "project-1"]


async def test_leaves_out_other_builders_old_registrations_and_sold_out_projects():
    assert await _shown(_launch(1, promoter="Sai Associates"), _launch(2, registered_on="2025-06-01"),
                        _launch(3, units_booked=100)) == []


async def test_judges_the_larger_homes_not_the_cheapest():
    cheap_small = _launch(1, (("2 BHK", 9_000_000, None), ("3 BHK", 16_000_000, None)))
    cheap_large = _launch(2, (("3 BHK", 13_000_000, None), ("4 BHK", 22_000_000, None)))
    small_only = _launch(3, (("2 BHK", 17_000_000, None),))
    assert await _shown(cheap_small, cheap_large, small_only) == ["project-1"]


async def test_leaves_out_a_project_with_no_picture_or_no_price():
    web_only = {"photos": [{"path": "pictures/other.jpg", "source": "web"}]}
    assert await _shown(_launch(1, profile={}), _launch(2, profile=web_only), _launch(3, prices=None)) == []


async def test_the_route_sends_cards_with_their_page_addresses(monkeypatch):
    db = FakeDb()
    await Store(db).projects.insert_one(_launch(1))
    real = facets.luxury_launches

    async def at_now(db):
        return await real(db, NOW)

    monkeypatch.setattr(facets, "luxury_launches", at_now)
    [card] = await router.public_luxury_launches(Response(), db)
    assert card["rank"] == 1 and card["path"].endswith("project-1") and card["photos"] and card["sizes"][0]["bhk"] == 3
