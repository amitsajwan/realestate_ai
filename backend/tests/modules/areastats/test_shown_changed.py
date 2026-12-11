"""An enrichment round moves the page's date only when it changed what the page shows (owner 2026-12-11: "refreshing pages
as they enrich"): the sitemap date drives the rebuild loop, and a date that moves on every read is one Google stops trusting."""
from datetime import datetime, timezone

import pytest

from app.modules.areastats import enrich, pages

from ..fakes import FakeDb

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)


def test_a_change_the_round_made_to_what_is_shown_is_the_pages_date():
    doc = {"page_text_at": datetime(2026, 12, 1, tzinfo=timezone.utc), "shown_changed_at": NOW}
    assert pages.page_updated(doc).startswith("2026-12-11")


def test_the_fingerprint_leaves_out_dates_that_move_with_every_read():
    a = {"page_updated": "2026-12-01", "web_facts": [{"floors": 22, "at": "2026-12-01"}], "enriched_at": "2026-12-01"}
    b = {"page_updated": "2026-12-11", "web_facts": [{"floors": 22, "at": "2026-12-11"}], "enriched_at": "2026-12-11"}
    assert pages._settled(a) == pages._settled(b)
    assert pages._settled({**b, "web_facts": [{"floors": 23}]}) != pages._settled(b)


async def _run(monkeypatch, keys):
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": "P1", "regno": "P1", "page_slug": "p1"})
    shown = iter(keys)

    async def key(db_, slug, now):
        return next(shown)

    async def round_(*a, **k):
        return {"regno": "P1"}

    monkeypatch.setattr(pages, "shown_key", key)
    monkeypatch.setattr(enrich, "_round", round_)
    from app.modules.newsroom.store import Store
    out = await enrich.enrich_one(Store(db), {"_id": "P1", "page_slug": "p1"}, None, NOW)
    return out, await db.get_collection("projects").find_one({"_id": "P1"})


@pytest.mark.asyncio
async def test_a_round_that_changed_the_page_moves_its_date(monkeypatch):
    out, doc = await _run(monkeypatch, ["old", "new"])
    assert out["shown_changed"] and doc["shown_changed_at"] == NOW


@pytest.mark.asyncio
async def test_a_round_that_found_the_same_facts_leaves_the_date_alone(monkeypatch):
    out, doc = await _run(monkeypatch, ["same", "same"])
    assert "shown_changed" not in out and "shown_changed_at" not in doc
