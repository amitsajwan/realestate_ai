"""The reading desk's routes (seo/router.py): owner-only, and a save through the existing route settles the registration."""
import asyncio
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.seo import router as seo
from tests.modules.fakes import FakeDb

IVARA = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
REGNO = "PR1260002502426"


def make(monkeypatch, owner=True):
    monkeypatch.setenv("MAHARERA_DESK", "on")
    monkeypatch.setenv("MAHARERA_READS_PER_DAY", "5")
    db = FakeDb()
    asyncio.run(db.get_collection("projects").insert_one({
        "_id": REGNO, "regno": REGNO, "name": "Ivara", "hot_score": 90, "completion_now": "2032-12-16", "units_total": 2792,
        "source_url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}))
    app = FastAPI()
    app.include_router(seo.owner_router, prefix="/insights-test")
    app.dependency_overrides[seo.get_db] = lambda: db
    if owner:
        app.dependency_overrides[seo.owner_only] = lambda: SimpleNamespace(id="OWNER")
    else:   # signed in, but not the owner
        app.dependency_overrides[current_active_user] = lambda: SimpleNamespace(id="agent1", is_superuser=False, role="agent")
    return TestClient(app), db


def test_the_desk_routes_are_owner_only(monkeypatch):
    client, _ = make(monkeypatch, owner=False)
    assert client.get("/insights-test/insights/maharera-reads/today").status_code == 403
    assert client.post("/insights-test/insights/maharera-reads/claim", json={"n": 3}).status_code == 403


def test_today_claim_and_save_run_the_desks_day(monkeypatch):
    client, db = make(monkeypatch)
    today = client.get("/insights-test/insights/maharera-reads/today").json()
    assert today["waiting"] == 1 and today["items"][0]["regno"] == REGNO
    claimed = client.post("/insights-test/insights/maharera-reads/claim", json={"n": 5}).json()
    assert [i["regno"] for i in claimed["items"]] == [REGNO] and claimed["open_gap_s"] == 20
    saved = client.post("/insights-test/insights/maharera-sheets", json={"regno": REGNO, "text": IVARA})
    assert saved.status_code == 200 and saved.json()["land_sqm"] == 52104.74
    after = client.get("/insights-test/insights/maharera-reads/today").json()
    assert (after["saved"], after["waiting"]) == (1, 0)


def test_a_refused_page_answers_400_and_is_counted(monkeypatch):
    client, _ = make(monkeypatch)
    client.get("/insights-test/insights/maharera-reads/today")
    bad = client.post("/insights-test/insights/maharera-sheets", json={"regno": REGNO, "text": "not the page"})
    assert bad.status_code == 400
    assert client.get("/insights-test/insights/maharera-reads/today").json()["refused"] == 1


def test_a_tab_that_did_not_load_can_be_skipped(monkeypatch):
    client, _ = make(monkeypatch)
    client.get("/insights-test/insights/maharera-reads/today")
    out = client.post("/insights-test/insights/maharera-reads/skip", json={"regno": REGNO, "reason": "land did not load"})
    assert out.json() == {"skipped": True}
    assert client.get("/insights-test/insights/maharera-reads/today").json()["skipped"] == 1


def test_the_owner_can_list_what_re_reads_found_different(monkeypatch):
    client, db = make(monkeypatch)
    for regno, big, day in (("A", True, 1), ("B", False, 2)):
        asyncio.run(db.get_collection("maharera_sheet_changes").insert_one(
            {"regno": regno, "at": f"2026-12-0{day}", "big": big, "say": ["homes: 100 to 120"], "changes": []}))
    everything = client.get("/insights-test/insights/maharera-changes").json()["changes"]
    assert [c["regno"] for c in everything] == ["B", "A"]
    assert [c["regno"] for c in client.get("/insights-test/insights/maharera-changes?big_only=true").json()["changes"]] == ["A"]
