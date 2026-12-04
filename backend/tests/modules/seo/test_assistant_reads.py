"""The read routes the owner's assistant uses: searches showing us, most seen first, and Google's stored index state of a few
pages (docs/plan/studio-assistant.md section 3)."""
import asyncio
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.seo import coverage, gaps
from app.modules.seo import router as seo_routes

from ..fakes import FakeDb


def owner_app(db, monkeypatch):
    app = FastAPI()
    app.include_router(seo_routes.owner_router, prefix="/newsroom")
    app.dependency_overrides[seo_routes.get_db] = lambda: db
    monkeypatch.setenv("NEWSROOM_OWNER_IDS", "owner1")
    app.dependency_overrides[current_active_user] = lambda: SimpleNamespace(id="owner1", is_superuser=False)
    return TestClient(app)


def test_searches_come_most_seen_first_and_filter_by_area(monkeypatch):
    db = FakeDb()
    demand = db.get_collection(gaps.DEMAND)
    for phrase, area, imp in (("flats in kharadi", "kharadi", 40), ("wagholi 2 bhk", "wagholi", 90), ("kharadi metro", "kharadi", 70),
                              ("never seen", "kharadi", 0)):
        asyncio.run(demand.insert_one({"_id": phrase, "phrase": phrase, "area": area, "kind": "area",
                                       "gsc": {"impressions": imp, "clicks": 1, "position": 12.0}}))
    c = owner_app(db, monkeypatch)
    every = [r["phrase"] for r in c.get("/newsroom/insights/demand").json()["items"]]
    kharadi = [r["phrase"] for r in c.get("/newsroom/insights/demand?area=kharadi").json()["items"]]
    assert every == ["wagholi 2 bhk", "kharadi metro", "flats in kharadi"]
    assert kharadi == ["kharadi metro", "flats in kharadi"]


def test_index_state_reads_what_the_coverage_loop_stored_and_names_pages_not_checked(monkeypatch):
    db = FakeDb()
    monkeypatch.setattr(seo_routes.settings, "public_site_url", "https://avasetu.in")
    asyncio.run(db.get_collection(coverage.COLLECTION).insert_one(
        {"_id": "https://avasetu.in/pune/kharadi", "state": "Submitted and indexed", "verdict": "PASS"}))
    r = owner_app(db, monkeypatch).get("/newsroom/insights/index?paths=/pune/kharadi,/pune/ravet").json()
    assert [i["state"] for i in r["items"]] == ["Submitted and indexed", "not checked yet"]
    assert r["counts"] == {"Submitted and indexed": 1}
