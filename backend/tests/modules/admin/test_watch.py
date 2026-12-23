"""The system watch (admin/watch.py): the owner hears when something stops, once, again daily while it lasts, and when it is
fixed; a morning report every day; an outside check that fails when the watch itself is quiet."""
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.admin import health, router as ar, watch
from app.modules.admin.service import AdminService
from app.modules.areastats import budget, owner
from app.modules.areastats.webfacts import NO_ANSWER
from app.platform import heartbeats
from app.platform.components import GROUPS, finish

from ..fakes import FakeDb

NOW = datetime(2026, 11, 19, 2, 0, tzinfo=timezone.utc)      # 07:30 in India, before the morning report
MORNING = datetime(2026, 11, 19, 4, 5, tzinfo=timezone.utc)  # 09:35 in India (the summary is at 9:30 since 6 Dec 2026)

OUT = {"key": "google_search", "label": "Google search (Serper)", "status": "bad", "text": "Out of credits (0)", "fix": "Top up"}
FINE = {"key": "google_search", "label": "Google search (Serper)", "status": "ok", "text": "2499 searches left", "fix": ""}
LATE = {"key": "leads_overdue", "label": "Leads overdue", "status": "bad", "text": "15 overdue", "fix": "Call"}
SILENT = {"key": "whatsapp", "label": "WhatsApp", "status": "bad", "text": "3 messages not answered", "fix": ""}
OFF = {"key": "messenger", "label": "Messenger", "status": "warn", "text": "DM replies are off", "fix": ""}


def as_read(*rows, now=NOW):
    """Rows as the screen and the watch get them: with their component's level and what they wait for."""
    return finish(rows, watch.components(), now)


class Told:
    def __init__(self):
        self.said = []

    async def __call__(self, kind, summary):
        self.said.append((kind, summary))


async def test_a_problem_is_told_once_then_daily_while_it_lasts_then_fixed():
    db, told = FakeDb(), Told()
    await watch.watch_once(db, NOW, [OUT, OFF], told)
    assert told.said == [("system_alert", "Google search (Serper): Out of credits (0). Fix: Top up")]
    await watch.watch_once(db, NOW + timedelta(minutes=15), [OUT, OFF], told)
    assert len(told.said) == 1                                       # every 15 minutes would be noise
    await watch.watch_once(db, NOW + watch.REPEAT, [OUT, OFF], told)
    assert len(told.said) == 2 and told.said[-1][0] == "system_alert"   # still out a day later: said again
    await watch.watch_once(db, NOW + watch.REPEAT + timedelta(minutes=15), [FINE, OFF], told)
    assert told.said[-1] == ("system_alert", "Fixed: Google search (Serper) is working again")


async def test_a_switched_off_feature_is_no_alarm_but_low_credits_are():
    db, told = FakeDb(), Told()
    low = {**FINE, "status": "warn", "text": "120 searches left"}
    await watch.watch_once(db, NOW, as_read(OFF, low), told)
    assert [s for _, s in told.said] == ["Google search (Serper): 120 searches left"]


async def test_a_problem_getting_worse_is_told_at_once():
    db, told = FakeDb(), Told()
    await watch.watch_once(db, NOW, as_read({**OUT, "status": "warn", "text": "120 searches left"}), told)
    await watch.watch_once(db, NOW + timedelta(minutes=15), [OUT], told)
    assert len(told.said) == 2


async def test_the_morning_report_comes_once_a_day_after_nine_in_india():
    db, told = FakeDb(), Told()
    await watch.watch_once(db, NOW, [FINE], told)
    await watch.watch_once(db, MORNING - timedelta(minutes=10), [FINE], told)   # 9:25: not yet
    assert told.said == []
    await watch.watch_once(db, MORNING, [FINE], told)
    await watch.watch_once(db, MORNING + timedelta(hours=3), [FINE], told)
    assert told.said == [("system_daily", "All 1 checks fine. Google search (Serper): 2499 searches left")]
    await watch.watch_once(db, MORNING + timedelta(days=1), [FINE], told)
    assert len(told.said) == 2


def test_the_morning_report_leads_with_what_needs_the_owner():
    assert watch.daily_report([OUT, OFF]).startswith("1 need you: Google search (Serper)")


def test_a_stopped_or_failing_loop_is_named_and_a_slow_round_is_not():
    beats = {"seo": {"last_ok_at": NOW - timedelta(hours=3)},
             "project_enrich": {"last_start_at": NOW - timedelta(minutes=14)},            # one long round, not stopped
             "radar": {"last_ok_at": NOW - timedelta(hours=2), "last_error_at": NOW - timedelta(minutes=5), "last_error": "boom"}}
    intervals = {"seo": 900.0, "project_enrich": 180.0, "radar": 600.0, "press": None, "engage": 60.0}
    row = health.loops_row(beats, intervals, NOW)
    assert row["status"] == "bad"
    assert "seo (3 hours)" in row["text"] and "engage (never ran)" in row["text"] and "radar: boom" in row["text"]
    assert "project_enrich" not in row["text"] and "press" not in row["text"]
    fine = health.loops_row({"seo": {"last_ok_at": NOW - timedelta(minutes=5)}}, {"seo": 900.0}, NOW)
    assert fine["status"] == "ok" and fine["text"] == "All 1 running"


def test_reading_that_comes_back_empty_is_an_alarm():
    assert health.reading_row(True, {"reads": 0})["status"] == "bad"
    assert health.reading_row(True, {"reads": 40, "with_sites": 30, "no_answer": 20})["status"] == "bad"
    assert health.reading_row(True, {"reads": 40, "with_sites": 30, "no_answer": 7})["status"] == "warn"
    assert health.reading_row(True, {"reads": 4, "with_sites": 4, "no_answer": 4})["status"] == "ok"    # too few to judge
    assert health.reading_row(False, {"reads": 0}) is None                                                # reading switched off
    refused = health.reading_row(True, {"reads": 40, "with_sites": 30, "no_answer": 0, "paid_refusing": ["lite"], "free_calls": 400})
    assert refused["status"] == "bad" and "ai.studio/spend" in refused["fix"]


async def test_reading_counts_the_last_day_from_the_records():
    db = FakeDb()
    projects = db.get_collection("projects")
    answered = {"web_facts": {"at": NOW, "read": [{"why": "2 facts"}]}, "enrichment": {"steps": {"web": {"checked": "2 facts from 1 of 2 sites"}}}}
    unanswered = {"web_facts": {"at": NOW, "read": [{"why": NO_ANSWER}]},
                  "enrichment": {"steps": {"web": {"checked": f"0 facts from 0 of 2 sites; {NO_ANSWER} on 2 of 2 pages"}}}}
    await projects.insert_one({"_id": "A", "enriched_at": NOW, **answered, "search_state": {"in": True, "at": NOW}})
    await projects.insert_one({"_id": "B", "enriched_at": NOW, **unanswered})
    await projects.insert_one({"_id": "C", "enriched_at": NOW, "cluster_primary": "A", **unanswered})     # a tower: read on A
    await projects.insert_one({"_id": "D", "enriched_at": NOW - timedelta(days=2), **unanswered})        # not today
    await db.get_collection(budget.USAGE).insert_one({"_id": budget.day_of(NOW), "free_calls": 400, "pools": {
        "lite": {"streak": budget.REFUSED_AFTER, "failed_at": NOW - timedelta(minutes=5)},
        "gemini": {"streak": budget.REFUSED_AFTER, "failed_at": NOW - timedelta(hours=5)}}})       # long ago: tried again since
    r = await owner.reading(db, NOW)
    assert (r["reads"], r["with_sites"], r["no_answer"], r["into_search"]) == (2, 2, 1, 1)
    assert r["paid_refusing"] == ["lite"] and r["free_calls"] == 400


async def test_the_watch_works_out_the_loops_row_and_tells_the_owner():
    db, told = FakeDb(), Told()
    await heartbeats.record(lambda: db, "seo", {"last_ok_at": NOW - timedelta(hours=5)})

    async def rows():
        kept = await db.get_collection(watch.COLLECTION).find_one({"_id": "_loops"})
        return [kept["row"]]
    out = await watch.cycle(db, NOW, {"seo": 900.0}, tell=told, rows_of=rows)
    assert out["alarms"] == ["loops"] and "seo" in told.said[0][1]


async def test_the_outside_check_fails_when_the_watch_is_quiet_or_buyers_are_stopped():
    db = FakeDb()
    assert (await watch.alive(db, NOW)) == {"ok": False, "failing": ["system_watch"], "degraded": []}
    await heartbeats.record(lambda: db, watch.NAME, {"last_ok_at": NOW - timedelta(minutes=10)})
    assert (await watch.alive(db, NOW))["ok"]
    await watch.watch_once(db, NOW, as_read(OUT, LATE), Told())       # credits out and leads overdue: named or left out, never "down"
    assert (await watch.alive(db, NOW)) == {"ok": True, "failing": [], "degraded": ["google_search"]}
    await watch.watch_once(db, NOW, as_read(OUT, SILENT), Told())
    assert (await watch.alive(db, NOW)) == {"ok": False, "failing": ["whatsapp"], "degraded": ["google_search"]}
    assert not (await watch.alive(db, NOW + timedelta(hours=1)))["ok"]     # the watch stopped: that alone fails the check


def test_the_public_check_answers_503_when_not_ok(monkeypatch):
    async def bad(db, now):
        return {"ok": False, "failing": ["loops"]}
    monkeypatch.setattr(watch, "alive", bad)
    monkeypatch.setattr(ar, "get_database", lambda: None)
    app = FastAPI()
    app.include_router(ar.public_router, prefix="/public")
    r = TestClient(app).get("/public/alive")
    assert r.status_code == 503 and r.json() == {"ok": False, "failing": ["loops"]}
    assert r.headers["cache-control"] == "no-store"


def test_alerts_ring_the_phone():
    from app.modules.notifications.push import TITLES
    assert "system_alert" in TITLES and "system_daily" in TITLES



async def test_a_disk_past_80_percent_rings_the_owner_and_past_90_is_red():
    # The site's kept pages filled the VM's disk to 92% in 12 hours (2026-12-05); the VM's own check wrote it to a log only.
    gb = 2**30
    assert health.disk_row(70 * gb, 100 * gb)["status"] == health.OK
    warn = health.disk_row(80 * gb, 100 * gb)
    assert warn["status"] == health.WARN and warn["text"].startswith("80% full (20.0 GB free")
    assert health.disk_row(92 * gb, 100 * gb)["status"] == health.BAD
    assert health.disk_row(None, None)["status"] == health.WARN
    db, told = FakeDb(), Told()
    await watch.watch_once(db, NOW, as_read(warn), told)
    assert told.said == [("system_alert", "Server disk: " + warn["text"] + ". Fix: " + warn["fix"])]


def test_the_disk_is_read_from_the_root_the_containers_share():
    used, total = watch._disk_usage()
    assert total and 0 < used <= total


async def test_the_morning_report_leads_with_the_leads_summary():
    db, told = FakeDb(), Told()
    await watch.watch_once(db, MORNING, [FINE], told, brief="Yesterday: 2 new leads (1 hot).")
    assert told.said == [("system_daily", "Yesterday: 2 new leads (1 hot). Health: All 1 checks fine. Google search (Serper): 2499 searches left")]


def test_the_maharera_desk_row_says_when_nobody_reads_and_when_pages_are_refused():
    base = {"on": True, "budget": 100, "waiting": 40, "oldest_waiting_days": 0, "stopped": 0, "saved_today": 30, "saved_3d": 60,
            "refused_3d": 4}
    assert health.desk_row({**base, "on": False}) is None and health.desk_row(None) is None
    assert health.desk_row(base)["status"] == "ok"
    quiet = health.desk_row({**base, "saved_today": 0, "saved_3d": 0, "refused_3d": 0, "oldest_waiting_days": 3})
    assert quiet["status"] == "warn" and "Nothing read" in quiet["text"]
    assert health.desk_row({**base, "saved_3d": 0, "refused_3d": 0, "oldest_waiting_days": 1})["status"] == "ok"   # a new list is not quiet yet
    refused = health.desk_row({**base, "saved_3d": 20, "refused_3d": 10})
    assert refused["status"] == "warn" and "10 of 30" in refused["text"]
    assert health.desk_row({**base, "saved_3d": 1, "refused_3d": 3})["status"] == "ok"                              # too few to judge
    assert "2 stopped" in health.desk_row({**base, "stopped": 2})["text"]


async def test_every_component_that_stops_buyers_fails_the_outside_check():
    down = [c for c in watch.components() if c.level == "down"]
    assert {c.key for c in down} == {"site", "whatsapp", "robots", "system_watch"}
    for c in down:
        db = FakeDb()
        await heartbeats.record(lambda: db, watch.NAME, {"last_ok_at": NOW})
        await watch.watch_once(db, NOW, as_read({**OUT, "key": c.key, "label": c.label}), Told())
        assert (await watch.alive(db, NOW))["failing"] == [c.key]


async def test_overdue_leads_leave_the_system_alarm_without_being_called_fixed():
    db, told = FakeDb(), Told()
    await db.get_collection(watch.COLLECTION).insert_one({"_id": "leads_overdue", "status": "bad", "label": "Leads overdue", "told_at": NOW})
    await watch.watch_once(db, NOW, as_read(LATE), told)
    assert told.said == [] and (await watch.alive(db, NOW))["degraded"] == []
    assert await db.get_collection(watch.COLLECTION).count_documents({"_id": "leads_overdue"}) == 0


async def test_one_failure_is_one_message_that_names_what_it_stops():
    db, told = FakeDb(), Told()
    gemini = {"key": "gemini", "label": "Gemini", "status": "bad", "text": "Not answering", "fix": "Check the cap"}
    above = {"key": "from_above", "label": "Site from above", "status": "warn", "text": "Gemini is not answering for 13 days", "fix": ""}
    rows = as_read(gemini, above)
    assert rows[1]["waits_for"] == ["Gemini"]
    await watch.watch_once(db, NOW, rows, told)
    assert told.said == [("system_alert", "Gemini: Not answering. Also stopped by it: Site from above. Fix: Check the cap")]
    # Gemini is back and Site from above still is not: now it rings for itself
    await watch.watch_once(db, NOW, as_read({**gemini, "status": "ok"}, above), told)
    assert [s.split(":")[0] for _, s in told.said[1:]] == ["Site from above", "Fixed"]


async def test_a_source_that_cannot_be_read_says_so_and_its_alarms_are_not_called_fixed(monkeypatch):
    class Broken:
        COMPONENTS = ()

        @staticmethod
        async def rows(r):
            raise RuntimeError("no")

    async def none(r):
        return []
    monkeypatch.setattr(watch, "_server_rows", none)
    monkeypatch.setattr(watch, "_lead_rows", none)
    watch.configure({"areastats": Broken})
    db, told = FakeDb(), Told()
    await db.get_collection(watch.COLLECTION).insert_one({"_id": "google_search", "status": "bad", "label": "Google search", "told_at": NOW})

    async def ping():
        return {"ok": True}
    rows = await watch.health_rows(AdminService(db), ping)
    assert "unread_areastats" in {r["key"] for r in rows}
    await watch.watch_once(db, NOW, rows, told)
    assert not [s for _, s in told.said if s.startswith("Fixed")]


def test_every_loop_of_the_worker_belongs_to_exactly_one_component():
    """A new loop with no component would run, or stop, with no row of its own."""
    from app import worker
    claimed = [n for c in watch.components() for n in c.loops]
    loops = set(worker.ALL_LOOP_NAMES) | {n for names in worker.ROLE_LOOPS.values() for n in names}
    # the WhatsApp and Messenger rows both rest on the one loop that reads buyers' messages
    assert set(claimed) == loops and [n for n in set(claimed) if claimed.count(n) > 1] == ["inbound_messages"]


def test_every_component_is_well_formed():
    known = watch.components()
    keys = [c.key for c in known]
    assert len(keys) == len(set(keys))
    assert {c.group for c in known} == set(GROUPS)
    assert all(n in keys for c in known for n in c.causes)


async def test_every_row_on_the_screen_has_a_component():
    async def ping():
        return {"ok": True}
    db = FakeDb()
    from app.worker import expected_intervals
    await db.get_collection(watch.COLLECTION).insert_one({"_id": "_loops", "row": None, "intervals": expected_intervals()})
    rows = await watch.health_rows(AdminService(db), ping)
    known = {c.key for c in watch.components()}
    assert {r["key"] for r in rows} <= known
    radar = next(r for r in rows if r["key"] == "radar")          # no row of its own in the module: read from its heartbeat
    assert radar["off"] or radar["status"] == "bad"


def test_something_that_runs_but_puts_nothing_out_is_amber_and_rings():
    post = {"key": "posting", "label": "Posting", "status": "ok", "text": "Running", "fix": ""}
    fresh, quiet = (as_read({**post, "last_output_at": NOW - timedelta(days=d)})[0] for d in (1, 9))
    assert fresh["status"] == "ok" and not watch.alarms([fresh])
    assert quiet["status"] == "warn" and "nothing has come out for 9 days" in quiet["text"] and watch.alarms([quiet])
    paused = as_read({**post, "status": "warn", "text": "Paused by you", "last_output_at": NOW - timedelta(days=9)})[0]
    assert paused["text"] == "Paused by you" and not watch.alarms([paused])


def test_the_site_not_answering_is_red_and_a_slow_page_is_amber():
    fine = {"path": "/", "status": 200, "seconds": 0.6}
    assert health.site_row([fine])["status"] == "ok"
    assert health.site_row([{**fine, "status": 502}])["status"] == health.site_row([])["status"] == "bad"
    slow = health.site_row([fine, {"path": "/projects", "status": 200, "seconds": 11.2}])
    assert slow["status"] == "warn" and "/projects took 11 s" in slow["text"]
    assert "/studio (no answer)" in health.site_row([fine, {"path": "/studio", "status": None, "seconds": 20}])["text"]


async def test_each_components_days_are_counted_so_it_can_be_judged_after_a_month():
    db = FakeDb()
    for i in range(96):
        await watch.remember(db, NOW + timedelta(minutes=15 * i), as_read({**FINE, "status": "ok" if i % 4 else "bad"}, {**OFF, "off": True}))
    await watch.remember(db, NOW, as_read(LATE))                                         # one round is no month
    assert await watch.month(db, NOW + timedelta(days=2)) == {"google_search": 75}
    assert await watch.month(db, NOW + timedelta(days=40)) == {}
