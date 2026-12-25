"""What the first server run of the brochure reader (2026-12-25, six brochures through the assistant's trial tools) got wrong,
pinned. Godrej Nurture, Green Cove and Park Greens (one-sheet unit plans), Majestique Towers (30 pages, whole-floor plans),
Godrej 24 (a 54-page kit whose only areas are on a configuration page) and Arvind Elan. Figures and words are as each
brochure prints them; the model's answers are the ones the server stored."""
from app.modules.propertyfacts import brochure as br
from app.modules.propertyfacts import brochure_once as once
from app.modules.propertyfacts import brochure_parse as bp
from app.modules.propertyfacts import brochure_triage as triage
from tests.modules.fakes import FakeDb


def _labels(**kinds):
    return {int(k[1:]): {"kind": v, "other_project": False, "cgi": False, "note": ""} for k, v in kinds.items()}


# ---- text rules kept only where the page's label allows them --------------------------------------------------------------
def test_a_unit_plans_heading_is_not_the_project_name_and_its_room_sizes_are_not_specifications():
    """Godrej Nurture page 1: the rules took "UNIT TYPE: 2 BHK" as the name and "Kitchen: 5100 x 3200" as a specification."""
    rules = [bp.Candidate("project_name", "UNIT TYPE: 2 BHK", 1, "UNIT TYPE: 2 BHK"),
             bp.Candidate("specifications", ["Kitchen: 3825 x 1050"], 1, "Kitchen\n3825 x 1050"),
             bp.Candidate("rera_no", "P52100020686", 1, "MahaRERA Registration No. P52100020686"),
             bp.Candidate("carpet_area", "577 sq ft", 1, "x", config="2 BHK")]
    kept = once.trust_rules(rules, _labels(p1="floor_plan"), {1: "MahaRERA Registration No. P52100020686"})
    assert [c.key for c in kept] == ["rera_no", "carpet_area"]


def test_a_render_or_lifestyle_headline_is_not_an_amenities_list():
    """Majestique Towers pages 6 and 9: "The wonder of a ready, grand CLUBHOUSE" read as three amenities."""
    rules = [bp.Candidate("amenities", ["The wonder of", "a ready, grand", "CLUBHOUSE"], 6, "x"),
             bp.Candidate("amenities", ["Jacuzzi", "Yoga Deck"], 3, "x")]
    kept = once.trust_rules(rules, _labels(p3="amenities", p6="lifestyle"), {})
    assert [c.page for c in kept] == [3]


def test_a_disclaimer_fragment_on_a_plan_is_not_an_amenity():
    """Godrej Green Cove: "other website" from each plan's small print was kept as an amenity on all three pages."""
    rules = [bp.Candidate("amenities", ["other website"], n, "other website") for n in (1, 2, 3)]
    assert once.trust_rules(rules, _labels(p1="floor_plan", p2="floor_plan", p3="floor_plan"), {}) == []


def test_the_number_shown_is_this_projects_own_not_the_first_on_an_our_projects_page():
    """Godrej 24 prints Godrej Prana's, Greens' and Infinity's numbers on page 51 (its other projects) and its own,
    P52100001005, on page 54. The rules showed Prana's as the brochure's number."""
    texts = {51: "Godrej Prana - MahaRERA Registration No. P52100001372, Godrej Greens - P52100000985",
             54: "The project Godrej 24 is registered with MahaRERA No. P52100001005"}
    labels = {**_labels(p54="legal"), 51: {"kind": "corporate", "other_project": True, "cgi": False, "note": ""}}
    rules = bp.extract(sorted(texts.items()))
    assert once.numbers_of(rules) == ["P52100001372", "P52100000985", "P52100001005"]   # every number still reaches the check
    kept = once.trust_rules(rules, labels, texts)
    assert [c.value for c in kept if c.key == "rera_no"] == ["P52100001005"]
    assert next(c for c in kept if c.key == "rera_no").page == 54


def test_nothing_else_is_taken_from_another_projects_page():
    """Godrej 24 page 52, "ABOUT GODREJ PROPERTIES", gave the builder."""
    rules = [bp.Candidate("promoter", "Godrej Properties", 52, "ABOUT GODREJ PROPERTIES")]
    labels = {52: {"kind": "corporate", "other_project": True, "cgi": False, "note": ""}}
    assert once.trust_rules(rules, labels, {}) == []


def test_a_list_the_model_read_replaces_the_text_layers_list_of_the_same_page():
    """Majestique Towers page 28: two columns of specifications run together in the text layer."""
    found = [bp.Candidate("specifications", ["Kitchen: Toilet doors - Flush doors laminated with"], 28, "x"),
             bp.Candidate("specifications", ["Kitchen: Granite kitchen platform"], 28, "x", by="vision"),
             bp.Candidate("amenities", ["Jacuzzi"], 3, "x")]
    kept = once.vision_lists_first(found)
    assert [(c.key, c.by) for c in kept] == [("specifications", "vision"), ("amenities", "rules")]


# ---- the model's answers -------------------------------------------------------------------------------------------------
def test_a_generic_word_or_a_unit_heading_is_not_a_project_name():
    """Majestique Towers: the model read "Towers" from the location page; Park Greens' rules took "2 BHK"."""
    facts = once.best_of_each([bp.Candidate("project_name", "Towers", 29, "Towers", by="vision"),
                               bp.Candidate("project_name", "2 BHK", 1, "2 BHK"),
                               bp.Candidate("project_name", "Majestique Towers", 1, "Majestique Towers", by="vision")])
    assert [c.value for c in facts if c.key == "project_name"] == ["Majestique Towers"]


def test_a_list_of_building_names_is_not_a_tower_count():
    """Majestique Towers' master plan: the model returned the layout's 20 building names as "towers"."""
    answer = {"towers": ["A", "B", "C1", "C2", "BUILDING - C3"], "floors": "14", "units": 4}
    got = {c.key: c.value for c in once.page_facts(answer, 13, "master_plan")}
    assert got == {"floors": 14, "units": 4}


def test_location_claims_given_as_lists_are_read_as_text():
    """Godrej 24: "['Rajiv Gandhi Infotech Park', 'Next to Wipro, Hinjewadi, Phase 1, Pune 411057', None]"."""
    assert once._item(["Rajiv Gandhi Infotech Park", "Next to Wipro", None]) == "Rajiv Gandhi Infotech Park, Next to Wipro"


def test_a_heading_printed_twice_is_said_once():
    """Green Cove's 3 BHK: group heading and column heading ran together."""
    assert once._once("AREA AS PER RERA AREA AS PER RERA [SQ. MT.]") == "AREA AS PER RERA [SQ. MT.]"
    assert once._once("RERA Carpet Area (m²)") == "RERA Carpet Area (m²)"
    rows = once.checked_rows({"rows": [{"type": "3 BHK", "columns": [
        {"label": "AREA AS PER RERA AREA AS PER RERA [SQ. MT.]", "sqm": 70.96, "sqft": None}]}]})
    assert rows[0]["label"] == "AREA AS PER RERA [SQ. MT.]"


# ---- text rules ----------------------------------------------------------------------------------------------------------
def test_a_builders_name_does_not_start_with_the_last_word_of_a_sentence():
    """Green Cove: "... at Village Mahalunge, Pune. Mahalunge Township Developers LLP," gave "Pune. Mahalunge ..."."""
    c = bp._promoter(1, "Godrej Green Cove is part of a Township at Village Mahalunge, Pune. Mahalunge Township Developers LLP, a")
    assert c.value == "Mahalunge Township Developers LLP"


def test_a_builders_name_does_not_run_across_lines():
    c = bp._promoter(52, "ABOUT GODREJ PROPERTIES\nGodrej Properties brings the Godrej Group philosophy")
    assert c.value == "Godrej Properties"


def test_the_tail_of_a_decimal_on_a_plan_is_not_a_building_count():
    """Majestique Towers' plan page: "... 0.95 76.52\\nBUILDING - D1" read as 52 buildings."""
    assert bp._count("towers", bp.TOWERS, 16, "704, 1204 2BHK 67.80 5.02 2.75 0.95 76.52\nBUILDING - D1") is None
    assert bp._count("towers", bp.TOWERS, 3, "7 buildings comprising 2 & 3 bedroom").value == 7


def test_a_room_size_is_not_a_specification_and_a_tile_size_still_is():
    spec = bp._specifications(1, "Kitchen\n3825 x 1050\nFlooring\n800 X 800 mm vitrified flooring\nKitchen\n5100 x 3200\n"
                                 "Doors: laminated flush doors")
    assert spec.value == ["Flooring: 800 X 800 mm vitrified flooring", "Doors: laminated flush doors"]


# ---- pages the area table is read from -------------------------------------------------------------------------------------
def test_a_configuration_table_that_is_not_a_plan_is_read_for_areas():
    """Godrej 24 page 50, labelled specs: "PRODUCT CONFIGURATION ... CARPET AREA ... 2 BHK 50.65-50.91". The table read ran
    only on plan pages, so the kit gave no carpet area at all."""
    texts = {49: "SPECIFICATIONS FLOORING Vitrified tiles", 50: "PRODUCT CONFIGURATION\nCARPET AREA EXCLUSIVE AREA\n"
             "2 BHK 50.65-50.91 10.63-16.34 61.28-67.25", 51: "Carpet area of Godrej Prana 2 BHK"}
    labels = {**_labels(p49="specs", p50="specs"), 51: {"kind": "corporate", "other_project": True, "cgi": False, "note": ""}}
    assert once.area_pages(labels, texts, []) == [50]
    assert once.area_pages(labels, texts, [50]) == []


async def test_a_plan_with_no_heading_read_takes_its_home_types_from_its_own_table(tmp_path, monkeypatch):
    """Green Cove page 3 (3 BHK) and Majestique's "1ST FLOOR PLAN" pages: no BHK heading read, so the plan picture had no
    home type though its own table names one. Godrej 24's configuration page now gives its carpet areas."""
    texts = {1: "UNIT PLAN - 1 BHK\nThe project is registered with MahaRERA No. P52100026875",
             2: "PRODUCT CONFIGURATION CARPET AREA 2 BHK 50.65-50.91 sq m"}
    monkeypatch.setattr(br, "read_pdf", lambda *a, **k: br.PdfRead(pages=3, texts=texts, images=[(1, "floor_plan", ["1 BHK"])]))
    monkeypatch.setattr(triage, "contact_sheet", lambda *a: b"sheet")
    monkeypatch.setattr(br, "render_images", lambda pdf, folder, pages: list(pages))
    monkeypatch.setattr(once, "page_jpeg", lambda data, n, side: f"page{n}".encode())

    async def ask(images, prompt):
        image = images[0]
        if image == b"sheet":
            return {"pages": [{"page": 1, "kind": "floor_plan"}, {"page": 2, "kind": "specs"}, {"page": 3, "kind": "floor_plan"}]}
        if prompt == once.HEADINGS:
            return {"plans": [{"title": "UNIT PLAN - 1 BHK", "carpet_area": "39.30"}]} if image == b"page1" else {"plans": []}
        if prompt == once.AREAS:
            rows = {b"page1": [{"type": "1 BHK", "columns": [{"label": "AREA AS PER RERA", "sqm": 39.30, "sqft": None}]}],
                    b"page3": [{"type": "3 BHK", "columns": [{"label": "AREA AS PER RERA [SQ. MT.]", "sqm": 70.96, "sqft": None}]}],
                    b"page2": [{"type": "2 BHK", "columns": [{"label": "CARPET AREA", "sqm": "50.65-50.91", "sqft": None}]}]}
            return {"rows": rows.get(image, [])}
        return {}
    out = await once.read_file(b"%PDF", tmp_path, ask)
    plans = {im["page"]: im["configs"] for im in out["images"] if im["kind"] == "floor_plan"}
    assert plans == {1: ["1 BHK"], 3: ["3 BHK"]}
    carpets = {f["config"]: f["value"] for f in out["facts"] if f["key"] == "carpet_area"}
    assert carpets == {"1 BHK": "423 sq ft", "3 BHK": "764 sq ft", "2 BHK": "545-548 sq ft"}


def test_a_specification_heading_whose_details_the_text_lost_is_left_out():
    """Arvind Elan page 13: each heading's bullet is a font glyph on its own line, so the rules kept "Structure: "."""
    spec = bp._specifications(13, "STRUCTURE\n\uf0b7\nEarthquake Resistant RCC Frame Structure\nFLOORING\n\uf0b7 Living, Dining, "
                                  "Kitchen and Bedrooms: 800 X 800 mm\nWINDOWS\n\uf0b7 UPVC windows")
    assert spec.value == ["Flooring: Living, Dining, Kitchen and Bedrooms: 800 X 800 mm", "Windows: UPVC windows"]


def test_a_highlights_page_gives_no_amenities_from_the_text_layer():
    """Arvind Elan page 4 (project highlights, labelled text): "Style", "Highlight", "your"."""
    rules = [bp.Candidate("amenities", ["Style", "Highlight", "your"], 4, "x")]
    assert once.trust_rules(rules, _labels(p4="text"), {}) == []


# ---- the second server run (reader version 2) ------------------------------------------------------------------------------
def test_a_lifestyle_pages_caption_still_names_the_home_type():
    """Arvind Elan page 2, labelled lifestyle: "Arvind Elan offers 2 BHK apartments at Kothrud". Dropping it left the TYPE
    rows with no home type, so the carpet area had none."""
    rules = [bp.Candidate("configurations", ["2 BHK"], 2, "Arvind Elan offers 2 BHK apartments at Kothrud"),
             bp.Candidate("amenities", ["Millennial", "Style"], 2, "x")]
    kept = once.trust_rules(rules, _labels(p2="lifestyle"), {})
    assert [c.key for c in kept] == ["configurations"]


def _plan_reader(monkeypatch, texts, labels, headings, tables):
    monkeypatch.setattr(br, "read_pdf", lambda *a, **k: br.PdfRead(pages=len(labels), texts=texts, images=[]))
    monkeypatch.setattr(triage, "contact_sheet", lambda *a: b"sheet")
    monkeypatch.setattr(br, "render_images", lambda pdf, folder, pages: list(pages))
    monkeypatch.setattr(once, "page_jpeg", lambda data, n, side: f"page{n}".encode())
    asked = []

    async def ask(images, prompt):
        image = images[0]
        if image == b"sheet":
            return {"pages": [{"page": n, "kind": k} for n, k in labels.items()]}
        n = int(image.decode()[4:])
        if prompt == once.HEADINGS:
            return {"plans": headings.get(n, [])}
        if prompt == once.AREAS:
            asked.append(n)
            left = tables.get(n, [])
            return {"rows": left.pop(0) if left else []}
        return {}
    return ask, asked


async def test_a_plan_page_that_gives_nothing_is_asked_once_more(tmp_path, monkeypatch):
    """Green Cove page 3 gave no heading and no table on the second run, so its 3 BHK had no carpet area."""
    row = [{"type": "3 BHK", "columns": [{"label": "AREA AS PER RERA", "sqm": 70.96, "sqft": None}]}]
    ask, asked = _plan_reader(monkeypatch, {1: "UNIT PLAN - 3 BHK"}, {1: "floor_plan"}, {}, {1: [[], row]})
    out = await once.read_file(b"%PDF", tmp_path, ask)
    assert asked == [1, 1]
    assert [(f["config"], f["value"]) for f in out["facts"] if f["key"] == "carpet_area"] == [("3 BHK", "764 sq ft")]
    assert [im["configs"] for im in out["images"] if im["kind"] == "floor_plan"] == [["3 BHK"]]


async def test_headings_that_name_no_home_type_leave_the_plan_to_its_table(tmp_path, monkeypatch):
    """Majestique's "1ST FLOOR PLAN" headings (title null, area 67.80) and Green Cove's 2 BHK heading with no area printed
    named no home type, so the plan pictures had none though their tables did."""
    heads = {1: [{"title": None, "carpet_area": "67.80", "unit_label": "101"}],
             2: [{"title": "UNIT PLAN - 2 BHK", "carpet_area": None, "unit_label": "2 BHK"}]}
    tables = {1: [[{"type": "2BHK", "columns": [{"label": "FLAT CARPET AREA SQ.M", "sqm": 67.80, "sqft": None}]}]],
              2: [[{"type": "2 BHK", "columns": [{"label": "AREA AS PER RERA [SQ. MT.]", "sqm": 55.01, "sqft": None}]}]]}
    ask, _ = _plan_reader(monkeypatch, {1: "1ST FLOOR PLAN", 2: "UNIT PLAN - 2 BHK"}, {1: "floor_plan", 2: "floor_plan"},
                          heads, tables)
    out = await once.read_file(b"%PDF", tmp_path, ask)
    assert {im["page"]: im["configs"] for im in out["images"] if im["kind"] == "floor_plan"} == {1: ["2 BHK"], 2: ["2 BHK"]}


async def test_type_rows_take_the_brochures_one_home_type_on_the_plan_picture_too(tmp_path, monkeypatch):
    """Arvind Elan: "UNIT PLAN- TYPE- 4" pages, rows "TYPE - 4", and a brochure that sells 2 BHK only."""
    heads = {2: [{"title": "UNIT PLAN- TYPE- 4", "carpet_area": "59.89", "unit_label": "A: 201"}]}
    tables = {2: [[{"type": "TYPE - 4", "columns": [{"label": "RERA CARPET AREA (A)", "sqm": 59.89, "sqft": None}]}]]}
    ask, _ = _plan_reader(monkeypatch, {1: "Arvind Elan offers 2 BHK apartments at Kothrud", 2: "UNIT PLAN- TYPE- 4"},
                          {1: "lifestyle", 2: "floor_plan"}, heads, tables)
    out = await once.read_file(b"%PDF", tmp_path, ask)
    assert [im["configs"] for im in out["images"] if im["kind"] == "floor_plan"] == [["2 BHK"]]
    assert [(f["config"], f["value"]) for f in out["facts"] if f["key"] == "carpet_area"] == [("2 BHK", "645 sq ft")]


# ---- reading for less (owner, 2026-12-25: "Don't waste money. Get it economical") ------------------------------------------
def test_headings_are_read_only_when_the_table_does_not_say_which_home_each_plan_is():
    """Majestique Towers' 14 plan pages each cost a headings call and a table call, though every table row names its BHK."""
    named = [{"type": "3BHK A", "units": "101", "sqft": 983.3}]
    assert not once.needs_headings(named, "")
    assert once.needs_headings([], "")                                                       # nothing read: look again
    assert once.needs_headings([{"type": "2 BHK", "units": "F-08+09", "sqft": 700}], "")     # a joined plan
    assert once.needs_headings([{"type": "TYPE B - 2", "units": "B: 301", "sqft": 676}], "")  # type rows, home type unknown
    assert not once.needs_headings([{"type": "TYPE B - 2", "units": "B: 301", "sqft": 676}], "2 BHK")   # Arvind Elan


async def test_a_plan_page_whose_table_names_its_homes_costs_one_call(tmp_path, monkeypatch):
    rows = [[{"type": "3BHK A", "columns": [{"label": "FLAT CARPET AREA SQ.M", "sqm": 91.35, "sqft": None}]}]]
    ask, asked = _plan_reader(monkeypatch, {1: "TYPICAL FLOOR PLAN BUILDING D1"}, {1: "floor_plan"}, {}, {1: rows})
    prompts = []

    async def counting(images, prompt):
        prompts.append(prompt)
        return await ask(images, prompt)
    out = await once.read_file(b"%PDF", tmp_path, counting)
    assert once.HEADINGS not in prompts and prompts.count(once.AREAS) == 1
    assert [im["configs"] for im in out["images"] if im["kind"] == "floor_plan"] == [["3 BHK"]]


async def test_a_file_read_again_pays_only_for_answers_not_kept(monkeypatch):
    """The same page picture and prompt is answered from the store; an empty answer is never kept, so a page that gave
    nothing is asked again (Green Cove's 3 BHK)."""
    calls = []

    async def read_counted(images, prompt, models=(), timeout=0, thinking=""):
        calls.append((prompt, tuple(models)))
        return ({"rows": []} if prompt == once.AREAS else {"pages": [{"page": 1, "kind": "floor_plan"}]},
                {"model": models[0], "tokens_in": 1000, "tokens_out": 100})
    monkeypatch.setattr(once.gemini, "read_counted", read_counted)
    db = FakeDb()
    answers = db.get_collection(once.ANSWERS)
    for _ in range(2):
        cost = once.Cost(usd_inr=90.0)
        ask = once.asker(cost, answers)
        await ask([b"sheet"], "sort these pages")
        await ask([b"page1"], once.AREAS)
    assert [p for p, _ in calls] == ["sort these pages", once.AREAS, once.AREAS]
    assert cost.calls == 1 and cost.reused == 1


def test_page_facts_go_to_the_lite_model_and_tables_and_numbers_to_the_full_one():
    assert once.models_for(once.FACTS)[0] == once.llm.GEMINI_LITE_MODEL
    assert once.models_for(once.FACTS)[1:] == tuple(once.gemini.READ_MODELS)   # the full model if lite fails
    for prompt in (once.AREAS, once.HEADINGS, once.NUMBER, triage.PROMPT):
        assert tuple(once.models_for(prompt)) == tuple(once.gemini.READ_MODELS)


async def test_a_3d_view_of_a_flat_is_asked_only_for_its_heading(tmp_path, monkeypatch):
    """Majestique Towers pages 26 and 27, "2 BHK - 3D VIEW": no table, so the table read and its retry were wasted."""
    heads = {1: [{"title": "2 BHK - 3D VIEW", "carpet_area": None, "unit_label": None}]}
    ask, asked = _plan_reader(monkeypatch, {1: "2 BHK - 3D VIEW"}, {1: "floor_plan"}, heads, {})

    async def cgi(images, prompt):
        if images[0] == b"sheet":
            return {"pages": [{"page": 1, "kind": "floor_plan", "cgi": True}]}
        return await ask(images, prompt)
    out = await once.read_file(b"%PDF", tmp_path, cgi)
    assert asked == []
    assert [im["configs"] for im in out["images"] if im["kind"] == "floor_plan"] == [[]]   # no area printed: not a home type
