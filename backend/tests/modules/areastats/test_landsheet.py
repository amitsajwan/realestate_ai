"""MahaRERA land sheets: a registration's land, open space and roads read from its page's text by label, never by a model."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.modules.areastats import landsheet
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
IVARA = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
REGNO = "PR1260002502426"


def run(coro):
    return asyncio.run(coro)


def proj(regno, hot=50, completion="2032-12-16", mid=61337, **kw):
    return {"_id": regno, "regno": regno, "name": regno, "hot_score": hot, "completion_now": completion,
            "source_url": f"https://maharerait.maharashtra.gov.in/public/project/view/{mid}", "units_total": 2792, **kw}


def seed(*docs):
    db = FakeDb()
    for d in docs:
        run(db.get_collection("projects").insert_one(d))
    return db


def test_ivara_page_gives_its_land_open_space_and_roads():
    s = landsheet.parse(IVARA, REGNO, 2792)
    assert s["layout_sqm"] == 53171 and s["land_sqm"] == 52104.74
    assert s["permissible_sqm"] == s["sanctioned_sqm"] == 322509.97
    assert s["open_space_sqm"] == 5322.46
    assert s["authority"] == "Pune Metropolitan Region Development Authority"
    assert s["roads"] == [{"side": "East", "width_m": 15.0}, {"side": "West", "width_m": 6.0}]
    assert s["buildings"] == {"towers": 11, "homes": 2792, "floors_max": 38}
    assert s["problems"] == []


def test_ivara_figures_are_open_space_per_home_and_homes_per_acre():
    f = landsheet.figures(landsheet.parse(IVARA, REGNO))
    assert f["open_space_pct"] == 10.0
    assert f["open_space_per_home_sqm"] == 1.9 and f["open_space_per_home_sqft"] == 20
    assert f["homes_per_acre"] == 217
    assert f["land_acres"] == 12.88 and f["built_over_land"] == 6.19


def test_the_page_read_without_tabs_gives_the_same_buildings():
    s = landsheet.parse(IVARA.replace("\t", " "), REGNO)
    assert s["buildings"] == {"towers": 11, "homes": 2792, "floors_max": 38}


def test_browser_text_keeps_authority_buildings_and_village_when_labels_share_lines():
    text = IVARA.replace("Full Name of the Planning Authority\n\nPune Metropolitan Region Development Authority",
                         "Full Name of Planning Authority Pune Metropolitan Region Development Authority")
    text = text.replace("Building Details\n#\t", "Building Details #\t")
    s = landsheet.parse(text, REGNO)
    assert s["authority"] == "Pune Metropolitan Region Development Authority"
    assert s["buildings"] == {"towers": 11, "homes": 2792, "floors_max": 38}
    assert s["village"] == "WAGHOLI"


def test_layout_open_space_is_scaled_to_this_registration_and_raw_value_is_kept():
    text = IVARA.replace("53171", "50000").replace("52104.74", "10000").replace("5322.46", "5000")
    s = landsheet.parse(text, REGNO)
    assert s["open_space_sqm"] == 5000
    assert s["open_space_phase_sqm"] == 1000
    assert landsheet.figures(s)["open_space_per_home_sqm"] == 0.4


def test_road_reader_handles_abbreviations_feet_intervening_words_and_unknown_width():
    text = IVARA.replace("15.00 M wide road, CG-10", "12-Meter-Wide DP Road")
    text = text.replace("6.00 M wide road , Gat No 1276/1", "6.90 M WIDE INTERNAL ROAD")
    text = text.replace("Gat no 1276/9, Gat no 1276/4, Gat no 1276/7, CG-17", "30 ft RD")
    text = text.replace("Gat no 1276/38(P)", "road")
    assert landsheet.parse(text, REGNO)["roads"] == [
        {"side": "East", "width_m": 12.0}, {"side": "West", "width_m": 6.9},
        {"side": "South", "width_m": 9.14}, {"side": "North", "width_m": None},
    ]


def test_zero_built_up_values_are_unknown():
    text = IVARA.replace("322509.97", "0")
    s = landsheet.parse(text, REGNO)
    assert s["permissible_sqm"] is None and s["sanctioned_sqm"] is None


def test_another_registrations_page_is_refused():
    with pytest.raises(landsheet.SheetError, match="not P52100055341"):
        landsheet.parse(IVARA, "P52100055341")


def test_the_page_before_the_captcha_is_refused():
    before = "Maharashtra Real Estate Regulatory Authority\nProject Details\nRegistration Number : PR1260002502426\nEnter the CAPTCHA"
    with pytest.raises(landsheet.SheetError, match="captcha"):
        landsheet.parse(before, REGNO)


def test_an_open_space_as_big_as_the_land_is_left_out():
    s = landsheet.parse(IVARA.replace("5322.46", "60000"), REGNO)
    assert s["open_space_sqm"] == 60000 and s["open_space_phase_sqm"] is None and "open space" in s["problems"][0]


def test_an_empty_field_never_takes_the_next_fields_number():
    page = IVARA.replace("Permissible Built-up Area\n322509.97", "Permissible Built-up Area\n")
    assert landsheet.parse(page, REGNO)["permissible_sqm"] is None


def test_buildings_far_from_the_registers_homes_are_doubted():
    s = landsheet.parse(IVARA, REGNO, units_total=1500)
    assert s["buildings"] is None and "2792 homes" in s["problems"][0]


def test_complainants_names_never_reach_the_sheet():
    db = seed(proj(REGNO))
    out = run(landsheet.save(db, REGNO, IVARA + "x" * landsheet.MAX_TEXT, "assistant", NOW))
    stored = run(db.get_collection("maharera_sheets").find_one({"_id": REGNO}))
    assert "Buyer One" not in repr(stored) and "Buyer One" not in repr(out)
    assert len(stored["text"]) <= landsheet.MAX_TEXT and "Village\nWAGHOLI" in stored["text"]
    assert run(db.get_collection("projects").find_one({"_id": REGNO}))["village"] == "WAGHOLI"
    assert "text" not in out
    assert out["figures"]["homes_per_acre"] == 217 and stored["captured_by"] == "assistant"


def test_saving_again_keeps_the_first_capture_date():
    db = seed(proj(REGNO))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    later = datetime(2027, 1, 5, tzinfo=timezone.utc)
    run(landsheet.save(db, REGNO, IVARA, "assistant", later))
    stored = run(db.get_collection("maharera_sheets").find_one({"_id": REGNO}))
    assert stored["first_captured_at"] == NOW and stored["captured_at"] == later


def test_an_unknown_registration_is_not_saved():
    with pytest.raises(KeyError):
        run(landsheet.save(seed(), REGNO, IVARA, "assistant", NOW))


def test_worklist_is_hottest_first_and_leaves_out_2026_projects():
    db = seed(proj("P1", hot=10, mid=1), proj("P2", hot=90, mid=2), proj("P3", hot=99, completion="2026-06-30", mid=3),
              proj("P4", hot=0, mid=4))
    w = run(landsheet.worklist(db))
    assert [r["regno"] for r in w["next"]] == ["P2", "P1"]
    assert w["top"] == 2 and w["remaining"] == 2


def test_a_hot_projects_registrations_come_together():
    db = seed(proj("P1", hot=90, mid=1, cluster_id="c1"), proj("P1B", hot=0, mid=11, cluster_id="c1", cluster_primary="P1"),
              proj("P2", hot=50, mid=2))
    assert [r["regno"] for r in run(landsheet.worklist(db))["next"]] == ["P2", "P1", "P1B"]   # together; one-sheet projects first


def test_a_read_registration_returns_only_after_a_newer_certificate():
    page = IVARA
    db = seed(proj(REGNO, maharera_certificate_at="2026-11-13"))
    run(landsheet.save(db, REGNO, page, "assistant", NOW))
    assert run(landsheet.worklist(db))["remaining"] == 0
    run(db.get_collection("projects").update_one({"_id": REGNO}, {"$set": {"maharera_certificate_at": "2027-02-01"}}))
    w = run(landsheet.worklist(db))
    assert w["remaining"] == 1 and w["next"][0]["again"] is True


def test_a_certificate_the_register_learns_after_the_reading_is_due_only_when_it_is_newer_than_the_reading():
    # the sheet was saved before the register knew any certificate date; the date arriving later is not a new certificate
    db = seed(proj(REGNO))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))   # read on 2026-12-16
    projects = db.get_collection("projects")
    for day in ("2021-09-08", "2026-12-16"):
        run(projects.update_one({"_id": REGNO}, {"$set": {"maharera_certificate_at": day}}))
        assert run(landsheet.worklist(db))["remaining"] == 0, day
    run(projects.update_one({"_id": REGNO}, {"$set": {"maharera_certificate_at": "2026-12-22"}}))
    w = run(landsheet.worklist(db))
    assert w["remaining"] == 1 and "new certificate on 2026-12-22" in w["next"][0]["why"]


def test_a_first_sheet_dates_the_registrations_page():
    db = seed(proj(REGNO))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    assert run(db.get_collection("projects").find_one({"_id": REGNO}))["land_sheet_at"] == NOW


def test_the_same_figures_read_again_leave_the_pages_date_alone():
    db = seed(proj(REGNO))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    run(landsheet.save(db, REGNO, IVARA, "assistant", datetime(2027, 1, 5, tzinfo=timezone.utc)))
    assert run(db.get_collection("projects").find_one({"_id": REGNO}))["land_sheet_at"] == NOW


def test_new_figures_move_the_pages_date():
    db = seed(proj(REGNO))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    later = datetime(2027, 1, 5, tzinfo=timezone.utc)
    run(landsheet.save(db, REGNO, IVARA.replace("5322.46", "6100.5"), "assistant", later))
    assert run(db.get_collection("projects").find_one({"_id": REGNO}))["land_sheet_at"] == later


def test_a_saved_sheet_is_on_the_page_at_once():
    from app.modules.areastats import landview
    db = seed(proj(REGNO))
    assert run(landview.all_sheets(db)) == {}
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    assert run(landview.all_sheets(db))[REGNO]["open_space_sqm"] == 5322.46


def test_sheets_saved_before_the_page_date_existed_take_their_capture_time_once():
    db = seed(proj(REGNO), proj("P2", mid=2, land_sheet_at=NOW))
    run(db.get_collection("maharera_sheets").insert_one({"_id": REGNO, "captured_at": NOW}))
    run(db.get_collection("maharera_sheets").insert_one({"_id": "P2", "captured_at": datetime(2026, 1, 1, tzinfo=timezone.utc)}))
    assert run(landsheet.stamp_existing(db)) == 1
    assert run(db.get_collection("projects").find_one({"_id": REGNO}))["land_sheet_at"] == NOW
    assert run(db.get_collection("projects").find_one({"_id": "P2"}))["land_sheet_at"] == NOW


def placed(regno, place, hot=50, mid=None, **kw):
    return proj(regno, hot=hot, mid=mid or abs(hash(regno)) % 100000, pune_place=place, pune_place_name=place.title(), **kw)


def seed_read(db, *docs):
    """Projects whose sheets we already hold."""
    for d in docs:
        run(db.get_collection("projects").insert_one(d))
        run(db.get_collection("maharera_sheets").insert_one({"_id": d["_id"], "captured_at": NOW}))


def test_the_area_one_read_short_of_stars_comes_before_a_hotter_project():
    db = seed(placed("HOT", "baner", hot=99), placed("UK9", "upper-kharadi", hot=20))
    seed_read(db, *[placed(f"UK{i}", "upper-kharadi", hot=5) for i in range(8)])
    w = run(landsheet.worklist(db))
    assert [r["regno"] for r in w["next"]] == ["UK9", "HOT"]
    assert "8 of 9 projects read; 1 more turn on open-space and room stars" in w["next"][0]["why"]
    assert "short of 9" in w["next"][1]["why"]
    uk = next(a for a in w["areas"] if a["place"] == "Upper-Kharadi")
    assert (uk["projects_read"], uk["left_in_list"], uk["stars_on"]) == (8, 1, False)


def test_a_project_in_an_area_with_stars_on_gets_its_own_stars_when_read():
    db = seed(placed("NEW", "wagholi", hot=10))
    seed_read(db, *[placed(f"W{i}", "wagholi", hot=5) for i in range(9)])
    w = run(landsheet.worklist(db))
    assert w["next"][0]["regno"] == "NEW" and "gets its open-space and room stars as soon as it is read" in w["next"][0]["why"]


def test_a_recertified_sheet_is_read_again_first():
    db = seed(placed("HOT", "baner", hot=99))
    seed_read(db, placed("OLD", "baner", hot=1, maharera_certificate_at="2027-02-01"))
    w = run(landsheet.worklist(db))
    assert w["next"][0]["regno"] == "OLD" and w["next"][0]["again"] and "new certificate on 2027-02-01" in w["next"][0]["why"]


def test_every_registration_of_a_project_is_listed_even_an_older_phase():
    db = seed(placed("P1", "kharadi", hot=90, cluster_id="c1"),
              placed("P1OLD", "kharadi", hot=0, completion="2026-05-31", cluster_id="c1", cluster_primary="P1"))
    w = run(landsheet.worklist(db))
    assert [r["regno"] for r in w["next"]] == ["P1", "P1OLD"]
    assert "2 registrations: all must be read" in w["next"][0]["why"]


def test_after_a_save_the_preview_shows_what_the_page_says():
    db = seed(proj(REGNO, page_slug="godrej-ivara-wagholi", pune_place="wagholi", pune_place_name="Wagholi",
                   registered_on="2026-02-20", completion_at_registration="2032-08-16", promoter="Manjari Housing Projects LLP"))
    run(landsheet.save(db, REGNO, IVARA, "assistant", NOW))
    out = run(landsheet.preview(db, REGNO))
    assert out["sheet"]["figures"]["homes_per_acre"] == 217
    assert out["page"]["maharera_land"]["open_space_per_home_sqm"] == 1.9
    assert out["page"]["roads"]["rows"][0] == {"side": "East", "width_m": 15.0}


def test_the_preview_of_an_unknown_registration_is_refused():
    with pytest.raises(KeyError):
        run(landsheet.preview(seed(), REGNO))
