"""The project title templates (project-page-leads change 5) are measured: on the first round after the hold the page doctor logs
one "template" line per page Google shows, once."""
from datetime import datetime, timezone

from app.modules.newsroom.store import Store
from app.modules.seo import doctor
from app.modules.seo.actions import ACTIONS

from ..fakes import FakeDb

AFTER_HOLD = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)


async def test_the_templates_are_logged_once_on_pages_google_shows():
    db = FakeDb()
    store = Store(db)
    docs = [{"_id": "P1", "regno": "P1", "page_slug": "vj-indilife-wakad", "pune_place": "wakad", "gsc_impressions": 1290, "gsc_position": 9.8, "gsc_clicks": 2},
            {"_id": "P2", "regno": "P2", "page_slug": "unseen", "pune_place": "wakad", "gsc_impressions": 0},
            {"_id": "P3", "regno": "P3", "page_slug": "a-tower", "cluster_primary": "P1", "gsc_impressions": 5}]
    assert await doctor.log_templates(store, docs, AFTER_HOLD) == 1
    assert await doctor.log_templates(store, docs, AFTER_HOLD) == 0
    rows = await db.get_collection(ACTIONS).find({}).to_list(10)
    assert [(r["fix"], r["path"], r["before"]["impressions"]) for r in rows] == [("template", "/pune/wakad/vj-indilife-wakad", 1290)]
