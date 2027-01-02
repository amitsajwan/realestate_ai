"""Old addresses Google still shows, for the site's temporary sitemap of moved pages."""
from datetime import datetime, timezone

from app.modules.newsroom.store import Store
from app.modules.seo import pageaudit

from ..fakes import FakeDb

NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)


async def test_only_old_addresses_still_shown_are_listed_most_shown_first():
    store = Store(FakeDb())
    await store.set_mark(pageaudit.MARK, at=NOW, rows=[
        {"path": "/projects/quiet-one", "impressions": 0},
        {"path": "/projects/area/moshi/commute", "impressions": 4},
        {"path": "/pune/wakad/vj-indilife-wakad", "impressions": 90},
        {"path": "/projects/vj-indilife-wakad", "impressions": 40},
        {"path": "/guides/upper-kharadi", "impressions": 12},
        {"path": "/projects", "impressions": 70},
    ])
    assert await pageaudit.moved_addresses(store) == [
        "/projects/vj-indilife-wakad", "/guides/upper-kharadi", "/projects/area/moshi/commute"]


async def test_nothing_is_listed_before_the_first_audit():
    assert await pageaudit.moved_addresses(Store(FakeDb())) == []
