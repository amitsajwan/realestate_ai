"""Coverage: which agents get the leads of which place (inbox/coverage.py, docs/plan/studio-coverage.md).

The rules pinned here: an area's rule beats its zone's, an area nobody touched still has its zone, "presales decide" stops the
search, an area goes into a zone and never into another area, every change is logged, and the old per-area rules keep working until an area has its own."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import coverage as cv
from app.modules.inbox import followups
from app.modules.inbox.coverage import Coverage, CoverageError
from app.modules.inbox.service import InboxService

from ..fakes import FakeDb
from ..test_lead_handover import HD, NOW, OWNER, FakeWhatsApp, form_lead, setup

pytestmark = pytest.mark.asyncio

ADMIN = "ADMIN"


async def seeded():
    db = FakeDb()
    c = Coverage(db, lambda: NOW)
    await c.ensure_seed(ADMIN)
    return db, c


def test_place_names_resolve_their_spellings_and_unknown_names_resolve_to_nothing():
    assert cv.place_key("Lohgaon, Pune") == "lohegaon"
    assert cv.place_key("flats in upper kharadi") == "upper_kharadi"
    assert cv.place_key("Mars colony") is None and cv.place_key("") is None


def test_partner_takes_the_first_agent_who_can_and_turns_go_round_from_the_cursor():
    assert cv.pick({"mode": "partner", "agents": ["A", "B"], "cursor": 0}, {"B"}) == ("B", 0)
    assert cv.pick({"mode": "partner", "agents": ["A"], "cursor": 0}, set()) is None
    rule = {"mode": "turns", "agents": ["A", "B", "C"], "cursor": 0}
    assert cv.pick(rule, {"A", "B", "C"}) == ("A", 1)
    assert cv.pick({**rule, "cursor": 1}, {"A", "B", "C"}) == ("B", 2)
    assert cv.pick({**rule, "cursor": 2}, {"A", "B", "C"}) == ("C", 0)
    assert cv.pick({**rule, "cursor": 1}, {"A", "C"}) == ("C", 0)       # B is away: the next one in line
    assert cv.pick({"mode": "inherit", "agents": ["A"], "cursor": 0}, {"A"}) is None


async def test_the_first_open_stores_the_areas_and_turns_an_old_area_rule_into_a_partner_rule():
    db = FakeDb()
    await db.get_collection("lead_routes").insert_one({"_id": "O:area:wagholi", "owner_id": "O", "agent_id": HD, "kind": "area",
                                                       "key": "wagholi", "label": "Wagholi"})
    c = Coverage(db, lambda: NOW)
    assert await c.ensure_seed(ADMIN) is True
    areas = {a["id"]: a for a in await c.areas()}
    assert len(areas) == len(cv.pune_places.PLACES) and areas["wagholi"]["zone_id"] == "east-pune"
    assert areas["wagholi"]["rule"] == {"mode": "partner", "agents": [HD], "cursor": 0}
    assert areas["baner"]["rule"]["mode"] == "inherit"
    assert await c.ensure_seed(ADMIN) is False                           # once
    assert "seed" in [h["action"] for h in await c.history()]


async def test_an_area_rule_beats_its_zone_and_an_area_with_no_rule_follows_its_zone():
    _, c = await seeded()
    await c.set_rule("zone", "east-pune", "turns", ["A", "B"], ADMIN)
    await c.set_rule("area", "wagholi", "partner", ["HD"], ADMIN)
    assert (await c.resolve(["Wagholi"]))["level"] == "area"
    hit = await c.resolve(["Hadapsar, Pune"])                           # no rule of its own: its zone speaks
    assert (hit["level"], hit["id"], hit["agents"]) == ("zone", "east-pune", ["A", "B"])
    assert await c.resolve(["Baner"]) is None                           # West Pune has no rule
    assert await c.resolve(["somewhere unknown"]) is None
    assert (await c.resolve(["somewhere unknown", "Wagholi"]))["id"] == "wagholi"   # the next name the lead gave


async def test_presales_decide_stops_the_search_so_no_zone_rule_takes_the_lead():
    _, c = await seeded()
    await c.set_rule("zone", "east-pune", "turns", ["A", "B"], ADMIN)
    await c.set_rule("area", "kharadi", "presales", [], ADMIN)
    hit = await c.resolve(["Kharadi"])
    assert hit["mode"] == "presales" and hit["agents"] == []


async def test_a_rule_needs_agents_who_can_take_a_lead_and_one_partner_means_one_agent():
    _, c = await seeded()
    with pytest.raises(CoverageError):
        await c.set_rule("area", "wagholi", "partner", [], ADMIN)
    with pytest.raises(CoverageError):
        await c.set_rule("area", "wagholi", "partner", ["A", "B"], ADMIN)
    with pytest.raises(CoverageError):
        await c.set_rule("area", "wagholi", "turns", ["GONE"], ADMIN, allowed={"A"})
    with pytest.raises(CoverageError):
        await c.set_rule("area", "nowhere", "presales", [], ADMIN)
    await c.set_rule("area", "wagholi", "turns", ["A", "B"], ADMIN, allowed={"A", "B"})
    await c.set_rule("area", "wagholi", "inherit", ["A"], ADMIN)         # back to the zone's: the agents are dropped
    wagholi = next(a for a in await c.areas() if a["id"] == "wagholi")
    assert wagholi["rule"] == {"mode": "inherit", "agents": [], "cursor": 0}


async def before(*docs):
    """A database from before the areas were all stored: (id, zone, places, rule)."""
    db = FakeDb()
    for i, zone, places, rule in docs:
        await db.get_collection("coverage_areas").insert_one({"_id": i, "name": i, "zone_id": zone, "places": places, "rule": rule or cv.blank_rule()})
    return db, Coverage(db, lambda: NOW)


async def joined(rule=None):
    """As an admin left it on 24 Dec 2026, when an area could still hold others: Wagholi and Upper Kharadi inside Kharadi."""
    return await before(("kharadi", "east-pune", ["kharadi", "upper_kharadi", "wagholi"], rule), ("wagholi", "east-pune", [], None),
                        ("upper_kharadi", "east-pune", [], None))


async def test_areas_that_were_put_inside_another_stand_alone_again_and_their_leads_keep_the_agent():
    _, c = await joined({"mode": "partner", "agents": ["A"], "cursor": 0})
    areas = {a["id"]: a for a in await c.areas()}
    assert {areas[k]["name"] for k in ("kharadi", "upper_kharadi", "wagholi")} == {"Kharadi", "Upper Kharadi", "Wagholi"}
    for name in ("Kharadi", "Upper Kharadi", "Wagholi"):
        hit = await c.resolve([name])
        assert (hit["name"], hit["agents"]) == (name, ["A"])


async def test_a_change_to_one_of_them_leaves_the_others_as_they_were():
    db, c = await joined({"mode": "partner", "agents": ["A"], "cursor": 0})
    await c.set_rule("area", "kharadi", "partner", ["B"], ADMIN)
    await c.move_area("wagholi", "others", ADMIN)
    assert (await c.resolve(["Kharadi"]))["agents"] == ["B"]
    assert (await c.resolve(["Wagholi"]))["agents"] == ["A"] and (await c.regions())["wagholi"] == "Others"
    assert (await c.resolve(["Upper Kharadi"]))["agents"] == ["A"] and (await c.regions())["upper_kharadi"] == "East Pune"
    docs = [d for d in await db.get_collection("coverage_areas").find({}).to_list(200) if not d.get("retired")]
    assert all(d["places"] == [d["_id"]] for d in docs)


async def test_an_area_the_admin_named_gives_its_places_back_with_its_agent():
    _, c = await before(("belt", "west-pune", ["kesnand"], {"mode": "turns", "agents": ["A", "B"], "cursor": 1}))
    hit = await c.resolve(["Kesnand"])
    assert (hit["id"], hit["agents"], hit["cursor"]) == ("kesnand", ["A", "B"], 1)
    await c.used("area", "kesnand", 0)
    assert (await c.resolve(["Kesnand"]))["cursor"] == 0 and (await c.regions())["kesnand"] == "West Pune"
    assert "belt" not in [a["id"] for a in await c.areas()]


async def test_moving_an_area_needs_a_known_area_and_a_zone_and_is_logged():
    _, c = await seeded()
    await c.move_area("hadapsar", "central-pune", ADMIN)
    assert (await c.regions())["hadapsar"] == "Central Pune"
    assert "area_moved" in [h["action"] for h in await c.history()]
    with pytest.raises(CoverageError):
        await c.move_area("atlantis", "east-pune", ADMIN)
    with pytest.raises(CoverageError):
        await c.move_area("hadapsar", "wagholi", ADMIN)                  # an area is not a zone


async def test_zones_can_be_added_and_renamed_but_pune_places_own_zones_cannot_be_retired():
    _, c = await seeded()
    z = await c.create_zone("Hills", ADMIN)
    with pytest.raises(CoverageError):
        await c.create_zone("east pune", ADMIN)
    await c.rename_zone("east-pune", "East side", ADMIN)
    names = {x["id"]: x["name"] for x in await c.zones()}
    assert names["east-pune"] == "East side" and names[z["id"]] == "Hills"
    await c.move_area("pashan", z["id"], ADMIN)
    with pytest.raises(CoverageError):
        await c.retire_zone(z["id"], ADMIN)                              # it still holds an area
    with pytest.raises(CoverageError):
        await c.retire_zone("east-pune", ADMIN)
    await c.move_area("pashan", "west-pune", ADMIN)
    await c.retire_zone(z["id"], ADMIN)
    assert z["id"] not in [x["id"] for x in await c.zones() if not x["retired"]]
    await c.set_rule("zone", "west-pune", "partner", ["A"], ADMIN)
    assert (await c.resolve(["Pashan"]))["id"] == "west-pune"           # moved to West Pune with its area


# ---- routing: InboxService.route_for and the automatic pass ---------------------------------------------------------------------
def lead_in(area: str) -> dict:
    return {"_id": "x", "agent_id": OWNER, "requirement": {"localities": [area]}}


async def routed():
    db = await setup(form_lead())
    for slug, agent, phone in (("second", "HD2", "+919921900002"), ("third", "HD3", "+919921900003")):
        await db.get_collection("agent_public_profiles").insert_one({"agent_id": agent, "slug": slug, "phone": phone,
                                                                     "branding_data": {"business_name": slug.title()}})
    svc = InboxService(db, FakeWhatsApp(), now=lambda: NOW)
    c = Coverage(db, lambda: NOW)
    await c.ensure_seed(ADMIN)
    return db, svc, c


async def test_a_coverage_rule_picks_the_agent_and_turns_move_on_once_a_lead_is_given():
    db, svc, c = await routed()
    await c.set_rule("zone", "east-pune", "turns", [HD, "HD2"], ADMIN)
    first = await svc.route_for(OWNER, lead_in("Hadapsar"), None)
    assert first["agent_id"] == HD and first["label"] == "East Pune (in turns)"
    assert (await svc.route_for(OWNER, lead_in("Hadapsar"), None))["agent_id"] == HD    # looking does not use up a turn
    await svc.rule_used(first)
    assert (await svc.route_for(OWNER, lead_in("Hadapsar"), None))["agent_id"] == "HD2"
    await db.get_collection("lead_desk").insert_one({"_id": "HD2", "available": False})
    assert (await svc.route_for(OWNER, lead_in("Hadapsar"), None))["agent_id"] == HD     # an agent who is Away is skipped


async def test_presales_decide_and_a_pool_nobody_can_take_leave_the_lead_with_the_house_even_with_an_old_rule():
    db, svc, c = await routed()
    await svc.add_route(OWNER, HD, "area", "Wagholi")                                    # the owner's old rule
    assert (await svc.route_for(OWNER, lead_in("Wagholi"), None))["agent_id"] == HD     # nothing in Coverage: the old rule works
    await c.set_rule("area", "wagholi", "presales", [], ADMIN)
    assert await svc.route_for(OWNER, lead_in("Wagholi"), None) is None
    await c.set_rule("area", "wagholi", "partner", ["HD3"], ADMIN)
    await db.get_collection("lead_desk").insert_one({"_id": "HD3", "available": False})
    assert await svc.route_for(OWNER, lead_in("Wagholi"), None) is None


async def test_a_project_rule_still_comes_before_coverage():
    db, svc, c = await routed()
    await c.set_rule("area", "wagholi", "partner", ["HD2"], ADMIN)
    await svc.add_route(OWNER, HD, "project", "Mansha", key="mansha-phase-ii-wagholi")
    project = {"slug": "mansha-phase-ii-wagholi", "area": "Wagholi", "name": "Mansha"}
    assert (await svc.route_for(OWNER, lead_in("Wagholi"), project))["agent_id"] == HD


async def test_the_automatic_pass_runs_on_a_coverage_rule_alone_and_turns_alternate():
    db, svc, c = await routed()
    await c.set_rule("area", "wagholi", "turns", [HD, "HD2"], ADMIN)
    contacts = db.get_collection("contacts")
    await contacts.update_one({"_id": "saket"}, {"$set": {"stage": "new"}})
    await contacts.insert_one(form_lead("next", ago=timedelta(minutes=6), phone="+918975300002", name="Next Buyer"))
    told = []

    async def notify(db_, agent, kind, text, ref, now):
        told.append(text)

    assert await followups.auto_passes(db, svc, OWNER, NOW, notify) == 2
    holders = {(await contacts.find_one({"_id": i}))["agent_id"] for i in ("saket", "next")}
    assert holders == {HD, "HD2"}                                       # one each, in turn
    assert all("East" not in t and "Wagholi (in turns)" in t for t in told)


async def test_nothing_is_passed_when_no_rule_exists_anywhere():
    db, svc, c = await routed()
    assert not await svc.has_coverage_rules()
    assert await followups.auto_passes(db, svc, OWNER, NOW) == 0
    await c.set_rule("area", "wagholi", "presales", [], ADMIN)
    assert not await svc.has_coverage_rules()                           # "presales decide" gives nobody a lead
    await c.set_rule("area", "wagholi", "partner", [HD], ADMIN)
    assert await svc.has_coverage_rules()


async def test_the_places_an_agent_is_sent_leads_of():
    db, c = await seeded()
    await c.set_rule("zone", "east-pune", "turns", ["A", "B"], ADMIN)
    await c.set_rule("area", "wagholi", "partner", ["B"], ADMIN)
    await db.get_collection("lead_routes").insert_one({"_id": "r1", "kind": "area", "agent_id": "A", "label": "Hinjewadi"})
    await db.get_collection("lead_routes").insert_one({"_id": "r2", "kind": "area", "agent_id": "A", "label": "Wagholi"})
    a, b = await c.places_of("A"), await c.places_of("B")
    assert "kharadi" in a and "kharadi" in b                       # the zone's agents take turns
    assert "wagholi" not in a and {"wagholi", "kesnand"} <= set(b) and "kesnand" in a  # the area's rule wins over its zone's and over an old one
    assert [k for k in a if k.startswith("hinj")] and await c.places_of("C") == []


async def test_pune_has_six_zones_and_an_area_can_be_moved():
    db, c = await seeded()
    assert [z["name"] for z in await c.zones()] == ["East Pune", "West Pune", "Central Pune", "South Pune", "Pimpri-Chinchwad", "Others"]
    zone = await c.regions()
    assert {k: zone[k] for k in ("kharadi", "baner", "camp", "kothrud", "moshi", "chakan", "baramati")} == {
        "kharadi": "East Pune", "baner": "West Pune", "camp": "Central Pune", "kothrud": "South Pune", "moshi": "Pimpri-Chinchwad",
        "chakan": "Others", "baramati": "Others"}
    # with the south for leads, though the public pages list them under East and Central
    assert {zone[k] for k in ("bibwewadi", "kondhwa", "nibm", "undri", "mohammadwadi")} == {"South Pune"}
    assert cv.pune_places.BY_KEY["kondhwa"].zone == "East Pune"
    await c.move_area("kothrud", "west-pune", ADMIN)
    assert (await c.regions())["kothrud"] == "West Pune"
    await c.move_area("kothrud", "others", ADMIN)                        # where it stood by default before: now a choice, so it stays
    assert (await c.regions())["kothrud"] == "Others"


async def test_the_first_open_stores_every_area_in_its_zone_once_and_keeps_what_the_admin_chose():
    rule = {"mode": "partner", "agents": ["A"], "cursor": 0}
    db, c = await before(("ravet", "others", ["ravet"], rule), ("kondhwa", "east-pune", ["kondhwa"], rule), ("warje", "west-pune", ["warje"], rule))
    assert await c.ensure_seed(ADMIN) is True
    docs = {d["_id"]: d for d in await db.get_collection("coverage_areas").find({}).to_list(500)}
    assert set(docs) == set(cv.pune_places.BY_KEY) and all(d["placed"] for d in docs.values())
    # Ravet and Kondhwa had only got an agent where they stood by default: they follow the six zones, and keep the agent
    assert [docs[k]["zone_id"] for k in ("ravet", "kondhwa", "katraj", "warje")] == ["pimpri-chinchwad", "south-pune", "south-pune", "west-pune"]
    assert docs["ravet"]["rule"]["agents"] == ["A"]
    assert await c.ensure_seed(ADMIN) is False                           # once: from now on the database decides
    await c.move_area("ravet", "others", ADMIN)
    await c.ensure_seed(ADMIN)
    assert (await c.regions())["ravet"] == "Others"


async def test_an_old_zone_with_a_rule_stays_until_the_rule_is_cleared_so_nobody_loses_leads():
    db, c = await before()
    zones = db.get_collection("coverage_zones")
    await zones.insert_one({"_id": "north-pune-and-chakan", "rule": {"mode": "partner", "agents": ["A"], "cursor": 0}})
    await zones.insert_one({"_id": "pune-district", "name": "District"})                      # only renamed: nothing to lose
    await c.ensure_seed(ADMIN)
    assert [z["name"] for z in await c.zones()][6:] == ["North Pune and Chakan"]
    assert (await c.resolve(["Chakan"]))["agents"] == ["A"]
    await c.set_rule("zone", "north-pune-and-chakan", "inherit", [], ADMIN)
    assert len(await c.zones()) == 6 and (await c.regions())["chakan"] == "Others"


async def test_a_rule_kept_on_south_pune_from_before_works_again_on_the_zone():
    db, c = await seeded()
    await db.get_collection("coverage_zones").insert_one({"_id": "south-pune", "rule": {"mode": "partner", "agents": ["A"], "cursor": 0}})
    assert (await c.resolve(["Kothrud"]))["agents"] == ["A"] and len(await c.zones()) == 6
