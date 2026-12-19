"""How it compares: a project placed among the other projects in its area by one fixed rule (areastats.stars), on the measures
pages works out (open space a home, homes an acre, date kept, selling pace, the builder's record)."""
from datetime import date

from app.core import definitions
from app.modules.areastats import pages, stars

TODAY = date(2026, 12, 16)
PEERS = 8


def proj(i, total=100, booked=50, registered="2024-06-01", first="2029-01-01", now="2029-01-01", promoter=None, **kw):
    return {"_id": f"P{i}", "regno": f"P{i}", "name": f"Project {i}", "pune_place": "wagholi", "pune_place_name": "Wagholi",
            "units_total": total, "units_booked": booked, "registered_on": registered, "completion_at_registration": first,
            "completion_now": now, "promoter": promoter or f"Builder{i} Developers LLP", "page_slug": f"project-{i}", **kw}


def sheet(land=10000.0, open_space=1000.0, homes=100):
    return {"land_sqm": land, "open_space_sqm": open_space, "sanctioned_sqm": 30000.0, "layout_sqm": None, "authority": "PMRDA",
            "roads": [], "buildings": {"towers": 2, "homes": homes, "floors_max": 20}, "captured_at": "2026-12-16"}


def compare(doc, docs, sheets=None):
    ix = pages.load_index(docs)
    return pages.compare_stars(doc, pages.project_scope(doc, docs, ix), docs, ix, sheets or {}, TODAY)


def rows(block):
    return {r["key"]: r for r in block["rows"]}


def test_the_top_fifth_gets_five_stars_and_the_bottom_fifth_one():
    peers = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
    assert stars.stars_for(10.0, peers, True) == 5
    assert stars.stars_for(0.5, peers, True) == 1
    assert stars.stars_for(5.5, peers, True) == 3


def test_projects_tied_on_a_figure_share_the_better_place():
    assert stars.stars_for(0, [0] * 8 + [6, 9], higher_better=False) == 5
    r = stars.row("date_kept", 0, [0] * 8 + [6, 9], "Not moved since registration")
    assert (r["stars"], r["same_as"], r["better_than"], r["peers"]) == (5, 8, 2, 10)


def test_fewer_than_eight_peers_give_the_figure_and_no_stars_never_zero():
    r = stars.row("open_space", 1.9, [2.0] * (definitions.COMPARE_MIN - 1), "1.9 m² (21 sq ft) a home")
    assert r["stars"] is None and r["reason"] == "few_projects" and r["value_text"] == "1.9 m² (21 sq ft) a home"
    assert all(stars.stars_for(x, [5.0] * 8, True) >= 1 for x in (0.0, 4.9))


def test_fewer_homes_an_acre_is_the_better_place():
    assert stars.stars_for(100, [200] * 8, higher_better=False) == 5
    assert stars.stars_for(300, [200] * 8, higher_better=False) == 1


def test_selling_pace_weights_each_registration_by_its_homes_and_age():
    small_old = proj(1, total=100, booked=50, registered="2024-12-16")       # two years
    big_new = proj(2, total=1000, booked=100, registered="2026-09-16")       # three months, counted as PACE_MIN_MONTHS
    p = pages.pace([small_old, big_new], TODAY)
    assert round(p["per_year"], 3) == round(150 / (100 * 2 + 1000 * definitions.PACE_MIN_MONTHS / 12), 3)
    assert (p["booked"], p["of"], p["months"]) == (150, 1100, 24)


def test_a_project_registered_under_a_year_ago_gets_no_date_kept_stars():
    docs = [proj(0, registered="2026-06-01")] + [proj(i) for i in range(1, PEERS + 2)]
    r = rows(compare(docs[0], docs))["date_kept"]
    assert r["stars"] is None and r["reason"] == "too_new" and r["value_text"] == "Not moved since registration"


def test_a_project_among_nine_others_is_placed_on_each_measure():
    docs = [proj(0, booked=90, now="2029-05-01")] + [proj(i, booked=10 * i) for i in range(1, PEERS + 2)]
    sheets = {"P0": sheet(open_space=3000.0)} | {f"P{i}": sheet(open_space=500.0 + 100 * i) for i in range(1, PEERS + 2)}
    block = compare(docs[0], docs, sheets)
    r = rows(block)
    assert [x["key"] for x in block["rows"]] == list(stars.ORDER) and block["place"] == "Wagholi" and block["scope"] == "registration"
    assert r["open_space"]["stars"] == 5 and r["open_space"]["value"] == 30.0 and r["open_space"]["better_than"] == 9
    assert r["room"]["stars"] == 5 and r["room"]["same_as"] == 9           # every project 40 homes an acre: a tie
    assert r["date_kept"]["value"] == 0                                    # 4 months later is MahaRERA's 2026 order alone
    assert r["selling_pace"]["stars"] == 5 and r["selling_pace"]["better_than"] == 8   # 90 booked beside 10 to 90
    assert r["builder_record"]["reason"] == "builder_few_projects" and r["builder_record"]["stars"] is None


def test_a_builders_record_needs_five_of_its_projects_with_both_dates():
    three = [proj(i, promoter="Same Builder LLP", pune_place="kharadi") for i in range(1, 4)]
    page = proj(0, promoter="Same Builder LLP")
    assert rows(compare(page, [page] + three))["builder_record"]["reason"] == "builder_few_projects"   # four with the page
    four = three + [proj(4, promoter="Same Builder LLP", pune_place="kharadi")]
    r = rows(compare(page, [page] + four))["builder_record"]
    assert r["value"] == 100 and r["value_text"] == "5 of 5 of its Pune projects kept their date" and r["reason"] == "few_projects"


def test_a_finished_project_is_neither_placed_nor_counted_among_the_peers():
    finished = proj(9, now="2024-01-01", first="2024-01-01")
    docs = [proj(0)] + [proj(i) for i in range(1, PEERS)] + [finished]
    assert compare(finished, docs) is None
    assert rows(compare(docs[0], docs))["selling_pace"]["peers"] == PEERS - 1


def test_each_project_counts_once_whatever_its_registrations():
    docs = [proj(0)] + [proj(i) for i in range(1, PEERS)]
    towers = [proj(10, cluster_id="c10", promoter="Tower Builder LLP"),
              proj(11, cluster_id="c10", cluster_primary="P10", promoter="Tower Builder LLP")]
    r = rows(compare(docs[0], docs + towers))["selling_pace"]
    assert r["peers"] == PEERS   # seven alone and one project of two registrations


def test_a_page_of_several_registrations_is_placed_as_the_whole_project():
    whole = [proj(0, total=100, booked=100, cluster_id="c0", promoter="Big Builder LLP"),
             proj(1, total=100, booked=0, cluster_id="c0", cluster_primary="P0", promoter="Big Builder LLP")]
    others = [proj(i, booked=50) for i in range(2, PEERS + 3)]
    block = compare(whole[0], whole + others)
    r = rows(block)
    assert block["scope"] == "project" and block["regno"] is None
    assert r["selling_pace"]["same_as"] == PEERS + 1   # 100 of 200 booked: the same pace as the others' 50 of 100


def test_a_whole_projects_open_space_waits_for_every_registration():
    whole = [proj(0, cluster_id="c0", promoter="Big Builder LLP"),
             proj(1, cluster_id="c0", cluster_primary="P0", promoter="Big Builder LLP")]
    r = rows(compare(whole[0], whole + [proj(i) for i in range(2, 11)], {"P0": sheet()}))
    assert r["open_space"]["reason"] == "not_every_registration_read" and r["open_space"]["value_text"] is None


def test_offices_get_no_comparison():
    office = proj(0, project_type="Commercial")
    assert compare(office, [office] + [proj(i) for i in range(1, 10)]) is None


def test_the_areas_measures_are_worked_out_once_per_load(monkeypatch):
    docs = [proj(i) for i in range(10)]
    calls = []
    real = pages.project_measures
    monkeypatch.setattr(pages, "project_measures", lambda d, *a: calls.append(d["_id"]) or real(d, *a))
    pages.forget_load()
    compare(docs[0], docs)
    compare(docs[1], docs)
    assert sorted(calls) == sorted(d["_id"] for d in docs)


def test_a_figure_too_new_to_compare_is_still_said_without_stars():
    r = stars.row("date_kept", None, [0] * 9, None, "too_new", figure_text="Moved 4 months later since registration")
    assert (r["stars"], r["reason"], r["value_text"]) == (None, "too_new", "Moved 4 months later since registration")


def test_a_project_of_three_homes_says_its_count_and_gets_no_selling_pace_stars():
    # Alapshree, Kothrud (2026-12-19): 1 of 3 homes booked read as "17% a year, faster than 170 of 201 projects"
    docs = [proj(0, total=3, booked=1)] + [proj(i, booked=10 * i) for i in range(1, PEERS + 2)]
    r = rows(compare(docs[0], docs))["selling_pace"]
    assert (r["stars"], r["value"], r["reason"]) == (None, None, "few_homes")
    assert r["value_text"] == "1 of 3 homes booked so far" and r["better_than"] == 0


def test_small_projects_are_left_out_of_the_others_selling_pace():
    small = [proj(i, total=definitions.COMPARE_MIN_HOMES - 1, booked=i) for i in range(10, 14)]
    docs = [proj(0)] + [proj(i) for i in range(1, PEERS + 1)] + small
    r = rows(compare(docs[0], docs))["selling_pace"]
    assert r["peers"] == PEERS and r["stars"] is not None
