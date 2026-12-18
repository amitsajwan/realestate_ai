"""Clicks per ref for other modules (the newsroom counts its stories' link clicks by zone, docs/plan/newsroom-pune-wide.md step 8)."""
from datetime import datetime, timezone

from app.modules.interest.service import clicks_by_ref

from ..fakes import FakeDb

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


async def test_clicks_add_up_over_every_channel_of_a_ref_and_leave_out_interest_taps_and_other_refs():
    db = FakeDb()
    links, events = db.get_collection("interest_links"), db.get_collection("interest_events")
    for code, ref, channel in [("aaa", "news-1", "instagram"), ("bbb", "news-1", "facebook"), ("ccc", "news-2", "instagram"),
                               ("ddd", "listing-9", "whatsapp")]:
        await links.insert_one({"_id": code, "code": code, "kind": "post", "ref": ref, "channel": channel})
    for code, kind in [("aaa", "click"), ("aaa", "click"), ("bbb", "click"), ("aaa", "interest"), ("ddd", "click")]:
        await events.insert_one({"code": code, "type": kind, "anon_id": "x", "ts": NOW})
    assert await clicks_by_ref(db, ["news-1", "news-2", "news-3"]) == {"news-1": 3, "news-2": 0, "news-3": 0}
    assert await clicks_by_ref(db, []) == {}
