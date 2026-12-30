"""Admin home: owner gating, overview aggregation, pause switches gating the runners, invite-request invite / dismiss."""
import asyncio
import logging
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.admin import health
from app.platform import controls
from app.modules.admin import router as ar
from app.modules.admin.service import AdminService, day_start
from app.modules.concierge import router as cr
from app.platform.components import GROUPS

from ..concierge.helpers import make

NOW = datetime(2026, 10, 2, 6, 0, 0)  # 11:30 in India
OWNER = SimpleNamespace(id="OWNER", is_superuser=True)
AGENT = SimpleNamespace(id="agent1", is_superuser=False)


async def ok_ping():
    return {"ok": True, "configured": True}


def client(user, db=None, ping=ok_ping):
    svc, db, _ = make(db)
    cr.limiter.hits.clear()
    health._ai_cache.clear()
    app = FastAPI()
    app.include_router(ar.router, prefix="/admin")
    app.dependency_overrides[ar.get_service] = lambda: AdminService(db, now=lambda: NOW)
    app.dependency_overrides[cr.get_service] = lambda: svc
    app.dependency_overrides[ar.get_ai_ping] = lambda: ping
    app.dependency_overrides[current_active_user] = lambda: user
    return TestClient(app), db, svc


@pytest.fixture(autouse=True)
def quiet_env(monkeypatch):
    for k in ("CONCIERGE_OWNER_IDS", "CALENDAR_ENABLED", "NEWSROOM_ENABLED", "ENGAGE_ENABLED", "WHATSAPP_ENABLED", "META_PAGE_ID",
              "META_PAGE_ACCESS_TOKEN", "META_IG_BUSINESS_ID", "SOCIAL_DRY_RUN"):
        monkeypatch.delenv(k, raising=False)


# ---- owner gating ------------------------------------------------------------------------------------------------------
def test_every_route_is_owner_only():
    c, _, _ = client(AGENT)
    assert c.get("/admin/overview").status_code == 403
    assert c.post("/admin/controls", json={"posting_paused": True}).status_code == 403
    assert c.get("/admin/invite-requests").status_code == 403
    assert c.post("/admin/invite-requests/x/invite").status_code == 403
    assert c.post("/admin/invite-requests/x/dismiss").status_code == 403
    for route in ar.router.routes:
        assert any(getattr(d.call, "__name__", "") == "owner_only" for d in route.dependant.dependencies), route.path


def test_concierge_owner_ids_grant_access(monkeypatch):
    monkeypatch.setenv("CONCIERGE_OWNER_IDS", "u9, u10")
    assert client(SimpleNamespace(id="u10", is_superuser=False))[0].get("/admin/controls").status_code == 200
    assert client(SimpleNamespace(id="u11", is_superuser=False))[0].get("/admin/controls").status_code == 403


# ---- overview ----------------------------------------------------------------------------------------------------------
def test_day_start_is_midnight_in_india():
    assert day_start(NOW) == datetime(2026, 10, 1, 18, 30)
    assert day_start(datetime(2026, 10, 1, 19, 0)) == datetime(2026, 10, 1, 18, 30)


async def seed(db):
    today, days3, days10 = NOW - timedelta(hours=1), NOW - timedelta(days=3), NOW - timedelta(days=10)
    contacts = db.get_collection("contacts")
    await contacts.insert_one({"source": "chat", "anon_ids": ["chat-abc"], "created_at": today, "phone": "+919000000099"})
    await contacts.insert_one({"source": "whatsapp", "anon_ids": ["whatsapp:1"], "created_at": today, "phone": "+919000000098"})
    await contacts.insert_one({"source": "facebook_comment", "anon_ids": [], "created_at": days3, "requirement": {"bhk": 2}})
    # not leads, on any screen (tracking.leadcount): a hello with nothing more, one of us testing, our own number
    await contacts.insert_one({"source": "facebook_comment", "anon_ids": [], "created_at": today, "stage": "new"})
    await contacts.insert_one({"source": "chat", "anon_ids": ["chat-t"], "created_at": today, "phone": "+919000000097", "name": "Test lead"})
    await contacts.insert_one({"source": "whatsapp", "anon_ids": [], "created_at": today, "phone": "+919767971656"})
    await contacts.insert_one({"source": "whatsapp", "anon_ids": [], "created_at": days10})
    for ts in (today, days3, days10):
        await db.get_collection("interest_events").insert_one({"type": "interest", "ts": ts})
    await db.get_collection("interest_events").insert_one({"type": "click", "ts": today})
    await db.get_collection("engage_comments").insert_one({"status": "replied", "replied_at": today})
    await db.get_collection("engage_comments").insert_one({"status": "dry_run", "processed_at": today})
    cal = db.get_collection("content_calendar")
    await cal.insert_one({"status": "published", "channel": "facebook_page", "published_at": today})
    await cal.insert_one({"status": "published", "channel": "instagram", "published_at": days3})
    await cal.insert_one({"status": "planned", "channel": "instagram"})
    await cal.insert_one({"status": "planned", "channel": "facebook_page"})
    await db.get_collection("publications").insert_one({"status": "published", "channel": "instagram", "updated_at": today})
    await db.get_collection("newsroom_items").insert_one({"status": "pending_review"})
    await db.get_collection("invite_requests").insert_one({"_id": ObjectId(), "name": "Web Person", "phone": "+919000000017", "city": "Pune",
                                                           "status": "new", "created_at": today})
    await db.get_collection("invite_requests").insert_one({"name": "Old", "phone": "+919000000018", "status": "invited", "created_at": days3})
    await db.get_collection("engage_status").insert_one({"_id": "facebook", "ok": False, "reconnect": True, "code": 190, "checked_at": today})
    await db.get_collection("calendar_status").insert_one({"_id": "runner", "last_run_at": today, "last_error": None})


def test_overview_counts_waiting_agents_health_and_controls(monkeypatch):
    monkeypatch.setenv("CALENDAR_ENABLED", "true")
    monkeypatch.setenv("META_PAGE_ID", "P1")
    monkeypatch.setenv("META_PAGE_ACCESS_TOKEN", "EAAB" + "x" * 30)
    from app.modules.admin import watch

    async def fetched(db, now):   # no network in tests: the robots.txt row is checked in test_health_rows_lead_spec
        return {"key": "robots", "label": "robots.txt", "status": "ok", "text": "Loads", "fix": ""}
    monkeypatch.setattr(watch, "_robots_row", fetched)
    c, db, svc = client(OWNER)
    asyncio.run(seed(db))
    asyncio.run(svc.create_agent("OWNER", "Rahul Sharma", "+919876543210", "Rahul, Baner"))
    r = c.get("/admin/overview")
    assert r.status_code == 200
    o = r.json()
    t, w = o["counts"]["today"], o["counts"]["week"]
    assert t["leads"] == 2 and t["chat_leads"] == 1 and t["whatsapp_leads"] == 1
    assert w["leads"] == 3 and w["leads_by_source"] == {"chat": 1, "whatsapp": 1, "facebook_comment": 1}
    assert t["interest_taps"] == 1 and w["interest_taps"] == 2
    assert t["comments_answered"] == 1
    assert t["posts_published"] == {"facebook_page": 1, "instagram": 1}
    assert w["posts_published"] == {"facebook_page": 1, "instagram": 2}
    assert o["waiting"] == {"posts": 2, "news": 1, "invite_requests": 1}
    assert [x["name"] for x in o["invite_requests"]] == ["Web Person"]
    assert o["invite_requests"][0]["mobile"] == "90******17"
    assert o["agents"][0]["name"] == "Rahul Sharma" and o["agents"][0]["progress"]["total"] == 8 and o["agents"][0]["mobile"] == "98******10"
    rows = {h["key"]: h for h in o["health"]}
    assert set(rows) == {"facebook", "instagram", "whatsapp", "messenger", "ai", "posting", "comments", "news", "indexnow", "google_index",
                         "neighbourhoods", "enrich", "freshness", "page_check", "google_search", "press", "area_pictures", "photo_scout",
                         "system_watch", "from_above", "trackers", "disk", "youtube", "vm_check", "site",
                         # the lead response spec (6 Dec 2026); Google impressions shows only with Search Console connected
                         "leads_overdue", "whatsapp_funds", "whatsapp_delivery", "robots", "memory",
                         # brochure plans and figures that wait for a person's tick
                         "brochure_checks"}
    assert all(r["group"] in GROUPS and r["level"] in ("down", "degraded", "todo") for r in rows.values())
    assert rows["system_watch"]["status"] == "bad"   # no worker in a test: the watch never ran, and the screen says so
    assert rows["press"]["status"] == "warn" and "PRESS_AGENT" in rows["press"]["fix"]   # off by default
    assert rows["area_pictures"]["status"] == "warn" and "AREA_FROM_ABOVE" in rows["area_pictures"]["fix"]   # off by default
    assert rows["from_above"]["status"] == "ok"   # AWS open data needs no account (areastats.earthsearch)
    assert rows["enrich"]["status"] == "warn" and "PROJECT_ENRICH_ENABLED" in rows["enrich"]["fix"]   # off by default
    assert rows["freshness"]["status"] == "ok" and rows["freshness"]["text"] == "First count runs within a day"
    assert rows["messenger"]["status"] == "warn"  # off by default
    assert rows["facebook"]["status"] == "bad" and "meta_connect.ps1" in rows["facebook"]["fix"]
    assert rows["ai"]["status"] == "ok" and rows["posting"]["status"] == "ok" and rows["posting"]["last_run_at"]
    assert rows["news"]["status"] == "warn" and rows["whatsapp"]["status"] == "warn"
    assert o["controls"]["posting_paused"] is False
    for phone in ("9876543210", "9000000017", "9000000099"):  # no phone numbers in the answer, only masked ones
        assert phone not in r.text


def test_ai_ping_is_cached_for_ten_minutes():
    health._ai_cache.clear()
    calls, t = [], [1000.0]

    async def ping():
        calls.append(1)
        return {"ok": len(calls) > 1, "configured": True}

    clock = lambda: t[0]
    assert asyncio.run(health.ai_status(ping, clock))["ok"] is False
    t[0] += 599
    assert asyncio.run(health.ai_status(ping, clock))["ok"] is False and len(calls) == 1
    t[0] += 2
    assert asyncio.run(health.ai_status(ping, clock))["ok"] is True and len(calls) == 2


def test_ai_ping_failure_shows_red():
    async def broken():
        raise RuntimeError("down")
    c, _, _ = client(OWNER, ping=broken)
    rows = {h["key"]: h for h in c.get("/admin/overview").json()["health"]}
    assert rows["ai"]["status"] == "bad" and rows["ai"]["fix"]


# ---- controls ----------------------------------------------------------------------------------------------------------
def test_controls_store_who_and_when_and_show_in_health():
    c, db, _ = client(OWNER)
    assert c.post("/admin/controls", json={"bogus": True}).status_code == 422
    r = c.post("/admin/controls", json={"posting_paused": True})
    assert r.json()["posting_paused"] is True and r.json()["comments_paused"] is False and r.json()["updated_by"] == "OWNER"
    c.post("/admin/controls", json={"news_paused": True})
    doc = asyncio.run(db.get_collection("admin_settings").find_one({"_id": "controls"}))
    assert doc["posting_paused"] and doc["news_paused"] and len(doc["history"]) == 2 and doc["history"][0]["by"] == "OWNER"
    rows = {h["key"]: h for h in c.get("/admin/overview").json()["health"]}
    assert rows["posting"]["text"] == "Paused by you"
    assert c.post("/admin/controls", json={"posting_paused": False}).json()["posting_paused"] is False
    assert r.json()["whatsapp_ai_on"] is False and c.post("/admin/controls", json={"whatsapp_ai_on": True}).json()["whatsapp_ai_on"] is True
    assert c.get("/admin/controls").json()["news_paused"] is True


async def _spin(module, monkeypatch, db):
    real_sleep = asyncio.sleep

    async def quick(_):
        await real_sleep(0)

    monkeypatch.setattr(module, "get_database", lambda: db)
    monkeypatch.setattr(module.asyncio, "sleep", quick)
    task = asyncio.create_task(module.loop())
    for _ in range(10):
        await real_sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def _paused_db(**flags):
    from tests.modules.fakes import FakeDb
    db = FakeDb()
    await controls.set_controls(db, flags, "OWNER", NOW)
    return db


async def test_calendar_runner_skips_while_posting_is_paused(monkeypatch, caplog):
    from app.modules.calendar import runner
    monkeypatch.setenv("CALENDAR_ENABLED", "true")
    calls = []

    async def run_once(*a, **k):
        calls.append(1)
        return {}

    monkeypatch.setattr(runner, "run_once", run_once)
    monkeypatch.setattr(runner, "prerender_reels", lambda *a, **k: asyncio.sleep(0))
    caplog.set_level(logging.INFO, logger=runner.__name__)
    await _spin(runner, monkeypatch, await _paused_db(posting_paused=True))
    assert calls == [] and "paused by owner" in caplog.text
    await _spin(runner, monkeypatch, await _paused_db(posting_paused=False, news_paused=True))
    assert calls  # resumed: the cycle runs again


async def test_newsroom_runner_skips_while_news_is_paused(monkeypatch, caplog):
    from app.modules.newsroom import runner
    monkeypatch.setenv("NEWSROOM_ENABLED", "true")
    calls = []

    async def cycle(*a, **k):
        calls.append(1)
        return {}

    monkeypatch.setattr(runner, "cycle", cycle)
    caplog.set_level(logging.INFO, logger=runner.__name__)
    await _spin(runner, monkeypatch, await _paused_db(news_paused=True))
    assert calls == [] and "paused by owner" in caplog.text
    await _spin(runner, monkeypatch, await _paused_db(posting_paused=True))
    assert calls


async def test_engage_runner_skips_while_comments_are_paused(monkeypatch, caplog):
    from app.modules.engage import runner
    monkeypatch.setenv("ENGAGE_ENABLED", "true")
    monkeypatch.setenv("META_PAGE_ID", "P1")
    monkeypatch.setenv("META_PAGE_ACCESS_TOKEN", "EAAB" + "x" * 30)
    calls = []

    class Svc:
        def __init__(self, *a, **k):
            pass

        async def run_once(self):
            calls.append(1)
            return {}

    monkeypatch.setattr(runner, "EngageService", Svc)
    monkeypatch.setattr(runner, "default_llm", lambda: None)
    caplog.set_level(logging.INFO, logger=runner.__name__)
    await _spin(runner, monkeypatch, await _paused_db(comments_paused=True))
    assert calls == [] and "paused by owner" in caplog.text
    await _spin(runner, monkeypatch, await _paused_db(comments_paused=False))
    assert calls


async def test_a_broken_settings_read_never_pauses():
    class Broken:
        def get_collection(self, name):
            raise RuntimeError("db down")
    assert await controls.is_paused(Broken(), "posting_paused") is False


# ---- invite requests ---------------------------------------------------------------------------------------------------
def test_invite_request_creates_the_agent_and_marks_it_invited():
    c, db, _ = client(OWNER)
    asyncio.run(seed(db))
    items = c.get("/admin/invite-requests").json()["items"]
    assert len(items) == 1 and items[0]["mobile"] == "90******17"
    rid = items[0]["id"]
    r = c.post(f"/admin/invite-requests/{rid}/invite")
    assert r.status_code == 200
    out = r.json()
    assert len(out["code"]) == 6 and "9000000017" in out["whatsapp_message"] and out["agent"]["name"] == "Web Person"
    assert out["request"]["status"] == "invited"
    doc = asyncio.run(db.get_collection("invite_requests").find_one({"_id": ObjectId(rid)}))
    assert doc["status"] == "invited" and doc["invited_by"] == "OWNER" and doc["agent_id"] == out["agent"]["id"]
    assert c.get("/admin/invite-requests").json()["items"] == []
    assert c.post(f"/admin/invite-requests/{rid}/invite").status_code == 409
    agents = c.get("/admin/overview").json()["agents"]
    assert [a["name"] for a in agents] == ["Web Person"]


def test_dismiss_and_missing_request():
    c, db, _ = client(OWNER)
    asyncio.run(seed(db))
    rid = c.get("/admin/invite-requests").json()["items"][0]["id"]
    assert c.post(f"/admin/invite-requests/{rid}/dismiss").json()["status"] == "dismissed"
    assert c.post(f"/admin/invite-requests/{rid}/dismiss").status_code == 409
    assert c.post(f"/admin/invite-requests/{ObjectId()}/invite").status_code == 404
    assert c.get("/admin/overview").json()["agents"] == []


# ---- search engines (docs/plan/seo.md) --------------------------------------------------------------------------------
def test_seo_rows_say_what_is_off_failing_or_working():
    from datetime import datetime, timezone
    from app.modules.admin.health import seo_rows
    at = datetime(2026, 10, 12, 9, 0, tzinfo=timezone.utc)
    off = seo_rows(indexnow_on=False, gsc_on=False, indexnow=None, coverage=None, pages=None)
    assert [(r["key"], r["status"]) for r in off] == [("indexnow", "warn"), ("google_index", "warn"), ("neighbourhoods", "warn")]
    assert "INDEXNOW_KEY" in off[0]["fix"] and "GSC_SA_KEY_B64" in off[1]["fix"]
    refused = seo_rows(indexnow_on=True, gsc_on=True, indexnow={"status": 403, "failed_at": at}, coverage=None, pages=None)
    assert refused[0]["status"] == "bad" and "403" in refused[0]["text"] and refused[1]["text"].startswith("On, first check")
    cov = {"at": at, "inspected": 10, "indexed": 5, "missing_by_state": {"Crawled - currently not indexed": 4, "URL is unknown to Google": 1}}
    rows = seo_rows(indexnow_on=True, gsc_on=True, indexnow={"at": at, "sent": 7, "status": 200}, coverage=cov,
                    pages={"near_page_one": [{"path": "/a"}, {"path": "/b"}]})
    assert rows[0]["status"] == "ok" and "7" in rows[0]["text"]
    assert rows[1]["status"] == "warn" and rows[1]["text"] == "5 of 10 checked sitemap pages are in Google; 2 pages just off page one"
    assert rows[1]["fix"] == 'Most common reason: "Crawled - currently not indexed" (4 pages)'
    assert seo_rows(indexnow_on=True, gsc_on=True, indexnow=None, coverage={**cov, "indexed": 9}, pages=None)[1]["status"] == "ok"


def test_neighbourhood_article_row():
    from app.modules.admin.health import seo_rows
    def row(**kw):
        return seo_rows(indexnow_on=True, gsc_on=True, indexnow=None, coverage=None, pages=None, **kw)[-1]
    assert row()["status"] == "warn" and "COMMUNITY_ARTICLES_ENABLED" in row()["fix"]
    assert row(articles_on=True, articles={"found": 0})["text"].startswith("On, finding")
    r = row(articles_on=True, articles={"found": 9, "published": 4, "last_note": "Ubale Nagar: too few facts"})
    assert r["text"] == "4 published of 9 neighbourhoods found" and r["fix"] == "Last one held back: Ubale Nagar: too few facts"


def test_pictures_row_off_missing_or_stale():
    from app.modules.admin.health import pictures_row
    off = pictures_row(False, None)
    assert off["status"] == "warn" and "AREA_FROM_ABOVE" in off["fix"]
    missing = pictures_row(True, {"areas": 8, "missing": ["Baner", "Wakad"], "worst_days": None, "worst_area": None})
    assert missing["status"] == "warn" and "2 of 8" in missing["text"] and "Baner" in missing["text"]
    fresh = pictures_row(True, {"areas": 8, "missing": [], "worst_days": 120, "worst_area": "Kharadi"})
    assert fresh["status"] == "ok" and "120 days" in fresh["text"]
    stale = pictures_row(True, {"areas": 8, "missing": [], "worst_days": 500, "worst_area": "Kharadi"})
    assert stale["status"] == "warn" and "Kharadi" in stale["text"] and "500" in stale["text"]


# ---- hot projects banner (areastats/spotlight.py) --------------------------------------------------------------------------
def test_the_owner_sets_the_hot_projects_banner_and_sees_what_it_shows():
    from app.modules.newsroom.store import Store
    c, db, _ = client(OWNER)
    asyncio.run(Store(db).projects.insert_one({"_id": "P1", "regno": "P1", "name": "Camelot", "locality": "kharadi", "news": [],
                                               "page_slug": "camelot-kharadi", "promoter": "Lodha", "completion_now": "2029-10-30"}))
    assert c.put("/admin/spotlight", json={"items": [{"slug": "nope"}]}).status_code == 400   # never a link to a missing page
    r = c.put("/admin/spotlight", json={"auto": False, "items": [{"slug": "camelot-kharadi", "area": "kharadi", "note": "New tower"}]})
    assert r.status_code == 200
    body = c.get("/admin/spotlight").json()
    assert body["auto"] is False and body["items"][0]["area"] == "kharadi" and body["updated_by"] == "OWNER"
    assert body["preview"] == []   # an area pick is not shown on pages with no area
    assert client(AGENT)[0].put("/admin/spotlight", json={"items": []}).status_code == 403


# ---- loops the pages depend on, and fresh pages (docs/plan/seo-system.md 8a, step 1) ------------------------------------------
def test_a_stopped_seo_loop_is_red_with_how_to_read_its_log():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc)
    beat = {"last_start_at": now - timedelta(hours=5), "last_ok_at": now - timedelta(hours=5)}
    r = health.loop_row("seo", "SEO loop", beat, 1800.0, now, "", "rankings are not being updated")
    assert r["status"] == "bad" and r["text"] == "Stopped: no round for 5 hours; rankings are not being updated"
    assert "pipeline=seo" in r["fix"]
    assert health.loop_row("seo", "SEO loop", {"last_ok_at": now - timedelta(minutes=20)}, 1800.0, now, "", "x")["status"] == "ok"


def test_a_loop_whose_last_round_failed_is_amber_with_the_error():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc)
    beat = {"last_ok_at": now - timedelta(minutes=40), "last_error_at": now - timedelta(minutes=5), "last_error": "gsc failed"}
    r = health.loop_row("seo", "SEO loop", beat, 1800.0, now, "", "x")
    assert r["status"] == "warn" and "gsc failed" in r["text"]


def test_a_loop_switched_off_says_how_to_switch_it_on_or_is_left_out():
    from datetime import datetime, timezone
    now = datetime(2026, 10, 26, 9, 0, tzinfo=timezone.utc)
    r = health.loop_row("enrich", "Project page refresh", None, None, now, "Set PROJECT_ENRICH_ENABLED=true", "pages go old")
    assert r["status"] == "warn" and r["fix"] == "Set PROJECT_ENRICH_ENABLED=true"
    assert health.loop_row("seo", "SEO loop", None, None, now, "", "x") is None   # the IndexNow and Google rows already say why


def test_stale_project_pages_turn_the_freshness_row_amber_then_red():
    def row(fresh):
        return health.freshness_row({"pages": 100, "fresh": fresh, "oldest": [{"slug": "sky-one", "updated": "2026-08-01T00:00:00"}]}, 35)
    assert row(90)["status"] == "ok" and row(90)["fix"] == ""
    assert row(60)["status"] == "warn" and "/projects/sky-one (2026-08-01)" in row(60)["fix"]
    assert row(20)["status"] == "bad"
    assert row(90)["text"] == "90 of 100 live project pages in our areas updated in the last 35 days (90%)"
