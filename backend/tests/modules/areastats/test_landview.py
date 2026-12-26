"""MahaRERA land sheets as a page shows them: the whole project's figures only when every registration was read, the roads at
the plot and the area's middle project (app/modules/areastats/landview.py)."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

from app.modules.areastats import landsheet, landview, sheetchecks
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
IVARA_TEXT = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
REGNO = "PR1260002502426"
IVARA = {**landsheet.parse(IVARA_TEXT, REGNO, 2792), "captured_at": NOW, "url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}


def reg(regno, homes=100):
    return {"_id": regno, "regno": regno, "units_total": homes, "source_url": f"https://maharera.example/{regno}"}


def sheet(land=10000.0, open_space=1000.0, layout=None, homes=100, roads=(), built=30000.0):
    return {"land_sqm": land, "open_space_sqm": open_space, "layout_sqm": layout, "sanctioned_sqm": built, "authority": "PMC",
            "roads": [{"side": s, "width_m": w} for s, w in roads], "buildings": {"towers": 2, "homes": homes, "floors_max": 20},
            "captured_at": NOW}


def test_ivara_has_1_9_m2_of_open_space_a_home_and_217_homes_an_acre():
    land = landview.project_land([reg(REGNO, 2792)], {REGNO: IVARA}, REGNO)
    assert (land["scope"], land["regno"], land["registrations"], land["with_sheet"]) == ("registration", REGNO, 1, 1)
    assert land["open_space_per_home_sqm"] == 1.9 and land["open_space_per_home_sqft"] == 20 and land["homes_per_acre"] == 217
    assert land["land_acres"] == 12.88 and land["open_space_pct"] == 10.0 and land["built_over_land"] == 6.19
    assert (land["homes"], land["towers"], land["floors_max"], land["read_on"]) == (2792, 11, 38, "2026-12-16")
    assert landview.whole(land)   # one registration: its figures are the page's


def test_mixed_use_land_figures_use_the_residential_count():
    r = {**reg("MIXED", 607), "building_totals": {"units_residential": 403, "units_other": 204}}
    s = sheet(land=10000, open_space=1000, homes=None)
    s["buildings"] = None
    land = landview.project_land([r], {"MIXED": s}, "MIXED")
    assert land["homes"] == 403 and land["homes_per_acre"] == 163
    assert land["open_space_per_home_sqm"] == 2.5


def test_plotted_layout_does_not_report_home_density():
    r = {**reg("PLOT", 40), "project_type": "Plotted Development"}
    land = landview.project_land([r], {"PLOT": sheet(land=107000, open_space=20000, homes=40, built=0)}, "PLOT")
    assert land["plotted"] and land["homes"] is None and land["homes_per_acre"] is None


def test_commercial_registrations_do_not_fall_back_to_units_as_homes_or_plots():
    r = {**reg("OFFICE", 104), "project_type": "Commercial",
         "building_totals": {"units_residential": 0, "units_other": 104}}
    land = landview.project_land([r], {"OFFICE": sheet(land=50000, homes=104, built=0)}, "OFFICE")
    assert not land["plotted"] and land["homes"] is None and land["homes_per_acre"] is None


def test_low_density_sheet_without_built_area_is_plotted():
    land = landview.project_land([reg("PLOT", 40)], {"PLOT": sheet(land=107000, open_space=20000, homes=40, built=0)}, "PLOT")
    assert land["plotted"] and land["homes"] is None


def test_the_whole_projects_land_only_when_every_registration_was_read():
    regs = [reg("A"), reg("B")]
    land = landview.project_land(regs, {"A": sheet(), "B": sheet(land=20000.0, open_space=2000.0)}, "A")
    assert land["scope"] == "project" and land["regno"] is None and land["land_sqm"] == 30000.0
    assert land["open_space_sqm"] == 3000.0 and land["homes"] == 200 and land["towers"] == 4


def test_one_registration_of_three_read_is_said_for_that_registration():
    land = landview.project_land([reg("A"), reg("B"), reg("C")], {"B": sheet()}, "A")
    assert (land["scope"], land["regno"], land["registrations"], land["with_sheet"]) == ("registration", "B", 3, 1)
    assert not landview.whole(land)


def test_phases_of_one_layout_get_their_share_of_open_space():
    one_layout = {"A": sheet(land=10000.0, open_space=5000.0, layout=50000.0), "B": sheet(land=15000.0, open_space=5000.0, layout=50000.0)}
    land = landview.project_land([reg("A"), reg("B")], one_layout, "A")
    assert land["open_space_sqm"] == 2500.0 and land["layout_sqm"] == 50000.0 and land["land_sqm"] == 25000.0


def test_phases_that_each_file_the_whole_layout_as_their_land_are_counted_once():
    # My Home Sanctuary (2026-12-26): both phases filed the layout's 40,000 m² as their own land, and the page said 80,000
    both = {"A": sheet(land=40000.0, open_space=3640.0, layout=40000.0, homes=724),
            "B": sheet(land=40000.0, open_space=3640.0, layout=40000.0, homes=467)}
    land = landview.project_land([reg("A", 724), reg("B", 467)], both, "A")
    assert land["land_sqm"] == 40000.0 and land["land_acres"] == 9.88
    assert land["open_space_sqm"] == 3640.0 and land["open_space_pct"] == 9.1
    assert land["homes"] == 1191 and land["homes_per_acre"] == 120


def test_parts_of_a_layout_never_hold_more_than_the_layout():
    parts = {"A": sheet(land=40000.0, open_space=4000.0, layout=40000.0), "B": sheet(land=10000.0, open_space=4000.0, layout=40000.0)}
    parts["B"]["open_space_phase_sqm"] = 1000.0
    land = landview.project_land([reg("A"), reg("B")], parts, "A")
    assert land["land_sqm"] == 40000.0 and land["open_space_sqm"] == 4000.0


def test_one_layout_filed_three_ways_is_said_and_counted_once():
    # Saniket The Rising (2026-12-26): phase 1 filed its own plot as the layout, phase 2 filed 0 open space, and the page said
    # "part of an approved layout of 49,817 m²" with the open space counted twice
    regs = [reg("A", 348), reg("B", 260), reg("C", 156)]
    sheets = {"A": sheet(land=8943.0, open_space=1879.88, layout=8943.0, homes=348),
              "B": sheet(land=6693.92, open_space=0.0, layout=20436.92, homes=260),
              "C": sheet(land=4035.42, open_space=1879.88, layout=20436.92, homes=156)}
    sheets["C"]["open_space_phase_sqm"] = 371.2
    land = landview.project_land(regs, sheets, "A")
    assert land["layout_sqm"] == 20436.92 and land["land_sqm"] == 19672.34
    assert land["open_space_sqm"] == 1879.88


def test_a_phase_that_filed_its_own_share_of_open_space_is_not_prorated_again():
    towers = {"A": sheet(land=4641.88, open_space=1964.22, layout=19600.0), "B": sheet(land=4657.54, open_space=465.75, layout=19600.0),
              "C": sheet(land=4657.54, open_space=1964.22, layout=19600.0)}
    land = landview.project_land([reg("A"), reg("B"), reg("C")], towers, "A")
    assert round(land["open_space_sqm"]) == 1398 and land["open_space_pct"] == 10.0


def test_phases_that_all_filed_their_own_share_are_added_as_filed():
    towers = {"A": sheet(land=1340.85, open_space=134.09, layout=3400.0, built=432.42),   # Calistara's own built-up figures are small
              "B": sheet(land=1139.86, open_space=113.99, layout=3400.0, built=2500.0),
              "C": sheet(land=919.29, open_space=91.93, layout=3400.0, built=2400.0)}
    land = landview.project_land([reg("A"), reg("B"), reg("C")], towers, "A")
    assert round(land["open_space_sqm"]) == 340 and land["open_space_pct"] == 10.0


def test_one_plot_is_no_bigger_than_its_largest_layout():
    plot = ("93/5", "93/6")
    wings = {"C": {**sheet(land=16600.0, open_space=1637.0, layout=16600.0), "survey": plot},
             "D": {**sheet(land=16600.0, open_space=1700.0, layout=16600.0), "survey": plot},
             "A": {**sheet(land=6002.29, open_space=3081.46, layout=18585.0), "survey": plot}}
    land = landview.project_land([reg("C"), reg("D"), reg("A")], wings, "C")
    assert land["land_sqm"] == 18585.0 and land["layout_sqm"] == 18585.0


def test_two_plots_with_their_own_survey_numbers_still_add_up():
    plots = {"A": {**sheet(land=10000.0, layout=10000.0), "survey": ("1/1",)},
             "B": {**sheet(land=11000.0, layout=11000.0), "survey": ("2/1",)}}
    assert landview.project_land([reg("A"), reg("B")], plots, "A")["land_sqm"] == 21000.0


def test_survey_numbers_are_read_off_the_kept_page():
    text = "Final Plot bearing No/CTS Number/Survey Number\nSR N0 93/5 (P) AND 93/6(P)\nTotal Land Area"
    assert landview.survey_numbers(text) == ("93/5", "93/6")
    db = FakeDb()
    asyncio.run(db.get_collection(landview.SHEETS).insert_one({"_id": "A", "land_sqm": 1.0, "text": text}))
    landview.forget()
    assert asyncio.run(landview.all_sheets(db))["A"]["survey"] == ("93/5", "93/6")


def test_no_sheet_no_land():
    assert landview.project_land([reg("A")], {}, "A") is None and landview.roads([reg("A")], {}, "A") is None


def test_roads_keep_the_widest_on_each_side_widest_first():
    sheets = {"A": sheet(roads=[("West", 6.0), ("East", 12.0)]), "B": sheet(roads=[("East", 15.0), ("North", 9.0)])}
    got = landview.roads([reg("A"), reg("B")], sheets, "A")
    assert got["scope"] == "project" and got["rows"] == [{"side": "East", "width_m": 15.0}, {"side": "North", "width_m": 9.0},
                                                         {"side": "West", "width_m": 6.0}]
    assert landview.roads([reg(REGNO)], {REGNO: IVARA}, REGNO)["rows"] == [{"side": "East", "width_m": 15.0},
                                                                          {"side": "West", "width_m": 6.0}]


def test_the_areas_middle_project_needs_eight_with_the_figure():
    seven = [{"open_space_per_home_sqm": x, "homes_per_acre": 100 + x} for x in range(1, 8)]
    assert landview.area_land(seven) is None
    eight = seven + [{"open_space_per_home_sqm": 8.0, "homes_per_acre": None}]
    assert landview.area_land(eight) == {"projects": 8, "with_open_space": 8, "open_space_per_home_sqm": 4.5, "homes_per_acre": None}


def test_sheets_are_read_once_a_minute_not_once_a_page():
    db = FakeDb()
    asyncio.run(db.get_collection(landview.SHEETS).insert_one({"_id": "A", **sheet()}))
    first = asyncio.run(landview.all_sheets(db))
    asyncio.run(db.get_collection(landview.SHEETS).insert_one({"_id": "B", **sheet()}))
    assert set(asyncio.run(landview.all_sheets(db))) == set(first) == {"A"}   # kept for the minute
    seen = landview.version()
    landview.forget()                                                           # a sheet was saved
    assert set(asyncio.run(landview.all_sheets(db))) == {"A", "B"} and landview.version() > seen


def test_a_filed_zero_open_space_is_not_a_figure():
    # 12 of Kharadi's 31 sheets file 0, and "0 m2 a home" was rated and set the area's middle (2026-12-22)
    land = landview.project_land([reg("A")], {"A": sheet(open_space=0.0)}, "A")
    assert land["open_space_filed_zero"] is True and land["homes_per_acre"] == 40
    assert land["open_space_sqm"] is None and land["open_space_pct"] is None and land["open_space_per_home_sqm"] is None
    assert landview.project_land([reg("A")], {"A": sheet()}, "A")["open_space_filed_zero"] is False


# -- figures that cannot be true are held back, never replaced ------------------------------------------------------------------

def test_a_towers_footprint_under_its_built_up_area_holds_the_projects_land():
    # Silver Altair (2026-12-26): Tower C filed its 1,044 m2 footprint under 16,859 m2 of building, beside the phase's 12,700 m2 plot
    both = {"A": sheet(land=12700.0, open_space=1324.47, layout=12700.0, homes=266, built=33785.59),
            "C": sheet(land=1044.49, open_space=None, layout=1044.49, homes=None, built=16859.0)}
    both["C"]["buildings"] = None
    land = landview.project_land([reg("A", 266), reg("C", 88)], both, "A")
    assert land["land_held"] is True
    for key in ("land_sqm", "land_acres", "layout_sqm", "open_space_sqm", "open_space_per_home_sqm", "homes_per_acre",
                "built_over_land"):
        assert land[key] is None, key
    assert land["built_up_sqm"] == 50644.59 and land["towers"] == 2 and land["authority"] == "PMC"
    assert "more than a plot can carry" in sheetchecks.impossible(both["C"])["land"]
    assert sheetchecks.impossible(both["A"]) == {}


def test_a_sheet_flagged_as_a_footprint_shows_no_land_and_no_open_space_a_home():
    s = {**sheet(land=2116.38, open_space=210.83, homes=475, built=17915.95), "flags": ["footprint_land"]}
    land = landview.project_land([reg("A", 475)], {"A": s}, "A")
    assert land["land_held"] and land["land_sqm"] is None and land["open_space_per_home_sqm"] is None and land["homes"] == 475


def test_open_space_over_half_the_plot_is_held_and_the_land_stays():
    land = landview.project_land([reg("A")], {"A": sheet(land=10000.0, open_space=6000.0)}, "A")
    assert land["open_space_sqm"] is None and land["open_space_pct"] is None and land["open_space_per_home_sqm"] is None
    assert land["land_sqm"] == 10000.0 and land["land_held"] is False


def test_a_real_dense_scheme_is_not_held():
    assert landview.project_land([reg(REGNO, 2792)], {REGNO: IVARA}, REGNO)["land_held"] is False
    assert sheetchecks.impossible(IVARA) == {}


# -- the listed facts: court cases --------------------------------------------------------------------------------------------

def litigated(*cases, answer=True):
    value = {"answer": answer, "cases": [{"court": c, "number": n, "year": y, "status": s} for c, n, y, s in cases] or
             (None if answer else [])}
    return {**sheet(), "facts": {"court_cases": value}, "url": "https://maharera.example/view/1"}


def cases_said(regs, sheets):
    got = [f for f in landview.page_facts(regs, sheets) if f["key"] == "court_cases"]
    return got[0]["text"] if got else None


def test_court_cases_are_counted_once_across_registrations_and_say_who_was_read():
    sheets = {"A": litigated(("Civil Court Pune", "15", 2014, "closed"), ("Bombay High Court", "220", 2024, "ongoing")),
              "B": litigated(("Civil Court Pune", "15", 2014, "ongoing"), ("Civil Court Pune", "7", 2020, None))}
    assert cases_said([reg("A"), reg("B"), reg("C")], sheets) == (
        "MahaRERA lists 3 court cases for 2 of the project's 3 registrations: 2 ongoing, 1 with no status given. "
        "We have read 2 of its 3 registrations for this.")
    got = landview.page_facts([reg("A"), reg("B")], sheets)[0]
    assert (got["title"], got["read_on"], got["url"]) == ("Court cases", "2026-12-16", "https://maharera.example/view/1")


def test_a_yes_without_the_cases_says_no_number():
    sheets = {"A": litigated(("Civil Court Pune", "15", 2014, "closed")), "B": litigated()}
    assert cases_said([reg("A"), reg("B")], sheets) == "MahaRERA lists litigation against 2 of the project's 2 registrations."
    assert cases_said([reg("B")], sheets) == "MahaRERA lists litigation against this project."


def test_no_litigation_is_said_only_when_every_registration_was_read_and_says_no():
    no = litigated(answer=False)
    assert cases_said([reg("A"), reg("B")], {"A": no, "B": no}) == "On MahaRERA the builder declares no litigation against this project."
    assert cases_said([reg("A"), reg("B")], {"A": no}) is None
    assert cases_said([reg("A")], {"A": sheet()}) is None and cases_said([reg("A")], {}) is None


def test_the_facts_are_read_off_the_kept_page_of_a_sheet_saved_before_they_were_listed():
    db = FakeDb()
    text = ("Is there any litigation against this proposed project : Yes (341/2016 ongoing, 732/2020 closed)\n"
            "Do you have Financial Encumberance : Yes\nBuilding Details\n")
    asyncio.run(db.get_collection(landview.SHEETS).insert_one({"_id": "A", "land_sqm": 1.0, "text": text}))
    landview.forget()
    sheets = asyncio.run(landview.all_sheets(db))
    assert sheets["A"]["facts"]["encumbrance"] == {"answer": True}
    assert cases_said([reg("A")], sheets) == "MahaRERA lists 2 court cases for this project: 1 ongoing, 1 closed."
    assert [f["key"] for f in landview.page_facts([reg("A")], sheets)] == ["court_cases"]   # encumbrance is kept, not shown
