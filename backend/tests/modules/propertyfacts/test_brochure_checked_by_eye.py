"""What checking brochure items by eye found the reader got wrong (2026-12-25): 1 BHK flats filed as 2 BHK, square metres
with no unit, totals with balconies and unnamed sizes taken as carpet, and captions read as amenity lists."""
from app.modules.areastats import profile
from app.modules.propertyfacts import brochure_once as once
from app.modules.propertyfacts import brochure_parse as bp


def _plan(title, area, label="", unit="", page=4):
    return {"title": title, "carpet_area": area, "area_label": label or None, "unit_label": unit, "page": page}


def _carpets(facts):
    return [(f.config, f.value) for f in facts]


def test_one_word_bhk_after_two_numbers_names_both_homes():
    assert bp.plan_configs("Rajmudra Nagari, 1 & 2 BHK homes") == ["1 BHK", "2 BHK"]
    assert bp.plan_configs("1, 2 and 3 BHK residences") == ["1 BHK", "2 BHK", "3 BHK"]
    assert bp.plan_configs("Tower 1, 2 BHK unit plan") == ["2 BHK"]
    assert bp.plan_configs("Phase 3 & 4 BHK") == ["4 BHK"]


def test_a_line_naming_two_home_types_gives_neither_its_carpet_area():
    text = "1 & 2 BHK HOMES\nCARPET AREA 424 sq ft"
    assert [c for c in bp.extract([(1, text)]) if c.key == "carpet_area"] == []
    assert [c for c in bp.extract([(1, "1 & 2 BHK carpet area 650 sq ft")]) if c.key == "carpet_area"] == []


def test_the_rows_of_an_area_table_never_become_the_plans_of_its_title():
    # Rajmudra Nagari page 4: "2 BHK - CARPET AREA STATEMENT" over a table that also lists five 1 BHK flats
    rows = [_plan("2 BHK - CARPET AREA STATEMENT", f"{a} sq ft", "CARPET AREA", str(f))
            for f, a in ((802, 409.71), (803, 425.75), (804, 424.12), (807, 425.90), (808, 424.12))]
    assert once.carpet_facts([], rows, {}) == []


def test_a_size_nothing_calls_carpet_is_not_a_carpet_area():
    typical = [_plan("2 BHK TYPICAL FLOOR PLAN", "662.00 SQFT.")]
    assert once.carpet_facts([], typical, {}) == []
    assert once.carpet_facts([], [_plan("2 BHK", "999 sq ft", "TOTAL CARPET AREA")], {}) == []
    assert once.carpet_facts([], [_plan("2 BHK", "999 sq ft", "Saleable area")], {}) == []
    assert _carpets(once.carpet_facts([], [_plan("2 BHK", "662 sq ft", "RERA Carpet")], {})) == [("2 BHK", "662 sq ft")]


def test_a_figure_with_no_unit_is_left_out_and_metres_are_turned_into_feet():
    assert once.carpet_facts([], [_plan("2 BHK UNIT PLAN", "62.77", "carpet")], {}) == []   # Godrej Woodsville
    [fact] = once.carpet_facts([], [_plan("2 BHK UNIT PLAN", "62.77 sq. m.", "carpet")], {})
    assert fact.value == "676 sq ft" and "676" in fact.quote and "62.77 sq. m." in fact.quote
    kit = {"facts": [{"key": fact.key, "value": fact.value, "config": fact.config, "quote": fact.quote, "page": 4,
                      "state": "confirmed"}]}
    assert profile.brochure_facts(kit, {})["carpet"] == [{"bhk": "2 BHK", "low": 676, "high": 676, "page": 4}]


def test_the_plans_of_one_home_type_make_one_figure_to_check():
    plans = [_plan("2 BHK", "662 sq ft", "carpet", "1"), _plan("2 BHK", "700 sq ft", "carpet", "2"),
             _plan("1 BHK", "443 to 450 sq.ft.", "carpet", "3")]
    assert _carpets(once.carpet_facts([], plans, {})) == [("2 BHK", "662-700 sq ft"), ("1 BHK", "443 to 450 sq.ft.")]


def test_a_figure_too_small_for_its_home_type_is_left_out():
    row = {"units": "", "type": "3 BHK", "sqm": 10.13, "sqft": 109.0, "sqm_max": 97.55, "sqft_max": 1050.0}
    assert once.carpet_facts([row], [], {}) == []   # Life Republic's "109-1050 sq ft"
    assert once.carpet_facts([], [_plan("2 BHK", "424 sq ft", "carpet")], {}) == []
    assert [c for c in bp.extract([(1, "2 BHK carpet area 409 sq ft")]) if c.key == "carpet_area"] == []


def test_captions_footnotes_and_level_names_are_not_amenities():
    said = ["EXPERIENCES", "AT THE GROUND LEVEL", "GROUND LEVEL", "CRICKET PITCH WITH OUTDOOR PERGOLA SIT-OUTS",
            "MULTI-PURPOSE COURT WITH KIDS PLAY AREA", "Artists' impression"]
    assert bp.amenity_items(said) == ["CRICKET PITCH WITH OUTDOOR PERGOLA SIT-OUTS", "MULTI-PURPOSE COURT WITH KIDS PLAY AREA"]
    assert bp.amenity_items(["are based on preliminary design"]) == []
    slogans = ["towards achieving this single-minded goal", "perfect harmony", "introduced the concept of", "took shape",
               "the world a better place"]
    assert bp.amenity_items(slogans) == []
    assert bp.amenity_items(["2 Branded Elevators of", "DG Backup", "L I V E", "Yoga Lawn"]) == ["DG Backup", "Yoga Lawn"]
    facts = once.page_facts({"amenities": ["perfect harmony", "took shape"]}, 3, "amenities")
    assert not [f for f in facts if f.key == "amenities"]


def test_an_ordinary_amenities_list_is_kept_whole():
    said = ["Swimming Pool", "Gymnasium", "Kids' Play Area", "Clubhouse", "Amphitheatre", "Jogging Track", "Party Lawn",
            "Multipurpose Hall", "CCTV Surveillance", "Rainwater Harvesting", "Senior Citizen Sit-out", "Acupressure Pathway"]
    assert bp.amenity_items(said) == said


def test_the_reader_is_a_new_version_so_a_trial_reads_the_same_file_again():
    assert once.older({"version": 3}) and not once.older({"version": once.VERSION})
