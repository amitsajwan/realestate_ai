"""Every picture a project page shows has a 640 px copy a phone is sent: made when it is saved, backfilled for the old ones,
and handed to the page only once the file exists."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import Image

from app.modules.projectphotos import sizes
from app.modules.projectphotos.service import public_photos
from app.modules.areastats.profile import public as profile_public
from app.modules.propertyfacts.router import listing_photos
from app.platform import media

from ..fakes import FakeDb

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def picture(path: Path, size=(1600, 1000), fmt="JPEG") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (90, 120, 160)).save(path, fmt)
    return path


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    """The site's uploads folder as the relative `uploads/` the app reads from its working directory."""
    monkeypatch.chdir(tmp_path)
    return tmp_path / "uploads"


def test_a_small_copy_is_640_px_webp_beside_the_original(uploads):
    big = picture(uploads / "images" / "hd-pristine-o2-world-02.jpg")
    small = media.make_small(big)
    assert small == uploads / "images" / "hd-pristine-o2-world-02-small.webp"
    with Image.open(small) as im:
        assert im.format == "WEBP" and max(im.size) == 640


def test_making_the_copy_twice_leaves_the_first_alone(uploads):
    big = picture(uploads / "images" / "a.jpg")
    first = media.make_small(big)
    stamp = first.stat().st_mtime_ns
    assert media.make_small(big) == first
    assert first.stat().st_mtime_ns == stamp


def test_a_missing_unreadable_or_small_file_makes_nothing(uploads):
    assert media.make_small(uploads / "images" / "nope.jpg") is None
    broken = uploads / "images" / "broken.jpg"
    broken.parent.mkdir(parents=True)
    broken.write_bytes(b"not a picture")
    assert media.make_small(broken) is None
    small = picture(uploads / "images" / "b-small.webp", (640, 400), "WEBP")
    assert media.make_small(small) is None


def test_the_page_is_given_the_small_address_only_when_the_file_exists(uploads):
    picture(uploads / "images" / "a.jpg")
    assert media.small_url_of("/uploads/images/a.jpg") is None
    media.make_small(uploads / "images" / "a.jpg")
    assert media.small_url_of("/uploads/images/a.jpg") == "/uploads/images/a-small.webp"
    assert media.small_url_of("https://avasetu.in/uploads/images/a.jpg") == "/uploads/images/a-small.webp"
    assert media.small_url_of("/uploads/images/a-small.webp") is None
    assert media.small_url_of("/elsewhere/a.jpg") is None
    assert media.small_url_of("/uploads/../etc/a.jpg") is None


def test_a_listing_photo_carries_its_small_address_once_made(uploads):
    big = picture(uploads / "images" / "a.jpg")
    media_rows = [{"url": "/uploads/images/a.jpg", "kind": "image", "order": 1, "quality": {"width": 1600, "height": 1000}}]
    assert "small_url" not in listing_photos(media_rows)[0]
    media.make_small(big)
    assert listing_photos(media_rows)[0] == {"url": "/uploads/images/a.jpg", "width": 1600, "height": 1000,
                                             "small_url": "/uploads/images/a-small.webp"}


def test_a_builder_picture_carries_its_small_address_once_made(uploads):
    big = picture(uploads / "profile" / "x" / "9d0e0e4d29202c29.webp", fmt="WEBP")
    profile = {"photos": [{"path": "profile/x/9d0e0e4d29202c29.webp", "width": 1600, "height": 1000, "alt": "Tower", "site": "b.example",
                           "page_url": "https://b.example/p", "source": "builder"}], "highlights": [], "plans": []}
    before = profile_public(profile)["photos"][0]
    assert "small_url" not in before
    media.make_small(big)
    assert profile_public(profile)["photos"][0]["small_url"] == "/uploads/profile/x/9d0e0e4d29202c29-small.webp"


@pytest.mark.asyncio
async def test_an_owner_photo_sends_its_small_address_to_the_page():
    db = FakeDb()
    await db.get_collection("project_photo_settings").insert_one({"_id": "P1", "curated": True})
    await db.get_collection("project_photos").insert_one(
        {"_id": "1", "id": "1", "regno": "P1", "status": "live", "main": True, "order": 0, "url": "/uploads/project_manual/P1/1.webp",
         "small_url": "/uploads/project_manual/P1/1-small.webp", "width": 1600, "height": 900, "caption": "Tower", "kind": "real"})
    got = await public_photos(db, "P1")
    assert got[0]["small_url"] == "/uploads/project_manual/P1/1-small.webp"


@pytest.mark.asyncio
async def test_the_backfill_makes_copies_for_old_listing_and_builder_pictures_then_stops(uploads):
    listing_file = picture(uploads / "images" / "old.jpg")
    enhanced = picture(uploads / "images" / "old-enh.jpg")
    builder_file = picture(uploads / "profile" / "x" / "1111111111111111.webp", fmt="WEBP")
    db = FakeDb()
    await db.get_collection("listings").insert_one({"_id": "L1", "status": "live", "media": [
        {"url": "/uploads/images/old.jpg", "enhanced_url": "/uploads/images/old-enh.jpg", "use_enhanced": True, "kind": "image"},
        {"url": "https://example.com/elsewhere.jpg", "kind": "image"}]})
    await db.get_collection("listings").insert_one({"_id": "L2", "status": "draft", "media": [
        {"url": "/uploads/images/draft.jpg", "kind": "image"}]})
    picture(uploads / "images" / "draft.jpg")
    await db.get_collection("projects").insert_one({"_id": "P1", "profile": {"photos": [
        {"path": "profile/x/1111111111111111.webp", "source": "builder"}]}})
    out = await sizes.cycle(db, uploads)
    assert out["made"] == 3 and out["left"] is False
    for f in (listing_file, enhanced, builder_file):
        assert media.small_path(f).is_file()
    assert not media.small_path(uploads / "images" / "draft.jpg").exists()   # a draft's photos are not shown
    assert (await sizes.cycle(db, uploads))["made"] == 0


@pytest.mark.asyncio
async def test_a_backfill_cycle_makes_at_most_its_limit_and_says_more_is_left(uploads):
    db = FakeDb()
    media_rows = []
    for i in range(3):
        picture(uploads / "images" / f"p{i}.jpg")
        media_rows.append({"url": f"/uploads/images/p{i}.jpg", "kind": "image"})
    await db.get_collection("listings").insert_one({"_id": "L1", "status": "live", "media": media_rows})
    first = await sizes.cycle(db, uploads, limit=2)
    assert first["made"] == 2 and first["left"] is True
    second = await sizes.cycle(db, uploads, limit=2)
    assert second["made"] == 1 and second["left"] is False


@pytest.mark.asyncio
async def test_one_unreadable_file_does_not_stop_the_pass(uploads):
    bad = uploads / "images" / "bad.jpg"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"junk")
    picture(uploads / "images" / "good.jpg")
    db = FakeDb()
    await db.get_collection("listings").insert_one({"_id": "L1", "status": "live", "media": [
        {"url": "/uploads/images/bad.jpg", "kind": "image"}, {"url": "/uploads/images/good.jpg", "kind": "image"}]})
    assert (await sizes.cycle(db, uploads))["made"] == 1
    assert media.small_path(uploads / "images" / "good.jpg").is_file()


async def test_a_picture_whose_file_is_gone_is_not_on_the_page(uploads):
    # Riverdale Grand's only floor plan was an empty frame: its file was no longer on the server (2026-12-22)
    picture(uploads / "project_media" / "p1" / "kept.webp", fmt="WEBP")
    profile = {"plans": [{"path": "project_media/p1/gone.webp"}], "photos": [{"path": "project_media/p1/kept.webp"}, {"path": "project_media/p1/lost.webp"}]}
    page = profile_public(profile)
    assert page["plans"] == [] and [x["url"] for x in page["photos"]] == ["/uploads/project_media/p1/kept.webp"]
    assert profile_public({"plans": profile["plans"]}) is not None and media.gone("/uploads/elsewhere/a.webp") is False


async def test_the_owners_chosen_photo_gets_its_small_copy_even_when_no_profile_holds_it(uploads):
    # The Strand's main photo, taken into the tool from the builder's site, was sent to phones in full (2026-12-22)
    picture(uploads / "project_media" / "p1" / "main.webp", fmt="WEBP")
    db = FakeDb()
    await db.get_collection("project_photo_settings").insert_one({"_id": "P1", "curated": True})
    await db.get_collection("project_photos").insert_one({"_id": "x", "id": "x", "regno": "P1", "status": "live", "main": True, "order": 0,
                                                          "url": "/uploads/project_media/p1/main.webp", "small_url": None})
    assert (await public_photos(db, "P1"))[0]["small_url"] is None
    assert (await sizes.cycle(db, uploads))["made"] == 1
    assert (await public_photos(db, "P1"))[0]["small_url"] == "/uploads/project_media/p1/main-small.webp"
