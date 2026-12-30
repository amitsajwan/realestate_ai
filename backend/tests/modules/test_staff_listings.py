"""Pre-sales and sales add and edit the house's listings (owner, 30 Dec 2026: "Give to sales and pre-sales add listing and
related access by default"), and pre-sales any agent's ("Pre-sales can update and add any listings"). They can't delete one,
and nobody else's account changes."""
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.areastats import pages  # noqa: F401  (loaded first: propertyfacts' router alone meets an import cycle)
from app.modules.listings import router as lr
from app.modules.onboarding import roles
from app.modules.propertyfacts import router as pf

from .listings_fakes import ListingsDb

HOUSE = "HOUSE"
FULL = {
    "title": "2BHK in Baner", "transaction": "sale", "property_type": "apartment", "price_inr": 8500000,
    "city": "Pune", "locality": "Baner", "bhk": 2, "description": {"en": "Nice"},
    "media": [{"url": "https://x/a.jpg", "kind": "image", "order": 0}],
}


@pytest.fixture(autouse=True)
def house():
    roles.configure(owner_ids=lambda: (HOUSE,), house_id=lambda: HOUSE)
    yield
    roles.configure(owner_ids=lambda: (), house_id=lambda: "")


@pytest.fixture
def env():
    db = ListingsDb()
    svc = lr.ListingService(db)
    who = SimpleNamespace(id="pre1", studio_role="presales", is_superuser=False)
    app = FastAPI()
    app.include_router(lr.router, prefix="/listings")
    app.include_router(lr.public_router, prefix="/public")
    app.dependency_overrides[lr.get_service] = lambda: svc
    app.dependency_overrides[current_active_user] = lambda: who
    db.get_collection("agent_public_profiles").docs.append(
        {"slug": "avasetu", "agent_id": HOUSE, "agent_name": "Avasetu", "phone": "1", "photo": None, "is_public": True})
    return TestClient(app), who, db


def _as(who, uid, role):
    who.id, who.studio_role = uid, role


def test_pre_sales_and_sales_have_listings_and_nothing_else_new():
    before = {"presales": {"all_leads", "assign_leads", "see_numbers", "approve_numbers", "whatsapp_reply", "whatsapp_templates"},
              "sales": {"whatsapp_reply", "whatsapp_templates"}}
    new = {"presales": {"listings", "all_listings"}, "sales": {"listings"}}
    for role, had in before.items():
        assert {p for p, yes in roles.CAN[role].items() if yes} == had | new[role]


@pytest.mark.parametrize("role", ["presales", "sales"])
def test_what_they_add_is_the_houses_and_public_on_its_page(env, role):
    c, who, db = env
    _as(who, "s1", role)
    lid = c.post("/listings", json=FULL).json()["id"]
    assert db.get_collection("listings").docs[0]["agent_id"] == HOUSE
    assert c.patch(f"/listings/{lid}", json={"price_inr": 9000000}).status_code == 200
    assert c.post(f"/listings/{lid}/publish").json()["status"] == "live"
    assert c.get(f"/public/listings/{lid}").json()["agent"]["slug"] == "avasetu"
    assert c.post(f"/listings/{lid}/confirm-available").status_code == 200
    assert c.post(f"/listings/{lid}/status", json={"status": "paused"}).status_code == 200
    # a colleague and the owner work the same listing
    _as(who, "s2", "presales")
    assert [x["id"] for x in c.get("/listings").json()["items"]] == [lid]
    _as(who, HOUSE, None)
    assert c.get(f"/listings/{lid}").status_code == 200


@pytest.mark.parametrize("role", ["presales", "sales"])
def test_they_can_not_delete_a_listing(env, role):
    c, who, db = env
    _as(who, "s1", role)
    lid = c.post("/listings", json=FULL).json()["id"]
    r = c.delete(f"/listings/{lid}")
    assert r.status_code == 403 and "can't delete" in r.json()["detail"]
    assert len(db.get_collection("listings").docs) == 1


def test_agents_and_a_second_admin_keep_their_own_listings(env):
    c, who, db = env
    _as(who, "s1", "sales")
    house_lid = c.post("/listings", json=FULL).json()["id"]
    for uid, role in (("a1", "agent"), ("a2", None), ("adm", "admin")):
        _as(who, uid, role)
        # an admin may open any listing, as they already can on an agent's behalf; agents may not
        assert c.get(f"/listings/{house_lid}").status_code == (200 if role == "admin" else 404)
        lid = c.post("/listings", json=FULL).json()["id"]
        assert next(d for d in db.get_collection("listings").docs if d["_id"] == lid)["agent_id"] == uid
        assert c.delete(f"/listings/{lid}").status_code == 204


def _agents_listing(env):
    """An agent with a page adds and publishes a listing of their own."""
    c, who, db = env
    db.get_collection("agent_public_profiles").docs.append(
        {"slug": "house-deal", "agent_id": "deal", "agent_name": "House Deal", "phone": "2", "photo": None, "is_public": True})
    _as(who, "deal", "agent")
    lid = c.post("/listings", json=FULL).json()["id"]
    assert c.post(f"/listings/{lid}/publish").status_code == 200
    return lid


def test_pre_sales_open_update_and_add_any_agents_listing(env):
    c, who, db = env
    lid = _agents_listing(env)
    _as(who, "pre1", "presales")
    assert c.get("/listings").json() == {"items": []}   # their list starts with the house's
    assert [x["id"] for x in c.get("/listings?agent=deal").json()["items"]] == [lid]
    assert c.patch(f"/listings/{lid}", json={"price_inr": 9000000}).json()["agent_id"] == "deal"
    assert c.post(f"/listings/{lid}/status", json={"status": "paused"}).status_code == 200
    added = c.post("/listings?agent=deal", json=FULL).json()
    assert added["agent_id"] == "deal"
    assert c.post(f"/listings/{added['id']}/publish").json()["status"] == "live"
    assert c.delete(f"/listings/{lid}").status_code == 403
    got = c.get("/listings/accounts").json()
    assert got["house"] == HOUSE and [(a["name"], a["listings"]) for a in got["items"]] == [("Avasetu", 0), ("House Deal", 2)]
    assert c.post("/listings?agent=nobody", json=FULL).status_code == 404
    assert len(db.get_collection("listings").docs) == 2


@pytest.mark.parametrize("uid,role", [("s1", "sales"), ("a9", "agent")])
def test_sales_and_agents_do_not_reach_another_agents_listing(env, uid, role):
    c, who, db = env
    lid = _agents_listing(env)
    _as(who, uid, role)
    assert c.get(f"/listings/{lid}").status_code == 404
    assert c.patch(f"/listings/{lid}", json={"price_inr": 1}).status_code == 404
    assert c.get("/listings?agent=deal").status_code == 403
    assert c.post("/listings?agent=deal", json=FULL).status_code == 403
    assert c.get("/listings/accounts").status_code == 403


def test_a_second_admin_deletes_no_one_elses_listing(env):
    c, who, db = env
    lid = _agents_listing(env)
    _as(who, "adm", "admin")
    assert c.delete(f"/listings/{lid}").status_code == 404
    assert len(db.get_collection("listings").docs) == 1


def test_marketing_a_house_listing_is_not_theirs(env):
    """The campaign routes stay on the signed-in person's own account, where the house's listings are not."""
    c, who, _ = env
    _as(who, "s1", "presales")
    lid = c.post("/listings", json=FULL).json()["id"]
    asked = []

    class Runs:
        async def create(self, agent_id, listing_id, *a, **k):
            asked.append(agent_id)
            raise pf.jobs.RunError("Listing not found", 404)

    app = FastAPI()
    app.include_router(pf.router, prefix="/listings")
    app.dependency_overrides[current_active_user] = lambda: who
    app.dependency_overrides[pf.get_runs] = lambda: Runs()
    app.dependency_overrides[pf.start_worker] = lambda: None
    assert TestClient(app).post(f"/listings/{lid}/campaign").status_code == 404
    assert asked == ["s1"]
