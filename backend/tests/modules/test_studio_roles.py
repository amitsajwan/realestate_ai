"""Studio roles (onboarding.roles): admin, presales, sales, agent; presales work every lead of the house and assign them, and
never open the owner's other screens."""
import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.inbox import router as inbox_routes
from app.modules.onboarding import roles
from app.modules.onboarding import router as onboarding_routes
from app.modules.seo import router as seo_routes
from app.modules.tracking import router as tracking_routes

from .fakes import FakeDb

NOW = datetime(2026, 12, 15, 5, 0, 0)
HOUSE = "OWNER"
OWNER = SimpleNamespace(id=HOUSE, is_superuser=False, studio_role=None)
PRESALES = SimpleNamespace(id="pre1", is_superuser=False, studio_role="presales")
SALES = SimpleNamespace(id="sales1", is_superuser=False, studio_role="sales")
AGENT = SimpleNamespace(id="agent1", is_superuser=False, studio_role=None)
SECOND_ADMIN = SimpleNamespace(id="adm2", is_superuser=False, studio_role="admin")


@pytest.fixture(autouse=True)
def house(monkeypatch):
    before = dict(roles._hooks)
    roles.configure(owner_ids=lambda: (HOUSE,), house_id=lambda: HOUSE)
    monkeypatch.setenv("CONCIERGE_OWNER_IDS", HOUSE)
    yield
    roles._hooks.update(before)


def run(coro):
    return asyncio.run(coro)


# ---- who is what -------------------------------------------------------------------------------------------------------------
def test_an_account_without_a_role_is_admin_for_the_owner_and_agent_for_everyone_else():
    assert roles.role_of(OWNER) == "admin"
    assert roles.role_of(SimpleNamespace(id="x", is_superuser=True)) == "admin"
    assert roles.role_of(AGENT) == "agent"
    assert roles.role_of(SimpleNamespace(id="y", studio_role="nonsense")) == "agent"


def test_the_owner_stays_admin_whatever_role_is_written_on_the_account():
    assert roles.role_of(SimpleNamespace(id=HOUSE, studio_role="sales")) == "admin"


def test_presales_works_the_house_account_and_sales_and_agents_their_own():
    assert roles.desk_id(PRESALES) == HOUSE
    assert roles.desk_id(SECOND_ADMIN) == HOUSE
    assert roles.desk_id(OWNER) == HOUSE
    assert roles.desk_id(SALES) == "sales1"
    assert roles.desk_id(AGENT) == "agent1"


def test_what_each_role_may_open():
    assert roles.me(PRESALES)["can"] == {"all_leads": True, "assign_leads": True, "listings": True, "all_listings": True, "remove_listings": False,
                                         "marketing": False, "owner_screens": False, "team": False, "see_numbers": True,
                                         "approve_numbers": True, "whatsapp_reply": True, "whatsapp_templates": True}
    assert roles.me(SALES)["can"]["all_leads"] is False and roles.me(SALES)["can"]["listings"] is True
    assert roles.me(AGENT)["can"]["listings"] is True and roles.me(AGENT)["can"]["assign_leads"] is False
    assert all(roles.me(OWNER)["can"].values())


# ---- the team: set by phone, owner untouchable -------------------------------------------------------------------------------
def _db():
    db = FakeDb()
    users = db.get_collection("users")
    run(users.insert_one({"_id": ObjectId(), "phone": "+919876543210", "first_name": "Riya", "is_active": True}))
    run(users.insert_one({"_id": HOUSE, "phone": "+919800000000", "first_name": "Owner", "is_superuser": True}))
    return db


def test_an_admin_gives_a_role_by_mobile_number_and_the_team_lists_it():
    db = _db()
    row = run(roles.set_role(db, "98765 43210", "presales", HOUSE, NOW))
    assert row["role"] == "presales" and row["name"] == "Riya"
    doc = run(db.get_collection("users").find_one({"phone": "+919876543210"}))
    assert doc["studio_role"] == "presales" and doc["studio_role_by"] == HOUSE and doc["studio_role_at"] == NOW
    team = run(roles.team(db))
    assert [(r["name"], r["role"]) for r in team] == [("Owner", "admin"), ("Riya", "presales")]


def test_a_role_needs_an_account_a_real_role_and_never_touches_the_owner():
    db = _db()
    with pytest.raises(roles.RoleError) as e:
        run(roles.set_role(db, "9123456789", "sales", HOUSE, NOW))
    assert e.value.status_code == 404
    with pytest.raises(roles.RoleError):
        run(roles.set_role(db, "9876543210", "boss", HOUSE, NOW))
    with pytest.raises(roles.RoleError) as e:
        run(roles.set_role(db, "9800000000", "sales", HOUSE, NOW))
    assert e.value.status_code == 409


def _team_client(user, db):
    app = FastAPI()
    app.include_router(onboarding_routes.team_router, prefix="/team")
    app.dependency_overrides[current_active_user] = lambda: user
    return TestClient(app)


def test_only_an_admin_sees_or_changes_the_team(monkeypatch):
    db = _db()
    monkeypatch.setattr(onboarding_routes, "get_database", lambda: db)
    for user in (PRESALES, SALES, AGENT):
        c = _team_client(user, db)
        assert c.get("/team").status_code == 403
        assert c.put("/team/role", json={"phone": "9876543210", "role": "admin"}).status_code == 403
        assert c.get("/team/me").json()["role"] == roles.role_of(user)
    c = _team_client(OWNER, db)
    assert c.put("/team/role", json={"phone": "9876543210", "role": "sales"}).json()["role"] == "sales"
    assert c.put("/team/role", json={"phone": "9123456789", "role": "sales"}).status_code == 404


# ---- the lead routes ---------------------------------------------------------------------------------------------------------
class SeenInbox:
    """Records which account each lead route read."""
    def __init__(self):
        self.seen = []

    async def threads(self, agent_id, only=None):
        assert only is None   # nobody here sits in an agent's sales chair (test_agent_teams.py has those)
        self.seen.append(agent_id)
        return []

    async def agents(self, owner_id):
        self.seen.append(owner_id)
        return [{"agent_id": "agent1", "name": "A"}]

    async def pass_lead(self, owner, lead_id, agent_id, always=None):
        self.seen.append(owner)
        return {"passed": lead_id, "to": agent_id}


class SeenLeads:
    def __init__(self):
        self.seen = []

    async def list_leads(self, agent_id, stage, limit, passed=False, only=None):
        assert only is None
        self.seen.append(agent_id)
        self.passed = passed
        return []


def _lead_client(user):
    inbox, leads = SeenInbox(), SeenLeads()
    app = FastAPI()
    app.include_router(inbox_routes.router, prefix="/conversations")
    app.include_router(tracking_routes.inbox_router, prefix="/inbox")
    app.dependency_overrides[current_active_user] = lambda: user
    app.dependency_overrides[inbox_routes.get_inbox] = lambda: inbox
    app.dependency_overrides[tracking_routes.get_service] = lambda: leads
    return TestClient(app), inbox, leads


def test_presales_reads_every_lead_of_the_house_and_assigns_them_to_agents():
    c, inbox, leads = _lead_client(PRESALES)
    assert c.get("/inbox/leads").status_code == 200
    assert c.get("/conversations").status_code == 200
    assert c.get("/conversations/agents").json()["items"][0]["agent_id"] == "agent1"
    assert c.post("/conversations/lead/L1/pass", json={"agent_id": "agent1"}).status_code == 200
    assert leads.seen == [HOUSE] and inbox.seen == [HOUSE, HOUSE, HOUSE]


def test_sales_and_agents_read_their_own_leads_and_cannot_assign():
    for user in (SALES, AGENT):
        c, inbox, leads = _lead_client(user)
        assert c.get("/inbox/leads").status_code == 200
        assert c.get("/conversations").status_code == 200
        assert c.get("/conversations/agents").status_code == 403
        assert c.post("/conversations/lead/L1/pass", json={"agent_id": "agent1"}).status_code == 403
        assert leads.seen == [str(user.id)] and inbox.seen == [str(user.id)]


def test_only_a_lead_manager_sees_the_buyers_the_house_passed_on():
    for user, sees in ((PRESALES, True), (OWNER, True), (SALES, False), (AGENT, False)):
        c, _, leads = _lead_client(user)
        assert c.get("/inbox/leads?passed=true").status_code == 200
        assert leads.passed is sees


def test_presales_and_sales_never_open_the_owners_seo_screens_and_a_second_admin_does():
    gate = seo_routes.owner_only
    for user in (PRESALES, SALES, AGENT):
        with pytest.raises(Exception) as e:
            run(gate(user))
        assert getattr(e.value, "status_code", None) == 403
    assert run(gate(SECOND_ADMIN)) is SECOND_ADMIN


def test_area_partner_invites_stay_the_admins_and_are_shut_to_presales():
    app = FastAPI()
    app.include_router(inbox_routes.board_router, prefix="/lead-board")
    app.dependency_overrides[current_active_user] = lambda: PRESALES
    app.dependency_overrides[inbox_routes.get_partners] = lambda: None
    c = TestClient(app)
    assert c.get("/lead-board/partners").status_code == 403
    assert c.post("/lead-board/partners", json={"rows": "A, 9876543210, Wagholi"}).status_code in (403, 422)
