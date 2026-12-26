"""What MahaRERA pages found by hand on 16 and 19 Dec 2026 taught the sheet reader (areastats/sheetchecks.py, landsheet.parse).
Each page is the Ivara fixture changed to the fault found; the real pages' stored text is redacted and not copied here."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.modules.areastats import landsheet, landview, sheetchecks, sheetfacts
from app.modules.areastats.health import figures_row
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
IVARA = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
REGNO = "PR1260002502426"
FULL_NAME = "Full Name of the Planning Authority\n\nPune Metropolitan Region Development Authority"


def run(coro):
    return asyncio.run(coro)




def swapped(text, old, new):
    assert old in text, old
    return text.replace(old, new, 1)


# -- what the page says about itself --------------------------------------------------------------------------------------------

def test_a_pmrda_page_with_no_full_name_line_still_gives_its_authority():
    text = swapped(IVARA, "Planning Authority\n\nOthers\n\n" + FULL_NAME, "Planning Authority\n\nPMRDA")
    assert landsheet.parse(text, REGNO)["authority"] == "PMRDA"


def test_others_alone_is_not_an_authority():
    text = swapped(IVARA, "Planning Authority\n\nOthers\n\n" + FULL_NAME, "Planning Authority\n\nOthers")
    assert landsheet.parse(text, REGNO)["authority"] is None


def test_a_plot_description_that_names_a_village_is_not_the_village():
    text = swapped(IVARA, "Gat no. 1276/39, 1276/40, 1276/2, 1276/3, 1276/5\nTotal Land",
                   "Survey no 12/1 Village Geras, Haveli, Pune\nTotal Land")
    assert landsheet.parse(text, REGNO)["village"] == "WAGHOLI"


def test_the_map_point_is_read_from_the_page():
    s = landsheet.parse(IVARA, REGNO)
    assert (s["lat"], s["lon"]) == (18.55007643287077, 73.96960777513799)
    assert s["flags"] == []


def test_a_map_point_of_zero_zero_is_dropped_and_said():
    text = swapped(swapped(IVARA, "73.96960777513799", "0.0"), "18.55007643287077", "0.0")
    s = landsheet.parse(text, REGNO)
    assert (s["lat"], s["lon"]) == (None, None) and s["flags"] == ["map_point_zero"]


def test_a_map_point_far_from_pune_is_dropped_and_said():
    text = swapped(swapped(IVARA, "73.96960777513799", "72.87"), "18.55007643287077", "19.07")   # Mumbai
    s = landsheet.parse(text, REGNO)
    assert (s["lat"], s["lon"]) == (None, None) and s["flags"] == ["map_point_far"]


def test_a_page_without_a_map_point_has_none_and_no_flag():
    text = swapped(swapped(IVARA, "Longitude :\n73.96960777513799", ""), "Latitude :\n18.55007643287077", "")
    s = landsheet.parse(text, REGNO)
    assert (s["lat"], s["lon"]) == (None, None) and s["flags"] == []


# -- land that cannot be compared -----------------------------------------------------------------------------------------------

def footprint_page():
    """Geras Avive Phase I: the registration's land is the towers' footprint, 2,572 m2, under 813 homes' worth of towers."""
    return swapped(IVARA, "52104.74\nPermissible", "2572\nPermissible")


def test_land_that_is_only_a_tower_footprint_is_flagged_and_says_so():
    s = landsheet.parse(footprint_page(), REGNO)
    assert "footprint_land" in s["flags"] and any("footprint" in p for p in s["problems"])
    assert s["land_sqm"] == 2572


def test_a_footprint_sheet_shows_no_density_and_no_open_space_share():
    f = landview.figures(landsheet.parse(footprint_page(), REGNO))
    assert f["homes_per_acre"] is None and f["open_space_pct"] is None and f["built_over_land"] is None
    assert f["land_acres"] == 0.64


def test_a_normal_scheme_is_not_called_a_footprint():
    assert "footprint_land" not in landsheet.parse(IVARA, REGNO)["flags"]


def test_a_registration_in_abeyance_is_flagged():
    text = swapped(IVARA, "Project Status\n\nActive", "Project Status\n\nAbeyance")
    s = landsheet.parse(text, REGNO)
    assert s["status"] == "Abeyance" and "abeyance" in s["flags"]


def test_an_active_registration_is_not_flagged():
    s = landsheet.parse(IVARA, REGNO)
    assert s["status"] == "Active" and "abeyance" not in s["flags"]


def test_a_commercial_registration_is_flagged_by_its_number():
    s = landsheet.parse(IVARA.replace(REGNO, "PC1260002502329"), "PC1260002502329")
    assert "commercial" in s["flags"]


def test_a_commercial_project_type_is_flagged_but_mixed_use_is_not():
    commercial = swapped(IVARA, "Residential / Group Housing", "Commercial")
    assert "commercial" in landsheet.parse(commercial, REGNO)["flags"]
    mixed = swapped(IVARA, "Residential / Group Housing", "Residential / Commercial")
    assert "commercial" not in landsheet.parse(mixed, REGNO)["flags"]


def sheet_doc(regno, **kw):
    return {"_id": regno, "land_sqm": 12000.0, "layout_sqm": 24000.0, "sanctioned_sqm": 60000.0, "open_space_sqm": 2400.0,
            "open_space_phase_sqm": 1200.0, "buildings": {"towers": 4, "homes": 400, "floors_max": 20}, "flags": [], **kw}


def reg(regno):
    return {"_id": regno, "regno": regno, "units_total": 400}


def test_a_flagged_sheet_keeps_the_project_off_how_it_compares():
    for flag in ("abeyance", "commercial", "same_land_as"):
        sheets = {"A": sheet_doc("A", flags=[flag])}
        land = landview.project_land([reg("A")], sheets, "A")
        assert land["homes_per_acre"] is None and land["open_space_per_home_sqm"] is None, flag
        assert land["land_sqm"] == 12000


def test_a_clean_sheet_still_has_its_figures():
    land = landview.project_land([reg("A")], {"A": sheet_doc("A")}, "A")
    assert land["homes_per_acre"] == 135 and land["open_space_per_home_sqm"] == 3.0


def test_two_phases_of_one_layout_count_the_layout_and_its_open_space_once():
    """31 Palma Drive: both phases file the same 24,000 m2 layout; the project's layout is 24,000, not 48,000."""
    sheets = {"A": sheet_doc("A"), "B": sheet_doc("B", land_sqm=12000.0, sanctioned_sqm=55000.0, buildings={"towers": 3, "homes": 300, "floors_max": 20})}
    land = landview.project_land([reg("A"), reg("B")], sheets, "A")
    assert land["layout_sqm"] == 24000 and land["land_sqm"] == 24000
    assert land["open_space_sqm"] == 2400   # each phase takes its half of the layout's 2,400 m2: the whole layout, once


# -- a copied page --------------------------------------------------------------------------------------------------------------

def seeded(*regnos):
    db = FakeDb()
    for r in regnos:
        run(db.get_collection("projects").insert_one({"_id": r, "regno": r, "name": r, "cluster_id": "c1",
                                                      "source_url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}))
    return db


def test_a_second_phase_with_exactly_the_first_phases_land_is_flagged_as_a_copy():
    """Majestique Tower East Phases 8 and 9 filed identical land figures."""
    db = seeded(REGNO, "PR1260002502427")
    run(landsheet.save(db, REGNO, IVARA, "test", NOW))
    second = run(landsheet.save(db, "PR1260002502427", IVARA.replace(REGNO, "PR1260002502427"), "test", NOW))
    assert "same_land_as" in second["flags"] and second["same_land_as"] == REGNO
    assert any("exactly these land figures" in p for p in second["problems"])


def test_phases_with_their_own_land_are_not_copies():
    db = seeded(REGNO, "PR1260002502427")
    run(landsheet.save(db, REGNO, IVARA, "test", NOW))
    other = IVARA.replace(REGNO, "PR1260002502427").replace("52104.74\nPermissible", "31000\nPermissible")
    assert "same_land_as" not in run(landsheet.save(db, "PR1260002502427", other, "test", NOW))["flags"]


def test_a_registration_with_no_project_has_no_siblings_to_copy():
    db = FakeDb()
    run(db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "x",
                                                  "source_url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}))
    assert run(landsheet.save(db, REGNO, IVARA, "test", NOW))["flags"] == []


# -- reading the saved pages again ----------------------------------------------------------------------------------------------

def old_saved_sheet(db):
    """A sheet saved before the map point, status and flags were read: the same page's figures, without those fields."""
    fresh = landsheet.parse(IVARA, REGNO)
    old = {k: v for k, v in fresh.items() if k not in {"lat", "lon", "status", "project_type", "flags"}}
    old.update({"_id": REGNO, "text": landsheet._kept_text(IVARA), "captured_at": NOW, "captured_by": "hand"})
    run(db.get_collection("maharera_sheets").insert_one(old))


def test_reparse_says_what_would_change_and_writes_nothing_without_apply():
    db = seeded(REGNO)
    old_saved_sheet(db)
    changes = run(landsheet.reparse(db, apply=False, now=NOW))
    assert [c["regno"] for c in changes] == [REGNO]
    assert changes[0]["changes"]["lat"] == [None, 18.55007643287077]
    assert "lat" not in run(db.get_collection("maharera_sheets").find_one({"_id": REGNO}))


def test_reparse_with_apply_writes_the_new_reading_and_keeps_the_capture_time():
    db = seeded(REGNO)
    old_saved_sheet(db)
    run(landsheet.reparse(db, apply=True, now=NOW))
    saved = run(db.get_collection("maharera_sheets").find_one({"_id": REGNO}))
    assert saved["lat"] == 18.55007643287077 and saved["status"] == "Active"
    assert saved["captured_at"] == NOW and saved["captured_by"] == "hand"


def test_a_second_reparse_finds_nothing_more_to_change():
    db = seeded(REGNO)
    old_saved_sheet(db)
    run(landsheet.reparse(db, apply=True, now=NOW))
    assert run(landsheet.reparse(db, apply=False, now=NOW)) == []


def test_reparse_moves_a_pages_date_only_when_what_it_shows_changed():
    db = seeded(REGNO)
    old_saved_sheet(db)
    run(landsheet.reparse(db, apply=True, now=NOW))      # only the map point, status and type are new: nothing a page shows
    assert not run(db.get_collection("projects").find_one({"_id": REGNO})).get("land_sheet_at")
    text = swapped(IVARA, "Project Status\n\nActive", "Project Status\n\nAbeyance")
    run(db.get_collection("maharera_sheets").update_one({"_id": REGNO}, {"$set": {"text": landsheet._kept_text(text)}}))
    run(landsheet.reparse(db, apply=True, now=NOW))      # now a flag a page reads appears
    assert run(db.get_collection("projects").find_one({"_id": REGNO})).get("land_sheet_at") == NOW


def test_a_saved_page_that_no_longer_parses_is_listed_and_left_alone():
    db = seeded(REGNO)
    run(db.get_collection("maharera_sheets").insert_one({"_id": REGNO, "text": "nothing here", "land_sqm": 5.0}))
    out = run(landsheet.reparse(db, apply=True, now=NOW))
    assert out[0]["regno"] == REGNO and "error" in out[0]
    assert run(db.get_collection("maharera_sheets").find_one({"_id": REGNO}))["land_sqm"] == 5.0


def test_map_point_function_keeps_a_point_inside_pune():
    assert sheetchecks.map_point(18.55, 73.97) == (18.55, 73.97, None)
    assert sheetchecks.map_point(None, 73.97) == (None, None, None)


def test_built_up_far_over_the_land_is_a_footprint_even_with_no_homes_filed():
    text = swapped(IVARA, "52104.74\nPermissible", "20000\nPermissible")   # 322,510 m2 built on 20,000 is 16 times
    fields = landsheet.parse(text, REGNO, None)
    assert "footprint_land" in fields["flags"] and fields["flags"].count("footprint_land") == 1


# -- the listed facts read off a page (sheetfacts) ------------------------------------------------------------------------------

QUESTION = "Litigation Details\nIs there any litigation against this proposed project :  "
TABLE = ("Yes\n#\tCourt Name\tDivision & Bench\tCity\tCase Number\tCase Year\tCase Status\tView\n"
         "1\tCivil Judge Senior Division, Pune\tCivil Judge Senior Division, Pune\tPune\t2396\t2023\tOngoing\tDownload Document\n"
         "2\tDivisional Joint Registrar\tPune\tPune\t64\t2018\tClosed\tDownload Document\n"
         "3\tCivil Judge, Pimpri\tPimpri\tPimpri\t15\t2014\t\tDownload Document\n"
         "Building Details\n1\tTower A\tNA\t43\t38\t298\t43\n")


def cases(said):
    return [(c["number"], c["year"], c["status"]) for c in sheetfacts.read_litigation(QUESTION + said)["cases"]]


def test_the_litigation_table_gives_each_case_and_its_status_and_no_building_row():
    assert cases(TABLE) == [("2396", 2023, "ongoing"), ("64", 2018, "closed"), ("15", 2014, None)]


def test_rows_copied_with_spaces_or_noted_by_the_reader_are_read_too():
    assert cases("Yes\n1 Civil Judge Senior Division, Pune Civil Judge Senior Division, Pune Pune 2396 2023 Ongoing "
                 "Download Document\nBuilding Details\n") == [("2396", 2023, "ongoing")]
    assert cases("Yes\n1 Civil Judge Senior Division, Pune; Pune; Case 2396; 2023; Ongoing\n"
                 "2 Bombay High Court; Mumbai; Case 220, 226 and 8933; 2024; Ongoing\nBuilding Details\n") == \
        [("2396", 2023, "ongoing"), ("220, 226 and 8933", 2024, "ongoing")]
    assert cases("Yes (341/2016 ongoing, 732/2020 closed)\n") == [("341", 2016, "ongoing"), ("732", 2020, "closed")]
    assert cases("Yes (civil case 2326/2025, ongoing)\n") == [("2326", 2025, "ongoing")]


def test_a_note_that_is_not_the_whole_list_or_a_missing_row_gives_no_count():
    for said in ("Yes (14 entries, 2001 to 2022: civil court and RTS appeal; only 285/2017 shows a status, Ongoing)\n",
                 "Yes (15/2014, 20/2021, status blank)\n",
                 TABLE.replace("2\tDivisional Joint Registrar\tPune\tPune\t64\t2018\tClosed\tDownload Document\n", "")):
        assert sheetfacts.read_litigation(QUESTION + said) == {"answer": True, "cases": None}, said


def test_no_and_not_on_the_page_are_not_the_same():
    assert sheetfacts.read_litigation(QUESTION + "No\n") == {"answer": False, "cases": []}
    assert sheetfacts.read_all("Building Details\n") == {}
    assert sheetfacts.read_encumbrance("Do you have Financial Encumberance : No\n") == {"answer": False}


def test_a_saved_sheet_keeps_the_listed_facts():
    assert landsheet.parse(IVARA, REGNO)["facts"]["court_cases"] == {"answer": False, "cases": []}


def test_health_lists_the_registrations_whose_figures_are_held_and_stays_green():
    sheets = {"A": sheet_doc("A"), "C": sheet_doc("C", land_sqm=1044.49, sanctioned_sqm=16859.0, open_space_phase_sqm=None)}
    got = figures_row(sheets)
    assert got["status"] == "ok" and got["text"] == "Figures held back from the pages of 1 registration: C (land)"
    assert figures_row({"A": sheet_doc("A")})["text"] == "No impossible figure in 1 sheets" and figures_row({}) is None
