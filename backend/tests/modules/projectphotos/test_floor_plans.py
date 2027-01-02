"""Floor plans are their own kind in the photo data (owner 2026-12-24): never in the gallery, never main, shown in Floor plans."""
from datetime import datetime, timezone

import pytest

from app.modules.projectphotos import plans, service
from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, tzinfo=timezone.utc)
REGNO = "P52100012345"


async def _resolved(value):
    return value


@pytest.fixture
def db(monkeypatch):
    project = {"_id": REGNO, "name": "Sample Homes", "profile": {}}
    monkeypatch.setattr(service, "_primary", lambda db, regno: _resolved(project))
    monkeypatch.setattr(service, "_profile_pictures", lambda doc: [])
    monkeypatch.setattr(service, "_listing_pictures", lambda db, regno: _resolved([]))
    monkeypatch.setattr(service, "_image", lambda body: _resolved((b"image bytes", "https://builder.example/new.jpg")))
    monkeypatch.setattr(service, "_photo_image", lambda raw, regno, photo_id, kind="": {
        "url": f"/uploads/{photo_id}.webp", "small_url": f"/uploads/{photo_id}-small.webp", "width": 1200, "height": 800})
    monkeypatch.setattr(service, "gone", lambda url: False)
    return FakeDb()


def _body(**kw):
    return {"source": "builder_site", "source_url": "https://builder.example/project", "credit": "Builder",
            "kind": "real", "caption": "Tower view", "image_url": "https://builder.example/a.jpg", **kw}


@pytest.mark.asyncio
async def test_a_floor_plan_upload_keeps_its_unit_type_and_size_and_is_never_main(db):
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan", caption="", unit_type=" 2  BHK ", size_sqft="680"), "owner", NOW))["photo"]
    assert plan["kind"] == "floor_plan" and plan["main"] is False
    assert plan["unit_type"] == "2 BHK" and plan["size_sqft"] == 680 and plan["caption"] == "Floor plan"
    photo = (await service.upload(db, REGNO, _body(), "owner", NOW))["photo"]
    assert photo["main"] is True
    assert [p["id"] for p in await service.public_photos(db, REGNO)] == [photo["id"]]
    plans = await service.public_plans(db, REGNO)
    assert [p["id"] for p in plans] == [plan["id"]]
    assert plans[0]["alt"] == "2 BHK floor plan, 680 sq ft" and plans[0]["label"] == "2 BHK, 680 sq ft" and plans[0]["bhk"] == 2 and plans[0]["photo_kind"] == "floor_plan"
    assert (await service.main_photos(db, [REGNO]))[REGNO] == [{"url": photo["url"], "alt": "Tower view", "source": "manual"}]


@pytest.mark.asyncio
async def test_a_caption_opening_floor_plan_makes_an_upload_a_floor_plan(db):
    # the night photo run of 2026-12-25 sends plans as real or render with such captions
    plan = (await service.upload(db, REGNO, _body(kind="render", caption="Floor plan: 3 BHK Tower B"), "owner", NOW))["photo"]
    assert plan["kind"] == "floor_plan" and plan["main"] is False
    assert await service.public_photos(db, REGNO) == []
    assert plan["unit_type"] == "3 BHK" and plan["bhk"] == 3 and plan["tower"] == "Tower B"   # read from the caption
    assert (await service.public_plans(db, REGNO))[0]["label"] == "3 BHK, Tower B"


@pytest.mark.asyncio
async def test_unit_type_and_size_are_refused_on_a_photo_and_out_of_range_sizes_on_a_plan(db):
    with pytest.raises(service.ProjectPhotoError):
        await service.upload(db, REGNO, _body(unit_type="2 BHK"), "owner", NOW)
    with pytest.raises(service.ProjectPhotoError):
        await service.upload(db, REGNO, _body(kind="floor_plan", size_sqft=5), "owner", NOW)
    with pytest.raises(service.ProjectPhotoError):
        await service.upload(db, REGNO, _body(kind="floor_plan", taken_on="2026-12"), "owner", NOW)


@pytest.mark.asyncio
async def test_a_floor_plan_cannot_be_set_main(db):
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    with pytest.raises(service.ProjectPhotoError, match="plan cannot be the main"):
        await service.set_main(db, REGNO, plan["id"], "owner", NOW)


@pytest.mark.asyncio
async def test_labelling_the_main_photo_a_floor_plan_passes_main_to_the_next_photo_and_back(db):
    first = (await service.upload(db, REGNO, _body(caption="Unit layout"), "owner", NOW))["photo"]
    second = (await service.upload(db, REGNO, _body(caption="Clubhouse"), "owner", NOW))["photo"]
    out = await service.label(db, REGNO, first["id"], {"kind": "floor_plan", "unit_type": "1 BHK", "size_sqft": 450}, "owner", NOW)
    assert out["unit_type"] == "1 BHK" and out["size_sqft"] == 450
    items = {p["id"]: p for p in (await service.list_photos(db, REGNO))["items"]}
    assert items[first["id"]]["main"] is False and items[second["id"]]["main"] is True
    assert items[first["id"]]["kind"] == "floor_plan"
    # back to a photo: the plan facts go, and the main stays where it is
    back = await service.label(db, REGNO, first["id"], {"kind": "real"}, "owner", NOW)
    assert back["unit_type"] is None and back["size_sqft"] is None


@pytest.mark.asyncio
async def test_ordering_with_a_plan_first_still_leads_with_a_photo(db):
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    photo = (await service.upload(db, REGNO, _body(), "owner", NOW))["photo"]
    await service.reorder(db, REGNO, [plan["id"], photo["id"]], "owner", NOW)
    items = {p["id"]: p for p in (await service.list_photos(db, REGNO))["items"]}
    assert items[photo["id"]]["main"] is True and items[plan["id"]]["main"] is False


@pytest.mark.asyncio
async def test_removing_the_main_photo_never_makes_a_plan_main(db):
    photo = (await service.upload(db, REGNO, _body(), "owner", NOW))["photo"]
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    await service.remove(db, REGNO, photo["id"], "owner", NOW)
    items = {p["id"]: p for p in (await service.list_photos(db, REGNO))["items"]}
    assert items[plan["id"]]["main"] is False


def _row(pid, caption, kind="real", main=False, order=0, status="live"):
    return {"_id": pid, "id": pid, "regno": REGNO, "url": f"/uploads/{pid}.webp", "kind": kind, "caption": caption,
            "main": main, "order": order, "status": status, "taken_on": "2026-11" if kind == "real" else None}


async def _night_run(db):
    """The night photo run of 2026-12-25: plans uploaded as photos, before the kind existed."""
    coll = db.get_collection(service.PHOTOS)
    for row in (_row("a" * 32, "Floor plan: 2 BHK, Tower A", main=True, order=0), _row("b" * 32, "Tower A", order=1),
                _row("c" * 32, "Typical floor plan, Tower B", kind="render", order=2), _row("d" * 32, "Master plan", order=3),
                _row("e" * 32, "Unit plan 3 BHK", status="removed", order=4), _row("f" * 32, "Floor plan of the clubhouse lawn", order=5),
                {**_row("9" * 32, "Unit plan 1 BHK", kind="unknown", order=6), "managed": False}):
        await coll.insert_one(row)
    await db.get_collection(service.SETTINGS).insert_one({"_id": REGNO, "curated": True})
    return coll


@pytest.mark.asyncio
async def test_the_list_to_move_reads_each_caption_and_leaves_hidden_and_reader_pictures_out(db):
    await _night_run(db)
    rows = {r["id"][0]: r for r in await service.plan_rows(db)}
    assert set(rows) == {"a", "c", "d", "f"}   # e is hidden; 9 is the builder-site reader's own, which is only reported
    assert (rows["a"]["kind"], rows["a"]["plan_type"], rows["a"]["unit_type"], rows["a"]["tower"]) == ("floor_plan", "unit", "2 BHK", "Tower A")
    assert (rows["c"]["kind"], rows["c"]["plan_type"], rows["c"]["tower"]) == ("floor_plan", "typical_floor", "Tower B")
    assert rows["d"]["kind"] == "master_plan"
    assert await service.plan_rows(db, "P52100099999") == []


@pytest.mark.asyncio
async def test_the_move_changes_only_reviewed_pictures_once_and_can_be_undone(db):
    coll = await _night_run(db)
    ids = {k: k * 32 for k in "abcdef"}
    # the clubhouse lawn was not marked ok; the picture of "c" says Tower C, whatever its caption said
    out = await service.move_plans(db, {ids["a"]: {}, ids["c"]: {"tower": "Tower C"}, ids["d"]: {}, ids["e"]: {}}, "script", NOW)
    assert out["projects"] == 1 and out["plans"] == 3 and out["moved"][REGNO]["photos"] == [ids["a"], ids["c"], ids["d"]]
    rows = {d["id"][0]: d for d in await coll.find({}).to_list(None)}
    assert rows["a"]["kind"] == "floor_plan" and rows["a"]["main"] is False and rows["a"]["taken_on"] is None
    assert rows["a"]["unit_type"] == "2 BHK" and rows["a"]["bhk"] == 2 and rows["a"]["migrated_from"] == "Floor plan: 2 BHK, Tower A"
    assert rows["c"]["tower"] == "Tower C" and rows["d"]["kind"] == "master_plan"
    assert rows["b"]["main"] is True   # the first photo left takes the main place
    assert rows["f"]["kind"] == "real" and rows["e"]["kind"] == "real"
    assert [rows[k]["order"] for k in "abcd"] == [0, 1, 2, 3]

    again = await service.move_plans(db, {ids["a"]: {}, ids["c"]: {}, ids["d"]: {}}, "script", NOW)
    assert again == {"projects": 0, "plans": 0, "moved": {}}

    await service.revert(db, out["moved"][REGNO]["change_id"], "owner", NOW)
    back = await coll.find_one({"id": ids["a"]})
    assert back["kind"] == "real" and back["main"] is True


@pytest.mark.asyncio
async def test_one_bad_value_in_the_reviewed_list_moves_nothing(db):
    coll = await _night_run(db)
    with pytest.raises(service.ProjectPhotoError):
        await service.move_plans(db, {"a" * 32: {}, "c" * 32: {"size_sqft": "big"}}, "script", NOW)
    assert {d["kind"] for d in await coll.find({}).to_list(None)} == {"real", "render", "unknown"}


@pytest.mark.asyncio
async def test_a_plan_caption_left_unmoved_is_still_kept_out_of_the_gallery_and_named_for_the_pages(db):
    coll = db.get_collection(service.PHOTOS)
    await coll.insert_one(_row("a" * 32, "Floor plan: 2 BHK", main=True))
    await coll.insert_one(_row("b" * 32, "Tower A", order=1))
    await db.get_collection(service.SETTINGS).insert_one({"_id": REGNO, "curated": True})
    assert [p["id"] for p in await service.public_photos(db, REGNO)] == ["b" * 32]
    assert [p["id"] for p in await service.public_plans(db, REGNO)] == ["a" * 32]
    assert (await service.hidden_urls(db, [REGNO]))[REGNO] == {"/uploads/" + "a" * 32 + ".webp"}
    assert REGNO not in await service.main_photos(db, [REGNO]) or \
        all("a" * 32 not in p["url"] for p in (await service.main_photos(db, [REGNO]))[REGNO])


@pytest.mark.asyncio
async def test_the_page_lists_the_owners_plans_first_then_the_builders_each_once(db):
    from app.modules.areastats.pages import with_owner_plans
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan", caption="", unit_type="3 BHK"), "owner", NOW))["photo"]
    builder = [{"url": "/uploads/builder/plan.webp", "alt": "Builder plan"}, {"url": plan["url"], "alt": "same file"}]
    out = await with_owner_plans(db, REGNO, builder)
    assert [p["url"] for p in out] == [plan["url"], "/uploads/builder/plan.webp"]
    assert out[0]["label"] == "3 BHK"


def test_the_studio_tools_take_the_floor_plan_kind_with_its_unit_type_and_size():
    from app.modules.assistant.photos import LabelBody, PhotoBody
    from app.modules.assistant.remote import PHOTO_SCHEMAS
    body = PhotoBody(source="own_photo", credit="Avasetu", kind="floor_plan", unit_type="2 BHK", size_sqft=680)
    assert body.kind == "floor_plan" and body.size_sqft == 680
    assert LabelBody(kind="floor_plan").model_dump(exclude_unset=True) == {"kind": "floor_plan"}
    assert PhotoBody(source="own_photo", credit="A", kind="master_plan").kind == "master_plan"
    for tool in ("photo_upload", "photo_label"):
        props = PHOTO_SCHEMAS[tool]["properties"]
        assert "floor_plan" in props["kind"]["enum"] and {"unit_type", "size_sqft"} <= set(props)


@pytest.mark.parametrize("caption,want", [
    ("Floor plan: 2 BHK, Tower A", ("floor_plan", "unit", "2 BHK", "Tower A", None)),
    ("floor plan - 3bhk 1,120 sq ft", ("floor_plan", "unit", "3 BHK", None, 1120)),
    ("Typical floor plan, Wing B", ("floor_plan", "typical_floor", None, "Wing B", None)),
    ("Studio layout", ("floor_plan", "unit", "Studio", None, None)),
    ("2 BHK with study unit plan", ("floor_plan", "unit", "2 BHK with study", None, None)),
    ("Master plan", ("master_plan", None, None, None, None)),
    ("Master layout plan", ("master_plan", None, None, None, None)),
    ("Site plan of phase 2", ("site_plan", None, None, None, None)),
])
def test_a_caption_says_which_plan_it_is_and_of_what(caption, want):
    got = plans.read_caption(caption)
    assert tuple(got.get(k) for k in ("kind", "plan_type", "unit_type", "tower", "size_sqft")) == want


@pytest.mark.parametrize("caption", ["Tower A", "Planned clubhouse", "2 BHK living room", "The third floor lobby", "", None])
def test_a_photo_caption_names_no_plan(caption):
    assert plans.read_caption(caption) == {}


def test_a_picture_from_the_builder_site_reader_stays_a_photo_until_the_owner_relabels_it():
    assert plans.is_photo({"kind": "unknown", "managed": False, "caption": "Floor plan: 2 BHK"})
    assert not plans.is_photo({"kind": "floor_plan", "managed": False, "caption": "x"})


@pytest.mark.asyncio
async def test_a_master_plan_sits_after_the_floor_plans_and_is_never_a_photo(db):
    master = (await service.upload(db, REGNO, _body(kind="master_plan", caption=""), "owner", NOW))["photo"]
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan", unit_type="2 BHK", caption=""), "owner", NOW))["photo"]
    photo = (await service.upload(db, REGNO, _body(), "owner", NOW))["photo"]
    assert master["caption"] == "Master plan" and master["main"] is False and photo["main"] is True
    listed = await service.list_photos(db, REGNO)
    assert listed["groups"] == {"photos": [photo["id"]], "floor_plans": [plan["id"]], "site_plans": [master["id"]]}
    assert [(p["photo_kind"], p["label"]) for p in await service.public_plans(db, REGNO)] == [("floor_plan", "2 BHK"), ("master_plan", "Master plan")]
    from app.modules.areastats.pages import with_owner_plans
    shown = await with_owner_plans(db, REGNO, [{"url": "/uploads/builder.webp"}])
    assert [p["url"] for p in shown] == [plan["url"], "/uploads/builder.webp", master["url"]]


@pytest.mark.asyncio
async def test_plans_do_not_use_up_the_photo_limit_and_each_section_has_its_own(db, monkeypatch):
    monkeypatch.setitem(service.CAPS, "photos", 1)
    monkeypatch.setitem(service.CAPS, "floor_plans", 1)
    await service.upload(db, REGNO, _body(), "owner", NOW)
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    with pytest.raises(service.ProjectPhotoError, match="limit of 1 floor plans"):
        await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW)
    with pytest.raises(service.ProjectPhotoError, match="limit of 1 photos"):
        await service.upload(db, REGNO, _body(), "owner", NOW)
    with pytest.raises(service.ProjectPhotoError, match="limit of 1 photos"):
        await service.label(db, REGNO, plan["id"], {"kind": "real", "caption": "Lobby"}, "owner", NOW)


@pytest.mark.asyncio
async def test_the_plans_are_ordered_apart_from_the_photos(db):
    a = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]["id"]
    photo = (await service.upload(db, REGNO, _body(), "owner", NOW))["photo"]["id"]
    b = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]["id"]
    await service.reorder(db, REGNO, [b, a], "owner", NOW)
    assert [p["id"] for p in await service.public_plans(db, REGNO)] == [b, a]
    items = {p["id"]: p for p in (await service.list_photos(db, REGNO))["items"]}
    assert items[photo]["main"] is True and (items[b]["section_order"], items[a]["section_order"]) == (0, 1)
    with pytest.raises(service.ProjectPhotoError):
        await service.reorder(db, REGNO, [a], "owner", NOW)


@pytest.mark.asyncio
async def test_a_plan_the_owner_hid_does_not_come_back_from_the_builders_plans(db):
    from app.modules.areastats.pages import with_owner_plans
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    await service.remove(db, REGNO, plan["id"], "owner", NOW)
    assert await with_owner_plans(db, REGNO, [{"url": plan["url"]}]) == []


def test_a_plan_is_saved_sharper_than_a_photo(monkeypatch):
    asked = []
    monkeypatch.setattr(service, "keep_photo", lambda raw, folder, pid, **kw: asked.append(kw.get("quality")) or
                        {"url": "u", "small_url": "s", "width": 1, "height": 1})
    for kind in ("real", "floor_plan", "master_plan"):
        service._photo_image(b"x", REGNO, "a" * 32, kind)
    assert asked == [None, service.PLAN_QUALITY, service.PLAN_QUALITY]


@pytest.mark.asyncio
async def test_a_buyer_who_asks_for_plans_is_sent_the_owners_first(db):
    from app.modules.areastats import materials
    coll = db.get_collection("projects")
    await coll.insert_one({"_id": REGNO, "regno": REGNO, "name": "Sample Homes", "page_slug": "sample-homes", "promoter": "B",
                           "completion_now": "2029-06-30", "locality": "wagholi"})
    assert (await materials.for_page(db, "sample-homes", NOW))["plans"] == []
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan"), "owner", NOW))["photo"]
    got = await materials.for_page(db, "sample-homes", NOW, site="https://x")
    assert got["plans"] == ["https://x" + plan["url"]]
    assert await materials.want(db, "sample-homes", NOW) is False   # the page has one: no search for a brochure


def test_the_script_moves_only_rows_marked_ok(tmp_path):
    from scripts.move_floor_plans import reviewed
    f = tmp_path / "plans.csv"
    f.write_text("id,kind,plan_type,unit_type,tower,size_sqft,verdict\naa,floor_plan,unit,2 BHK,,680,OK\nbb,floor_plan,,,,,wrong type\ncc,site_plan,,,,,\n")
    assert reviewed(str(f)) == {"aa": {"kind": "floor_plan", "plan_type": "unit", "unit_type": "2 BHK", "tower": "", "size_sqft": "680"}}


@pytest.mark.asyncio
async def test_the_report_lists_the_readers_photos_that_look_like_plans_and_changes_nothing(db, tmp_path, monkeypatch):
    from PIL import Image, ImageDraw
    from scripts import move_floor_plans as script
    monkeypatch.setattr(service, "UPLOADS", tmp_path)
    drawing = Image.new("RGB", (900, 700), "white")
    pen = ImageDraw.Draw(drawing)
    for x in range(100, 801, 140):
        pen.line([x, 80, x, 620], fill="black", width=8)
    for y in range(80, 621, 180):
        pen.line([100, y, 800, y], fill="black", width=8)
    drawing.save(tmp_path / "drawn.webp")
    Image.new("RGB", (900, 700), (90, 140, 200)).save(tmp_path / "tower.webp")
    photos = [{"path": "tower.webp", "alt": "Tower"}, {"path": "drawn.webp", "alt": "Sample Homes"}, {"path": "gone.webp", "alt": "2 BHK floor plan"},
              {"path": "hid.webp", "alt": "Master plan"}]
    await db.get_collection("projects").insert_one({"_id": REGNO, "name": "Sample Homes", "profile": {"photos": photos}})
    await db.get_collection(service.PHOTOS).insert_one({**_row("a" * 32, "x", status="removed"), "url": "/uploads/hid.webp"})
    before = [dict(d) for d in db.get_collection(service.PHOTOS).docs]
    found = await script.report(db)
    assert [(r["why"], r["page"].rsplit("/", 1)[-1]) for r in found] == [("how it looks", "drawn.webp"), ("its words", "gone.webp")]
    assert db.get_collection(service.PHOTOS).docs == before


def test_a_credit_loses_its_own_photo_or_plan_word_so_the_page_never_says_it_twice():
    # the night run of 2026-12-25 credited Riverdale Grove's duplex plans "Plan: Duville Estates"
    assert service._credit("Plan: Duville Estates") == "Duville Estates"
    assert service._credit("Photo: Plan: Duville Estates") == "Duville Estates"
    assert service._credit("photo: abodes.thestrand.in") == "abodes.thestrand.in"
    assert service._credit("Planet Homes") == "Planet Homes"
    assert service._credit("Plan:") is None


@pytest.mark.parametrize("facts,caption,said", [
    # the live cards of 2026-12-25 said every fact twice: "3 BHK, Tower 1 and 2: 3 BHK, Tower 1 and 2, Unit 4 (...)"
    ({"unit_type": "3 BHK", "tower": "Tower 1 and 2"}, "Floor plan: 3 BHK, Tower 1 and 2, Unit 4 (room sizes only)", "3 BHK, Tower 1 and 2, Unit 4 (room sizes only)"),
    ({"unit_type": "2 BHK B", "tower": "W8"}, "Floor plan: 2 BHK B, wing W8 (room sizes in metres)", "2 BHK B, wing W8 (room sizes in metres)"),
    ({"unit_type": "2 BHK", "tower": "Tower A3", "size_sqft": 708}, "Floor plan: 2 BHK, Tower A3 unit 1, 708.26 sq ft RERA carpet", "2 BHK, Tower A3 unit 1, 708.26 sq ft RERA carpet"),
    ({"tower": "Tower 7", "plan_type": "typical_floor"}, "Floor plan: typical floor of Tower 7 (two 3 BHK and two 2 BHK homes)", "Typical floor of Tower 7 (two 3 BHK and two 2 BHK homes)"),
    # what the caption leaves out is still said, once
    ({"unit_type": "3 BHK", "tower": "Tower B"}, "Floor plan: 3 BHK, corner home", "3 BHK, corner home, Tower B"),
    ({"unit_type": "3 BHK", "tower": "Tower B"}, "Floor plan: corner home", "3 BHK, Tower B: corner home"),
    # a longer number is another tower or home, not this one
    ({"unit_type": "3 BHK", "tower": "Tower 1"}, "Floor plan: 3 BHK, near Tower 12", "3 BHK, near Tower 12, Tower 1"),
])
def test_a_plans_line_says_each_fact_once(facts, caption, said):
    assert plans.label({"kind": "floor_plan", "caption": caption, **facts}) == said


@pytest.mark.asyncio
async def test_a_typical_floor_of_several_home_types_is_under_none_of_them(db):
    caption = "Floor plan: typical floor of Tower 7 (two 3 BHK and two 2 BHK homes)"
    assert plans.read_caption(caption)["unit_type"] is None
    assert plans.read_caption("Floor plan: 2 BHK, typical floor of wing W8 (2 BHK B and 2 BHK C homes)")["unit_type"] == "2 BHK"
    # one saved as "3 BHK" before this rule is put right as the page reads it
    await db.get_collection(service.SETTINGS).insert_one({"_id": REGNO, "curated": True})
    await db.get_collection(service.PHOTOS).insert_one({**_row("a" * 32, caption), "kind": "floor_plan", "plan_type": "typical_floor",
                                                        "unit_type": "3 BHK", "bhk": 3, "tower": "Tower 7"})
    shown = (await service.public_plans(db, REGNO))[0]
    assert (shown["unit_type"], shown["bhk"], shown["alt"]) == (None, None, "Typical floor plan, Tower 7")
