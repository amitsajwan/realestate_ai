"""The worker process (python -m app.worker) and RUN_BACKGROUND_LOOPS: who starts the background loops. No real Mongo."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI

from app import worker
from app.core import application
from app.modules.reels import listing_reel
from tests.platform_layer.test_leases import LeaseDb

T0 = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)


def recording_loop(name, state):
    async def loop():
        state["running"].add(name)
        try:
            await asyncio.Event().wait()
        finally:
            state["running"].discard(name)
            state["stopped"].append(name)
    return loop


@pytest.fixture
def events(monkeypatch):
    seen = []

    async def init():
        seen.append("init")

    async def close():
        seen.append("close")

    import app.readiness as readiness
    monkeypatch.setattr(worker, "setup_logging", lambda **_: None)  # the real one reconfigures logging for later tests
    monkeypatch.setattr(readiness, "log_readiness", lambda *_: None)
    monkeypatch.setattr(worker, "init_database", init)
    monkeypatch.setattr(worker, "close_database", close)
    return seen


async def test_worker_runs_each_loop_under_its_lease_and_releases_them_on_stop(events, monkeypatch):
    db, state, stop = LeaseDb(), {"running": set(), "stopped": []}, asyncio.Event()
    released_before_close = []

    async def close():
        now = datetime.now(timezone.utc)
        released_before_close.append(all(d["expires_at"] <= now for d in db.col.docs.values()))
        events.append("close")
    monkeypatch.setattr(worker, "close_database", close)
    names = ("engage", "newsroom", "calendar", "listing_reels")
    table = {n: recording_loop(n, state) for n in names}
    task = asyncio.create_task(worker.run(stop, table=table, get_db=lambda: db))
    for _ in range(50):
        await asyncio.sleep(0.01)
        if len(state["running"]) == 4:
            break
    assert state["running"] == set(names)
    assert set(db.col.docs) == set(names)  # one lease per loop, held by this worker
    holders = {d["holder"] for d in db.col.docs.values()}
    assert len(holders) == 4  # one holder id per loop

    stop.set()  # what SIGTERM does
    await asyncio.wait_for(task, 5)
    assert state["running"] == set() and sorted(state["stopped"]) == sorted(names)
    now = datetime.now(timezone.utc)
    assert all(d["expires_at"] <= now for d in db.col.docs.values())  # released: the next process takes over at once
    assert events == ["init", "close"] and released_before_close == [True]  # the database closes after the release


async def test_worker_does_not_run_a_loop_another_process_holds(events):
    db, state, stop = LeaseDb(), {"running": set(), "stopped": []}, asyncio.Event()
    db.col.docs["calendar"] = {"_id": "calendar", "holder": "api:1", "expires_at": T0 + timedelta(days=3650), "renewed_at": T0}
    task = asyncio.create_task(worker.run(stop, table={"calendar": recording_loop("calendar", state)}, get_db=lambda: db))
    await asyncio.sleep(0.05)
    assert state["running"] == set()
    stop.set()
    await asyncio.wait_for(task, 5)
    assert db.col.docs["calendar"]["holder"] == "api:1"


async def test_worker_in_production_refuses_to_start_without_the_database(events, monkeypatch):
    async def down():
        raise ConnectionError("mongo unreachable")
    monkeypatch.setattr(worker, "init_database", down)
    monkeypatch.setattr(worker.settings, "environment", "production")
    started = []
    monkeypatch.setattr(worker, "start_loops", lambda *a, **k: started.append(1) or {})
    with pytest.raises(ConnectionError):
        await worker.run(asyncio.Event(), table={})
    assert started == []


def test_the_worker_runs_the_fifteen_loops_under_the_api_lease_names():
    from app.modules.calendar.runner import loop as calendar_loop
    from app.modules.calendar.runner import render_loop as calendar_reels_loop
    from app.modules.insights.collector import loop as insights_loop
    from app.modules.knowledge.gaps import loop as gaps_loop
    from app.modules.knowledge.index import loop as knowledge_index_loop
    from app.modules.engage.runner import loop as engage_loop
    from app.modules.newsroom.runner import loop as newsroom_loop
    from app.modules.propertyfacts.jobs import loop as marketing_loop
    from app.modules.areastats.enrich import loop as enrich_loop
    from app.modules.areastats.picturesloop import loop as area_pictures_loop
    from app.modules.radar import loop as radar_loop
    from app.modules.seo.runner import loop as seo_loop
    from app.modules.seo.rebuild import loop as page_rebuild_loop
    from app.modules.communities.runner import loop as communities_loop
    from app.modules.whatsapp.jobs import loop as inbound_loop
    from app.services.token_cleanup_service import loop as token_cleanup_loop
    from app.modules.reels.render_job import dispatch_loop
    from app.modules.areastats.batch import dispatch_loop as enrich_dispatch_loop
    from app.modules.inbox.followups import loop as lead_followups_loop
    from app.modules.inbox.clockloop import loop as lead_clock_loop
    from app.modules.admin.video_cleanup import loop as video_cleanup_loop
    from app.modules.tracking.jobs import loop as geoip_loop
    from app.modules.press import loop as press_loop
    from app.modules.areaphotos.runner import loop as area_photo_scout_loop
    from app.modules.whatsapp.alerts import loop as whatsapp_alerts_loop
    from app.modules.propertyfacts.daily import loop as listing_daily_loop
    from app.modules.neighbourhood.runner import loop as neighbourhood_loop
    from app.modules.areastats.sheets import loop as price_sheets_loop
    from app.modules.projectphotos.sizes import loop as photo_sizes_loop
    table = worker.loops()
    watch = table.pop("system_watch")         # made with the worker's own intervals, so a new function each time
    assert callable(watch) and watch.__qualname__.startswith("loop_with")
    assert table == {"render_dispatch": dispatch_loop, "enrich_dispatch": enrich_dispatch_loop, "engage": engage_loop, "newsroom": newsroom_loop, "calendar": calendar_loop,
                              "calendar_reels": calendar_reels_loop, "listing_reels": listing_reel.loop,
                              "marketing_runs": marketing_loop,
                              "project_enrich": enrich_loop, "insights": insights_loop,
                              "answer_gaps": gaps_loop, "inbound_messages": inbound_loop,
                              "token_cleanup": token_cleanup_loop, "radar": radar_loop,
                              "seo": seo_loop, "page_rebuild": page_rebuild_loop, "communities": communities_loop,
                              "knowledge_index": knowledge_index_loop, "lead_followups": lead_followups_loop,
                              "lead_clock": lead_clock_loop,
                              "video_cleanup": video_cleanup_loop, "geoip": geoip_loop,
                              "press": press_loop, "area_pictures": area_pictures_loop,
                              "area_photo_scout": area_photo_scout_loop, "whatsapp_alerts": whatsapp_alerts_loop,
                              "listing_daily": listing_daily_loop, "neighbourhood": neighbourhood_loop,
                              "price_sheets": price_sheets_loop, "photo_sizes": photo_sizes_loop}


def test_worker_roles_partition_every_loop_once():
    # dispatch replaces media on the VM once the Cloud Run renderer draws the reels: it is not a slice of the loops
    assigned = [name for role, names in worker.ROLE_LOOPS.items() if role != "dispatch" for name in names]
    assert sorted(assigned) == sorted(worker.ALL_LOOP_NAMES)
    assert len(assigned) == len(set(assigned))
    assert worker.requested_loop_names("conversations") == ("engage", "answer_gaps", "inbound_messages", "lead_followups", "lead_clock",
                                                                "system_watch", "whatsapp_alerts")
    assert worker.requested_loop_names("dispatch") == ("render_dispatch", "enrich_dispatch")
    assert "render_dispatch" not in worker.ALL_LOOP_NAMES and "enrich_dispatch" not in worker.ALL_LOOP_NAMES


def test_explicit_loop_selection_is_validated_and_deduplicated():
    assert worker.requested_loop_names(value="seo, calendar,seo") == ("seo", "calendar")
    with pytest.raises(ValueError, match="unknown loop"):
        worker.requested_loop_names(value="seo,missing")
    with pytest.raises(ValueError, match="at least one"):
        worker.requested_loop_names(value=" , ")


# ---- --check ----------------------------------------------------------------------------------------------------------
INTERVALS = {"engage": 60.0, "newsroom": None, "calendar": 300.0, "listing_reels": 900.0}


async def test_check_passes_when_every_enabled_loop_is_fresh(capsys):
    docs = {"engage": {"last_start_at": T0 - timedelta(seconds=30)},
            "calendar": {"last_ok_at": T0 - timedelta(seconds=500), "last_error": "boom"},
            "listing_reels": {"last_start_at": T0 - timedelta(seconds=70)}}

    async def read():
        return docs
    assert await worker.check(read, INTERVALS, T0) == 0
    out = capsys.readouterr().out
    assert "OFF   newsroom" in out and "OK    calendar" in out and "last error: boom" in out


async def test_check_hides_an_error_a_later_good_cycle_passed(capsys):
    docs = {"engage": {"last_ok_at": T0 - timedelta(seconds=30), "last_error": "old", "last_error_at": T0 - timedelta(days=4)},
            "calendar": {"last_ok_at": T0 - timedelta(seconds=30)}, "listing_reels": {"last_ok_at": T0 - timedelta(seconds=30)}}

    async def read():
        return docs
    assert await worker.check(read, INTERVALS, T0) == 0
    assert "last error" not in capsys.readouterr().out


async def test_check_fails_on_a_stale_or_missing_heartbeat_but_not_on_a_disabled_loop(capsys):
    docs = {"engage": {"last_start_at": T0 - timedelta(seconds=121)},  # limit is 2 x 60s
            "calendar": {"last_start_at": T0 - timedelta(seconds=10)},
            "newsroom": {"last_start_at": T0 - timedelta(days=30)}}  # switched off: not checked

    async def read():
        return docs
    assert await worker.check(read, INTERVALS, T0) == 1
    out = capsys.readouterr().out
    assert "STALE engage: last heartbeat 121s ago (limit 120s)" in out
    assert "STALE listing_reels: last heartbeat never" in out
    assert "newsroom" in out and "STALE newsroom" not in out


async def test_check_says_so_when_it_cannot_read_the_heartbeats(capsys):
    async def read():
        raise ConnectionError("mongo down")
    assert await worker.check(read, INTERVALS, T0) == 2
    assert "could not read" in capsys.readouterr().out


def test_the_health_check_never_reads_the_whole_register_unless_asked(monkeypatch):
    # The health check runs `--check --role <role>` inside each worker container every 15 minutes. The register lines read
    # ~13k records (~280 MB) in that second process, which took the conversations role past its 512 MB limit (2026-12-05).
    seen = []

    async def fake_check(read=None, intervals=None, now=None, register=False):
        seen.append(register)
        return 0
    monkeypatch.setattr(worker, "check", fake_check)
    monkeypatch.setattr(worker, "expected_intervals", lambda: {n: 60.0 for n in worker.ALL_LOOP_NAMES + ("render_dispatch",)})
    assert worker.main(["--check", "--role", "conversations"]) == 0
    assert worker.main(["--check", "--role", "newsroom", "--register"]) == 0
    assert seen == [False, True]


async def test_check_reads_the_register_only_when_asked(monkeypatch, capsys):
    calls = []

    async def status(now):
        calls.append(now)
        return ["OK   rera sweep"]
    monkeypatch.setattr(worker, "_register_status", status)
    monkeypatch.setattr(worker, "_read_heartbeats", lambda: _docs({"engage": {"last_start_at": T0}}))
    assert await worker.check(None, {"engage": 60.0}, T0) == 0
    assert calls == [] and "rera sweep" not in capsys.readouterr().out
    assert await worker.check(None, {"engage": 60.0}, T0, register=True) == 0
    assert calls == [T0] and "rera sweep" in capsys.readouterr().out


async def _docs(d):
    return d


def test_disabled_loops_are_not_expected(monkeypatch):
    for k in ("ENGAGE_ENABLED", "NEWSROOM_ENABLED", "CALENDAR_ENABLED", "SOCIAL_DRY_RUN"):
        monkeypatch.delenv(k, raising=False)
    got = worker.expected_intervals()
    assert got["engage"] is None and got["newsroom"] is None and got["calendar"] is None
    assert got["insights"] is None   # dry run (the default): nothing real is published, so there is nothing to read
    assert got["listing_reels"] == listing_reel.HEARTBEAT_INTERVAL_S
    monkeypatch.setenv("CALENDAR_ENABLED", "true")
    monkeypatch.setenv("CALENDAR_INTERVAL_SECONDS", "120")
    assert worker.expected_intervals()["calendar"] == 120.0


# ---- RUN_BACKGROUND_LOOPS in the API process -----------------------------------------------------------------------------
async def _noop(*_a, **_k):
    return None


@pytest.fixture
def api_startup(monkeypatch):
    import app.utils.database_init as database_init
    monkeypatch.setattr(application, "setup_logging", lambda **_: None)
    for name in ("init_database", "close_database"):
        monkeypatch.setattr(application, name, _noop)
    monkeypatch.setattr(database_init, "initialize_database", _noop)
    started = []
    monkeypatch.setattr(application, "start_background_loops", lambda app: started.append(app))
    return started


async def test_api_starts_the_loops_by_default(api_startup, monkeypatch):
    assert application.settings.run_background_loops is True  # the default: nothing changes until the worker is deployed
    app = FastAPI()
    async with application.lifespan(app):
        assert api_startup == [app]


async def test_api_leaves_the_loops_to_the_worker_when_switched_off(api_startup, monkeypatch):
    monkeypatch.setattr(application.settings, "run_background_loops", False)
    app = FastAPI()
    async with application.lifespan(app):
        assert api_startup == []
        assert getattr(app.state, "engage_task", None) is None


@pytest.fixture
def fake_leader(monkeypatch):
    import app.platform.leases as leases
    calls = []

    async def run_as_leader(name, loop, get_db):
        calls.append(name)
        await asyncio.Event().wait()
    monkeypatch.setattr(leases, "run_as_leader", run_as_leader)
    monkeypatch.setattr(listing_reel, "_task", None)
    yield calls
    task = listing_reel._task
    if task is not None:
        task.cancel()


async def test_reel_routes_start_no_reel_worker_in_the_api_when_switched_off(fake_leader, monkeypatch):
    monkeypatch.setattr(application.settings, "run_background_loops", False)  # the same settings object ensure_worker reads
    assert listing_reel.ensure_worker() is None
    await asyncio.sleep(0)
    assert fake_leader == [] and listing_reel._task is None


async def test_reel_routes_start_the_reel_worker_by_default(fake_leader):
    task = listing_reel.ensure_worker()
    await asyncio.sleep(0)
    assert fake_leader == ["listing_reels"] and listing_reel.ensure_worker() is task  # idempotent
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


# ---- each runner records its heartbeat ------------------------------------------------------------------------------------
class LoopDb:
    """worker_heartbeats as in test_heartbeats; every other collection is empty (nothing paused)."""

    def __init__(self):
        from tests.platform_layer.test_heartbeats import HbCollection
        self.hb = HbCollection()

    def get_collection(self, name):
        if name == "worker_heartbeats":
            return self.hb

        class Empty:
            async def find_one(self, *a, **k):
                return None
        return Empty()


async def _spin(module, monkeypatch, db, loop=None):
    from app.platform import heartbeats
    heartbeats._last_write.clear()
    real_sleep = asyncio.sleep

    async def quick(_):
        await real_sleep(0)

    if hasattr(module, "get_database"):
        monkeypatch.setattr(module, "get_database", lambda: db)
    monkeypatch.setattr(module.asyncio, "sleep", quick)
    task = asyncio.create_task((loop or module.loop)())
    for _ in range(10):
        await real_sleep(0)
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)
    return db.hb.docs


async def _nothing_planned(*_a, **_k):
    return 0


async def test_calendar_runner_records_a_heartbeat_only_while_enabled(monkeypatch):
    from app.modules.calendar import runner
    monkeypatch.setattr(runner, "run_once", _noop_counts)
    monkeypatch.setattr(runner, "prerender_reels", lambda *a, **k: asyncio.sleep(0))
    # the day's planning reads collections this stand-in database has not got; a planning that fails is now on the heartbeat
    from app.modules.calendar import delay_reels, number_reels
    monkeypatch.setattr(delay_reels, "autoplan", _nothing_planned)
    monkeypatch.setattr(number_reels, "autoplan", _nothing_planned)
    monkeypatch.delenv("CALENDAR_ENABLED", raising=False)
    assert await _spin(runner, monkeypatch, LoopDb()) == {}
    monkeypatch.setenv("CALENDAR_ENABLED", "true")
    doc = (await _spin(runner, monkeypatch, LoopDb()))["calendar"]
    assert doc["last_start_at"] and doc["last_ok_at"] and "last_error" not in doc


async def test_calendar_reel_renderer_has_its_own_heartbeat(monkeypatch):
    from app.modules.calendar import runner

    monkeypatch.setenv("CALENDAR_ENABLED", "true")
    async def no_reels(*_a, **_k):
        return 0

    monkeypatch.setattr(runner, "prerender_reels", no_reels)  # not asyncio.sleep: _spin replaces it
    doc = (await _spin(runner, monkeypatch, LoopDb(), runner.render_loop))["calendar_reels"]
    assert doc["last_start_at"] and doc["last_ok_at"]


async def test_newsroom_runner_records_a_failed_cycle_as_an_error(monkeypatch):
    from app.modules.newsroom import runner
    monkeypatch.setenv("NEWSROOM_ENABLED", "true")
    monkeypatch.setattr(runner, "default_stages", lambda: (_ for _ in ()).throw(RuntimeError("no stages")))

    class Store:
        def __init__(self, db):
            pass

        async def set_run(self, **k):
            pass
    monkeypatch.setattr(runner, "Store", Store)
    doc = (await _spin(runner, monkeypatch, LoopDb()))["newsroom"]
    assert doc["last_error"] == "RuntimeError: no stages" and "last_ok_at" not in doc


async def test_engage_runner_records_a_heartbeat_when_connected(monkeypatch):
    from app.modules.engage import runner
    monkeypatch.setenv("ENGAGE_ENABLED", "true")
    monkeypatch.setenv("META_PAGE_ID", "P1")
    monkeypatch.setenv("META_PAGE_ACCESS_TOKEN", "EAAB" + "x" * 30)

    class Svc:
        def __init__(self, *a, **k):
            pass

        async def run_once(self):
            return {}
    monkeypatch.setattr(runner, "EngageService", Svc)
    monkeypatch.setattr(runner, "EngageGraph", lambda cfg: None)
    monkeypatch.setattr(runner, "default_llm", lambda: None)
    monkeypatch.setattr(runner, "_ig", lambda cfg: None)
    monkeypatch.setattr(runner, "interest_resolver", lambda *a: None)
    doc = (await _spin(runner, monkeypatch, LoopDb()))["engage"]
    assert doc["last_start_at"] and doc["last_ok_at"]


async def test_reel_loop_records_a_heartbeat(monkeypatch):
    db = LoopDb()

    class Jobs:
        async def fail_stale(self):
            pass

        async def run_once(self):
            return False
    docs = await _spin(listing_reel, monkeypatch, db, lambda: listing_reel.loop(lambda: Jobs(), poll=0, get_db=lambda: db))
    assert docs["listing_reels"]["last_start_at"] and docs["listing_reels"]["last_ok_at"]


async def _noop_counts(*a, **k):
    return {}


async def test_worker_applies_the_startup_wiring_before_its_loops_run(events, monkeypatch):
    """The loops use callbacks wired at startup (app/wiring.py): the comment assistant's listing facts, the grounded
    answers' sample homes. The API wires them when its route list loads; the worker must wire them itself."""
    from app.modules.engage import service as engage_service
    from app.modules.knowledge import grounding

    monkeypatch.setattr(engage_service, "_listing_facts", {"from_docs": None})  # as in a fresh worker process
    monkeypatch.setattr(grounding, "_sources", {**grounding._sources, "evergreen_post": lambda slug: None})
    seen = {}

    async def loop():
        seen["listing_facts"] = engage_service._listing_facts["from_docs"]
        seen["evergreen_post"] = grounding._sources["evergreen_post"]
        await asyncio.Event().wait()

    stop = asyncio.Event()
    task = asyncio.create_task(worker.run(stop, table={"engage": loop}, get_db=lambda: LeaseDb()))
    for _ in range(50):
        await asyncio.sleep(0.01)
        if seen:
            break
    stop.set()
    await asyncio.wait_for(task, 5)
    from app.modules.calendar.library import BY_SLUG
    from app.modules.marketing.facts import Facts
    assert seen["listing_facts"] == Facts.from_docs
    assert seen["evergreen_post"] == BY_SLUG.get


def test_the_watch_expects_only_the_loops_of_the_roles_that_run(monkeypatch):
    # since reels are drawn by Cloud Run the media container runs `dispatch`: its three drawing loops are not missing, just elsewhere
    monkeypatch.setattr(worker.settings, "media_role", "dispatch")
    names = set(worker.deployed_intervals())
    assert "render_dispatch" in names and "system_watch" in names and "project_enrich" in names
    assert not names & {"calendar_reels", "listing_reels", "marketing_runs"}
    monkeypatch.setattr(worker.settings, "media_role", "media")
    assert {"calendar_reels", "listing_reels", "marketing_runs"} <= set(worker.deployed_intervals())
    monkeypatch.setattr(worker.settings, "media_role", "nonsense")
    assert worker.deployed_roles()[-1] == "media"



# ---- loops begin one after another (every deploy restarted them all in the same second, 2026-12-23) ---------------------------
def test_loops_buyers_wait_on_begin_at_once_and_heavy_ones_in_turn():
    for role in ("conversations", "newsroom", "dispatch"):
        waits = worker.start_waits(worker.ROLE_LOOPS[role])
        assert len(set(waits.values())) == len(waits)   # no two together
    assert not {"engage", "inbound_messages", "lead_clock", "lead_followups", "calendar", "system_watch"} & set(worker.START_IN_TURN)
    assert set(worker.START_IN_TURN) <= set(worker.ALL_LOOP_NAMES)
    assert worker.start_waits(["seo", "geoip"]) == {"seo": 0, "geoip": worker.START_GAP_S}   # only this process's loops are counted


def test_no_loop_waits_so_long_at_the_start_that_its_heartbeat_looks_stopped():
    intervals = worker.expected_intervals()
    for role in ("conversations", "newsroom"):
        for name, wait in worker.start_waits(worker.ROLE_LOOPS[role]).items():
            assert intervals[name] is None or wait <= intervals[name], name


async def test_a_loop_waits_its_turn_before_its_first_round(monkeypatch):
    slept, ran = [], []

    async def sleep(s):
        slept.append(s)

    async def loop():
        ran.append(list(slept))
    monkeypatch.setattr(worker.asyncio, "sleep", sleep)
    await worker._starting_after(60.0, loop)()
    assert ran == [[60.0]]
    assert worker._starting_after(0, loop) is loop
