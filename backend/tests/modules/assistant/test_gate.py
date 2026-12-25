"""The assistant's key opens only the allowlisted owner routes, inside its scope and limits, runs them as the owner, and every
call is logged (docs/plan/studio-assistant.md, phase P0)."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi_users.jwt import decode_jwt
from fastapi_users.authentication import JWTStrategy
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.modules.assistant import log as alog
from app.modules.assistant.config import Config, digest, load, parse_keys
from app.modules.assistant.gate import AssistantGate

from ..fakes import FakeDb

NOW = datetime(2026, 12, 4, 6, 0, tzinfo=timezone.utc)
SECRET = "test-secret"
OWNER = "64b000000000000000000001"
PC, MOBILE = "pc-key-123", "mobile-key-456"


def config(**kw) -> Config:
    keys = parse_keys(f"pc:act:{digest(PC)},mobile:read:{digest(MOBILE)}")
    return Config(keys=keys, owner_id=kw.get("owner_id", OWNER), calls_per_minute=kw.get("per_minute", 60),
                  acts_per_day=kw.get("per_day", 200), photo_acts_per_day=kw.get("photo_per_day", 400),
                  brochure_acts_per_day=kw.get("brochure_per_day", 1000))


async def echo(request: Request):
    """Stands in for an owner route: says what auth it was handed and what body it got."""
    return JSONResponse({"auth": request.headers.get("authorization"), "name": request.headers.get("x-assistant-name"),
                         "cookie": request.headers.get("cookie"), "body": (await request.body()).decode()})


inner = Starlette(routes=[Route(p, echo, methods=["GET", "POST"]) for p in (
    "/api/v1/admin/overview", "/api/v1/newsroom/trackers", "/api/v1/newsroom/trackers/{slug}/status",
    "/api/v1/admin/controls", "/api/v1/lead-board", "/api/v1/newsroom/items/{id}/approve",
    "/api/v1/newsroom/insights/maharera-sheets", "/api/v1/newsroom/insights/maharera-sheets/{regno}",
    "/api/v1/assistant/project-photos/{regno}", "/api/v1/assistant/project-photos/{regno}/{photo}/main",
    "/api/v1/assistant/brochure-checks", "/api/v1/assistant/brochure-checks/{kit}",
    "/api/v1/assistant/brochure-checks/undo/{change}")])


def client(db, **kw):
    gate = AssistantGate(inner, get_db=lambda: db, clock=lambda: NOW, config=lambda: config(**kw),
                         strategy=JWTStrategy(secret=SECRET, lifetime_seconds=120))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=gate), base_url="http://t")


@pytest.mark.asyncio
async def test_a_call_without_the_key_passes_untouched_and_cannot_claim_a_device_name():
    db = FakeDb()
    async with client(db) as c:
        r = await c.get("/api/v1/admin/overview", headers={"Authorization": "Bearer owner", "X-Assistant-Name": "pc"})
    assert r.json()["auth"] == "Bearer owner" and r.json()["name"] is None
    assert db.get_collection(alog.ACTIONS).docs == []


@pytest.mark.asyncio
async def test_a_read_key_runs_an_allowlisted_read_as_the_owner_with_a_short_token():
    db = FakeDb()
    async with client(db) as c:
        r = await c.get("/api/v1/newsroom/trackers", headers={"X-Assistant-Key": MOBILE, "Authorization": "Bearer x", "Cookie": "s=1"})
    assert r.status_code == 200
    token = r.json()["auth"].removeprefix("Bearer ")
    assert decode_jwt(token, SECRET, ["fastapi-users:auth"])["sub"] == OWNER
    assert r.json()["name"] == "mobile" and r.json()["cookie"] is None


@pytest.mark.asyncio
async def test_an_unknown_or_revoked_key_is_401_and_logged():
    db = FakeDb()
    async with client(db) as c:
        r = await c.get("/api/v1/admin/overview", headers={"X-Assistant-Key": "removed-key"})
    assert r.status_code == 401
    assert db.get_collection(alog.ACTIONS).docs[0]["status"] == 401


@pytest.mark.asyncio
async def test_a_route_off_the_allowlist_is_403_whatever_the_scope():
    db = FakeDb()
    async with client(db) as c:
        controls = await c.post("/api/v1/admin/controls", headers={"X-Assistant-Key": PC}, json={"x": 1})
        approve = await c.post("/api/v1/newsroom/items/abc/approve", headers={"X-Assistant-Key": PC})
        board = await c.get("/api/v1/lead-board", headers={"X-Assistant-Key": PC})   # only the agents' anonymised view
        agent_view = await c.get("/api/v1/lead-board?as_agent=true", headers={"X-Assistant-Key": PC})
    assert (controls.status_code, approve.status_code, board.status_code, agent_view.status_code) == (403, 403, 403, 200)


@pytest.mark.asyncio
async def test_a_read_key_cannot_act():
    db = FakeDb()
    async with client(db) as c:
        r = await c.post("/api/v1/newsroom/trackers/metro-line-3/status", headers={"X-Assistant-Key": MOBILE}, json={})
    assert r.status_code == 403
    assert db.get_collection(alog.ACTIONS).docs[0]["action"] == "tracker_set_status"


@pytest.mark.asyncio
async def test_an_act_reaches_the_route_with_its_body_and_is_logged_with_arguments_and_answer():
    db = FakeDb()
    async with client(db) as c:
        r = await c.post("/api/v1/newsroom/trackers/metro-line-3/status", headers={"X-Assistant-Key": PC},
                         json={"status": "17 stations open"})
    assert r.status_code == 200 and "17 stations open" in r.json()["body"]
    row = db.get_collection(alog.ACTIONS).docs[0]
    assert (row["key"], row["action"], row["tier"], row["status"]) == ("pc", "tracker_set_status", "act", 200)
    assert "17 stations open" in row["args"] and "17 stations open" in row["answer"]


@pytest.mark.asyncio
async def test_reads_are_logged_as_one_counted_row_per_tool_per_hour():
    db = FakeDb()
    async with client(db) as c:
        for _ in range(3):
            await c.get("/api/v1/newsroom/trackers", headers={"X-Assistant-Key": PC})
    rows = db.get_collection(alog.ACTIONS).docs
    assert len(rows) == 1 and rows[0]["count"] == 3 and rows[0]["action"] == "trackers"


@pytest.mark.asyncio
async def test_acts_over_the_day_limit_and_calls_over_the_minute_limit_are_429():
    db = FakeDb()
    async with client(db, per_day=2) as c:
        codes = [(await c.post("/api/v1/newsroom/trackers/x/status", headers={"X-Assistant-Key": PC}, json={})).status_code
                 for _ in range(3)]
    assert codes == [200, 200, 429]
    async with client(FakeDb(), per_minute=2) as c:
        codes = [(await c.get("/api/v1/admin/overview", headers={"X-Assistant-Key": PC})).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.asyncio
async def test_photo_changes_have_their_own_day_apart_from_other_acts_and_reads_count_for_neither():
    # a night of photo work stopped at "200 acts today already" (2026-12-18): photo changes now count only against their own day
    db = FakeDb()
    key = {"X-Assistant-Key": PC}
    async with client(db, per_day=2, photo_per_day=3) as c:
        for _ in range(5):   # photos_list before each change is a read
            assert (await c.get("/api/v1/assistant/project-photos/P52100056021", headers=key)).status_code == 200
        acts = [(await c.post("/api/v1/newsroom/trackers/x/status", headers=key, json={})).status_code for _ in range(2)]
        photos = [(await c.post("/api/v1/assistant/project-photos/P52100056021/" + "a" * 32 + "/main", headers=key,
                                json={})).status_code for _ in range(4)]
        more = (await c.post("/api/v1/newsroom/trackers/x/status", headers=key, json={})).status_code
    assert acts == [200, 200] and photos == [200, 200, 200, 429] and more == 429
    refused = [r for r in db.get_collection(alog.ACTIONS).docs if r["status"] == 429]
    assert [r["answer"] for r in refused] == ["3 photo changes today already", "2 acts today already"]


@pytest.mark.asyncio
async def test_brochure_checks_have_their_own_day_apart_from_photos_and_other_acts():
    # the first pass over waiting builder brochures stopped at "200 acts today already" (owner, 2026-12-25: "raise the limit")
    db = FakeDb()
    key = {"X-Assistant-Key": PC}
    kit, change = "b" * 32, "c" * 32
    async with client(db, per_day=2, photo_per_day=1, brochure_per_day=3) as c:
        assert (await c.get("/api/v1/assistant/brochure-checks", headers=key)).status_code == 200   # a read counts for none
        acts = [(await c.post("/api/v1/newsroom/trackers/x/status", headers=key, json={})).status_code for _ in range(2)]
        photo = (await c.post("/api/v1/assistant/project-photos/P52100056021/" + "a" * 32 + "/main", headers=key,
                              json={})).status_code
        checks = [(await c.post(f"/api/v1/assistant/brochure-checks/{kit}", headers=key, json={})).status_code
                  for _ in range(2)]
        undo = (await c.post(f"/api/v1/assistant/brochure-checks/undo/{change}", headers=key, json={})).status_code
        over = (await c.post(f"/api/v1/assistant/brochure-checks/{kit}", headers=key, json={})).status_code
        more = (await c.post("/api/v1/newsroom/trackers/x/status", headers=key, json={})).status_code
    assert acts == [200, 200] and photo == 200 and checks == [200, 200] and undo == 200
    assert over == 429 and more == 429
    refused = [r["answer"] for r in db.get_collection(alog.ACTIONS).docs if r["status"] == 429]
    assert refused == ["3 brochure checks today already", "2 acts today already"]


def test_brochure_checks_default_to_1000_a_day_and_other_acts_keep_200(monkeypatch):
    for name in ("ASSISTANT_ACTS_PER_DAY", "ASSISTANT_PHOTO_ACTS_PER_DAY", "ASSISTANT_BROCHURE_ACTS_PER_DAY"):
        monkeypatch.delenv(name, raising=False)
    cfg = load()
    assert (cfg.acts_per_day, cfg.photo_acts_per_day, cfg.brochure_acts_per_day) == (200, 400, 1000)
    monkeypatch.setenv("ASSISTANT_BROCHURE_ACTS_PER_DAY", "50")
    assert load().brochure_acts_per_day == 50


@pytest.mark.asyncio
async def test_without_an_owner_account_the_key_gets_503_not_someone_elses_rights():
    db = FakeDb()
    async with client(db, owner_id=None) as c:
        r = await c.get("/api/v1/admin/overview", headers={"X-Assistant-Key": PC})
    assert r.status_code == 503


# ---- restart guards and the hand list ----------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_a_second_restart_of_a_service_inside_the_hour_is_refused_and_a_fourth_in_a_day():
    db = FakeDb()
    await alog.record_op(db, "pc", {"op": "restart", "phase": "check", "service": "backend"}, NOW)
    await alog.record_op(db, "pc", {"op": "restart", "phase": "done", "service": "backend"}, NOW)
    with pytest.raises(alog.OpRefused):
        await alog.record_op(db, "mobile", {"op": "restart", "phase": "check", "service": "backend"}, NOW + timedelta(minutes=30))
    for n, svc in enumerate(("studio", "newsroom")):
        await alog.record_op(db, "pc", {"op": "restart", "phase": "done", "service": svc}, NOW + timedelta(minutes=n + 1))
    with pytest.raises(alog.OpRefused, match="3 restarts today"):
        await alog.record_op(db, "pc", {"op": "restart", "phase": "check", "service": "media"}, NOW + timedelta(hours=2))


@pytest.mark.asyncio
async def test_the_request_indexing_list_takes_ten_pages_a_day_once_each():
    db = FakeDb()
    for n in range(10):
        assert (await alog.add_ask(db, "pc", f"https://avasetu.in/p/{n}", "", NOW))["added"]
    again = await alog.add_ask(db, "pc", "https://avasetu.in/p/1", "", NOW)
    eleventh = await alog.add_ask(db, "pc", "https://avasetu.in/p/10", "", NOW)
    assert (again["added"], eleventh["added"]) == (False, False)


async def overview(request: Request):
    return JSONResponse({"health": [{"name": "Site", "status": "OK"}], "counts": {"leads": 3},
                         "agents": [{"name": "A. Agent", "phone": "+91 90000 00000"}], "invite_requests": [{"phone": "x"}]})


@pytest.mark.asyncio
async def test_the_key_gets_only_the_health_part_of_the_overview_never_agents_or_invite_phones():
    app = Starlette(routes=[Route("/api/v1/admin/overview", overview)])
    gate = AssistantGate(app, get_db=lambda: FakeDb(), clock=lambda: NOW, config=config,
                         strategy=JWTStrategy(secret=SECRET, lifetime_seconds=120))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate), base_url="http://t") as c:
        by_key = (await c.get("/api/v1/admin/overview", headers={"X-Assistant-Key": PC})).json()
        by_owner = (await c.get("/api/v1/admin/overview")).json()
    assert by_key == {"counts": {"leads": 3}, "health": [{"name": "Site", "status": "OK"}]}
    assert "agents" in by_owner


def test_whoami_lists_what_a_scope_may_change_from_the_allowlist_itself():
    from app.modules.assistant.router import powers
    act, read = powers("act"), powers("read")
    assert "tracker_set_status" in act["may_change"] and read["may_change"] == []
    assert "trackers" in read["may_read"] and any("publish" in n for n in act["never"])


@pytest.mark.asyncio
async def test_a_disk_cleanup_keeps_the_restart_limits_and_cleans_nothing_but_the_disk():
    db = FakeDb()
    await alog.record_op(db, "pc", {"op": "cleanup", "phase": "check", "service": "disk"}, NOW)
    await alog.record_op(db, "pc", {"op": "cleanup", "phase": "done", "service": "disk"}, NOW)
    with pytest.raises(alog.OpRefused):
        await alog.record_op(db, "pc", {"op": "cleanup", "phase": "check", "service": "disk"}, NOW + timedelta(minutes=20))
    with pytest.raises(alog.OpRefused):
        await alog.record_op(db, "pc", {"op": "cleanup", "phase": "check", "service": "mongo"}, NOW + timedelta(hours=3))


@pytest.mark.asyncio
async def test_a_read_key_sees_the_maharera_worklist_but_only_an_act_key_saves_a_page():
    db = FakeDb()
    async with client(db) as c:
        listed = await c.get("/api/v1/newsroom/insights/maharera-sheets", headers={"X-Assistant-Key": MOBILE})
        refused = await c.post("/api/v1/newsroom/insights/maharera-sheets", headers={"X-Assistant-Key": MOBILE}, json={})
        preview = await c.get("/api/v1/newsroom/insights/maharera-sheets/PR1260002502426", headers={"X-Assistant-Key": MOBILE})
        saved = await c.post("/api/v1/newsroom/insights/maharera-sheets", headers={"X-Assistant-Key": PC},
                             json={"regno": "PR1260002502426", "text": "page"})
    assert (listed.status_code, refused.status_code, preview.status_code, saved.status_code) == (200, 403, 200, 200)
    assert [r["action"] for r in db.get_collection(alog.ACTIONS).docs][-1] == "maharera_sheet_save"


def test_a_project_name_can_be_given_and_taken_back_by_an_act_key_only():
    from app.modules.assistant import allowlist, remote
    for path, action in (("/newsroom/insights/names/accept", "names_accept"), ("/newsroom/insights/names/undo", "names_undo")):
        rule = allowlist.find("POST", path)
        assert (rule.action, rule.tier) == (action, "act")
    assert allowlist.find("POST", "/newsroom/insights/names/skip") is None   # skipping a row stays the owner's
    assert {"names_accept", "names_undo"} <= {t["name"] for t in remote.tools()}


def test_a_refusal_reaches_the_phone_with_its_reason_whichever_shape_the_app_answers_in():
    from app.modules.assistant import remote
    assert remote._why({"error": {"message": "image_url returned HTTP 406", "code": "HTTP_ERROR"}}) == "image_url returned HTTP 406"
    assert remote._why({"detail": "No such project"}) == "No such project"
    assert remote._why("plain text") == "plain text"
