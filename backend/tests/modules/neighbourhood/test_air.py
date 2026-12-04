"""Air quality: the official stations around Pune and each one's last full month of PM2.5 and PM10 (via OpenAQ), and a page's
nearest station within 5 km with enough days of readings; off without the key; a stale station is left out."""
from datetime import datetime, timezone
from types import SimpleNamespace

import httpx
import pytest

from app.modules.neighbourhood.researchers import air
from app.modules.neighbourhood.researchers.base import Context, ViewContext

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
CFG = SimpleNamespace(openaq_key="test-key")
WAKAD = {"id": 3409436, "name": "Park Street Wakad, Pimpri Chinchwad - MPCB", "provider": {"name": "CPCB"},
         "coordinates": {"latitude": 18.59051, "longitude": 73.77946}, "datetimeLast": {"utc": "2026-12-04T08:00:00Z"},
         "sensors": [{"id": 11, "parameter": {"name": "pm25"}}, {"id": 12, "parameter": {"name": "pm10"}}]}
STALE = {**WAKAD, "id": 2585, "name": "AAQMS Karve Road Pune", "datetimeLast": {"utc": "2018-02-22T00:00:00Z"}}


def handler(seen):
    def h(r: httpx.Request) -> httpx.Response:
        seen.append((r.url.path, r.headers.get("X-API-Key")))
        if r.url.path == "/v3/locations":
            return httpx.Response(200, json={"results": [WAKAD, STALE]})
        if r.url.path == "/v3/sensors/11/days":
            assert r.url.params["date_from"] == "2026-11-01" and r.url.params["date_to"] == "2026-11-30"
            return httpx.Response(200, json={"results": [{"value": 40.0}] * 20 + [{"value": 70.0}] * 10})
        if r.url.path == "/v3/sensors/12/days":
            return httpx.Response(200, json={"results": [{"value": 90.0}] * 30})
        return httpx.Response(404)
    return h


@pytest.mark.asyncio
async def test_the_months_averages_come_from_live_stations_only_with_the_key_sent():
    seen = []
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler(seen))) as http:
        found = await air.RESEARCHER.run(Context(db=None, store=None, now=NOW, cfg=CFG, http=http), "_city")
    [st] = found.data["stations"]
    assert found.data["month"] == "2026-11" and st["name"].startswith("Park Street Wakad")
    assert st["pm25"] == {"mean": 50, "days": 30} and st["pm10"] == {"mean": 90, "days": 30}
    assert all(key == "test-key" for _, key in seen) and "/v3/sensors/2585/days" not in [p for p, _ in seen]


def test_a_page_shows_its_nearest_station_within_5_km_with_the_standard_beside_it():
    data = {"month": "2026-11", "stations": [{"id": 1, "name": "Park Street Wakad", "provider": "CPCB", "lat": 18.59051, "lon": 73.77946,
                                              "month": "2026-11", "pm25": {"mean": 50, "days": 30}, "pm10": {"mean": 90, "days": 30}}]}
    block = air.RESEARCHER.present(data, ViewContext(place="wakad", lat=18.60225, lon=73.76445))
    assert block["station"] == "Park Street Wakad" and block["km"] < 3 and block["month"] == "2026-11"
    assert block["pm25"] == {"mean": 50, "days": 30, "standard_24h": 60}
    assert air.RESEARCHER.present(data, ViewContext(place="wagholi", lat=18.575, lon=73.988)) is None   # no station within 5 km


def test_a_month_with_too_few_days_of_readings_is_not_shown():
    data = {"stations": [{"id": 1, "name": "X", "lat": 18.6, "lon": 73.76, "month": "2026-11", "pm25": {"mean": 50, "days": 9}}]}
    assert air.RESEARCHER.present(data, ViewContext(place="wakad", lat=18.6, lon=73.76)) is None


def test_without_the_key_the_researcher_does_not_run():
    assert not air.RESEARCHER.enabled(SimpleNamespace(openaq_key=""))
    assert air.RESEARCHER.enabled(CFG)


def test_last_month_is_the_whole_month_before_today():
    assert air.last_month(NOW.date())[2] == "2026-11"
    assert air.last_month(datetime(2027, 1, 3).date())[:2] == (datetime(2026, 12, 1).date(), datetime(2026, 12, 31).date())
