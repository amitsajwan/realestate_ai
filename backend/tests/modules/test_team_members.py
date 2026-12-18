"""Studio > Team: the owner adds a presales or sales person by mobile number, which makes their account and their sign-in, and
switches a team member on or off (onboarding.roles add_member / set_active, router /team/member). Owner, 18 Dec 2026: a
presales person given a role could not sign in, because sign-in only knew agent invites and their account was switched off."""
import asyncio
from datetime import datetime
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.onboarding import roles
from app.modules.onboarding import router as onboarding_routes
from app.modules.onboarding.invites import InviteService
from app.modules.onboarding.otp import OTPError
from app.modules.onboarding.service import SWITCHED_OFF, OnboardingService

from .fakes import FakeDb

NOW = datetime(2026, 12, 18, 6, 0, 0)
HOUSE = "OWNER"
OWNER = SimpleNamespace(id=HOUSE, is_superuser=False, studio_role=None)
PRESALES = SimpleNamespace(id="pre1", is_superuser=False, studio_role="presales")


def run(coro):
    return asyncio.run(coro)


@pytest.fixture(autouse=True)
def owner_ids():
    roles.configure(owner_ids=lambda: (HOUSE,), house_id=lambda: HOUSE)
    yield
    roles.configure(owner_ids=lambda: (), house_id=lambda: "")


def _db():
    db = FakeDb()
    users = db.get_collection("users")
    run(users.insert_one({"_id": HOUSE, "phone": "+919800000000", "first_name": "Owner", "is_superuser": True}))
    return db


def _creator(db):
    async def create(phone):
        await db.get_collection("users").insert_one({"_id": ObjectId(), "phone": phone, "is_active": True})
    return create


def test_adding_a_new_number_makes_the_account_names_it_and_gives_the_role():
    db = _db()
    row = run(roles.add_member(db, "98765 43210", "Riya Shah", "presales", HOUSE, NOW, _creator(db)))
    assert row["created"] and row["role"] == "presales" and row["name"] == "Riya Shah" and row["active"]
    doc = run(db.get_collection("users").find_one({"phone": "+919876543210"}))
    assert doc["studio_role"] == "presales" and doc["first_name"] == "Riya" and doc["last_name"] == "Shah"
    assert [r["role"] for r in run(roles.team(db))] == ["admin", "presales"]


def test_adding_a_switched_off_account_switches_it_on_and_keeps_its_name():
    db = _db()
    run(db.get_collection("users").insert_one({"_id": ObjectId(), "phone": "+919876543210", "first_name": "Riya",
                                               "is_active": False}))
    row = run(roles.add_member(db, "9876543210", "Someone Else", "sales", HOUSE, NOW, _creator(db)))
    assert not row["created"] and row["active"] and row["name"] == "Riya" and row["role"] == "sales"
    doc = run(db.get_collection("users").find_one({"phone": "+919876543210"}))
    assert doc["is_active"] is True and doc["active_by"] == HOUSE


def test_the_owner_can_not_be_added_switched_off_or_given_a_made_up_role():
    db = _db()
    with pytest.raises(roles.RoleError) as e:
        run(roles.add_member(db, "9800000000", "", "sales", HOUSE, NOW, _creator(db)))
    assert e.value.status_code == 409
    with pytest.raises(roles.RoleError):
        run(roles.add_member(db, "9876543210", "", "boss", HOUSE, NOW, _creator(db)))
    with pytest.raises(roles.RoleError) as e:
        run(roles.set_active(db, HOUSE, False, "adm2", NOW))
    assert e.value.status_code == 409


def test_switching_off_and_on_and_never_your_own_account():
    db = _db()
    row = run(roles.add_member(db, "9876543210", "Riya", "admin", HOUSE, NOW, _creator(db)))
    off = run(roles.set_active(db, row["user_id"], False, HOUSE, NOW))
    assert off["active"] is False
    assert run(roles.team(db))[1]["can_sign_in"] is False
    assert run(roles.set_active(db, row["user_id"], True, HOUSE, NOW))["active"] is True
    with pytest.raises(roles.RoleError) as e:
        run(roles.set_active(db, row["user_id"], False, row["user_id"], NOW))
    assert e.value.status_code == 409


def test_an_agent_is_not_switched_from_the_team_page():
    db = _db()
    uid = ObjectId()
    run(db.get_collection("users").insert_one({"_id": uid, "phone": "+919876543210", "is_active": True}))
    with pytest.raises(roles.RoleError) as e:
        run(roles.set_active(db, str(uid), False, HOUSE, NOW))
    assert e.value.status_code == 404


def test_in_invite_mode_the_team_list_says_who_can_sign_in():
    db = _db()
    run(roles.add_member(db, "9876543210", "Riya", "presales", HOUSE, NOW, _creator(db)))
    assert [r["can_sign_in"] for r in run(roles.team(db, invite_mode=True))] == [True, False]
    run(InviteService(db, "s").issue("+919876543210"))
    assert [r["can_sign_in"] for r in run(roles.team(db, invite_mode=True))] == [True, True]
    assert [r["can_sign_in"] for r in run(roles.team(db))] == [True, True]


# ---- the routes -------------------------------------------------------------------------------------------------------------
def _client(user, db, monkeypatch, mode="invite"):
    monkeypatch.setattr(onboarding_routes, "get_database", lambda: db)
    monkeypatch.setattr(onboarding_routes.settings, "join_mode", mode)

    class Store:
        async def create(self, phone):
            await _creator(db)(phone)
    monkeypatch.setattr(onboarding_routes, "BeanieUserStore", Store)
    app = FastAPI()
    app.include_router(onboarding_routes.team_router, prefix="/team")
    app.dependency_overrides[current_active_user] = lambda: user
    return TestClient(app)


def test_adding_a_member_gives_their_sign_in_code_once_and_switching_off_takes_it_back(monkeypatch):
    db = _db()
    c = _client(OWNER, db, monkeypatch)
    r = c.post("/team/member", json={"phone": "98765 43210", "name": "Riya", "role": "presales"}).json()
    assert r["role"] == "presales" and r["can_sign_in"] and len(r["code"]) == 6
    assert "/join" in r["whatsapp_message"] and r["code"] in r["whatsapp_message"]
    assert r["whatsapp_url"].startswith("https://wa.me/919876543210?text=")
    inv = run(db.get_collection("invites").find_one({"_id": "+919876543210"}))
    assert inv and not inv["revoked"] and inv["label"] == "team presales"
    # adding again (a role change) issues no new code: the one they have keeps working
    again = c.post("/team/member", json={"phone": "9876543210", "name": "", "role": "sales"}).json()
    assert again["code"] is None and again["role"] == "sales"
    off = c.put(f"/team/member/{r['user_id']}/active", json={"active": False}).json()
    assert off["active"] is False and off["can_sign_in"] is False
    assert run(db.get_collection("invites").find_one({"_id": "+919876543210"}))["revoked"] is True
    on = c.put(f"/team/member/{r['user_id']}/active", json={"active": True}).json()
    assert on["active"] and len(on["code"]) == 6
    assert run(db.get_collection("invites").find_one({"_id": "+919876543210"}))["revoked"] is False


def test_in_otp_mode_no_invite_is_made(monkeypatch):
    db = _db()
    c = _client(OWNER, db, monkeypatch, mode="otp")
    r = c.post("/team/member", json={"phone": "9876543210", "name": "Riya", "role": "sales"}).json()
    assert r["code"] is None and r["can_sign_in"]
    assert run(db.get_collection("invites").find_one({"_id": "+919876543210"})) is None


def test_only_an_admin_adds_or_switches_team_members(monkeypatch):
    db = _db()
    c = _client(PRESALES, db, monkeypatch)
    assert c.post("/team/member", json={"phone": "9876543210", "name": "", "role": "sales"}).status_code == 403
    assert c.put(f"/team/member/{HOUSE}/active", json={"active": False}).status_code == 403
    c = _client(OWNER, db, monkeypatch)
    assert c.put(f"/team/member/{ObjectId()}/active", json={"active": False}).status_code == 404


# ---- signing in ---------------------------------------------------------------------------------------------------------------
class Users:
    def __init__(self, **people):
        self.people = people

    async def get_by_phone(self, phone):
        return self.people.get(phone)

    async def create(self, phone):
        u = SimpleNamespace(id="new", phone=phone, is_active=True, studio_role=None, is_superuser=False)
        self.people[phone] = u
        return u


class Codes:
    def __init__(self):
        self.asked = []

    async def request(self, phone):
        self.asked.append(phone)
        return None

    async def verify(self, phone, code):
        return None


async def _token(user):
    return f"t-{user.id}"


def _svc(users):
    codes = Codes()
    return OnboardingService(FakeDb(), codes, users, _token, "https://x.test/"), codes


def test_a_switched_off_account_is_told_so_and_sent_no_code():
    off = SimpleNamespace(id="u1", phone="+919876543210", is_active=False, studio_role="presales", is_superuser=False)
    svc, codes = _svc(Users(**{"+919876543210": off}))
    with pytest.raises(OTPError) as e:
        run(svc.request_code("+919876543210"))
    assert str(e.value) == SWITCHED_OFF and e.value.status_code == 403 and codes.asked == []
    with pytest.raises(OTPError):
        run(svc.verify_and_login("+919876543210", "123456"))


def test_a_team_member_goes_straight_into_studio_and_an_agent_makes_a_website():
    pre = SimpleNamespace(id="u1", phone="+919876543210", is_active=True, studio_role="presales", is_superuser=False)
    svc, _ = _svc(Users(**{"+919876543210": pre}))
    r = run(svc.verify_and_login("+919876543210", "123456"))
    assert r["staff"] is True and r["has_site"] is False
    r = run(svc.verify_and_login("+919111111111", "123456"))
    assert r["staff"] is False and r["is_new_user"] is True
