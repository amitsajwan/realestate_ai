"""Our projects near a tracker's reference places (hubs.near_reference): ring road villages, Line 3's open stations, the airport
site. Only checked positions on both sides; a station not open yet is not a reason to list a project."""
from app.core import pune_infra
from app.modules.areastats import hubs

from .test_areamap import seeded


def at(lat, lon):
    return {"geo": {"lat": lat, "lon": lon, "located_from": "google"}, "enrichment": {"steps": {"places": {"ok": True}}}}


ALANDI = (18.67724, 73.89811)       # a ring road village with a checked position (data/infra/pune-ring-road.json)


async def test_a_project_within_two_km_of_a_ring_road_village_is_listed_with_the_village():
    db = await seeded(("P52100000001", "near-alandi", {**at(ALANDI[0] + 0.005, ALANDI[1]), "units_total": 120, "units_booked": 40}),
                      ("P52100000002", "far-away", {**at(18.55, 73.95), "units_total": 80, "units_booked": 10}),
                      ("P52100000003", "no-checked-pin", {"geo": {"lat": ALANDI[0], "lon": ALANDI[1]}, "units_total": 50, "units_booked": 5}))
    rows = await hubs.near_reference(db, "pune-ring-road")
    assert [r["slug"] for r in rows] == ["near-alandi"]
    assert rows[0]["near"] == "Alandi" and rows[0]["km"] < 1


async def test_only_open_stations_bring_projects_onto_the_line_3_list():
    line3 = [p for p in pune_infra.get("pune-metro-line-3")["points"]]
    shut = next(p for p in line3 if p["status"] != "open")
    open_ = next(p for p in line3 if p["status"] == "open")
    db = await seeded(("P52100000004", "by-a-closed-station", {**at(shut["lat"], shut["lng"]), **{}}),
                      ("P52100000005", "by-an-open-station", at(open_["lat"], open_["lng"])))
    near = {r["slug"]: r["near"] for r in await hubs.near_reference(db, "pune-metro-line-3")}
    assert "by-an-open-station" in near
    assert near.get("by-a-closed-station") in (None, *[p["name"] for p in line3 if p["status"] == "open"])


async def test_a_tracker_without_reference_places_lists_nothing():
    db = await seeded(("P52100000006", "anywhere", at(*ALANDI)))
    assert await hubs.near_reference(db, "home-loan-rates") == []


