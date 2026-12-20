"""The team summary and coverage overview (inbox/summary.py): every house lead in one bucket by whose turn it is, counted per agent,
area or zone, and the unsorted places the admin has still to group."""
from datetime import timedelta

import pytest

from app.modules.inbox import coverage as cv
from app.modules.inbox import summary
from app.modules.inbox.service import InboxService

from ..fakes import FakeDb
from ..test_lead_handover import HD, NOW, OWNER, FakeWhatsApp, form_lead, setup

pytestmark = pytest.mark.asyncio

ADMIN = "ADMIN"


# ---- the bucket of one lead ---------------------------------------------------------------------------------------------------------
def state(name, at=None):
    return {"state": name, "at": at, "by": None, "channel": None}


def test_a_lead_nobody_has_answered_is_ours_and_a_buyer_who_wrote_last_is_ours_even_in_negotiation():
    fresh = {"stage": "new", "created_at": NOW - timedelta(hours=2)}
    assert summary.bucket_of(fresh, state("not_contacted", fresh["created_at"]), None, NOW) == {
        "bucket": "us", "since": fresh["created_at"], "late": False}
    wrote = NOW - timedelta(hours=1)
    got = summary.bucket_of({"stage": "negotiating", "created_at": NOW - timedelta(days=9)}, state("waiting_you", wrote), None, NOW)
    assert got["bucket"] == "us" and got["since"] == wrote


def test_ours_is_late_when_the_clock_ran_out_or_a_day_passed_without_one():
    old = {"stage": "new", "created_at": NOW - timedelta(hours=30)}
    assert summary.bucket_of(old, state("not_contacted", old["created_at"]), None, NOW)["late"] is True
    clock = {"deadlines": {"owner": NOW - timedelta(minutes=30)}, "heat": "hot"}
    fresh = {"stage": "new", "created_at": NOW - timedelta(hours=1)}
    assert summary.bucket_of(fresh, state("not_contacted", fresh["created_at"]), clock, NOW)["late"] is True
    ok = {"deadlines": {"owner": NOW + timedelta(minutes=30)}, "heat": "hot"}
    assert summary.bucket_of(fresh, state("not_contacted", fresh["created_at"]), ok, NOW)["late"] is False
    answered = {**clock, "responded_at": NOW}
    assert summary.bucket_of(fresh, state("in_touch"), answered, NOW)["bucket"] == "buyer"


def test_when_nothing_waits_on_us_the_stage_says_moving_or_with_the_buyer_and_closed_leads_are_closed():
    assert summary.bucket_of({"stage": "site_visit"}, state("in_touch"), None, NOW)["bucket"] == "moving"
    assert summary.bucket_of({"stage": "contacted"}, state("no_answer"), None, NOW)["bucket"] == "buyer"
    assert summary.bucket_of({"stage": "new"}, state("no_reply"), None, NOW)["bucket"] == "buyer"
    assert summary.bucket_of({"stage": "won"}, state("closed"), None, NOW)["bucket"] == "won"
    assert summary.bucket_of({"stage": "lost"}, state("closed"), None, NOW)["bucket"] == "lost"


# ---- counted per agent, area and zone ---------------------------------------------------------------------------------------------
async def world():
    db = await setup()
    contacts = db.get_collection("contacts")
    n = 0

    async def add(area, holder=OWNER, ago=timedelta(hours=2), stage="new", **kw):
        nonlocal n
        n += 1
        passed = {"passed_by": OWNER, "passed_to": holder} if holder != OWNER else {}
        await contacts.insert_one(form_lead(f"L{n}", ago=ago, phone=f"+91897530{n:04d}", name=f"Buyer {n}", agent_id=holder, first_touch={},
                                            stage=stage, requirement={"bhk": 2.0, "localities": [area] if area else []}, **passed, **kw))
    await add("Wagholi")                                           # L1 house, waiting 2 h
    await add("Wagholi", ago=timedelta(days=3))                    # L2 house, stuck
    await add("Wagholi", HD, stage="contacted")                    # L3 with HD, the buyer's turn
    await add("Baner", HD, stage="negotiating")                    # L4 moving
    await add("Hadapsar", HD, stage="won")                         # L5 closed, in no area
    await add(None)                                                # L6 no place at all
    for lead in await contacts.find({}).to_list(50):
        if lead["stage"] == "contacted":
            await contacts.update_one({"_id": lead["_id"]}, {"$set": {"contacted_at": NOW - timedelta(hours=1)}})
    inbox = InboxService(db, FakeWhatsApp(), now=lambda: NOW)
    await cv.Coverage(db, lambda: NOW).ensure_seed(ADMIN)
    return db, inbox


async def test_by_agent_the_house_row_holds_what_nobody_took_and_late_leads_come_first():
    db, inbox = await world()
    out = await summary.team_summary(db, inbox, [OWNER], NOW, "agent", 30)
    rows = {r["key"]: r for r in out["rows"]}
    house = rows[summary.HOUSE]
    assert house["name"] == "Unassigned (with the house)"
    assert (house["us"], house["late"], house["total"]) == (3, 1, 3) and house["oldest"] == "3 days"
    hd = rows[HD]
    assert (hd["buyer"], hd["moving"], hd["won"], hd["us"]) == (1, 1, 1, 0) and hd["name"] == "House Deal"
    assert out["rows"][0]["key"] == summary.HOUSE                    # the row with a late lead first
    t = out["totals"]
    assert (t["total"], t["us"], t["late"], t["unassigned"], t["won"]) == (6, 3, 1, 3, 1)
    assert set(out["definitions"]) >= {"us", "late", "buyer", "moving", "closed"}


async def test_by_area_a_place_no_area_holds_gets_its_own_marked_row_and_unknown_places_are_kept():
    db, inbox = await world()
    rows = {r["key"]: r for r in (await summary.team_summary(db, inbox, [OWNER], NOW, "area", 30))["rows"]}
    assert rows["wagholi"]["total"] == 3 and rows["baner"]["moving"] == 1
    assert rows["place:hadapsar"]["name"] == "Hadapsar (no area)" and rows["place:hadapsar"]["unsorted"] is True
    assert rows["unknown"]["name"] == "Place not known" and rows["unknown"]["total"] == 1


async def test_a_regrouped_area_moves_the_old_leads_with_it_and_zones_add_up_to_the_total():
    db, inbox = await world()
    c = cv.Coverage(db, lambda: NOW)
    await c.create_area("East belt", "east-pune", ["wagholi", "hadapsar"], ADMIN)
    rows = {r["key"]: r for r in (await summary.team_summary(db, inbox, [OWNER], NOW, "area", 30))["rows"]}
    assert rows["east-belt"]["total"] == 4 and "place:hadapsar" not in rows
    zones = (await summary.team_summary(db, inbox, [OWNER], NOW, "zone", 30))["rows"]
    assert {r["key"]: r["total"] for r in zones} == {"east-pune": 4, "west-pune": 1, "unknown": 1}
    assert sum(r["total"] for r in zones) == 6


async def test_the_area_filter_keeps_only_those_areas_and_lists_every_choice():
    db, inbox = await world()
    out = await summary.team_summary(db, inbox, [OWNER], NOW, "agent", 30, ["wagholi", "place:hadapsar"])
    assert out["totals"]["total"] == 4 and out["selected_areas"] == ["place:hadapsar", "wagholi"]
    assert {a["id"] for a in out["areas"]} == {"wagholi", "baner", "place:hadapsar", "unknown"}


async def test_the_leads_behind_a_cell_come_longest_waiting_first_and_a_house_lead_names_who_a_rule_would_give_it_to():
    db, inbox = await world()
    await cv.Coverage(db, lambda: NOW).set_rule("area", "wagholi", "partner", [HD], ADMIN)
    out = await summary.team_leads(db, inbox, [OWNER], OWNER, NOW, "agent", summary.HOUSE, "us", 30)
    assert out["total"] == 3
    first = out["items"][0]
    assert first["late"] is True and first["waited"] == "3 days" and first["suggested"]["agent_id"] == HD
    assert first["suggested"]["why"] == "Wagholi (one partner)"
    assert [i["suggested"] for i in out["items"] if i["area"] != "Wagholi"] == [None]
    late_only = await summary.team_leads(db, inbox, [OWNER], OWNER, NOW, "agent", summary.HOUSE, "late", 30)
    assert late_only["total"] == 1


async def test_a_test_lead_an_import_or_an_agents_own_lead_is_not_a_house_lead():
    db, inbox = await world()
    await db.get_collection("contacts").insert_one(form_lead("OWN", phone="+918975399997", first_touch={}, agent_id=HD))
    await db.get_collection("contacts").insert_one(form_lead("T1", name="test buyer", phone="+918975399999", first_touch={}))
    await db.get_collection("contacts").insert_one(form_lead("I1", phone="+918975399998", first_touch={}, imported_at=NOW))
    out = await summary.team_summary(db, inbox, [OWNER], NOW, "agent", 30)
    assert out["totals"]["total"] == 6


# ---- the coverage overview ---------------------------------------------------------------------------------------------------------
async def test_the_overview_shows_buyers_per_area_the_gaps_the_unsorted_places_and_who_is_next():
    db, inbox = await world()
    c = cv.Coverage(db, lambda: NOW)
    await c.set_rule("area", "wagholi", "partner", [HD], ADMIN)
    out = await summary.coverage_overview(db, inbox, [OWNER], OWNER, NOW, ADMIN)
    east = next(z for z in out["zones"] if z["id"] == "east-pune")
    wagholi = next(a for a in east["areas"] if a["id"] == "wagholi")
    assert wagholi["buyers_30d"] == 3 and wagholi["next"]["agent_id"] == HD and wagholi["gap"] is False
    assert wagholi["rule"]["agent_names"] == ["House Deal"]
    baner = next(a for z in out["zones"] for a in z["areas"] if a["id"] == "baner")
    assert baner["buyers_30d"] == 1 and baner["gap"] is True and baner["next"] is None
    assert out["gaps"] == 1
    assert [(u["key"], u["buyers_30d"]) for u in out["unsorted"]] == [("hadapsar", 1)]
    assert len(out["places"]) > 90 and any(p["key"] == "wagholi" and p["area_id"] == "wagholi" for p in out["places"])
    assert HD in [a["agent_id"] for a in out["agents"]]


async def test_presales_decide_is_a_choice_not_a_gap():
    db, inbox = await world()
    await cv.Coverage(db, lambda: NOW).set_rule("area", "baner", "presales", [], ADMIN)
    out = await summary.coverage_overview(db, inbox, [OWNER], OWNER, NOW, ADMIN)
    baner = next(a for z in out["zones"] for a in z["areas"] if a["id"] == "baner")
    assert baner["gap"] is False and baner["presales"] is True


async def test_an_empty_key_means_every_row():
    db, inbox = await world()
    out = await summary.team_leads(db, inbox, [OWNER], OWNER, NOW, "agent", "", "us", 30)
    assert out["total"] == 3
