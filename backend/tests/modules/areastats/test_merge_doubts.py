"""Merges are automatic; the owner is asked only when there is doubt, such as a location mismatch (owner, 2026-12-11).
A doubtful merge that would change pages waits; one already on one page stays and is listed for a check; every change is
logged with its rule (areastats.clusters: doubts, hold_doubts, respect_apart, assign_clusters)."""
from datetime import datetime, timezone

from app.modules.areastats import clusters
from app.modules.newsroom.store import Store
from app.modules.seo import splits

from ..fakes import FakeDb

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)
KHARADI = (18.5515, 73.9348)


def pinned(lat, lon):
    """A pin measured on the project itself (samegroup._pin): Google's place, checked by the places step."""
    return {"geo": {"lat": lat, "lon": lon, "located_from": "google"}, "enrichment": {"steps": {"places": {"ok": True}}}}


def tower(regno, name, pincode="411014", place="kharadi", promoter="Sunrise Developers Pvt Ltd", **more):
    return {"_id": regno, "regno": regno, "name": name, "promoter": promoter, "pincode": pincode, "locality": place,
            "pune_place": place, **more}


async def run(*docs):
    db = FakeDb()
    store = Store(db)
    for d in docs:
        await store.projects.insert_one(dict(d))
    await clusters.assign_clusters(store, await store.all_projects(), NOW)
    return db, store


async def log(db):
    return await db.get_collection(clusters.MERGES).find({}).to_list(None)


def test_close_pins_or_one_place_raise_no_doubt():
    a = tower("P1", "Sunrise Phase 1", **pinned(*KHARADI))
    b = tower("P2", "Sunrise Phase 2", pincode="411036", **pinned(KHARADI[0] + 0.005, KHARADI[1]))   # ~0.6 km, other pincode
    assert clusters.doubts([a, b]) == []                         # measured pins settle it: a project can straddle a pincode
    assert clusters.doubts([tower("P1", "x"), tower("P2", "y")]) == []


def test_far_pins_different_pincodes_or_places_are_doubts():
    a = tower("P1", "Sunrise Phase 1", **pinned(*KHARADI))
    b = tower("P2", "Sunrise Phase 2", **pinned(KHARADI[0] + 0.03, KHARADI[1]))                       # ~3.3 km
    assert clusters.doubts([a, b]) == ["pins 3.3 km apart"]
    c = tower("P3", "Sunrise Phase 3", pincode="412207", place="wagholi")                              # no pin
    assert clusters.doubts([a, c]) == ["different pincodes: 411014, 412207", "different places: kharadi, wagholi"]


async def test_a_new_merge_with_a_location_mismatch_waits_for_the_owner_and_the_pages_stay_apart():
    db, store = await run(tower("P1", "Sunrise Phase 1", **pinned(*KHARADI)),
                          tower("P2", "Sunrise Phase 2", **pinned(KHARADI[0] + 0.03, KHARADI[1])))
    p1, p2 = await store.project("P1"), await store.project("P2")
    assert p1.get("cluster_id") is None and p2.get("cluster_id") is None
    assert p1["cluster_doubt"]["held"] is True and p1["cluster_doubt"]["why"] == ["pins 3.3 km apart"]
    assert p1["cluster_doubt"]["with"] == ["P1", "P2"] and p1["cluster_doubt"]["rule"] == "name, promoter and pincode"
    assert [(e["action"], e["after"], e["doubts"]) for e in await log(db)] == [("held", ["P1", "P2"], ["pins 3.3 km apart"])]


async def test_a_merge_with_no_doubt_is_made_and_logged_with_its_rule():
    db, store = await run(tower("P1", "Sunrise Phase 1"), tower("P2", "Sunrise Phase 2"))
    p1 = await store.project("P1")
    assert p1["cluster_id"] and p1.get("cluster_doubt") is None
    [entry] = await log(db)
    assert (entry["action"], entry["before"], entry["after"], entry["rule"], entry["at"]) == \
        ("merged", [], ["P1", "P2"], "name, promoter and pincode", NOW)
    await clusters.assign_clusters(store, await store.all_projects(), NOW)   # nothing changed: nothing more logged
    assert len(await log(db)) == 1


async def test_a_page_already_merged_stays_merged_and_is_listed_for_a_check():
    far = KHARADI[0] + 0.03, KHARADI[1]
    db, store = await run(tower("P1", "Sunrise Phase 1", cluster_id="C1", **pinned(*KHARADI)),
                          tower("P2", "Sunrise Phase 2", cluster_id="C1", cluster_primary="P1", **pinned(*far)))
    p1, p2 = await store.project("P1"), await store.project("P2")
    assert p1["cluster_id"] == p2["cluster_id"]                        # no address 301s back and forth
    assert p2["cluster_doubt"]["held"] is False and p2["cluster_doubt"]["why"] == ["pins 3.3 km apart"]
    assert [e["action"] for e in await log(db) if e["action"] in ("held", "check")] == ["check"]


async def test_the_owners_same_makes_a_held_merge_and_keep_separate_ends_the_question():
    far = KHARADI[0] + 0.03, KHARADI[1]
    db, store = await run(tower("P1", "Sunrise Phase 1", page_slug="p1", **pinned(*KHARADI)),
                          tower("P2", "Sunrise Phase 2", page_slug="p2", **pinned(*far)))
    await splits.decide(store, ["P1", "P2"], "same")
    p1, p2 = await store.project("P1"), await store.project("P2")
    assert p1["cluster_id"] == p2["cluster_id"] and p1["cluster_id"].startswith("group:owner:") and p1.get("cluster_doubt") is None
    await splits.decide(store, ["P1", "P2"], "apart")
    p1, p2 = await store.project("P1"), await store.project("P2")
    assert p1.get("cluster_id") is None and p2.get("cluster_id") is None and p1.get("cluster_doubt") is None


async def test_keep_separate_splits_towers_the_name_rule_put_on_one_page():
    # before 2026-12-11 only the web proof read "apart": towers the name rule joined stayed on one page
    db, store = await run(tower("P1", "Sunrise Phase 1", page_slug="p1"), tower("P2", "Sunrise Phase 2", page_slug="p2"))
    assert (await store.project("P1"))["cluster_id"]
    await splits.decide(store, ["P1", "P2"], "apart")
    assert (await store.project("P1")).get("cluster_id") is None and (await store.project("P2")).get("cluster_id") is None
    assert [e["action"] for e in await log(db)] == ["merged", "split"]


async def test_a_held_merge_comes_first_in_the_owners_to_do_with_its_reason():
    far = KHARADI[0] + 0.03, KHARADI[1]
    db, store = await run(tower("P1", "Sunrise Phase 1", page_slug="p1", units_total=100, **pinned(*KHARADI)),
                          tower("P2", "Sunrise Phase 2", page_slug="p2", units_total=80, **pinned(*far)))
    view = splits.view(await store.all_projects(), {}, [])["split"]
    first = view["items"][0]
    assert (first["state"], first["why"], first["homes"]) == ("held", "pins 3.3 km apart", 180)
    assert [m["regno"] for m in first["members"]] == ["P1", "P2"] and view["held"] == 1
    assert sum(1 for r in view["items"] if {m["regno"] for m in r["members"]} & {"P1", "P2"}) == 1   # one row, not two


async def test_a_merge_moves_the_pages_date_once_so_the_area_list_is_remade():
    db, store = await run(tower("P1", "Sunrise Phase 1"), tower("P2", "Sunrise Phase 2"))
    assert (await store.project("P1"))["shown_changed_at"] == NOW and (await store.project("P2"))["shown_changed_at"] == NOW
    later = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    await clusters.assign_clusters(store, await store.all_projects(), later)   # nothing new: the date stays
    assert (await store.project("P1"))["shown_changed_at"] == NOW


async def test_a_group_joined_before_the_rule_existed_is_dated_by_the_next_run():
    db, store = await run(tower("P1", "Sunrise Phase 1", shown_changed_at=datetime(2026, 12, 1, tzinfo=timezone.utc)),
                          tower("P2", "Sunrise Phase 2"))
    for regno in ("P1", "P2"):   # as a run before this rule left them: joined, logged, with no new date
        await store.projects.update_one({"_id": regno}, {"$set": {"shown_changed_at": datetime(2026, 12, 1, tzinfo=timezone.utc)}})
    later = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    await clusters.assign_clusters(store, await store.all_projects(), later)
    assert (await store.project("P1"))["shown_changed_at"] == later


async def test_a_group_unchanged_for_more_than_a_day_keeps_its_date():
    old = datetime(2026, 12, 1, tzinfo=timezone.utc)
    db, store = await run(tower("P1", "Sunrise Phase 1"), tower("P2", "Sunrise Phase 2"))
    for regno in ("P1", "P2"):
        await store.projects.update_one({"_id": regno}, {"$set": {"shown_changed_at": old}})
    await clusters.assign_clusters(store, await store.all_projects(), datetime(2026, 12, 13, tzinfo=timezone.utc))
    assert (await store.project("P1"))["shown_changed_at"] == old
