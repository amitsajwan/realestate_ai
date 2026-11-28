"""Corrections: the owner adds a dated correction to a public story; the story and the site's corrections log show it, and the
story's updated_at moves. Also the new public fields: kind, table, records and corrections."""
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.newsroom import public as pub
from app.modules.newsroom import router as nr
from app.modules.newsroom.samples import AS_OF, SAMPLES
from app.modules.newsroom.store import Store

from ..fakes import FakeDb


@pytest.fixture(autouse=True)
def owner_env(monkeypatch):
    monkeypatch.setenv("NEWSROOM_OWNER_IDS", "OWNER")


def setup(user_id="OWNER"):
    store = Store(FakeDb())
    app = FastAPI()
    app.include_router(nr.router, prefix="/newsroom")
    app.include_router(pub.router, prefix="/public")
    app.dependency_overrides[nr.get_store] = lambda: store
    app.dependency_overrides[pub.get_store] = lambda: store
    app.dependency_overrides[current_active_user] = lambda: SimpleNamespace(id=user_id, is_superuser=False)
    return TestClient(app), store


async def put(store, _id, status="published", **extra):
    await store.items.insert_one({**SAMPLES[0], "_id": _id, "status": status, "updated_at": AS_OF, **extra})


async def test_the_owner_adds_a_correction_and_the_story_and_the_log_show_it():
    c, store = setup()
    await put(store, "a1b2c3d4e5")
    r = c.post("/newsroom/items/a1b2c3d4e5/corrections", json={"text": "The stretch is 32 km, not 23 km as we first wrote."})
    assert r.status_code == 200 and r.json()["corrections"][0]["text"].startswith("The stretch is 32 km")
    doc = await store.get("a1b2c3d4e5")
    assert doc["updated_at"] > AS_OF and doc["corrected_at"] == doc["updated_at"] and doc["corrections"][0]["by"] == "OWNER"
    item = c.get("/public/news/a1b2c3d4e5").json()
    assert item["corrections"] == [{"date": doc["corrections"][0]["date"], "text": "The stretch is 32 km, not 23 km as we first wrote."}]
    assert item["updated_at"] == doc["updated_at"].isoformat() and "at" not in item["corrections"][0] and "by" not in item["corrections"][0]
    log = c.get("/public/news/corrections").json()
    assert log == [{"id": item["id"], "slug": item["id"], "headline": item["headline"], **item["corrections"][0]}]


async def test_a_correction_by_public_address_works_and_a_draft_or_a_bad_text_is_refused():
    c, store = setup()
    await put(store, "a1b2c3d4e5")
    await put(store, "pend000001", status="pending_review")
    slug = c.get("/public/news/a1b2c3d4e5").json()["id"]
    assert c.post(f"/newsroom/items/{slug}/corrections", json={"text": "The date of the approval was 29 September."}).status_code == 200
    assert c.post("/newsroom/items/pend000001/corrections", json={"text": "Not public yet, so nothing to correct."}).status_code == 409
    assert c.post("/newsroom/items/missing/corrections", json={"text": "Nothing here to correct at all."}).status_code == 404
    assert c.post("/newsroom/items/a1b2c3d4e5/corrections", json={"text": "short"}).status_code == 422
    assert c.post("/newsroom/items/a1b2c3d4e5/corrections", json={"text": "Call 9876543210 for the right figure."}).status_code == 422


async def test_only_the_owner_adds_corrections():
    c, store = setup(user_id="someone")
    await put(store, "a1b2c3d4e5")
    assert c.post("/newsroom/items/a1b2c3d4e5/corrections", json={"text": "The stretch is 32 km long."}).status_code == 403


async def test_the_corrections_log_is_newest_first_and_leaves_out_stories_no_longer_public():
    c, store = setup()
    await put(store, "a1b2c3d4e5", corrections=[{"date": "2026-11-01", "text": "First fix of the figure."},
                                                {"date": "2026-11-20", "text": "Second fix of the date."}], corrected_at=AS_OF + timedelta(days=50))
    await put(store, "b1b2c3d4e5", status="withdrawn", corrections=[{"date": "2026-11-25", "text": "Taken down after this."}],
              corrected_at=AS_OF + timedelta(days=55))
    log = c.get("/public/news/corrections").json()
    assert [r["text"] for r in log] == ["Second fix of the date.", "First fix of the figure."]


async def test_public_kinds_report_analysis_data_and_digest_and_the_data_storys_table_and_records():
    c, store = setup()
    table = {"title": "From the MahaRERA record", "columns": [{"key": "label", "label": "Fact"}], "rows": [{"label": "Homes", "value": 240}]}
    records = [{"kind": "maharera", "regno": "PR1", "name": "X", "url": "https://maharerait.test/1", "page": "/projects/x"}]
    await put(store, "d1d2d3d4d5", kind="data", table=table, records=records)
    await put(store, "e1e2e3e4e5", kind="analysis", our_check={"places": [], "lines": ["y"]})
    await put(store, "f1f2f3f4f5")
    kinds = {r["id"][-10:]: r["kind"] for r in c.get("/public/news").json()}
    assert sorted(kinds.values()) == ["analysis", "data", "report"]
    full = c.get("/public/news/d1d2d3d4d5").json()
    assert full["kind"] == "data" and full["table"] == table and full["records"] == records and full["our_check"] is None
    assert pub.kind({"draft": {"format": "digest"}}) == "digest"
