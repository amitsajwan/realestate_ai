from datetime import datetime, timezone

import httpx
import pytest

from app.modules.projectphotos import service
from ..fakes import FakeDb


NOW = datetime(2026, 12, 17, tzinfo=timezone.utc)
REGNO = "P52100012345"
URL = "https://builder.example/project/photo.jpg"
REAL_CLIENT = httpx.AsyncClient


@pytest.fixture
def setup_photos(monkeypatch):
    project = {"_id": REGNO, "name": "Sample Homes", "profile": {}}
    monkeypatch.setattr(service, "_primary", lambda db, regno: _resolved(project))
    monkeypatch.setattr(service, "_profile_pictures", lambda doc: [
        {"url": URL, "alt": "Old builder photo", "site": "builder.example", "page_url": "https://builder.example/project"}
    ])
    monkeypatch.setattr(service, "_image", lambda body: _resolved((b"image bytes", "https://builder.example/new.jpg")))
    monkeypatch.setattr(service, "_photo_image", lambda raw, regno, photo_id, kind="": {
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
    assert public[0]["credit"] == "builder.example"   # the page writes "Photo: " before it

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


@pytest.mark.asyncio
async def test_a_photo_change_dates_its_project_page_and_a_hidden_photo_is_named_for_the_pages(setup_photos):
    db = setup_photos
    db.get_collection("projects").docs = [{"_id": REGNO, "name": "Sample Homes"}]
    listed = await service.list_photos(db, REGNO)
    await service.remove(db, REGNO, listed["items"][0]["id"], "owner", NOW)
    assert db.get_collection("projects").docs[0]["photos_changed_at"] == NOW
    assert await service.hidden_urls(db, [REGNO]) == {REGNO: {URL}}


def _web(monkeypatch, answers: dict, private=()):
    """Image addresses answered from `answers` ({url: httpx.Response}); hosts in `private` resolve to an internal address."""
    import socket

    def resolve(host, port, type=None):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5" if host in private else "93.184.216.34", port))]
    monkeypatch.setattr(service.socket, "getaddrinfo", resolve)
    asked = []

    def handler(request):
        asked.append(str(request.url))
        return answers.get(str(request.url)) or httpx.Response(404)
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))
    return asked


@pytest.mark.asyncio
async def test_an_avif_image_behind_a_forwarding_address_is_read(monkeypatch):
    # Nivaan's builder image address forwards to its CDN, and builders' sites serve AVIF (2026-12-17)
    asked = _web(monkeypatch, {
        "https://nivaan.example/img/hero.avif": httpx.Response(302, headers={"location": "https://cdn.nivaan.example/hero.avif"}),
        "https://cdn.nivaan.example/hero.avif": httpx.Response(200, headers={"content-type": "image/avif"}, content=b"avif bytes"),
    })
    raw, came_from = await service._image({"image_url": "https://nivaan.example/img/hero.avif"})
    assert raw == b"avif bytes" and came_from == "https://cdn.nivaan.example/hero.avif"
    assert asked == ["https://nivaan.example/img/hero.avif", "https://cdn.nivaan.example/hero.avif"]


@pytest.mark.asyncio
async def test_a_forwarding_address_that_leads_to_a_private_machine_or_plain_http_is_refused(monkeypatch):
    for target, why in (("https://inside.example/x.jpg", "public internet"), ("http://cdn.example/x.jpg", "public HTTPS")):
        asked = _web(monkeypatch, {"https://builder.example/x.jpg": httpx.Response(301, headers={"location": target})},
                     private={"inside.example"})
        with pytest.raises(service.ProjectPhotoError, match=why):
            await service._image({"image_url": "https://builder.example/x.jpg"})
        assert asked == ["https://builder.example/x.jpg"]   # the forwarded address is never asked


@pytest.mark.asyncio
async def test_an_address_that_forwards_without_end_is_refused(monkeypatch):
    _web(monkeypatch, {"https://loop.example/a.jpg": httpx.Response(302, headers={"location": "/a.jpg"})})
    with pytest.raises(service.ProjectPhotoError, match="forwarded more than"):
        await service._image({"image_url": "https://loop.example/a.jpg"})


@pytest.mark.asyncio
async def test_a_site_firewall_that_refuses_the_bot_is_asked_once_more_as_a_browser_with_the_builders_page_as_referer(monkeypatch):
    # K Raheja Corp's site answered every plan with 406 (2026-12-25) while the same file opened in a browser
    import socket
    monkeypatch.setattr(service.socket, "getaddrinfo",
                        lambda host, port, type=None: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))])
    seen = []

    def handler(request):
        seen.append(dict(request.headers))
        if "AvasetuBot" in request.headers["user-agent"]:
            return httpx.Response(406)
        return httpx.Response(200, headers={"content-type": "image/jpeg"}, content=b"plan bytes")
    monkeypatch.setattr(service.httpx, "AsyncClient", lambda **kw: REAL_CLIENT(transport=httpx.MockTransport(handler), **kw))
    page = "https://builder.example/project/sterling/"
    raw, came_from = await service._image({"image_url": "https://builder.example/plan-1.jpg", "source_url": page})
    assert raw == b"plan bytes" and came_from == "https://builder.example/plan-1.jpg"
    assert len(seen) == 2 and "Chrome" in seen[1]["user-agent"]
    assert all(h["referer"] == page and "*/*" in h["accept"] for h in seen)


@pytest.mark.asyncio
async def test_an_address_that_is_simply_missing_is_asked_once_and_says_its_status(monkeypatch):
    asked = _web(monkeypatch, {})
    with pytest.raises(service.ProjectPhotoError, match="HTTP 404"):
        await service._image({"image_url": "https://builder.example/gone.jpg"})
    assert asked == ["https://builder.example/gone.jpg"]


@pytest.mark.asyncio
async def test_a_refusal_from_both_agents_says_the_status(monkeypatch):
    asked = _web(monkeypatch, {"https://builder.example/x.jpg": httpx.Response(406)})
    with pytest.raises(service.ProjectPhotoError, match="HTTP 406"):
        await service._image({"image_url": "https://builder.example/x.jpg"})
    assert asked == ["https://builder.example/x.jpg"] * 2


def _with_house_deals_listing(db):
    db.get_collection("listings").docs = [{"_id": "l1", "rera_no": REGNO, "status": "live", "agent_id": "hd",
                                           "media": [{"url": f"/uploads/images/hd-sample-0{i}.jpg", "order": i} for i in (1, 2)]}]
    db.get_collection("agent_public_profiles").docs = [{"_id": "a1", "agent_id": "hd", "slug": "house-deal", "is_public": True,
                                                        "branding_data": {"business_name": "House Deal"}}]
    return db


@pytest.mark.asyncio
async def test_the_selling_agents_listing_photos_are_in_the_tool_before_the_builders_and_can_be_set_or_hidden(setup_photos):
    # Birla EVAM opened on House Deal's pool deck and Gulmohar City on their advert banner, neither in the tool (2026-12-18)
    db = _with_house_deals_listing(setup_photos)
    items = (await service.list_photos(db, REGNO))["items"]
    assert [x["url"] for x in items] == ["/uploads/images/hd-sample-01.jpg", "/uploads/images/hd-sample-02.jpg", URL]
    assert items[0]["source"] == "agent_listing" and items[0]["credit"] == "Photo: House Deal's listing" and items[0]["main"]
    assert await service.taken_urls(db, [REGNO]) == {}            # untouched: the page shows the listing as before

    await service.remove(db, REGNO, items[0]["id"], "owner", NOW)
    await service.set_main(db, REGNO, items[1]["id"], "owner", NOW)
    public = await service.public_photos(db, REGNO)
    assert [p["url"] for p in public] == ["/uploads/images/hd-sample-02.jpg", URL]
    assert public[0]["credit"] == "House Deal's listing"          # the page writes "Photo: " before it
    # the tool now holds both listing photos: the page and the cards take them from it, the hidden one nowhere
    assert (await service.taken_urls(db, [REGNO]))[REGNO] >= {"/uploads/images/hd-sample-01.jpg",
                                                                                     "/uploads/images/hd-sample-02.jpg"}
    assert (await service.hidden_urls(db, [REGNO]))[REGNO] == {"/uploads/images/hd-sample-01.jpg"}


@pytest.mark.asyncio
async def test_the_sites_own_agent_listing_is_not_offered_as_a_project_photo(setup_photos):
    db = _with_house_deals_listing(setup_photos)
    db.get_collection("agent_public_profiles").docs[0]["slug"] = "avasetu"
    assert [x["url"] for x in (await service.list_photos(db, REGNO))["items"]] == [URL]
