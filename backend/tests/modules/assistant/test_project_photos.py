from datetime import datetime, timezone

import pytest

from app.modules.projectphotos import service
from ..fakes import FakeDb


NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)
REGNO = "P52100012345"
URL = "https://builder.example/project/photo.jpg"


@pytest.fixture
def setup_photos(monkeypatch):
    project = {"_id": REGNO, "name": "Sample Homes", "profile": {}}
    monkeypatch.setattr(service, "_primary", lambda db, regno: _resolved(project))
    monkeypatch.setattr(service, "_profile_pictures", lambda doc: [
        {"url": URL, "alt": "Old builder photo", "site": "builder.example", "page_url": "https://builder.example/project"}
    ])
    monkeypatch.setattr(service, "_image", lambda body: _resolved((b"image bytes", "https://builder.example/new.jpg")))
    monkeypatch.setattr(service, "_photo_image", lambda raw, regno, photo_id: {
        "url": f"/uploads/{photo_id}.webp", "small_url": f"/uploads/{photo_id}-small.webp", "width": 1200, "height": 800
    })
    return FakeDb()


async def _resolved(value):
    return value


def _upload_body():
    return {"source": "builder_site", "source_url": "https://builder.example/project", "credit": "Builder",
            "kind": "real", "caption": "Updated photo", "image_url": "https://builder.example/new.jpg"}


@pytest.mark.asyncio
async def test_existing_builder_photos_are_listed_then_can_be_replaced_and_reverted(setup_photos):
    db = setup_photos
    listed = await service.list_photos(db, REGNO)
    original = listed["items"][0]
    assert original["url"] == URL
    assert original["managed"] is False
    assert await service.public_photos(db, REGNO) is None

    changed = await service.replace_project(db, REGNO, original["id"], {"image_url": "https://builder.example/fixed.jpg"}, "owner", NOW)
    public = await service.public_photos(db, REGNO)
    assert public[0]["url"].startswith("/uploads/")
    assert public[0]["credit"] == "Photo: builder.example"

    await service.revert(db, changed["change_id"], "owner", NOW)
    assert await service.public_photos(db, REGNO) is None


@pytest.mark.asyncio
async def test_first_curation_upload_can_be_undone_without_losing_profile_photos(setup_photos):
    db = setup_photos
    changed = await service.upload(db, REGNO, _upload_body(), "owner", NOW)
    public = await service.public_photos(db, REGNO)
    assert len(public) == 2
    assert public[0]["source"] == "manual"

    await service.revert(db, changed["change_id"], "owner", NOW)
    assert await service.public_photos(db, REGNO) is None
    assert (await service.list_photos(db, REGNO))["items"][0]["url"] == URL


@pytest.mark.asyncio
async def test_remove_last_curated_photo_publishes_an_empty_gallery(setup_photos):
    db = setup_photos
    listed = await service.list_photos(db, REGNO)
    await service.remove(db, REGNO, listed["items"][0]["id"], "owner", NOW)
    assert await service.public_photos(db, REGNO) == []
