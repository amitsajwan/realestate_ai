"""The Trackers row on Health and in the watch: a line waiting for the owner over 48 hours, a big tracker with no report in 21
days, reference facts due a check (2026-12-04: Line 3 waited a month, Purandar had no report for 16 days, nobody was told)."""
from datetime import datetime, timedelta, timezone

from app.modules.admin import health, watch
from app.modules.newsroom import health as newsroom_health
from app.modules.newsroom.store import Store
from app.platform.components import finish

from ..fakes import FakeDb

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)


def test_every_tracker_moving_is_ok_and_any_problem_is_a_warning_with_its_fix():
    assert health.trackers_row([], [], [])["status"] == health.OK
    row = health.trackers_row(["pune-metro-line-3"], ["purandar-airport"], [])
    assert row["status"] == health.WARN and "waiting for you: pune-metro-line-3" in row["text"]
    assert "no new report in 21 days: purandar-airport" in row["text"] and "Studio" in row["fix"]
    assert "trackers" in watch.alarms(finish([row], watch.components(), NOW))   # told to the owner, not only shown


async def test_the_watch_finds_a_held_line_and_a_quiet_big_tracker():
    db = FakeDb()
    store = Store(db)
    await store.trackers.insert_one({"_id": "pune-metro-line-3", "suggestion": {"held": "says 'Open'", "at": NOW - timedelta(days=3)}})
    await store.trackers.insert_one({"_id": "hcmtr", "suggestion": {"held": "says 'open'", "at": NOW - timedelta(hours=2)}})   # too new
    for slug, days in (("pune-ring-road", 2), ("pune-metro-line-3", 1), ("purandar-airport", 30)):
        await store.tracker_rows.insert_one({"_id": f"{slug}|x", "slug": slug, "date": NOW - timedelta(days=days)})
    row = await newsroom_health.trackers_now(db, NOW)
    assert "waiting for you: pune-metro-line-3;" in row["text"]   # hcmtr's line is two hours old: not yet
    # hcmtr is there for another reason: its status waits for the 30 October deadline
    assert "date passed, not confirmed: hcmtr;" in row["text"]
    assert "no new report in 21 days: purandar-airport" in row["text"] and "pune-ring-road" not in row["text"]
