"""Google Maps photos on project pages (mapphotos): read from Google only on a person's tap, never kept, credited, and capped per
tap, per visit (10), per address and per day; robots and offices get none."""
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.mapphotos import router as mr
from app.modules.mapphotos import service as ms
from app.modules.mapphotos.service import Counter, MapPhotoError, MapPhotos
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)
CHROME = "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36"
GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
HEADLESS = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/120.0 Safari/537.36"
SESSION = "visit-abcdef12"
PLACE = {"regno": "P52100055555", "place_id": "ChIJplace", "place": "Ganga Avanta", "address": "Kharadi, Pune 411014",
         "project": "GANGA AVANTA A2"}


def google(photos=8, types=("premise",), asked=None):
    """A fake Places API (New): Place Details gives `photos` (or types), each media call a plain picture address."""
    def handler(req: httpx.Request) -> httpx.Response:
        if asked is not None:
            asked.append(req)
        path = req.url.path
        if path.endswith("/media"):
            name = path[len("/v1/"):-len("/media")]
            return httpx.Response(200, json={"name": name, "photoUri": f"https://lh3.googleusercontent.com/{name.split('/')[-1]}"})
        if req.headers.get("X-Goog-FieldMask") == "types":
            return httpx.Response(200, json={"types": list(types)})
        return httpx.Response(200, json={"photos": [
            {"name": f"places/ChIJplace/photos/p{i}", "widthPx": 4000, "heightPx": 3000,
             "authorAttributions": [{"displayName": f"Person {i}", "uri": f"https://maps.google.com/contrib/{i}"}],
             "googleMapsUri": f"https://www.google.com/maps/photo/{i}"} for i in range(photos)]})
    return httpx.MockTransport(handler)


def svc(db=None, transport=None, key="KEY", sessions=None, addresses=None) -> MapPhotos:
    return MapPhotos(db or FakeDb(), key, now=lambda: NOW, sessions=sessions or Counter(3600.0),
                     addresses=addresses or Counter(3600.0), transport=transport or google())


async def turned_on(s: MapPhotos, regno=PLACE["regno"]) -> None:
    await s.set(regno, True, {**PLACE, "regno": regno}, "owner")


@pytest.mark.asyncio
async def test_a_tap_gives_three_credited_photos_with_their_maps_links_and_no_key():
    asked = []
    s = svc(transport=google(asked=asked))
    await turned_on(s)
    got = await s.photos([PLACE["regno"]], SESSION, "1.2.3.4", CHROME)
    assert len(got["photos"]) == 3 and got["next"] == 3 and got["left"] == 7
    first = got["photos"][0]
    assert first["image"] == "https://lh3.googleusercontent.com/p0"
    assert first["authors"] == [{"name": "Person 0", "url": "https://maps.google.com/contrib/0"}]
    assert first["maps_url"] == "https://www.google.com/maps/photo/0"
    assert (first["width"], first["height"]) == (1200, 900)
    # the key travels in a header only, and pictures are asked for their plain address, not a redirect
    assert all("KEY" not in str(r.url) for r in asked)
    media = [r for r in asked if r.url.path.endswith("/media")]
    assert all(r.url.params["skipHttpRedirect"] == "true" for r in media)
    # Place Details is asked for photos alone: the free SKU
    details = [r for r in asked if not r.url.path.endswith("/media") and r.headers.get("X-Goog-FieldMask") != "types"]
    assert [r.headers["X-Goog-FieldMask"] for r in details] == ["photos"]


@pytest.mark.asyncio
async def test_a_visit_sees_ten_photos_at_most_across_every_page():
    db = FakeDb()
    s = svc(db, transport=google(photos=10))
    await turned_on(s, "P52100055555")
    await turned_on(s, "P52100066666")
    seen = []
    for regno in ("P52100055555", "P52100066666"):
        start = 0
        while start is not None:
            got = await s.photos([regno], SESSION, "1.2.3.4", CHROME, start)
            seen += got["photos"]
            start = got["next"]
    assert len(seen) == 10
    assert (await s.photos(["P52100066666"], SESSION, "1.2.3.4", CHROME, 0))["photos"] == []
    assert await s.today() == 10


@pytest.mark.asyncio
async def test_robots_get_no_photos_and_google_is_not_asked():
    asked = []
    s = svc(transport=google(asked=asked))
    await turned_on(s)
    asked.clear()
    for ua in (GOOGLEBOT, HEADLESS, ""):
        assert (await s.photos([PLACE["regno"]], SESSION, "1.2.3.4", ua))["photos"] == []
        assert (await s.shown([PLACE["regno"]], ua)) == {"on": False}
    assert asked == []


@pytest.mark.asyncio
async def test_a_project_the_owner_has_not_turned_on_shows_nothing():
    asked = []
    s = svc(transport=google(asked=asked))
    assert (await s.shown([PLACE["regno"]], CHROME)) == {"on": False}
    assert (await s.photos([PLACE["regno"]], SESSION, "1.2.3.4", CHROME))["photos"] == []
    await turned_on(s)
    await s.set(PLACE["regno"], False, None, "owner")
    assert (await s.shown([PLACE["regno"]], CHROME)) == {"on": False}
    assert [r for r in asked if r.url.path.endswith("/media")] == []


@pytest.mark.asyncio
async def test_the_day_cap_stops_photos_for_everyone(monkeypatch):
    monkeypatch.setattr(ms, "DAY_PHOTOS", 4)
    s = svc()
    await turned_on(s)
    a = await s.photos([PLACE["regno"]], "visit-aaaaaaaa", "1.1.1.1", CHROME)
    b = await s.photos([PLACE["regno"]], "visit-bbbbbbbb", "2.2.2.2", CHROME)
    assert (len(a["photos"]), len(b["photos"])) == (3, 1)
    assert (await s.photos([PLACE["regno"]], "visit-cccccccc", "3.3.3.3", CHROME))["photos"] == []
    assert (await s.shown([PLACE["regno"]], CHROME)) == {"on": False}


@pytest.mark.asyncio
async def test_one_address_rotating_sessions_is_held_by_its_hourly_cap(monkeypatch):
    monkeypatch.setattr(ms, "IP_PHOTOS", 5)
    s = svc()
    await turned_on(s)
    got = [len((await s.photos([PLACE["regno"]], f"visit-{i:08d}", "9.9.9.9", CHROME))["photos"]) for i in range(3)]
    assert got == [3, 2, 0]


@pytest.mark.asyncio
async def test_nothing_of_a_photo_is_kept_only_the_place_id():
    db = FakeDb()
    s = svc(db)
    await turned_on(s)
    await s.photos([PLACE["regno"]], SESSION, "1.2.3.4", CHROME)
    kept = await db.get_collection(ms.SWITCHES).find({}).to_list(None)
    assert len(kept) == 1 and "photos" not in str(kept[0]) and kept[0]["place_id"] == "ChIJplace"
    day = await db.get_collection(ms.DAYS).find({}).to_list(None)
    assert [(d["_id"], d["photos"]) for d in day] == [("2026-12-14", 3)]


@pytest.mark.asyncio
async def test_a_sales_office_cannot_be_turned_on():
    s = svc(transport=google(types=("real_estate_agency", "point_of_interest")))
    with pytest.raises(MapPhotoError) as e:
        await turned_on(s)
    assert e.value.status_code == 409 and "real estate agency" in str(e.value)
    assert (await s.shown([PLACE["regno"]], CHROME)) == {"on": False}


@pytest.mark.asyncio
async def test_google_failing_leaves_the_section_out():
    s = svc()
    await turned_on(s)
    s.transport = httpx.MockTransport(lambda req: httpx.Response(500, text="boom"))
    got = await s.photos([PLACE["regno"]], SESSION, "1.2.3.4", CHROME)
    assert got["photos"] == [] and got["next"] is None and got["left"] == 10


def _client(user, monkeypatch, db):
    app = FastAPI()
    app.include_router(mr.router, prefix="/map-photos")
    app.include_router(mr.public_router, prefix="/public")
    app.dependency_overrides[current_active_user] = lambda: user
    app.dependency_overrides[mr.get_service] = lambda: svc(db)

    async def find(_db, q, limit):
        return [PLACE] if q in (PLACE["regno"], "ganga") else []
    monkeypatch.setitem(mr._hooks, "find_places", find)
    monkeypatch.setattr(mr, "get_database", lambda: db)
    return TestClient(app)


def test_only_the_owner_turns_a_project_on_and_the_page_then_offers_the_button(monkeypatch):
    db = FakeDb()
    agent = _client(SimpleNamespace(id="agent1", is_superuser=False), monkeypatch, db)
    assert agent.put(f"/map-photos/{PLACE['regno']}", json={"on": True}).status_code == 403
    owner = _client(SimpleNamespace(id="OWNER", is_superuser=True), monkeypatch, db)
    assert owner.get("/map-photos?q=ganga").json()["found"][0]["regno"] == PLACE["regno"]
    assert owner.put(f"/map-photos/{PLACE['regno']}", json={"on": True}).json()["on"] is True
    listed = owner.get("/map-photos?q=ganga").json()
    assert [d["regno"] for d in listed["on"]] == [PLACE["regno"]] and listed["found"] == []
    shown = owner.get(f"/public/map-photos/shown?regno={PLACE['regno']}", headers={"user-agent": CHROME})
    assert shown.json() == {"on": True} and shown.headers["cache-control"] == "no-store"
    got = owner.get(f"/public/map-photos?regno={PLACE['regno']}&session={SESSION}", headers={"user-agent": CHROME})
    assert len(got.json()["photos"]) == 3 and got.headers["cache-control"] == "no-store"
    assert owner.put("/map-photos/P52100099999", json={"on": True}).status_code == 404
