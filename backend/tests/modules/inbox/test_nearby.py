"""Projects near a buyer's (inbox/nearby.py, areastats/around.py, docs/plan/agent-teams.md)."""
from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.areastats import pages, prices
from app.modules.inbox import nearby
from app.modules.newsroom import store as shared
from app.modules.onboarding.seats import Seat, current_seat
from app.platform.text import price_label
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 22, 9, 0, tzinfo=timezone.utc)
HERE = (18.5500, 73.9400)
KM = 1 / 111.195           # degrees of latitude in a km, on the sphere km_between uses


def pinned(km_north):
    return {"geo": {"lat": HERE[0] + km_north * KM, "lon": HERE[1], "located_from": "google"},
            "enrichment": {"steps": {"places": {"ok": True}}}}


def project(slug, n, **kw):
    regno = f"P521000{n:05d}"
    return {"_id": regno, "regno": regno, "name": slug.replace("-", " ").title(), "page_slug": slug, "locality": "kharadi",
            "pune_place": "kharadi", "pune_place_name": "Kharadi", "promoter": f"Builder {n}", "pincode": "411014", "news": [],
            "completion_now": "2028-12-31", "units_total": 100, "units_booked": 40, **kw}


async def db_with(*projects):
    db = FakeDb()
    db.get_collection("projects").docs = list(projects)
    shared._SHARED.clear()
    return db


@pytest.fixture(autouse=True)
def centre(monkeypatch):
    async def middle(db, place):
        return HERE if place == "kharadi" else None
    monkeypatch.setattr(nearby, "_centre", middle)
    yield
    shared._SHARED.clear()
    pages.forget_load()


def lead(slug=None, areas=(), **kw):
    return {"_id": "L1", "agent_id": "A1", "project_slug": slug, "requirement": {"localities": list(areas)}, **kw}


def slugs(rows):
    return [r["slug"] for r in rows]


async def test_projects_come_nearest_first_and_the_buyers_own_is_not_among_them():
    db = await db_with(project("mine", 1, **pinned(0)), project("far", 2, **pinned(1.9)), project("next-door", 3, **pinned(0.4)))
    got = await nearby.for_lead(db, lead("mine"), 2, NOW)
    assert got["km"] == 2 and got["from"] == {"kind": "project", "name": "Mine"} and got["total"] == 2
    assert [(r["slug"], r["km"]) for r in got["items"]] == [("next-door", 0.4), ("far", 1.9)]
    assert got["items"][0] == {"slug": "next-door", "name": "Next Door", "url": got["items"][0]["url"], "area": "Kharadi", "km": 0.4,
                               "bhk": None, "price_from": None, "price_all_in": None, "price_label": None, "possession": "Dec 2028", "sold_out": False}
    assert got["items"][0]["url"].startswith("http") and got["items"][0]["url"].endswith("/pune/kharadi/next-door")


async def test_two_and_five_km_stop_at_their_edge():
    db = await db_with(project("mine", 1, **pinned(0)), *(project(f"at-{i}", 10 + i, **pinned(k))
                                                          for i, k in enumerate((1.99, 2.01, 4.99, 5.01))))
    assert slugs((await nearby.for_lead(db, lead("mine"), 2, NOW))["items"]) == ["at-0"]
    assert slugs((await nearby.for_lead(db, lead("mine"), 5, NOW))["items"]) == ["at-0", "at-1", "at-2"]


async def test_sold_out_projects_are_marked_and_last_and_finished_ones_left_out():
    db = await db_with(project("mine", 1, **pinned(0)), project("sold", 2, units_booked=100, **pinned(0.1)),
                       project("selling", 3, **pinned(1.5)), project("finished", 4, completion_now="2020-01-31", **pinned(0.2)),
                       project("just-finished", 5, completion_now="2026-10-31", **pinned(1.6)))
    got = await nearby.for_lead(db, lead("mine"), 2, NOW)
    assert [(r["slug"], r["sold_out"]) for r in got["items"]] == [("selling", False), ("just-finished", False), ("sold", True)]


async def test_a_project_with_no_checked_position_is_listed_for_its_place_without_a_distance():
    on_the_centre = {**pinned(0), "geo": {"lat": HERE[0], "lon": HERE[1], "located_from": "locality"}}
    db = await db_with(project("mine", 1, **pinned(0)), project("no-pin", 2), project("at-the-area-centre", 3, **on_the_centre),
                       project("elsewhere", 4, pune_place="wakad", locality="wakad"), project("a-sold-one", 5, units_booked=100))
    got = await nearby.for_lead(db, lead("mine"), 5, NOW)
    assert got["items"] == [] and got["total"] == 3
    assert [(r["slug"], r["km"]) for r in got["same_area"]] == [("at-the-area-centre", None), ("no-pin", None), ("a-sold-one", None)]


async def test_towers_of_one_project_are_one_row_with_the_whole_projects_figures():
    both = {"cluster_id": "c1"}
    db = await db_with(project("mine", 1, **pinned(0)),
                       project("big", 2, units_booked=100, completion_now="2027-06-30", **both, **pinned(1)),
                       project("big-tower-b", 3, units_booked=10, completion_now="2029-04-30", cluster_primary="P52100000002", **both, **pinned(1.1)))
    (row,) = (await nearby.for_lead(db, lead("mine"), 2, NOW))["items"]
    assert (row["slug"], row["possession"], row["sold_out"]) == ("big", "Jun 2027 to Apr 2029", False)   # tower A alone is sold out


async def test_a_project_is_finished_only_when_its_last_tower_is():
    both = {"cluster_id": "c1"}
    db = await db_with(project("mine", 1, **pinned(0)), project("big", 2, completion_now="2020-06-30", **both, **pinned(1)),
                       project("big-tower-b", 3, cluster_primary="P52100000002", **both, **pinned(1)))
    assert slugs((await nearby.for_lead(db, lead("mine"), 2, NOW))["items"]) == ["big"]


async def test_a_lead_on_a_tower_leaves_out_the_whole_project():
    both = {"cluster_id": "c1"}
    db = await db_with(project("big", 2, **both, **pinned(0)), project("other", 4, **pinned(1)),
                       project("big-tower-b", 3, cluster_primary="P52100000002", **both, **pinned(0.1)))
    got = await nearby.for_lead(db, lead("big-tower-b"), 2, NOW)
    assert got["from"]["name"] == "Big" and slugs(got["items"]) == ["other"]


async def test_prices_and_sizes_are_the_cards():
    at = datetime(2026, 12, 20, tzinfo=timezone.utc)

    def row(bhk, inr):
        return {"bhk": bhk, "from_inr": inr, "at": at, "sources": [{"url": "https://builder.example/p", "site": "builder.example", "official": True, "quote": f"{bhk} from {inr}"}]}
    priced = {"prices": {"at": at, "rows": [row("2 BHK", 9_750_000), row("3 BHK", 14_000_000)]}}
    db = await db_with(project("mine", 1, **pinned(0)), project("priced", 2, **priced, **pinned(1)),
                       project("offices", 3, project_type="Commercial", **priced, **pinned(1.2)))
    homes, offices = (await nearby.for_lead(db, lead("mine"), 2, NOW))["items"]
    assert (homes["bhk"], homes["price_label"]) == ("2, 3 BHK", f"from {price_label(prices.price_from(priced, NOW))}")
    assert (offices["bhk"], offices["price_label"]) == (None, None)


async def test_with_no_project_it_is_measured_from_the_first_area_the_buyer_wants():
    db = await db_with(project("one", 1, **pinned(1)), project("no-pin", 2))
    got = await nearby.for_lead(db, lead(areas=["near office", "Kharadi", "Wakad"]), 2, NOW)
    assert got["from"] == {"kind": "area", "name": "Kharadi"} and slugs(got["items"]) == ["one"] and slugs(got["same_area"]) == ["no-pin"]


async def test_a_project_without_a_position_is_measured_from_the_middle_of_its_area():
    db = await db_with(project("mine", 1), project("one", 2, **pinned(1)))
    got = await nearby.for_lead(db, lead("mine"), 2, NOW)
    assert got["from"] == {"kind": "area", "name": "Kharadi"} and slugs(got["items"]) == ["one"] and got["same_area"] == []


async def test_an_area_whose_middle_is_not_known_lists_its_projects_without_distances():
    here = {"pune_place": "wakad", "pune_place_name": "Wakad", "locality": "wakad"}
    db = await db_with(project("one", 1, **here, **pinned(1)))
    got = await nearby.for_lead(db, lead(areas=["Wakad"]), 2, NOW)
    assert got["from"] == {"kind": "area", "name": "Wakad"} and [(r["slug"], r["km"]) for r in got["same_area"]] == [("one", None)]


async def test_nothing_to_measure_from_says_so():
    db = await db_with(project("one", 1, **pinned(1)))
    assert await nearby.for_lead(db, lead(), 5, NOW) == {"km": 5, "from": None, "items": [], "same_area": [], "total": 0}


def call(monkeypatch, db, seat, path):
    app = FastAPI()
    app.include_router(nearby.router, prefix="/inbox")   # as api/v1/router.py mounts it
    app.dependency_overrides[current_seat] = lambda: seat
    monkeypatch.setattr(nearby, "get_database", lambda: db)
    return TestClient(app).get(path)


@pytest.mark.parametrize("seat, status", [
    (Seat("A1", "A1", "agent"), 200),
    (Seat("H", "HOUSE", "admin"), 200),                          # the house still opens a lead it passed on
    (Seat("A2", "A2", "agent"), 404),
    (Seat("S1", "A1", "sales", only="S1", team="A1"), 200),
    (Seat("S2", "A1", "sales", only="S2", team="A1"), 404),      # in the team, not their lead
    (Seat("S1", "HOUSE", "sales", only="S1", team="HOUSE"), 404),
])
async def test_only_someone_who_can_open_the_lead_gets_it(monkeypatch, seat, status):
    db = await db_with(project("mine", 1, **pinned(0)))
    await db.get_collection("contacts").insert_one(lead("mine", assigned_to="S1", passed_by="HOUSE"))
    res = call(monkeypatch, db, seat, "/inbox/leads/L1/nearby?km=2")
    assert res.status_code == status
    if status == 200:
        assert res.json()["km"] == 2 and res.json()["from"]["name"] == "Mine"


async def test_other_distances_are_refused(monkeypatch):
    assert call(monkeypatch, await db_with(), Seat("A1", "A1", "agent"), "/inbox/leads/L1/nearby?km=50").status_code == 422


async def test_the_public_project_page_carries_its_nearest_and_serves_the_rest_on_a_tap():
    from app.modules.areastats import around, router as ar
    db = await db_with(project("mine", 1, **pinned(0)), project("no-pin", 2), project("gone", 3, units_booked=100, **pinned(0.1)),
                       *(project(f"n-{i:02d}", 10 + i, **pinned(0.2 + i / 10)) for i in range(14)), project("far", 40, **pinned(4)))
    app = FastAPI()
    app.include_router(ar.public_router, prefix="/public")
    app.dependency_overrides[ar.get_db] = lambda: db
    c = TestClient(app)
    here = c.get("/public/register/projects/mine").json()["nearby"]
    assert (here["km"], here["total"], len(here["items"])) == (2, 15, around.HERE)
    assert here["items"][0]["slug"] == "n-00" and here["items"][0]["path"] == "/pune/kharadi/n-00"
    two = c.get("/public/register/projects/mine/nearby?km=2").json()
    assert two["total"] == len(two["items"]) == 15 and two["items"][-1]["slug"] == "gone" and two["items"][-1]["sold_out"]
    five = c.get("/public/register/projects/mine/nearby?km=5").json()
    assert five["total"] == 16 and "far" in slugs(five["items"]) and "no-pin" not in slugs(five["items"])
    assert c.get("/public/register/projects/mine/nearby?km=50").status_code == 422
    # no checked position: nothing is measured from its area's centre, and the page is still served
    assert c.get("/public/register/projects/no-pin").json()["nearby"] is None
    assert c.get("/public/register/projects/no-pin/nearby?km=2").status_code == 404
    assert c.get("/public/register/projects/nope/nearby").status_code == 404


async def test_a_failing_nearby_list_never_takes_the_project_page_down(monkeypatch):
    from app.modules.areastats import around, router as ar

    async def broken(*a, **k):
        raise RuntimeError("no list")
    monkeypatch.setattr(around, "near_page", broken)
    db = await db_with(project("mine", 1, **pinned(0)))
    app = FastAPI()
    app.include_router(ar.public_router, prefix="/public")
    app.dependency_overrides[ar.get_db] = lambda: db
    got = TestClient(app).get("/public/register/projects/mine")
    assert got.status_code == 200 and got.json()["nearby"] is None
