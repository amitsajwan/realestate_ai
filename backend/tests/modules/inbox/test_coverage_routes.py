"""Coverage and the team summary over HTTP: presales read, only an admin changes, agents and signed-out callers get nothing."""
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.inbox import router as ir
from app.modules.inbox.service import InboxService

from ..fakes import FakeDb
from ..test_lead_handover import HD, OWNER, FakeWhatsApp, form_lead, setup

ADMIN = SimpleNamespace(id="ADM", is_superuser=False, studio_role="admin")
PRESALES = SimpleNamespace(id="PRE", is_superuser=False, studio_role="presales")
AGENT = SimpleNamespace(id=HD, is_superuser=False, studio_role="agent")


@pytest.fixture
def world(monkeypatch):
    import asyncio
    monkeypatch.setenv("CONCIERGE_OWNER_IDS", OWNER)
    db = asyncio.get_event_loop_policy().new_event_loop().run_until_complete(setup(form_lead(stage="new")))
    inbox = InboxService(db, FakeWhatsApp())
    monkeypatch.setattr(ir, "get_database", lambda: db)
    monkeypatch.setattr(ir, "get_inbox", lambda: inbox)
    app = FastAPI()
    app.include_router(ir.coverage_router, prefix="/coverage")
    app.include_router(ir.desk_router, prefix="/lead-desk")
    app.dependency_overrides[ir.get_coverage] = lambda: ir.coveragemod.Coverage(db)
    app.dependency_overrides[ir.get_inbox] = lambda: inbox

    def as_(user):
        app.dependency_overrides[current_active_user] = lambda: user
        return TestClient(app)
    return as_, db


def test_signed_out_callers_get_nothing(world):
    as_, _ = world
    c = as_(None)

    def signed_out():
        raise HTTPException(401, "Unauthorized")   # what the login dependency answers without a valid token
    c.app.dependency_overrides[current_active_user] = signed_out
    assert c.get("/coverage").status_code == 401
    assert c.get("/lead-desk/summary").status_code == 401
    assert c.post("/coverage/zones", json={"name": "Hills"}).status_code == 401


def test_agents_cannot_read_coverage_or_the_summary(world):
    as_, _ = world
    c = as_(AGENT)
    assert c.get("/coverage").status_code == 403
    assert c.get("/lead-desk/summary").status_code == 403
    assert c.put("/coverage/rules/area/wagholi", json={"mode": "presales", "agents": []}).status_code == 403


def test_presales_read_everything_and_change_nothing(world):
    as_, _ = world
    c = as_(PRESALES)
    r = c.get("/coverage")
    assert r.status_code == 200 and {"zones", "unsorted", "places", "agents", "gaps"} <= set(r.json())
    s = c.get("/lead-desk/summary?group_by=area")
    assert s.status_code == 200 and s.json()["group_by"] == "area" and s.json()["totals"]["total"] == 1
    assert c.get("/lead-desk/summary/leads?key=wagholi&group_by=area").status_code == 200
    assert c.post("/coverage/zones", json={"name": "Hills"}).status_code == 403
    assert c.patch("/coverage/areas/wagholi", json={"name": "X"}).status_code == 403
    assert c.put("/coverage/rules/area/wagholi", json={"mode": "presales", "agents": []}).status_code == 403


def test_an_admin_builds_zones_and_areas_and_sets_rules_and_mistakes_come_back_as_plain_errors(world):
    as_, _ = world
    c = as_(ADMIN)
    c.get("/coverage")                                                    # the first open seeds our eight areas
    assert c.post("/coverage/zones", json={"name": "Hills"}).json() == {"id": "hills"}
    assert c.post("/coverage/zones", json={"name": "hills"}).status_code == 409
    made = c.post("/coverage/areas", json={"name": "Wagholi belt", "zone_id": "east-pune", "places": ["wagholi", "kesnand"]})
    assert made.status_code == 200
    assert c.post("/coverage/areas", json={"name": "Odd", "zone_id": "east-pune", "places": ["atlantis"]}).status_code == 422
    assert c.patch("/coverage/areas/wagholi-belt", json={"name": "Wagholi side"}).status_code == 200
    ok = c.put("/coverage/rules/area/wagholi-belt", json={"mode": "partner", "agents": [HD]})
    assert ok.status_code == 200
    assert c.put("/coverage/rules/area/wagholi-belt", json={"mode": "partner", "agents": ["NOBODY"]}).status_code == 422
    assert c.put("/coverage/rules/area/wagholi-belt", json={"mode": "bogus", "agents": []}).status_code == 422
    view = c.get("/coverage").json()
    belt = next(a for z in view["zones"] for a in z["areas"] if a["id"] == "wagholi-belt")
    assert belt["name"] == "Wagholi side" and belt["rule"]["agents"] == [HD] and belt["next"]["agent_id"] == HD
    assert c.post("/coverage/areas/wagholi-belt/merge", json={"into": "wagholi-belt"}).status_code == 422
    assert c.delete("/coverage/areas/wagholi-belt").status_code == 409     # it still holds places
    assert [h["action"] for h in view["history"]][0] == "rule_set"
