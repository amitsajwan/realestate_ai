"""Tests for areastats.clusters: name matching, no-promoter rule, cross-promoter safety, confirmed groups."""
import pytest

from app.modules.areastats.clusters import (
    assign_clusters,
    base_name,
    cluster_key,
    compute_clusters,
    confirmed_groups,
    squash,
)
from app.modules.areastats.pages import assign_all
from app.modules.newsroom.store import Store

from ..fakes import FakeDb


# ---------------------------------------------------------------------------
# base_name and cluster_key
# ---------------------------------------------------------------------------

def test_base_name_strips_tower_label_and_number():
    assert base_name("Lodha Camelot Tower 1") == "lodha camelot"
    assert base_name("Lodha Camelot Tower 2") == "lodha camelot"
    assert base_name("Kharadi New Project - Tower 1") == "kharadi new project"
    assert base_name("Kharadi New Project - Tower 8") == "kharadi new project"


def test_base_name_strips_wing_label():
    assert base_name("Venkatesh Vanaya Phase 1 Wing A") == "venkatesh vanaya"
    assert base_name("Venkatesh Vanaya Wing B") == "venkatesh vanaya"


def test_base_name_strips_phase_label_with_number_or_roman():
    assert base_name("Majestique Marbella Phase I") == "majestique marbella"
    assert base_name("Majestique Marbella Phase IV") == "majestique marbella"
    assert base_name("Joyville Hinjawadi Phase 3") == "joyville hinjawadi"
    assert base_name("Majestique Towers East phase 1") == "majestique towers east"


def test_base_name_strips_a_letter_and_number_tower_id():
    # Sonigara The Unicorn, Ravet: three registrations that never met (docs/plan/rival-housiey-ravet.md L3)
    assert base_name("The Unicorn Building C Wing C1 & C2") == "the unicorn"
    assert base_name("The Unicorn Building A Wing A1 & A2") == "the unicorn"
    assert base_name("Skyline Tower T-3") == "skyline"
    assert base_name("Kohinoor B2B") == "kohinoor b2b"   # a letter-number word with no label stays part of the name


def test_base_name_strips_a_number_glued_to_its_label():
    # VTP Beaumonde Nation R2: towers 4 and 5, one promoter and pincode, stayed on two pages (2026-11-23)
    assert squash(base_name("VTP Beaumonde-Nation R2 Tower4")) == squash(base_name("Vtp Beaumonde- Nation R2 Tower5")) == "vtpbeaumondenationr2"
    assert base_name("VTP Aethereus phase2") == base_name("VTP Aethereus Phase 1") == "vtp aethereus"
    assert base_name("MANTRA CITY 360 PHASE01") == "mantra city 360"
    # only a number is read glued: a letter would make "Wings" wing "s"
    assert base_name("Grand Wings") == "grand wings"
    assert base_name("Sky Towers") == "sky towers"


def test_base_name_strips_trailing_roman_numeral():
    assert base_name("Majestique Marbella II") == "majestique marbella"
    assert base_name("Majestique Marbella I") == "majestique marbella"


def test_base_name_preserves_mid_name_towers_word():
    """'Towers' in the middle of a project name must not be stripped."""
    assert base_name("Majestique Towers East Phase 1") == "majestique towers east"


def test_base_name_strips_building_label():
    assert base_name("Manhattan H Building") == "manhattan"
    assert base_name("Manhattan Building C") == "manhattan"


def test_base_name_same_after_strip_gives_cluster():
    assert base_name("Lodha Camelot Tower 1") == base_name("Lodha Camelot Tower 2")
    assert base_name("Venkatesh Vanaya Phase 1") == base_name("Venkatesh Vanaya Phase 8")


def test_cluster_key_requires_promoter():
    doc_with = {"name": "Prasun Elara Tower 1", "promoter": "Prasun Developers", "pincode": "411062"}
    doc_without = {"name": "Gulmohar Villas Phase 1", "promoter": None, "pincode": "411062"}
    assert cluster_key(doc_with) is not None
    assert cluster_key(doc_without) is None


def test_cluster_key_same_for_same_project_different_towers():
    doc1 = {"name": "Prasun Elara Tower 1", "promoter": "Prasun Developers Pvt Ltd", "pincode": "411062"}
    doc2 = {"name": "Prasun Elara Tower 2", "promoter": "Prasun Developers Pvt Ltd", "pincode": "411062"}
    assert cluster_key(doc1) == cluster_key(doc2)


def test_cluster_key_differs_by_promoter():
    d1 = {"name": "Sunrise Tower 1", "promoter": "Alpha Builders", "pincode": "411062"}
    d2 = {"name": "Sunrise Tower 1", "promoter": "Beta Builders", "pincode": "411062"}
    assert cluster_key(d1) != cluster_key(d2)


def test_cluster_key_differs_by_pincode():
    d1 = {"name": "Sunrise Tower 1", "promoter": "Alpha Builders", "pincode": "411062"}
    d2 = {"name": "Sunrise Tower 1", "promoter": "Alpha Builders", "pincode": "411001"}
    assert cluster_key(d1) != cluster_key(d2)


# ---------------------------------------------------------------------------
# compute_clusters
# ---------------------------------------------------------------------------

def _doc(regno, name, promoter, pincode):
    return {"_id": regno, "regno": regno, "name": name, "promoter": promoter, "pincode": pincode}


def test_compute_clusters_groups_same_project():
    docs = [
        _doc("T1", "Lodha Camelot Tower 1", "Lodha Builders Pvt Ltd", "411014"),
        _doc("T2", "Lodha Camelot Tower 2", "Lodha Builders Pvt Ltd", "411014"),
        _doc("T3", "Lodha Camelot Tower 3", "Lodha Builders Pvt Ltd", "411014"),
        _doc("U1", "Unrelated Project", "Other Developer", "411014"),
    ]
    clusters = compute_clusters(docs, {})
    # T1/T2/T3 must be in one cluster
    found = [c for c in clusters.values() if "T1" in c and "T2" in c and "T3" in c]
    assert len(found) == 1 and "U1" not in found[0]


def test_compute_clusters_no_merge_without_promoter():
    docs = [
        _doc("G1", "Gulmohar Villas Phase 1", None, "411014"),
        _doc("G2", "Gulmohar Villas Phase 2", None, "411014"),
        _doc("G3", "Gulmohar Villas Phase 3", None, "411014"),
    ]
    clusters = compute_clusters(docs, {})
    # No promoter → no cluster
    for members in clusters.values():
        assert not any(r in members for r in ["G1", "G2", "G3"]), \
            "Records without a promoter must never be merged"


def test_compute_clusters_no_cross_promoter_merge():
    """The cluster key includes the promoter, so two docs with different promoters can never
    share a key — cross-promoter merges are structurally impossible.  B1 has a different
    promoter from A1+A2 so it goes to a different key and is never merged with them."""
    docs = [
        _doc("A1", "Palm Spring Tower 1", "Alpha Developers Pvt Ltd", "411045"),
        _doc("A2", "Palm Spring Tower 2", "Alpha Developers Pvt Ltd", "411045"),
        _doc("B1", "Palm Spring Tower 1", "Beta Realtors Pvt Ltd", "411045"),
    ]
    clusters = compute_clusters(docs, {})
    # A1+A2 share promoter + base_name + pincode → one cluster
    a_cluster = [c for c in clusters.values() if "A1" in c and "A2" in c]
    assert len(a_cluster) == 1
    assert "B1" not in a_cluster[0], "B1 (different promoter) must not be in the A cluster"
    # B1 is alone → no cluster for it (need 2+ members)
    b_clusters = [c for c in clusters.values() if "B1" in c]
    assert len(b_clusters) == 0, "B1 alone with its key must not form a cluster"


def test_compute_clusters_confirmed_group_wins():
    docs = [
        _doc("C1", "Lodha Project Tower 1", "Lodha Builders Pvt Ltd", "411014"),
        _doc("C2", "Lodha Project Tower 2", "Lodha Builders Pvt Ltd", "411014"),
        _doc("C3", "Lodha Project Tower 3", "Lodha Builders Pvt Ltd", "411014"),
    ]
    confirmed = {"group:CAMELOT": ["C1", "C2", "C3"]}
    clusters = compute_clusters(docs, confirmed)
    assert "group:CAMELOT" in clusters
    assert set(clusters["group:CAMELOT"]) == {"C1", "C2", "C3"}


def test_compute_clusters_confirmed_excludes_from_name_rule():
    """A member in a confirmed group must not also appear in a name-based cluster."""
    docs = [
        _doc("C1", "Lodha Project Tower 1", "Lodha Builders Pvt Ltd", "411014"),
        _doc("C2", "Lodha Project Tower 2", "Lodha Builders Pvt Ltd", "411014"),
    ]
    confirmed = {"group:CAMELOT": ["C1", "C2"]}
    clusters = compute_clusters(docs, confirmed)
    # Only the confirmed cluster, not a duplicate name-based one
    assert len(clusters) == 1
    assert "group:CAMELOT" in clusters


# ---------------------------------------------------------------------------
# assign_clusters (integration with FakeDb)
# ---------------------------------------------------------------------------

async def _seeded_db(*triples):
    """triples: (regno, name, locality, promoter, pincode)"""
    db = FakeDb()
    store = Store(db)
    for regno, name, locality, promoter, pincode in triples:
        await store.projects.insert_one({
            "_id": regno, "regno": regno, "name": name,
            "locality": locality, "promoter": promoter, "pincode": pincode,
        })
    return db, store


async def test_assign_clusters_sets_fields():
    db, store = await _seeded_db(
        ("P1", "Sunrise Phase 1", "wagholi", "Sunrise Developers Pvt Ltd", "412207"),
        ("P2", "Sunrise Phase 2", "wagholi", "Sunrise Developers Pvt Ltd", "412207"),
        ("P3", "Standalone Project", "wagholi", "Other Builder", "412207"),
    )
    docs = await store.all_projects()
    n = await assign_clusters(store, docs)
    assert n > 0
    p1 = await store.project("P1")
    p2 = await store.project("P2")
    # Both share the same cluster_id
    assert p1["cluster_id"] is not None
    assert p1["cluster_id"] == p2["cluster_id"]
    # Exactly one of them is the primary (the other has cluster_primary set)
    primaries = [p1.get("cluster_primary"), p2.get("cluster_primary")]
    assert primaries.count(None) == 1, "Exactly one member is the primary (cluster_primary is None on it)"
    # Standalone project has no cluster
    p3 = await store.project("P3")
    assert p3.get("cluster_id") is None


async def test_assign_clusters_no_promoter_no_cluster():
    db, store = await _seeded_db(
        ("G1", "Gulmohar Villas Phase 1", "wagholi", None, "412207"),
        ("G2", "Gulmohar Villas Phase 2", "wagholi", None, "412207"),
    )
    docs = await store.all_projects()
    await assign_clusters(store, docs)
    for regno in ("G1", "G2"):
        doc = await store.project(regno)
        assert doc.get("cluster_id") is None, f"{regno} without a promoter must not be clustered"


async def test_assign_all_also_runs_clusters():
    """assign_all now also calls assign_clusters; cluster fields must be set after it."""
    db, store = await _seeded_db(
        ("R1", "Rohan Abhilasha Phase 1", "wagholi", "Rohan Builders Pvt Ltd", "412207"),
        ("R2", "Rohan Abhilasha Phase 2", "wagholi", "Rohan Builders Pvt Ltd", "412207"),
    )
    await assign_all(store)
    r1 = await store.project("R1")
    r2 = await store.project("R2")
    assert r1.get("cluster_id") is not None and r1["cluster_id"] == r2.get("cluster_id")


# ---------------------------------------------------------------------------
# split_candidates: one project the name rule leaves on separate pages (docs/plan/rival-housiey-ravet.md)
# ---------------------------------------------------------------------------

from app.modules.areastats.clusters import split_candidates  # noqa: E402


def _reg(regno, name, promoter="", pincode="412101", **kw):
    return {"_id": regno, "regno": regno, "name": name, "promoter": promoter, "pincode": pincode, "page_slug": regno.lower(), **kw}


def test_towers_without_a_promoter_are_proposed_as_one_project():
    docs = [_reg("P52100052724", "The Unicorn Building C Wing C1 & C2", units_total=260),
            _reg("PR1262022600338", "The Unicorn Building A Wing A1 & A2", units_total=14),
            _reg("PM1260002601012", "The Unicorn Building D", units_total=64)]
    [row] = split_candidates(docs)
    assert row["name"] == "The Unicorn" and row["why"] == "no promoter" and row["homes"] == 338
    assert [m["regno"] for m in row["members"]] == ["P52100052724", "PM1260002601012", "PR1262022600338"]


def test_a_tower_label_the_name_rule_does_not_read_is_proposed_even_with_one_promoter():
    docs = [_reg("A1", "Sky Garden Wing C1 & C2", "Sky Builders LLP"), _reg("A2", "Sky Garden Wing D", "SKY BUILDERS")]
    assert [r["why"] for r in split_candidates(docs)] == ["tower label"]


def test_two_promoters_a_short_name_another_pincode_or_a_hand_split_are_never_proposed():
    assert split_candidates([_reg("B1", "Green Park Tower 1", "Alpha Homes"), _reg("B2", "Green Park Tower 2", "Beta Realty")]) == []
    assert split_candidates([_reg("C1", "Sai Wing A"), _reg("C2", "Sai Wing B")]) == []
    assert split_candidates([_reg("D1", "Blue Ridge Tower 1"), _reg("D2", "Blue Ridge Tower 2", pincode="411057")]) == []
    assert split_candidates([_reg("E1", "Palm Grove Tower 1"), _reg("E2", "Palm Grove Tower 2", cluster_skip=True)]) == []


def test_registrations_already_on_one_page_are_left_out_and_our_areas_come_first():
    merged = [_reg("F1", "Lake View Tower 1", cluster_id="k"), _reg("F2", "Lake View Tower 2", cluster_id="k")]
    assert split_candidates(merged) == []
    far = [_reg("G1", "Hill Crest Tower 1", units_total=900), _reg("G2", "Hill Crest Tower 2")]
    near = [_reg("H1", "River Bend Tower 1", pincode="412207", locality="wagholi", units_total=10), _reg("H2", "River Bend Tower 2", pincode="412207")]
    assert [r["name"] for r in split_candidates(far + near)] == ["River Bend", "Hill Crest"]


# ---------------------------------------------------------------------------
# same_project: one stable name, one promoter, one place = one project (docs/plan/one-project-one-page.md 1a)
# ---------------------------------------------------------------------------

def _at(regno, name, promoter, pincode, place, **extra):
    return {**_doc(regno, name, promoter, pincode), "locality": place, **extra}


def test_a_confirmed_group_takes_in_a_tower_registered_later_under_the_same_name():
    # Lodha Camelot's confirmed list had towers 1-4 and 11; tower 5, filed later in another pincode, kept its own page and price
    docs = [_at("T1", "Kharadi New Project - Tower 1", "Lodha Developers Limited", "412207", "upper_kharadi"),
            _at("T2", "Kharadi New Project -Tower 2", "Lodha Developers Limited", "412207", "upper_kharadi"),
            _at("T5", "KHARADI NEW PROJECT -TOWER 5", "Lodha Developers Limited", "411014", "upper_kharadi")]
    clusters = compute_clusters(docs, {"group:T1": ["T1", "T2"]})
    assert clusters["group:T1"] == ["T1", "T2", "T5"]
    assert not [cid for cid in clusters if cid != "group:T1" and "T5" in clusters[cid]]


def test_two_single_pages_sold_under_one_name_by_one_promoter_in_one_place_become_one():
    docs = [_at("A1", "ADITYA VIVAAZ", "ADITYA PROMOTERS", "411044", "ravet"),
            _at("A3", "Aditya Vivaaz Project Three", "ADITYA PROMOTERS", "411033", "ravet", market_name="Aditya Vivaaz")]
    assert compute_clusters(docs, {}) == {"same:A1": ["A1", "A3"]}


def test_the_same_name_is_not_one_project_across_promoters_or_places_or_after_the_owner_split_it():
    docs = [_at("P1", "Aria", "OM ASSOCIATES", "410506", "talegaon"),
            _at("P2", "Aria", "Another Builder LLP", "410506", "talegaon"),        # another promoter
            _at("P3", "Aria", "OM ASSOCIATES", "411045", "baner"),                 # another place
            _at("P4", "Aria", "OM ASSOCIATES", "410506", "talegaon", cluster_skip=True)]
    clusters = compute_clusters(docs, {})
    assert [ms for ms in clusters.values() if "P1" in ms] in ([], [["P1", "P4"]]) and all("P4" not in ms for ms in clusters.values())
    assert all(not ({"P1", "P2"} <= set(ms) or {"P1", "P3"} <= set(ms)) for ms in clusters.values())


def test_two_confirmed_groups_are_never_joined_by_a_name():
    docs = [_at("X1", "Green Hive Wing A1", "Ram India Shelters", "412308", "phursungi"),
            _at("X2", "Green Hive Wing A2", "Ram India Shelters", "412308", "phursungi")]
    clusters = compute_clusters(docs, {"group:X1": ["X1"], "group:owner:X2": ["X2"]})
    assert clusters["group:X1"] == ["X1"] and clusters["group:owner:X2"] == ["X2"]


def test_the_search_name_never_decides_which_project_a_registration_is():
    # the rank loop changes search names as it tunes titles; a page's project must not move with them
    docs = [_at("S1", "Sky One", "Sky Builders", "411057", "hinjawadi", search_name="Sky Towers Hinjawadi"),
            _at("S2", "Sky Two", "Sky Builders", "411057", "hinjawadi", search_name="Sky Towers Hinjawadi")]
    assert compute_clusters(docs, {}) == {}


# ---------------------------------------------------------------------------
# One promoter spelled with and without spaces (Goel Ganga Asmi, Wakad, 2026-12-18)
# ---------------------------------------------------------------------------

def _asmi():
    first = {**_doc("P52100027644", "GANGA ASMI", "SHANTI MOHAN DEVELOPERS LLP", "411057"), "locality": "wakad"}
    second = {**_doc("P52100034068", "GANGA ASMI WING 2", "SHANTIMOHANDEVELOPERS LLP", "411057"), "locality": "wakad",
              "market_name": "Goel Ganga Asmi"}
    return first, second


def test_one_promoter_spelled_with_and_without_spaces_is_one_project():
    first, second = _asmi()
    clusters = compute_clusters([first, second], {})
    assert sorted(m for ms in clusters.values() for m in ms) == ["P52100027644", "P52100034068"]
    assert len(clusters) == 1


def test_a_merged_spelling_keeps_the_id_its_group_already_had():
    # the registration filed with the spaced name was already a group of two; the third joins it under the same id
    first, second = _asmi()
    third = {**_doc("P52100099999", "GANGA ASMI WING 3", "SHANTI MOHAN DEVELOPERS LLP", "411057"), "locality": "wakad"}
    alone = compute_clusters([first, third], {})
    together = compute_clusters([first, second, third], {})
    assert list(together) == list(alone)
    assert sorted(next(iter(together.values()))) == ["P52100027644", "P52100034068", "P52100099999"]


def test_two_different_promoters_are_still_never_merged():
    d1 = _doc("P1", "Sunrise Tower 1", "Alpha Builders", "411062")
    d2 = _doc("P2", "Sunrise Tower 2", "Alpha Builders Infra", "411062")
    assert compute_clusters([d1, d2], {}) == {}


def test_split_candidates_offer_a_project_whose_promoter_is_spelled_two_ways():
    from app.modules.areastats.samegroup import split_candidates
    first, second = _asmi()
    first["name"], second["name"] = "Ganga Asmi Residency", "Ganga Asmi Residency Wing 2"
    assert [c["name"] for c in split_candidates([first, second])]


def test_base_name_strips_part_ph_bldg_and_a_dashed_tower_number():
    # a card each in the area lists until read (Kharadi, Baner, Wagholi; 2026-12-18)
    assert base_name("Pristine Allure Part 1") == base_name("Pristine Allure PART2") == "pristine allure"
    assert base_name("Leela by Empyrean Landmarks Ph2") == base_name("Leela by Empyrean Landmarks - Phase I")
    assert base_name("MARVEL CERISE Bldg-A") == base_name("Marvel Cerise BLDG B, C, D") == "marvel cerise"
    assert base_name("Raheja Vistas - T4") == base_name("Raheja Vistas - T6 & T7") == "raheja vistas"
    # words that only start like a label stay, and so does a bare number that is part of a name
    assert base_name("Bharat Partners Plaza") == "bharat partners plaza"
    assert base_name("Alpha Ph Residency") == "alpha ph residency"
    assert base_name("Westfield 23") == "westfield 23"


# ---------------------------------------------------------------------------
# same_spot: one name, one pin, one builder (owner, 2026-12-18: "we need this thing to be automated")
# ---------------------------------------------------------------------------

def _pinned(regno, name, promoter, lat, lon, pincode="411057", **more):
    return {**_doc(regno, name, promoter, pincode), "geo": {"located_from": "google", "lat": lat, "lon": lon},
            "enrichment": {"steps": {"places": {"ok": True}}}, **more}


def _members(clusters):
    return sorted(sorted(ms) for ms in clusters.values())


def test_wings_with_no_promoter_on_record_join_when_their_pins_meet():
    a = _pinned("P1", "Kuber Antonia A Wing", None, 18.59800, 73.76000)
    c = _pinned("P2", "Kuber Antonia C Wing", None, 18.59820, 73.76010)   # ~25 m
    assert _members(compute_clusters([a, c], {})) == [["P1", "P2"]]


def test_one_brands_two_companies_join_at_one_pin():
    g = _pinned("P1", "Ganga Altus Building G", "Goel Ganga Heights Private Limited", 18.55100, 73.94000, "411014")
    f = _pinned("P2", "Ganga Altus Wing F", "Goel Ganga India Pvt Ltd", 18.55110, 73.94005, "411014")
    clusters = compute_clusters([g, f], {})
    assert _members(clusters) == [["P1", "P2"]]
    assert next(iter(clusters)).startswith("spot:")


def test_a_brand_word_in_front_of_the_name_still_reads_as_one_project():
    a = _pinned("P1", "JOY ON THE TREETOPS", "Gera Developments Private Limited", 18.59000, 73.70000, "411057")
    b = _pinned("P2", "Gera Joy On The Tree Tops", "Gera Developments Pvt Ltd", 18.59005, 73.70002, "411057")
    assert _members(compute_clusters([a, b], {})) == [["P1", "P2"]]


def test_pins_apart_or_missing_join_nothing():
    a = _pinned("P1", "Kuber Antonia A Wing", None, 18.59800, 73.76000)
    far = _pinned("P2", "Kuber Antonia C Wing", None, 18.60300, 73.76000)   # ~550 m
    unpinned = _doc("P3", "Kuber Antonia B Wing", None, "411057")
    assert compute_clusters([a, far, unpinned], {}) == {}


def test_two_builders_at_one_pin_are_never_joined_even_through_a_record_with_no_promoter():
    x = _pinned("P1", "Sai Residency Wing A", "Alpha Builders", 18.59800, 73.76000)
    y = _pinned("P2", "Sai Residency Wing B", "Beta Constructions", 18.59801, 73.76001)
    z = _pinned("P3", "Sai Residency Wing C", None, 18.59802, 73.76002)
    assert compute_clusters([x, y], {}) == {}
    assert all(not ({"P1", "P2"} <= set(ms)) for ms in compute_clusters([x, y, z], {}).values())


def test_a_registration_split_by_hand_stays_alone_at_its_pin():
    a = _pinned("P1", "Kuber Antonia A Wing", None, 18.59800, 73.76000)
    c = _pinned("P2", "Kuber Antonia C Wing", None, 18.59801, 73.76001, cluster_skip=True)
    assert compute_clusters([a, c], {}) == {}


def test_one_builder_reads_spacing_and_brands():
    from app.modules.areastats.brands import one_builder
    assert one_builder([{"promoter": "SHANTI MOHAN DEVELOPERS LLP"}, {"promoter": "SHANTIMOHANDEVELOPERS LLP"}])
    assert one_builder([{"promoter": "Goel Ganga India Pvt Ltd"}, {"promoter": "Goel Ganga Heights Private Limited"}])
    assert one_builder([{"promoter": "Alpha Builders"}, {"promoter": None}])
    assert not one_builder([{"promoter": "Alpha Builders"}, {"promoter": "Beta Constructions"}])
    assert not one_builder([{"promoter": "Goel Ganga India Pvt Ltd"}, {"promoter": "Beta Constructions"}])


# --- close names (2027-01-02): one project under two spellings is put to the owner, never merged by the rule -----------------

VISHAL = "VISHAL CHUGERA PROPERTIES PRIVATE LIMITED"


def _near(*rows):
    return {r: {"_id": r, "regno": r, "name": name, "promoter": promoter, "locality": "wagholi", **extra}
            for r, name, promoter, extra in rows}


def test_a_dropped_letter_and_india_in_the_builders_name_are_asked_about():
    from app.modules.areastats.clusters import near_asks
    by_id = _near(("P1", "NIVAAN MEADOWS", VISHAL, {}), ("P2", "Nivaan Medows", VISHAL, {}),
                  ("P3", "Vishal Nivaan Meadows", "VISHAL CHUGERA PROPERTIES INDIA PRIVATE LIMITED", {}))
    asks = near_asks({}, by_id, set())
    assert list(asks) == ["near:P1"]
    assert asks["near:P1"]["with"] == ["P1", "P2", "P3"] and asks["near:P1"]["held"]


def test_phases_by_numeral_other_builders_other_areas_and_apart_are_not_asked_about():
    from app.modules.areastats.clusters import near_asks
    by_id = _near(("P1", "Royal Avenue II Heights", VISHAL, {}), ("P2", "Royal Avenue III Heights", VISHAL, {}),
                  ("P3", "Green Meadows", VISHAL, {}), ("P4", "Green Medows", "Other Builders LLP", {}),
                  ("P5", "Sunrise Residency", VISHAL, {}), ("P6", "Sunrise Residence", VISHAL, {"locality": "baner"}),
                  ("P7", "Silver Gardens", VISHAL, {"split_apart": "P7"}), ("P8", "Silver Garden", VISHAL, {"split_apart": "P7"}),
                  ("P9", "Silver Oak", VISHAL, {}), ("P10", "Silver Elm", VISHAL, {}))
    assert near_asks({}, by_id, set()) == {}


def test_registrations_already_on_one_page_are_not_asked_about():
    from app.modules.areastats.clusters import near_asks
    by_id = _near(("P1", "Nivaan Meadows", VISHAL, {}), ("P2", "Nivaan Medows", VISHAL, {}))
    assert near_asks({"name:x": ["P1", "P2"]}, by_id, set()) == {}
    assert near_asks({}, by_id, {"P2"}) == {}


async def test_a_close_name_waits_for_the_owner_and_no_page_moves():
    db, store = await _seeded_db(
        ("P1", "Nivaan Meadows", "wagholi", VISHAL, "412207"),
        ("P2", "Nivaan Medows", "wagholi", VISHAL, "412207"),
    )
    await assign_clusters(store, await store.all_projects())
    for regno in ("P1", "P2"):
        doc = await store.project(regno)
        assert doc.get("cluster_id") is None and doc["cluster_doubt"]["held"] and doc["cluster_doubt"]["rule"] == "close name"

