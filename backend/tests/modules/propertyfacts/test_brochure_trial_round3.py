"""What the third brochure trial (2026-12-25) showed the reader getting wrong, pinned. The brochures: Arvind Elan (Kothrud),
Rohan Harita (Wakad), Godrej Park Greens (Mamurdi), VTP Earth One (Mahalunge), Godrej Ivara and Majestique Towers (sold as
Kharadi, sited in Wagholi). Figures are as each brochure prints them."""
from datetime import datetime

from PIL import Image

from app.modules.areastats import profile
from app.modules.propertyfacts import brochure_once as once
from app.modules.propertyfacts import brochure_parse as bp
from app.modules.propertyfacts import brochure_triage as triage
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 25, 9, 0)


def _cols(*cols):
    return [{"label": label, "sqm": sqm, "sqft": sqft} for label, sqm, sqft in cols]


# ---- the carpet column is picked by its heading, in code ------------------------------------------------------------------
def test_basic_carpet_is_taken_and_total_carpet_never():
    """VTP Earth One: BASIC CARPET 71.21 sq m / 766.50 sq ft, TOTAL CARPET 79.99 / 861.06 (carpet plus balconies)."""
    rows = once.checked_rows({"rows": [{"type": "2BHK", "columns": _cols(
        ("BASIC CARPET", 71.21, 766.50), ("BALCONY", 6.91, 74.42), ("DRY BALCONY", 1.87, 20.13),
        ("TOTAL CARPET", 79.99, 861.06), ("GARDEN", 18.32, 197.14))}]})
    assert [(r["sqft"], r["label"]) for r in rows] == [(766.5, "BASIC CARPET")]


def test_rera_carpet_is_taken_and_a_total_carpet_area_of_five_columns_never():
    """Arvind Elan: RERA CARPET AREA (A) 62.84 sq m; TOTAL CARPET AREA (A+B+C+D+E) 77.54 sq m / 834.63 sq ft."""
    rows = once.checked_rows({"rows": [{"type": "TYPE B - 2", "columns": _cols(
        ("RERA CARPET AREA (A)", 62.84, None), ("LIVING (OPEN) BALCONY (B)", 5.79, None),
        ("TOTAL CARPET AREA (A+B+C+D+E)", 77.54, 834.63))}]})
    assert [(r["sqm"], r["sqft"], r["label"]) for r in rows] == [(62.84, 676.4, "RERA CARPET AREA (A)")]


def test_a_carpet_heading_comes_before_area_as_per_rera_when_both_are_printed():
    """Godrej Ivara prints "Carpet Area [SQ.MT.]" 61.96 and "AREA AS PER RERA" 67.81 sq m (729.91 sq ft), the total, for
    its 2 BHK Premium."""
    rows = once.checked_rows({"rows": [{"type": "2 BHK PREMIUM", "columns": _cols(
        ("Carpet Area [SQ.MT.]", 61.96, None), ("AREA AS PER RERA", 67.81, 729.91))}]})
    assert [(r["sqm"], r["label"]) for r in rows] == [(61.96, "Carpet Area [SQ.MT.]")]


def test_area_as_per_rera_alone_is_kept_and_the_totals_under_its_group_heading_are_not():
    """Godrej Park Greens: under one "AREA AS PER RERA" heading, AREA AS PER RERA 45.36, EXCLUSIVE 7.52, TOTAL 52.88 sq m."""
    rows = once.checked_rows({"rows": [{"type": "[2 BHK]", "columns": _cols(
        ("AREA AS PER RERA", 45.36, None), ("AREA AS PER RERA EXCLUSIVE AREA [SQ.MT]", 7.52, None),
        ("AREA AS PER RERA TOTAL AREA [SQ.MT]", 52.88, None))}]})
    assert [(r["sqm"], r["label"]) for r in rows] == [(45.36, "AREA AS PER RERA")]


def test_flat_carpet_is_taken_and_total_usable_area_is_not():
    """Majestique Towers: FLAT CARPET AREA SQ.M 91.35, TOTAL USABLE AREA SQ.M 101.77 (3BHK A)."""
    rows = once.checked_rows({"rows": [{"type": "3BHK A", "columns": _cols(
        ("FLAT CARPET AREA SQ.M", 91.35, None), ("TOTAL USABLE AREA SQ.M", 101.77, None))}]})
    assert [(r["sqm"], r["label"]) for r in rows] == [(91.35, "FLAT CARPET AREA SQ.M")]


def test_unheaded_columns_among_headed_ones_and_rows_with_no_carpet_column_give_nothing():
    assert once.checked_rows({"rows": [{"type": "2 BHK", "columns": _cols(("", 60.0, 645.8), ("TOTAL", 70.0, 753.5))}]}) == []
    assert once.checked_rows({"rows": [{"type": "2 BHK", "columns": _cols(("SALEABLE", 90.0, 968.8))}]}) == []


def test_a_carpet_column_in_sq_ft_only_and_a_range_are_kept():
    """Rohan Harita: "Usable Carpet Area" 733 to 755 sq ft for its 2 BHK PB, no sq m printed."""
    rows = once.checked_rows({"rows": [{"type": "2 BHK PB", "columns": _cols(("Usable Carpet Area", None, "733 to 755"))}]})
    assert [(r["sqft"], r["sqft_max"], r["label"]) for r in rows] == [(733.0, 755.0, "Usable Carpet Area")]
    facts = once.carpet_facts(rows, [], {"2 BHK": 4})
    assert [(f.value, f.config, f.quote) for f in facts] == [("733-755 sq ft", "2 BHK", "Usable Carpet Area: 733-755 sq ft")]


def test_a_sq_m_range_gives_a_range_not_nothing():
    """Godrej 24 prints its carpet areas as sq m ranges only ("50.65-50.91")."""
    rows = once.checked_rows({"rows": [{"type": "2 BHK", "columns": _cols(("RERA Carpet Area (sq m)", "50.65-50.91", None))}]})
    assert [(r["sqm"], r["sqm_max"], r["sqft"], r["sqft_max"]) for r in rows] == [(50.65, 50.91, 545.2, 548.0)]
    assert [f.value for f in once.carpet_facts(rows, [], {})] == ["545-548 sq ft"]


def test_rows_naming_a_type_and_no_bhk_take_the_brochures_one_home_type():
    """Arvind Elan sells 2 BHK only and names its rows TYPE B-2, TYPE B-3."""
    rows = [{"units": "", "type": "TYPE B - 2", "sqm": 62.84, "sqft": 676.4, "label": "RERA CARPET AREA (A)"},
            {"units": "", "type": "TYPE B - 3", "sqm": 59.89, "sqft": 644.7, "label": "RERA CARPET AREA (A)"}]
    rules = [bp.Candidate("configurations", ["2 BHK"], 3, "2 BHK homes")]
    only = once.only_config(rules, [])
    assert only == "2 BHK"
    facts = once.carpet_facts(rows, [], {"": 26}, only)
    assert [(f.value, f.config, f.page) for f in facts] == [("645-676 sq ft", "2 BHK", 26)]
    assert once.only_config(rules + [bp.Candidate("configurations", ["3 BHK"], 4, "3 BHK homes")], []) == ""


# ---- the text layer --------------------------------------------------------------------------------------------------------
def test_a_total_carpet_line_is_not_a_carpet_area_and_a_basic_carpet_one_is():
    total = "2 BHK TOTAL CARPET AREA (A+B+C+D+E) 834.63 sq ft"
    assert [c for c in bp.extract([(1, total)]) if c.key == "carpet_area"] == []
    basic = "2BHK BASIC CARPET 766.50 sq ft TOTAL CARPET 861.06 sq ft"
    assert [c.value for c in bp.extract([(1, basic)]) if c.key == "carpet_area"] == ["766.50 sq ft"]


def test_an_unlabelled_area_is_carpet_only_under_a_carpet_heading_on_a_page_naming_no_other_area():
    assert [c for c in bp.extract([(1, "2 BHK 650 sq ft")]) if c.key == "carpet_area"] == []
    table = "Type | Carpet area\n2 BHK | 650 sq ft\n3 BHK | 900 sq ft"
    assert [c.value for c in bp.extract([(1, table)]) if c.key == "carpet_area"] == ["650 sq ft", "900 sq ft"]
    saleable = "Type | Carpet | Saleable\n2 BHK | 650 sq ft"
    assert [c for c in bp.extract([(1, saleable)]) if c.key == "carpet_area"] == []


def test_a_townships_acres_are_not_the_projects_land():
    assert bp._land(1, "Spread across 104 acres township") is None
    assert bp._land(1, "Land area: 4.5 acres").value == "4.5 acres"


# ---- pages that are not about this project's homes -------------------------------------------------------------------------
def test_a_specifications_page_names_no_home_types_and_the_small_print_no_land():
    answer = {"configurations": ["2 BHK", "4 BHK"], "specifications": ["Vitrified tiles", "Granite platform"],
              "land_area": "104 acres"}
    keys = {c.key for c in once.page_facts(answer, 9, "specs")}
    assert "configurations" not in keys and "specifications" in keys
    assert "land_area" not in {c.key for c in once.page_facts(answer, 30, "legal")}
    assert {"configurations", "land_area"} <= {c.key for c in once.page_facts(answer, 2, "cover")}


def test_testimonial_and_contact_pages_are_never_read():
    labels = triage.clean({"pages": [{"page": 12, "kind": "people"}, {"page": 13, "kind": "amenities"}]}, [12, 13])
    assert labels[12]["kind"] == "people"
    assert 12 not in triage.read_order(labels, 13) and 13 in triage.read_order(labels, 13)


def test_the_sorting_prompt_names_stock_pictures_and_township_plans():
    assert "stock image" in triage.PROMPT and "township" in triage.PROMPT


# ---- several numbers on a picture page ----------------------------------------------------------------------------------------
async def test_every_number_on_a_picture_page_is_read_twice_and_kept(monkeypatch):
    """Platino's cover prints three wings' numbers; each must reach the check, each read twice."""
    monkeypatch.setattr(once, "page_jpeg", lambda *a: b"x")
    said = iter([{"boxes": [[10, 10, 20, 40], [30, 10, 40, 40], [50, 10, 60, 40]]},
                 {"number": "P52100003874"}, {"number": "P52100003874"},
                 {"number": "P52100004784"}, {"number": "P52100004785"},      # the reads disagree: dropped
                 {"number": "P52100015428"}, {"number": "P52100015428"}])

    async def ask(images, prompt):
        return next(said)
    assert await once.read_numbers(b"", 1, ask) == ["P52100003874", "P52100015428"]


async def test_the_older_one_box_answer_still_reads(monkeypatch):
    monkeypatch.setattr(once, "page_jpeg", lambda *a: b"x")
    said = iter([{"box_2d": [100, 100, 200, 400]}, {"number": "PM1260002501030"}, {"number": "PM1260002501030"}])

    async def ask(images, prompt):
        return next(said)
    assert await once.read_numbers(b"", 1, ask) == ["PM1260002501030"]


# ---- a newer edition with renders only keeps the older one's plans on the page -----------------------------------------------
async def test_plans_come_from_the_newest_brochure_that_has_plans(tmp_path):
    db = FakeDb()
    uploads, media = tmp_path / "uploads", tmp_path / "media"
    kits = [("new", NOW, [("p1", "render")]), ("old", datetime(2026, 6, 1), [("p1", "render"), ("p5", "floor_plan")])]
    for sha, at, images in kits:
        folder = uploads / "brochures" / profile._safe("site:P52100000001") / sha
        folder.mkdir(parents=True)
        for im_id, _ in images:
            Image.new("RGB", (40, 30), "white").save(folder / f"{im_id}.jpg")
        await db.get_collection("brochures").insert_one({
            "_id": sha, "listing_id": "site:P52100000001", "sha256": sha, "status": "done", "uploaded_at": at,
            "registration": {"status": "verified", "rera_no": "P52100000001"},
            "images": [{"id": i, "kind": k, "page": int(i[1:]), "state": "confirmed"} for i, k in images]})
    photos, plans, why = await profile.brochure_pictures(db, "P52100000001", "Erandwane Central", media, uploads)
    assert len(photos) == 1 and photos[0]["path"].endswith("/p1.webp")
    assert len(plans) == 1 and plans[0]["path"].endswith("/old-p5.webp")
    assert why == "brochure: 1 renders, 1 plans"


async def test_two_numbers_in_one_box_are_both_kept_when_each_read_gives_both(monkeypatch):
    """Venkatesh Vanaya's plan prints "PHASE 3 - PR1261012601229" over "PHASE 2 - PR1261012601206" in one box. Read one at a
    time, the two reads gave different numbers and both were dropped, so the project's own was never found (2026-12-25)."""
    monkeypatch.setattr(once, "page_jpeg", lambda *a: b"x")
    said = iter([{"boxes": [[10, 10, 30, 60]]},
                 {"numbers": ["PR1261012601229", "PR1261012601206"]}, {"numbers": ["PR1261012601229", "PR1261012601206"]}])

    async def ask(images, prompt):
        return next(said)
    assert await once.read_numbers(b"", 1, ask) == ["PR1261012601229", "PR1261012601206"]
    assert "every" in once.NUMBER and "numbers" in once.NUMBER


async def test_a_number_only_one_read_gives_is_dropped_and_the_other_kept(monkeypatch):
    monkeypatch.setattr(once, "page_jpeg", lambda *a: b"x")
    said = iter([{"boxes": [[10, 10, 30, 60]]},
                 {"numbers": ["PR1261012601229", "PR1261012601206"]}, {"numbers": ["PR1261012601206", "PR1261012601228"]}])

    async def ask(images, prompt):
        return next(said)
    assert await once.read_numbers(b"", 1, ask) == ["PR1261012601206"]


def test_a_rera_carpet_column_beats_the_total_with_balconies():
    """Venkatesh Vanaya prints RERA CARPET 98.66 sq m beside the total with its balconies; the first reader took the total."""
    rows = once.checked_rows({"rows": [{"type": "3 BHK", "columns": _cols(("RERA CARPET", 98.66, 1062.0),
                                                                         ("TOTAL AREA (CARPET + BALCONY)", 109.4, 1177.6))}]})
    assert [(r["sqm"], r["label"]) for r in rows] == [(98.66, "RERA CARPET")]
