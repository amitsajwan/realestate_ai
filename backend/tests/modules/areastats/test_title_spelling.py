"""Area titles name the spelling people search beside ours ("Hinjawadi (Hinjewadi)"), only once the title hold ends: shipped
before 2026-12-15, on by itself that day. Google Trends 2026-12-04: "flats in hinjewadi" 0.34, "flats in hinjawadi" 0.00."""
from datetime import datetime, timezone

from app.core import pune_places, seo_hold
from app.modules.areastats import pages

from .test_areamap import seeded


def test_the_title_name_puts_the_searched_spelling_beside_ours_and_leaves_other_places_alone():
    assert pune_places.title_name("hinjawadi", "Hinjawadi") == "Hinjawadi (Hinjewadi)"
    assert pune_places.title_name("lohegaon", "Lohegaon") == "Lohegaon (Lohgaon)"
    assert pune_places.title_name("kharadi", "Kharadi") == "Kharadi"


async def test_the_places_list_sends_the_plain_name_until_the_hold_ends_then_both(monkeypatch):
    db = await seeded(("P52100000010", "hinj-one", {"pune_place": "hinjawadi", "pune_place_name": "Hinjawadi"}))
    monkeypatch.setattr(pages, "on_hold", lambda now: True)
    row = next(p for p in await pages.places(db) if p["key"] == "hinjawadi")
    assert row["title_name"] == "Hinjawadi"
    monkeypatch.setattr(pages, "on_hold", lambda now: False)
    row = next(p for p in await pages.places(db) if p["key"] == "hinjawadi")
    assert row["title_name"] == "Hinjawadi (Hinjewadi)"


def test_the_hold_ends_on_15_december():
    assert seo_hold.on_hold(datetime(2026, 12, 14, 23, 59, tzinfo=timezone.utc))
    assert not seo_hold.on_hold(datetime(2026, 12, 15, tzinfo=timezone.utc))
