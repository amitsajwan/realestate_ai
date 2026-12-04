"""The page doctor treats a page whose search is rising before one with more but steady impressions, inside each group
(2026-12-04, search-trends-2026-12.md T13: "vj indilife wakad" went from 350 to 1,249 impressions at position 9.9)."""
from datetime import datetime, timezone

from app.core import paths
from app.modules.newsroom.store import Store
from app.modules.seo import doctor

from ..fakes import FakeDb

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)


def page(slug, impressions, position):
    return {"_id": slug.upper(), "regno": slug.upper(), "page_slug": slug, "locality": "wakad",
            "gsc_impressions": impressions, "gsc_position": position}


async def test_a_rising_page_near_page_one_goes_before_a_bigger_steady_one(monkeypatch):
    for name in ("_served", "searchable"):
        monkeypatch.setattr(doctor, name, lambda d, *a: True)
    monkeypatch.setattr(doctor, "can_host", lambda d: False)
    steady, rising = page("steady-towers", 400, 11.0), page("vj-indilife-wakad", 120, 9.9)
    db = FakeDb()
    await db.get_collection(doctor.DEMAND).insert_one({"_id": "vj indilife wakad", "rising": True,
                                                       "gsc": {"pages": [paths.project_path(rising)]}})
    picked = await doctor.pick(Store(db), [steady, rising], NOW, limit=5)
    assert [d["page_slug"] for d, why in picked if why == "near page one"] == ["vj-indilife-wakad", "steady-towers"]
