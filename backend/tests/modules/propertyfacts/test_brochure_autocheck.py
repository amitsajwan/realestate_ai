"""The automatic brochure check (owner, 2026-12-29: "How can we automate it, like the human approval touch you did"): what the
hand check of 2026-12-29 kept off is kept off by rule or by the look at the whole page, a picture or fact is ticked only when
the rules and the look agree, and anything unsure waits for a person. Every decision is in the change ledger as `auto`."""
from datetime import datetime, timedelta

from app.modules.areastats import budget
from app.modules.assistant import allowlist, brochure_checks, remote
from app.modules.propertyfacts import brochure as br
from app.modules.propertyfacts import brochure_autocheck as ac
from app.modules.propertyfacts import brochure_once as once
from app.modules.propertyfacts import health
from app.platform import gemini

from ..fakes import FakeDb

NOW = datetime(2026, 12, 29, 6, 0)
REGNO = "P52100080254"


def fact(key, value, quote="", config="", state="pending", _id="f1", page=5):
    return {"id": _id, "key": key, "value": value, "quote": quote, "config": config, "page": page, "state": state}


# ---- the rules, on what the hand check of 2026-12-29 kept off ------------------------------------------------------------
def test_a_carpet_figure_with_no_unit_is_kept_off_as_it_could_be_square_metres():
    # Godrej Woodsville's "2 BHK UNIT PLAN: 62.77"
    assert ac.carpet_rule(fact("carpet_area", "62.77", "2 BHK UNIT PLAN: 62.77", "2 BHK"), [])[0] == "dropped"


def test_a_size_not_printed_as_carpet_or_naming_no_home_is_kept_off():
    # Pratik Nagar's switch board schedule, Aros's "Area statement" for a 3 RLK
    assert ac.carpet_rule(fact("carpet_area", "1257 SQ.FT", "3BHK_XXL_1257 SQ.FT, SWITCH BOARD SCHEDULE", "3 BHK"), [])[0] == "dropped"
    assert ac.carpet_rule(fact("carpet_area", "963 sq ft", "RERA carpet: 963 sq ft", ""), [])[0] == "dropped"


def test_a_size_with_the_balcony_in_it_is_kept_off():
    # Palladio Presidential: RERA carpet plus the enclosed balcony
    out = ac.carpet_rule(fact("carpet_area", "1450 sq ft", "RERA Carpet + Encl. Balcony: 1450 sq ft", "3 BHK"), [])
    assert out[0] == "dropped" and "balcony" in out[1]


def test_a_home_type_the_brochure_does_not_sell_waits_for_the_builder():
    # JAI: the cover sells 1 & 2 BHK, page 22 calls flats 701-704 3 BHK
    facts = [fact("configurations", "1 & 2 BHK", _id="f2", page=1)]
    out = ac.carpet_rule(fact("carpet_area", "1109 SQ.FT", "CARPET AREA - 1109 SQ.FT", "3 BHK"), facts)
    assert out[0] == "pending" and "builder" in out[1]
    assert ac.carpet_rule(fact("carpet_area", "800 sq ft", "CARPET AREA - 800 SQ.FT", "2 BHK"), facts) is None


def test_a_carpet_area_printed_as_carpet_passes_the_rules():
    assert ac.carpet_rule(fact("carpet_area", "1296 sq ft", "RERA Carpet: 1296 sq ft", "5 BHK"), []) is None


def test_a_list_with_headings_or_captions_read_as_items_is_kept_off():
    # Livience Unione page 21
    livience = fact("amenities", ["EXPERIENCES", "GROUND LEVEL", "CRICKET PITCH WITH OUTDOOR PERGOLA SIT-OUTS", "Artists’ impression"])
    assert ac.list_rule(livience)[0] == "dropped"


def test_a_list_cut_mid_sentence_is_kept_off():
    # Altura page 20, and Dosti's specifications cut at 120 characters
    assert ac.list_rule(fact("amenities", ["are designed around", "2 Branded Elevators of", "Yoga Deck"]))[0] == "dropped"
    dosti = fact("specifications", ["KITCHEN: Kitchen platform with marble support, 4 Ft. (2 Ft. x 2 Ft. tiles) dado of"])
    assert ac.list_rule(dosti)[0] == "dropped"


def test_a_specification_paired_with_a_room_name_is_kept_off():
    # Magnus page 16: "Windows: BALCONY"
    magnus = fact("specifications", ["Flooring: 1800 X 1200 MM Marble finish vitrified flooring tiles", "Windows: BALCONY"])
    assert ac.list_rule(magnus)[0] == "dropped"


def test_an_amenities_list_that_is_mostly_building_services_is_kept_off_and_one_with_a_few_is_not():
    services = fact("amenities", ["Anti-termite treatment", "DG backup for lifts", "CCTV in common areas", "Rainwater harvesting",
                                  "Swimming pool"])
    out = ac.list_rule(services)
    assert out[0] == "dropped" and "4 of its 5" in out[1]
    some = fact("amenities", ["Swimming pool", "Gymnasium", "Yoga deck", "Kids play area", "Clubhouse", "CCTV in common areas"])
    assert ac.list_rule(some) is None


def test_a_page_labelled_stock_or_another_project_keeps_its_picture_off():
    im = {"id": "i4", "page": 4, "kind": "render"}
    assert ac.image_rule(im, {"kind": "lifestyle"})[0] == "dropped"
    assert ac.image_rule(im, {"kind": "render", "other_project": True})[0] == "dropped"
    assert ac.image_rule(im, {"kind": "render", "note": "pool render, stock image tag"})[0] == "dropped"
    assert ac.image_rule(im, {"kind": "render", "cgi": True, "note": "tower render"}) is None


def test_the_carpet_table_must_agree_when_it_has_the_home_type():
    rows = [{"type": "3 BHK", "sqft": 1076.0, "sqft_max": 1109.0}]
    assert ac.table_agrees(fact("carpet_area", "1076-1109 sq ft", config="3 BHK"), rows) is True
    assert ac.table_agrees(fact("carpet_area", "1250 sq ft", config="3 BHK"), rows) is False
    assert ac.table_agrees(fact("carpet_area", "800 sq ft", config="2 BHK"), rows) is None


# ---- what the look at the whole page decides -------------------------------------------------------------------------
def test_a_page_mixing_a_stock_photo_with_a_render_is_kept_off_and_a_clean_own_page_is_ticked():
    clean = {"own": True, "stock": False, "mixed": False, "marked": False, "other_project": False, "fitout": False,
             "reason": "Wing A render, artist's impression"}
    assert ac.image_verdict(clean) == ("confirmed", "Wing A render, artist's impression")
    assert ac.image_verdict({**clean, "mixed": True})[0] == "dropped"     # Supreme Towers pages 22-29, Unity Towers page 2
    assert ac.image_verdict({**clean, "fitout": True})[0] == "dropped"    # VJ IndiWorks' sample office layouts
    assert ac.image_verdict({**clean, "own": None})[0] == "pending"
    assert ac.image_verdict({"own": True})[0] == "pending"                # it did not say it saw no stock
    assert ac.image_verdict(None)[0] == "pending"


def test_a_fact_is_ticked_only_when_printed_as_read_for_this_project_with_no_problem():
    ok = {"printed": True, "this_project": True, "problems": []}
    assert ac.fact_verdict(ok)[0] == "confirmed"
    assert ac.fact_verdict({**ok, "printed": False})[0] == "dropped"
    assert ac.fact_verdict({**ok, "this_project": False})[0] == "dropped"
    assert ac.fact_verdict({**ok, "problems": ["building services listed as amenities"]})[0] == "pending"
    assert ac.fact_verdict({"printed": None})[0] == "pending"


# ---- a whole kit -----------------------------------------------------------------------------------------------------
def kit_doc(**over):
    doc = {"_id": "k1", "listing_id": f"site:{REGNO}", "sha256": "aa" * 32, "status": "done", "uploaded_at": NOW,
           "registration": {"status": "verified", "rera_no": REGNO},
           "images": [{"id": "i3", "page": 3, "kind": "render", "state": "pending"},
                      {"id": "i4", "page": 4, "kind": "render", "state": "pending"},
                      {"id": "i9", "page": 9, "kind": "floor_plan", "state": "pending"},
                      {"id": "i12", "page": 12, "kind": "floor_plan", "state": "confirmed"},
                      {"id": "i20", "page": 20, "kind": "location_map", "state": "pending"}],
           "facts": [fact("carpet_area", "62.77", "2 BHK UNIT PLAN: 62.77", "2 BHK", _id="f1", page=9),
                     fact("carpet_area", "650 sq ft", "RERA carpet: 650 sq ft", "2 BHK", _id="f2", page=9),
                     fact("amenities", ["Swimming pool", "Gymnasium", "Clubhouse"], _id="f3", page=7),
                     fact("promoter", "Ketan", _id="f4", page=1)]}
    doc.update(over)
    return doc


READING = {"labels": {"3": {"kind": "render", "cgi": True}, "4": {"kind": "lifestyle"}, "9": {"kind": "floor_plan"}},
           "area_rows": [{"type": "2 BHK", "sqft": 650.0}]}


def answers(prompt):
    if "page 3" in prompt:
        return {"own": True, "stock": False, "mixed": False, "marked": False, "other_project": False, "fitout": False,
                "reason": "the tower, artist's impression"}
    if "page 9" in prompt and "floor plan" in prompt and "From page 9 the website" in prompt:
        return {"own": None, "stock": False, "mixed": False, "marked": False, "reason": "too small to read"}
    return {"printed": True, "this_project": True, "problems": []}


class Kits:
    def __init__(self):
        self.calls = []

    async def check(self, kit_id, item, item_id, state, by, note=""):
        self.calls.append((item, item_id, state, by, note))
        return {"change_id": "c"}


async def test_a_kit_is_ticked_kept_off_and_left_as_a_person_would_and_only_pending_page_items_are_touched():
    kits, asked = Kits(), []

    async def ask(images, prompt):
        asked.append(prompt)
        return answers(prompt)
    counts = await ac.run(kits, kit_doc(), READING, b"%PDF", ask, lambda pdf, n, side: b"page", "Ketan Heights")
    decided = {(c[0], c[1]): c[2] for c in kits.calls}
    assert decided == {("image", "i3"): "confirmed", ("image", "i4"): "dropped", ("fact", "f1"): "dropped",
                       ("fact", "f2"): "confirmed", ("fact", "f3"): "confirmed"}
    assert counts == {"confirmed": 3, "dropped": 2, "pending": 1}             # the unsure floor plan waits
    assert all(c[3] == "auto" and c[4].startswith("Page ") for c in kits.calls)
    assert all("Ketan Heights" in p for p in asked) and len(asked) == 4       # the stock page and the unit-less size cost nothing


async def test_with_the_model_stopped_the_rules_still_keep_items_off_and_the_rest_waits():
    kits = Kits()

    async def ask(images, prompt):
        raise ac.Stop()
    counts = await ac.run(kits, kit_doc(), READING, b"%PDF", ask, lambda pdf, n, side: b"page")
    assert {(c[1], c[2]) for c in kits.calls} == {("i4", "dropped"), ("f1", "dropped")}
    assert counts == {"confirmed": 0, "dropped": 2, "pending": 4}


async def test_a_brochure_with_another_number_is_never_checked():
    kits = Kits()

    async def ask(images, prompt):
        return answers(prompt)
    await ac.run(kits, kit_doc(registration={"status": "unverified", "rera_no": REGNO}), READING, b"%PDF", ask,
                 lambda pdf, n, side: b"page")
    assert kits.calls == []


# ---- in the reader, with the ledger, the spot check and Health ---------------------------------------------------------
def stored_reading():
    return {"pages": 12, "image_only_pages": [], "labels": READING["labels"], "numbers": [REGNO], "area_rows": READING["area_rows"],
            "images": [{"id": "i3", "page": 3, "kind": "render", "state": "pending", "configs": []},
                       {"id": "i4", "page": 4, "kind": "render", "state": "pending", "configs": []}],
            "facts": [{"key": "carpet_area", "value": "62.77", "page": 9, "quote": "2 BHK UNIT PLAN: 62.77", "config": "2 BHK", "by": "vision"},
                      {"key": "carpet_area", "value": "650 sq ft", "page": 9, "quote": "RERA carpet: 650 sq ft", "config": "2 BHK", "by": "vision"}]}


async def reader(tmp_path, monkeypatch, gemini_answer):
    async def verified(clients, rera, name="", now=None, others=()):
        return {"status": "verified", "rera_no": rera, "note": "ok"}
    monkeypatch.setattr(br, "check_registration", verified)

    async def no_refresh(self, reg):
        return None
    monkeypatch.setattr(br.Brochures, "_refresh_page", no_refresh)
    monkeypatch.setattr(once, "page_jpeg", lambda *a: b"page")
    monkeypatch.setattr(gemini, "read_counted", gemini_answer)
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "JAI",
                                                    "profile": {"brochure_links": ["https://associatedrecons.com/JAI.pdf"]}})

    async def read(data, folder, ask):
        return stored_reading()

    async def download(url):
        return b"%PDF-1.7 jai"
    kits = br.Brochures(db, tmp_path, now=lambda: NOW)
    reads = once.BrochureReads(db, tmp_path, kits, now=lambda: NOW, read=read, download=download, check=ac.run)
    await reads.sweep()
    assert await reads.run_once()
    return db, kits


async def test_the_reader_checks_a_new_brochure_and_every_decision_can_be_listed_and_undone(tmp_path, monkeypatch):
    async def gemini_answer(images, prompt, models=(), timeout=0, thinking=""):
        return answers(prompt), {"model": "gemini-2.5-flash", "tokens_in": 1000, "tokens_out": 50}
    db, kits = await reader(tmp_path, monkeypatch, gemini_answer)
    kit = await db.get_collection("brochures").find_one({})
    assert {im["id"]: im["state"] for im in kit["images"]} == {"i3": "confirmed", "i4": "dropped"}
    assert [f["state"] for f in kit["facts"]] == ["dropped", "confirmed"]
    assert {im["checked_by"] for im in kit["images"]} == {"auto"}
    day = await budget.today(db, NOW)
    assert day["gemini_inr"] > 0                                                # the looks are on the day's budget

    spot = (await brochure_checks.brochure_checks_auto(24, 100, None, kits))["items"]
    assert {(s["id"], s["state"]) for s in spot} == {("i3", "confirmed"), ("i4", "dropped"), ("f1", "dropped"), ("f2", "confirmed")}
    assert all(s["project"] == "JAI" and s["why"].startswith("Page ") and s["change_id"] for s in spot)
    assert await kits.auto_counts() == (2, 2)
    row = health.brochure_row(0, 0, *await kits.auto_counts())
    assert row["status"] == "ok" and "ticked 2 and kept off 2" in row["text"]

    i3 = next(s for s in spot if s["id"] == "i3")
    await kits.undo_check(i3["change_id"], "owner")
    kit = await db.get_collection("brochures").find_one({})
    assert next(im for im in kit["images"] if im["id"] == "i3")["state"] == "pending"
    assert await kits.auto_counts() == (1, 2)


async def test_with_no_credit_the_reader_still_keeps_off_by_rule_and_leaves_the_rest(tmp_path, monkeypatch):
    async def gemini_answer(images, prompt, models=(), timeout=0, thinking=""):
        raise gemini.GeminiError("HTTP 429 quota")
    db, kits = await reader(tmp_path, monkeypatch, gemini_answer)
    kit = await db.get_collection("brochures").find_one({})
    assert {im["id"]: im["state"] for im in kit["images"]} == {"i3": "pending", "i4": "dropped"}
    assert [f["state"] for f in kit["facts"]] == ["dropped", "pending"]
    job = await db.get_collection("brochure_jobs").find_one({})
    assert job["status"] == "done"                                               # the kit stands either way


def test_the_assistant_may_list_the_automatic_checks_for_a_spot_check():
    assert allowlist.find("GET", "/assistant/brochure-checks/auto").action == "brochure_checks_auto"
    tool = next(t for t in remote.tools() if t["name"] == "brochure_checks_auto")
    assert "undo" in tool["description"]
