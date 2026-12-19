"""What a re-read of a MahaRERA page found different (areastats/sheetchanges.py, kept by landsheet.save)."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.areastats import landsheet, sheetchanges
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
LATER = NOW + timedelta(days=91)
IVARA = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
REGNO = "PR1260002502426"


def run(coro):
    return asyncio.run(coro)


def sheet(**kw):
    return {"land_sqm": 52104.74, "layout_sqm": 53171.0, "open_space_sqm": 5322.46, "sanctioned_sqm": 322509.97,
            "buildings": {"towers": 11, "homes": 2792}, **kw}


def test_a_first_reading_is_not_a_change():
    assert sheetchanges.diff(None, sheet()) == []


def test_the_same_figures_read_again_change_nothing():
    assert sheetchanges.diff(sheet(), sheet()) == []


def test_more_homes_filed_is_a_big_change():
    got = sheetchanges.diff(sheet(), sheet(buildings={"towers": 11, "homes": 3000}))
    assert [(c["field"], c["old"], c["new"], c["big"]) for c in got] == [("homes", 2792, 3000, True)]


def test_a_small_move_in_land_is_kept_but_not_big_and_a_large_one_is():
    small = sheetchanges.diff(sheet(), sheet(land_sqm=52100.0))
    assert small[0]["field"] == "land_sqm" and small[0]["big"] is False
    large = sheetchanges.diff(sheet(), sheet(land_sqm=60000.0))
    assert large[0]["big"] is True


def test_a_figure_missing_on_either_side_is_not_a_change():
    assert sheetchanges.diff(sheet(), sheet(open_space_sqm=None)) == []
    assert sheetchanges.diff(sheet(open_space_sqm=None), sheet()) == []


def test_a_change_reads_as_a_plain_sentence():
    c = sheetchanges.diff(sheet(), sheet(land_sqm=60000.0))[0]
    assert sheetchanges.say(c) == "land area: 52104.7 m2 to 60000 m2"


def seeded():
    db = FakeDb()
    run(db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "Ivara", "units_total": 2792,
                                                  "source_url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}))
    return db


def test_a_save_that_finds_new_figures_keeps_what_changed():
    db = seeded()
    run(landsheet.save(db, REGNO, IVARA, "amit", NOW))
    assert db.get_collection("maharera_sheet_changes").docs == []
    run(landsheet.save(db, REGNO, IVARA.replace("52104.74\nPermissible", "58000\nPermissible"), "amit", LATER))
    [kept] = db.get_collection("maharera_sheet_changes").docs
    assert kept["regno"] == REGNO and kept["at"] == LATER and kept["big"] is True
    assert kept["say"] == ["land area: 52104.7 m2 to 58000 m2"]


def test_a_save_that_finds_the_same_figures_keeps_nothing():
    db = seeded()
    run(landsheet.save(db, REGNO, IVARA, "amit", NOW))
    run(landsheet.save(db, REGNO, IVARA, "amit", LATER))
    assert db.get_collection("maharera_sheet_changes").docs == []
