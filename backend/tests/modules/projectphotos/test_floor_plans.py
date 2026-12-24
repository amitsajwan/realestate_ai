"""Floor plans are their own kind in the photo data (owner 2026-12-24): never in the gallery, never main, shown in Floor plans."""
from datetime import datetime, timezone

import pytest

from app.modules.projectphotos import service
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
    monkeypatch.setattr(service, "_photo_image", lambda raw, regno, photo_id: {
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
    plans = await service.public_floor_plans(db, REGNO)
    assert [p["id"] for p in plans] == [plan["id"]]
    assert plans[0]["alt"] == "2 BHK, 680 sq ft" and plans[0]["photo_kind"] == "floor_plan"
    assert (await service.main_photos(db, [REGNO]))[REGNO] == [{"url": photo["url"], "alt": "Tower view", "source": "manual"}]


@pytest.mark.asyncio
async def test_a_caption_opening_floor_plan_makes_an_upload_a_floor_plan(db):
    # the night photo run of 2026-12-25 sends plans as real or render with such captions
    plan = (await service.upload(db, REGNO, _body(kind="render", caption="Floor plan: 3 BHK Tower B"), "owner", NOW))["photo"]
    assert plan["kind"] == "floor_plan" and plan["main"] is False
    assert await service.public_photos(db, REGNO) == []
    assert (await service.public_floor_plans(db, REGNO))[0]["alt"] == "3 BHK Tower B"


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
    with pytest.raises(service.ProjectPhotoError, match="floor plan cannot be the main"):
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


@pytest.mark.asyncio
async def test_the_move_makes_every_existing_plan_its_own_kind_once_and_can_be_undone(db):
    coll = db.get_collection(service.PHOTOS)
    for row in (_row("a" * 32, "Floor plan: 2 BHK", main=True, order=0), _row("b" * 32, "Tower A", order=1),
                _row("c" * 32, "Typical floor plan, Tower B", kind="render", order=2), _row("d" * 32, "Master plan", order=3),
                _row("e" * 32, "Unit plan 3 BHK", status="removed", order=4)):
        await coll.insert_one(row)
    await db.get_collection(service.SETTINGS).insert_one({"_id": REGNO, "curated": True})

    dry = await service.move_floor_plans(db, "script", NOW, dry_run=True)
    assert dry["floor_plans"] == 2 and (await coll.find_one({"id": "a" * 32}))["kind"] == "real"

    out = await service.move_floor_plans(db, "script", NOW)
    assert out == {"projects": 1, "floor_plans": 2, "moved": {REGNO: ["a" * 32, "c" * 32]}}
    rows = {d["id"]: d for d in await coll.find({}).to_list(None)}
    assert rows["a" * 32]["kind"] == "floor_plan" and rows["a" * 32]["main"] is False and rows["a" * 32]["taken_on"] is None
    assert rows["c" * 32]["kind"] == "floor_plan"
    assert rows["b" * 32]["main"] is True                  # the first photo left takes the main place
    assert rows["d" * 32]["kind"] == "real"                # a master plan is the whole site, a photo
    assert rows["e" * 32]["kind"] == "real"                # a hidden row stays as it is

    again = await service.move_floor_plans(db, "script", NOW)
    assert again == {"projects": 0, "floor_plans": 0, "moved": {}}

    change = await db.get_collection(service.CHANGES).find_one({"regno": REGNO})
    await service.revert(db, change["_id"], "owner", NOW)
    assert (await coll.find_one({"id": "a" * 32}))["kind"] == "real"


@pytest.mark.asyncio
async def test_a_plan_caption_left_unmoved_is_still_kept_out_of_the_gallery_and_named_for_the_pages(db):
    coll = db.get_collection(service.PHOTOS)
    await coll.insert_one(_row("a" * 32, "Floor plan: 2 BHK", main=True))
    await coll.insert_one(_row("b" * 32, "Tower A", order=1))
    await db.get_collection(service.SETTINGS).insert_one({"_id": REGNO, "curated": True})
    assert [p["id"] for p in await service.public_photos(db, REGNO)] == ["b" * 32]
    assert [p["id"] for p in await service.public_floor_plans(db, REGNO)] == ["a" * 32]
    assert (await service.hidden_urls(db, [REGNO]))[REGNO] == {"/uploads/" + "a" * 32 + ".webp"}
    assert REGNO not in await service.main_photos(db, [REGNO]) or \
        all("a" * 32 not in p["url"] for p in (await service.main_photos(db, [REGNO]))[REGNO])


@pytest.mark.asyncio
async def test_the_page_lists_the_owners_plans_first_then_the_builders_each_once(db):
    from app.modules.areastats.pages import _with_owner_plans
    plan = (await service.upload(db, REGNO, _body(kind="floor_plan", caption="", unit_type="3 BHK"), "owner", NOW))["photo"]
    builder = [{"url": "/uploads/builder/plan.webp", "alt": "Builder plan"}, {"url": plan["url"], "alt": "same file"}]
    out = await _with_owner_plans(db, REGNO, builder)
    assert [p["url"] for p in out] == [plan["url"], "/uploads/builder/plan.webp"]
    assert out[0]["alt"] == "3 BHK"


def test_the_studio_tools_take_the_floor_plan_kind_with_its_unit_type_and_size():
    from app.modules.assistant.photos import LabelBody, PhotoBody
    from app.modules.assistant.remote import PHOTO_SCHEMAS
    body = PhotoBody(source="own_photo", credit="Avasetu", kind="floor_plan", unit_type="2 BHK", size_sqft=680)
    assert body.kind == "floor_plan" and body.size_sqft == 680
    assert LabelBody(kind="floor_plan").model_dump(exclude_unset=True) == {"kind": "floor_plan"}
    for tool in ("photo_upload", "photo_label"):
        props = PHOTO_SCHEMAS[tool]["properties"]
        assert "floor_plan" in props["kind"]["enum"] and {"unit_type", "size_sqft"} <= set(props)
