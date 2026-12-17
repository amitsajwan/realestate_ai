"""A project page's address comes from the name it is sold under, moved a few a day with the old one kept
(docs/plan/one-project-one-page.md 1c)."""
from datetime import datetime, timedelta, timezone

from app.core import paths
from app.modules.areastats import pages, spotlight

from .test_pages import FULL as _FULL, seeded

FULL = {**_FULL, "promoter": "Sky Developers LLP"}   # no brand: the address is the selling name as it is

NOW = datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc)


def test_the_address_name_is_the_selling_name_never_the_search_name_or_a_place_only_name():
    base = {"name": "KHARADI NEW PROJECT -TOWER 5", "locality": "upper_kharadi"}
    assert pages.address_name(base) is None   # only the registered name: the address stays as given
    assert pages.address_name({**base, "search_name": "Lodha Camelot Kharadi"}) is None   # the rank loop's, it changes
    assert pages.address_name({**base, "group_name": "Kharadi New Project"}) is None      # place and filler words only
    assert pages.address_name({**base, "market_name": "Lodha Camelot"}) == "Lodha Camelot"
    assert pages.address_name({**base, "market_name": "Lodha Camelot", "marketed_name_override": "Camelot by Lodha"}) == "Camelot by Lodha"
    assert pages.address_slug({**base, "market_name": "Lodha Camelot"}) == "lodha-camelot-upper-kharadi"
    assert pages.address_slug({**base, "page_slug": "x"}) == pages.base_slug(base)
    # what sites add to the selling name comes off: a tower, a trailing place, the word "Project"
    assert pages.address_name({**base, "market_name": "Majestique 27 Grand Residences Tower 1 in Balewadi"}) == "Majestique 27 Grand Residences"
    assert pages.address_name({**base, "group_name": "Geras Planet of Joy Project"}) == "Geras Planet of Joy"
    assert pages.address_name({**base, "market_name": "Life in Green"}) == "Life in Green"   # short names keep their words
    assert pages.address_name({**base, "market_name": "Ganga Amber PH"}) == "Ganga Amber"
    assert pages.address_name({**base, "market_name": "Samrajya Heights Wing GH"}) == "Samrajya Heights"
    # one word names nothing a buyer types, unless the owner chose it
    assert pages.address_name({**base, "market_name": "Bramha"}) is None
    assert pages.address_name({**base, "market_name": "Top Towers"}) == "Top Towers"   # stripping "Towers" would leave one word
    assert pages.address_name({**base, "marketed_name_override": "Sukoon"}) == "Sukoon"
    # the builder's brand in front when buyers search it that way and the name lacks it
    assert pages.address_name({**base, "market_name": "Abhilasha", "promoter": "Rohan Builders"}) == "Rohan Abhilasha"


async def test_pages_move_to_their_selling_name_a_few_a_day_least_seen_first_keeping_the_old_address():
    db, store = await seeded(
        ("P1", "Aditya Vivaaz Project Three", "upper_kharadi", {**FULL, "page_slug": "aditya-vivaaz-project-three-upper-kharadi",
                                                                 "market_name": "Aditya Vivaaz", "gsc_impressions": 900}),
        ("P2", "Sky One Building A", "upper_kharadi", {**FULL, "page_slug": "sky-one-building-a-upper-kharadi",
                                                        "market_name": "Sky One", "gsc_impressions": 3}),
        ("P3", "Rohan Abhilasha", "upper_kharadi", {**FULL, "page_slug": "rohan-abhilasha-upper-kharadi"}),   # nothing to change
        # no selling name: stays where it is even when its registered name would give another address (Godrej Ivara)
        ("P4", "Godrej Ivara", "upper_kharadi", {**FULL, "page_slug": "godrej-ivara-pune"}))
    out = await pages.rename_addresses(store, NOW, limit=1)
    assert out == {"renamed": 1, "left": 1, "day": "2026-11-28"}
    p2 = await store.project("P2")
    assert (p2["page_slug"], p2["old_slugs"], p2["address_from"]) == ("sky-one-upper-kharadi", ["sky-one-building-a-upper-kharadi"],
                                                                      "sky-one-building-a-upper-kharadi")
    assert (await pages.rename_addresses(store, NOW + timedelta(hours=2), limit=1))["renamed"] == 0   # the day's one is spent
    assert (await store.project("P4"))["page_slug"] == "godrej-ivara-pune"
    assert (await pages.rename_addresses(store, NOW + timedelta(days=1), limit=1))["renamed"] == 1
    assert (await store.project("P1"))["page_slug"] == "aditya-vivaaz-upper-kharadi"
    # the old address still serves the page, under its new address (the site answers 308)
    assert (await pages.project_page(db, "sky-one-building-a-upper-kharadi"))["slug"] == "sky-one-upper-kharadi"
    # a later name that is the same selling name leaves it where it is
    assert (await pages.rename_addresses(store, NOW + timedelta(days=2), limit=5))["renamed"] == 0
    assert (await store.project("P2"))["address_name_used"] == "Sky One"


async def test_an_address_another_page_has_or_had_is_never_taken():
    db, store = await seeded(
        ("P1", "Sky One Building A", "upper_kharadi", {**FULL, "page_slug": "sky-one-building-a-upper-kharadi", "market_name": "Sky One"}),
        ("P2", "Sky One", "upper_kharadi", {**FULL, "page_slug": "old-sky", "old_slugs": ["sky-one-upper-kharadi"]}),
        ("P3", "Tower Two", "upper_kharadi", {**FULL, "page_slug": "tower-two-upper-kharadi", "market_name": "Tower Two",
                                               "cluster_primary": "P1"}))   # a tower serves its primary's page: never moved
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 0
    assert (await store.project("P1"))["page_slug"] == "sky-one-building-a-upper-kharadi"


async def test_nothing_moves_when_the_daily_pace_is_zero():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", {**FULL, "page_slug": "sky-one-building-a-upper-kharadi",
                                                                             "market_name": "Sky One"}))
    assert (await pages.rename_addresses(store, NOW, limit=0))["renamed"] == 0
    assert (await store.project("P1"))["page_slug"] == "sky-one-building-a-upper-kharadi"


async def test_a_banner_pick_saved_under_an_old_address_still_shows_its_project():
    db, store = await seeded(("P1", "Sky One", "upper_kharadi", {**FULL, "page_slug": "sky-one-upper-kharadi",
                                                                  "old_slugs": ["sky-one-building-a-upper-kharadi"]}))
    await db.get_collection(spotlight.COLLECTION).insert_one({"_id": spotlight.DOC_ID, "auto": False,
                                                               "items": [{"slug": "sky-one-building-a-upper-kharadi"}]})
    got = await spotlight.public(db, now=NOW)
    assert [x["slug"] for x in got] == ["sky-one-upper-kharadi"]
    saved = await spotlight.set_config(db, {"items": [{"slug": "sky-one-building-a-upper-kharadi"}]}, "OWNER", NOW)
    assert [x["slug"] for x in saved["items"]] == ["sky-one-upper-kharadi"]


MOVED = {**FULL, "market_name": "Sky One", "address_from": "sky-one-building-a-upper-kharadi", "address_name_used": "Sky One",
         "page_slug": "sky-one-upper-kharadi", "old_slugs": ["sky-one-building-a-upper-kharadi"]}


async def test_a_moved_page_whose_name_is_corrected_moves_again_and_keeps_the_address_it_leaves():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", MOVED))
    await store.set_project("P1", market_name="Sky Vista")
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 1
    p = await store.project("P1")
    assert (p["page_slug"], p["address_name_used"], p["address_from"]) == ("sky-vista-upper-kharadi", "Sky Vista", "sky-one-upper-kharadi")
    assert sorted(p["old_slugs"]) == ["sky-one-building-a-upper-kharadi", "sky-one-upper-kharadi"]


async def test_a_moved_page_with_an_unchanged_name_stays():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", {**MOVED, "page_slug": "sky-one-elsewhere"}))
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 0
    assert (await store.project("P1"))["page_slug"] == "sky-one-elsewhere"


async def test_a_page_moved_before_the_name_was_recorded_is_not_moved_but_remembers_its_name():
    old = {k: v for k, v in MOVED.items() if k != "address_name_used"}
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", {**old, "page_slug": "sky-one-elsewhere"}))
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 0
    p = await store.project("P1")
    assert (p["page_slug"], p["address_name_used"]) == ("sky-one-elsewhere", "Sky One")
    await store.set_project("P1", market_name="Sky Vista")   # a name changed after that is a correction, once it holds
    assert (await pages.rename_addresses(store, NOW + timedelta(days=1), limit=5))["renamed"] == 0
    assert (await pages.rename_addresses(store, NOW + timedelta(days=1 + pages.NAME_HOLD_DAYS), limit=5))["renamed"] == 1


async def test_reverting_a_name_returns_the_page_to_its_own_old_address_and_the_one_it_leaves_becomes_old():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi",
                              {**MOVED, "page_slug": "sky-vista-upper-kharadi", "address_name_used": "Sky Vista",
                               "old_slugs": ["sky-one-upper-kharadi", "sky-one-building-a-upper-kharadi"]}))
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 1
    p = await store.project("P1")
    assert p["page_slug"] == "sky-one-upper-kharadi" and p["address_name_used"] == "Sky One"
    assert sorted(p["old_slugs"]) == ["sky-one-building-a-upper-kharadi", "sky-vista-upper-kharadi"]


async def test_another_pages_old_address_is_still_refused_when_a_name_is_corrected():
    db, store = await seeded(
        ("P1", "Sky One Building A", "upper_kharadi", {**MOVED, "page_slug": "sky-vista-upper-kharadi", "address_name_used": "Sky Vista",
                                                       "old_slugs": ["sky-one-building-a-upper-kharadi"]}),
        ("P2", "Other", "upper_kharadi", {**FULL, "page_slug": "other-upper-kharadi", "old_slugs": ["sky-one-upper-kharadi"]}))
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 0
    assert (await store.project("P1"))["page_slug"] == "sky-vista-upper-kharadi"


async def test_a_web_name_moves_the_address_only_after_it_has_held_a_week():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", MOVED))
    assert (await pages.rename_addresses(store, NOW, limit=5))["renamed"] == 0   # first look: remembered as held
    await store.set_project("P1", market_name="Sky Vista")
    assert (await pages.rename_addresses(store, NOW + timedelta(days=1), limit=5))["renamed"] == 0
    assert (await store.project("P1"))["address_name_seen"]["name"] == "Sky Vista"
    assert (await pages.rename_addresses(store, NOW + timedelta(days=8), limit=5))["renamed"] == 1
    assert (await store.project("P1"))["page_slug"] == "sky-vista-upper-kharadi"


async def test_a_web_name_that_flips_back_within_the_week_never_moves_the_page():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", MOVED))
    await pages.rename_addresses(store, NOW, limit=5)
    await store.set_project("P1", market_name="Sky Vista")
    await pages.rename_addresses(store, NOW + timedelta(days=1), limit=5)
    await store.set_project("P1", market_name="Sky One")   # back again: its hold starts over
    assert (await pages.rename_addresses(store, NOW + timedelta(days=3), limit=5))["renamed"] == 0
    await store.set_project("P1", market_name="Sky Vista")
    assert (await pages.rename_addresses(store, NOW + timedelta(days=9), limit=5))["renamed"] == 0   # Sky Vista only since day 9
    p = await store.project("P1")
    assert p["page_slug"] == MOVED["page_slug"] and p["address_name_seen"]["since"] is not None


async def test_the_owners_name_moves_the_address_at_the_next_pass_without_a_hold():
    db, store = await seeded(("P1", "Sky One Building A", "upper_kharadi", MOVED))
    await pages.rename_addresses(store, NOW, limit=5)
    await store.set_project("P1", marketed_name_override="Sky Vista")
    assert (await pages.rename_addresses(store, NOW + timedelta(hours=1), limit=5))["renamed"] == 1
    assert (await store.project("P1"))["page_slug"] == "sky-vista-upper-kharadi"


TOWERS = [
    {"_id": "P1", "regno": "P1", "page_slug": "camelot-kharadi", "old_slugs": ["camelot-1-kharadi"], "locality": "kharadi",
     "cluster_id": "C1", **FULL},
    {"_id": "P2", "regno": "P2", "page_slug": "camelot-tower-b-kharadi", "old_slugs": ["camelot-b-kharadi"], "locality": "kharadi",
     "cluster_id": "C1", "cluster_primary": "P1", **FULL},
    {"_id": "P3", "regno": "P3", "page_slug": "solo-wagholi", "locality": "wagholi", **FULL},
]


def test_a_towers_slug_maps_straight_to_its_primarys_address():
    got = pages.addresses(TOWERS)
    assert got["camelot-tower-b-kharadi"] == "/pune/kharadi/camelot-kharadi"   # not its own page, which answers 308 again
    assert got["camelot-b-kharadi"] == "/pune/kharadi/camelot-kharadi"
    assert got["camelot-kharadi"] == got["camelot-1-kharadi"] == "/pune/kharadi/camelot-kharadi"
    assert got["solo-wagholi"] == "/pune/wagholi/solo-wagholi"


def test_every_address_is_a_fixed_point():
    got = pages.addresses(TOWERS)
    for key, path in got.items():
        assert got[paths.project_slug(path)] == path, key   # one hop: the final page's own slug sends nowhere else


def test_the_marketed_projects_link_names_its_page_at_its_final_address_not_the_catalog_address():
    ix = pages.load_index(TOWERS)
    group = {"name": "Camelot", "tower": "Tower B", "towers": 2, "path": "/projects/camelot", "regnos": ["P2", "P1"]}
    assert pages._group_at_final_address(group, TOWERS, ix)["path"] == "/pune/kharadi/camelot-kharadi"   # P2's project page
    own = {**group, "path": "/agent/house-deal/projects/camelot"}   # an agent's own page is not ours to move
    assert pages._group_at_final_address(own, TOWERS, ix) == own
    assert pages._group_at_final_address(None, TOWERS, ix) is None
