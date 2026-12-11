"""Many projects enriched side by side on Cloud Run (areastats.batch; owner 2026-12-11: "use google run for faster turnaround")."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.areastats import batch, enrich

from ..fakes import FakeDb

pytestmark = pytest.mark.asyncio
NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


async def test_hot_projects_are_taken_before_the_rest_and_each_by_one_worker_only():
    db = FakeDb()
    await batch.add(db, ["P1", "P2"], NOW, priority=batch.REST)
    await batch.add(db, ["P3"], NOW + timedelta(minutes=1), priority=batch.HOT)
    taken = [await batch.claim(db, NOW) for _ in range(4)]
    assert taken == ["P3", "P1", "P2", None]


async def test_a_project_waiting_keeps_its_place_unless_asked_again_with_more_priority():
    db = FakeDb()
    assert await batch.add(db, ["P1"], NOW, priority=batch.HOT) == 1
    assert await batch.add(db, ["P1"], NOW, priority=batch.REST) == 0
    assert await batch.add(db, ["P2"], NOW) == 1 and await batch.add(db, ["P2"], NOW, priority=batch.ASKED) == 1


async def test_a_claim_left_by_a_cut_job_is_taken_again_but_not_forever():
    db = FakeDb()
    await batch.add(db, ["P1"], NOW)
    assert await batch.claim(db, NOW) == "P1"
    assert await batch.claim(db, NOW + timedelta(minutes=5)) is None
    assert await batch.claim(db, NOW + batch.CLAIM_STALE + timedelta(minutes=1)) == "P1"
    assert await batch.claim(db, NOW + 2 * batch.CLAIM_STALE + timedelta(minutes=2)) == "P1"
    assert await batch.claim(db, NOW + 3 * batch.CLAIM_STALE + timedelta(minutes=3)) is None   # three tries


async def test_the_drain_runs_projects_side_by_side_and_marks_each_done_or_failed(monkeypatch):
    db = FakeDb()
    await batch.add(db, [f"P{i}" for i in range(6)], NOW)
    monkeypatch.setattr(batch, "IDLE_WAIT_S", 0)
    running, most = 0, 0

    async def run(regno):
        nonlocal running, most
        running += 1
        most = max(most, running)
        await asyncio.sleep(0.01)
        running -= 1
        if regno == "P3":
            raise RuntimeError("MahaRERA down")
        return {"ok": True, "note": "4/4"}

    assert await batch.drain(db, parallel=3, run=run) == 6
    states = {d["_id"]: d["state"] for d in db.get_collection(batch.QUEUE).docs}
    assert most == 3 and states["P3"] == "failed" and sum(s == "done" for s in states.values()) == 5


async def test_the_job_is_started_only_when_projects_wait_and_none_runs(monkeypatch):
    db, started = FakeDb(), []

    async def token(client):
        return "t"

    async def running(client, tok, job, now, max_run):
        return bool(started)

    async def start(client, tok, job):
        started.append(job)
        return "exec-1"

    monkeypatch.setattr(batch.cloudrun, "token", token)
    monkeypatch.setattr(batch.cloudrun, "running", running)
    monkeypatch.setattr(batch.cloudrun, "start", start)
    cfg = enrich.Config()
    assert await batch.dispatch_once(db, None, cfg) is None          # nothing waits
    await batch.add(db, ["P1"], NOW)
    assert await batch.dispatch_once(db, None, cfg) == "exec-1"
    assert await batch.dispatch_once(db, None, cfg) is None          # one runs
    assert await batch.dispatch_once(db, None, enrich.Config(batch_on=False)) is None


async def test_filling_from_hot_takes_hot_pages_worth_a_model_hottest_first_and_skips_towers_and_finished_projects():
    db = FakeDb()
    coll = db.get_collection("projects")
    for regno, score, extra in [("P1", 40, {}), ("P2", 90, {}), ("P3", 10, {}), ("P4", 80, {"cluster_primary": "P2"}),
                                ("P5", 70, {"completion_now": "2026-06-30"}), ("P6", 60, {"page_slug": None})]:
        await coll.insert_one({"_id": regno, "regno": regno, "hot_score": score, "page_slug": f"p-{regno}",
                               "completion_now": "2028-12-31", **extra})
    assert await batch.fill_hot(db, NOW) == 2
    assert [await batch.claim(db, NOW) for _ in range(3)] == ["P2", "P1", None]
