"""Researcher: air. Once for all of Pune (scope "city"), every 30 days: the official air-quality stations around Pune (CPCB, MPCB
and IITM monitors, read through OpenAQ's API) and each one's average PM2.5 and PM10 over the last full month.

A place or project page shows its nearest station within NEAR_KM, named, with its distance and how many days of that month had
readings; none when no station is near or fewer than MIN_DAYS days had readings (Wagholi's nearest is about 6 km away on
2026-12-04, so Wagholi shows none rather than another area's air). The page states the figure and India's 24-hour standard
beside it, the official benchmark (CPCB NAAQS 2009): no "clean" or "polluted" of ours. Monthly, like the satellite medians, so
the block says one thing a buyer can compare across areas, not today's reading.

Off until `OPENAQ_API_KEY` is set (neighbourhood/config.py). When OpenAQ cannot be read the run raises: the loop keeps the
last good month and tries again (base.py).
"""
import logging
from datetime import date, timedelta
from typing import Any, List, Optional

from ..geo import km, shown_km
from .base import Context, Found, Researcher, ViewContext

log = logging.getLogger(__name__)

API = "https://api.openaq.org/v3"
CENTRE = (18.56, 73.85)    # middle Pune; OpenAQ's radius is at most 25 km, which reaches Wagholi, Hinjawadi and PCMC
RADIUS_M = 25000
NEAR_KM = 5.0
MIN_DAYS = 15
LIVE_DAYS = 10             # a station with no reading in this many days is not used
PARAMS = ("pm25", "pm10")
STANDARD_24H = {"pm25": 60, "pm10": 100}   # µg/m³, India's National Ambient Air Quality Standards (CPCB, 2009)
SOURCE = {"name": "CPCB, MPCB and IITM monitoring stations, via OpenAQ", "url": "https://explore.openaq.org"}


def last_month(today: date) -> tuple:
    """(first day, last day, "YYYY-MM") of the month before `today`'s."""
    end = today.replace(day=1) - timedelta(days=1)
    return end.replace(day=1), end, end.strftime("%Y-%m")


async def _get(ctx: Context, path: str, **params) -> dict:
    r = await ctx.http.get(f"{API}{path}", params=params, headers={"X-API-Key": ctx.cfg.openaq_key, "Accept": "application/json"},
                           timeout=30)
    r.raise_for_status()
    return r.json()


def _live(loc: dict, today: date) -> bool:
    last = ((loc.get("datetimeLast") or {}).get("utc") or "")[:10]
    try:
        return (today - date.fromisoformat(last)).days <= LIVE_DAYS
    except ValueError:
        return False


async def _month(ctx: Context, sensor_id: int, first: date, last: date) -> Optional[dict]:
    """{mean, days} of a sensor's daily averages over the month, or None when it has none."""
    rows = (await _get(ctx, f"/sensors/{sensor_id}/days", date_from=first.isoformat(), date_to=last.isoformat(),
                       limit=40)).get("results") or []
    vals = [float(r["value"]) for r in rows if isinstance(r.get("value"), (int, float)) and r["value"] >= 0]
    return {"mean": round(sum(vals) / len(vals)), "days": len(vals)} if vals else None


async def _run(ctx: Context, place: str) -> Optional[Found]:
    today = ctx.now.date()
    first, last, month = last_month(today)
    locs = (await _get(ctx, "/locations", coordinates=f"{CENTRE[0]},{CENTRE[1]}", radius=RADIUS_M, limit=100)).get("results") or []
    stations: List[dict] = []
    for loc in locs:
        if not _live(loc, today):
            continue
        st = {"id": loc["id"], "name": loc.get("name") or str(loc["id"]), "provider": (loc.get("provider") or {}).get("name") or "",
              "lat": loc["coordinates"]["latitude"], "lon": loc["coordinates"]["longitude"], "month": month}
        for p in PARAMS:
            sensor = next((s for s in loc.get("sensors") or [] if (s.get("parameter") or {}).get("name") == p), None)
            if sensor:
                try:
                    got = await _month(ctx, sensor["id"], first, last)
                except Exception as e:   # one sensor that will not answer never loses the others
                    log.info("air: %s %s not read (%s)", st["name"], p, type(e).__name__)
                    got = None
                if got:
                    st[p] = got
        if st.get("pm25"):
            stations.append(st)
    if not stations:
        return None
    return Found(data={"month": month, "stations": stations}, sources=[{**SOURCE, "read_on": today.isoformat()}])


def nearest(data: Any, lat: float, lon: float) -> Optional[tuple]:
    """(km, station) of the nearest station within NEAR_KM with enough days of PM2.5, or None."""
    best = None
    for st in (data or {}).get("stations") or []:
        if (st.get("pm25") or {}).get("days", 0) < MIN_DAYS:
            continue
        d = km(lat, lon, st["lat"], st["lon"])
        if d <= NEAR_KM and (best is None or d < best[0]):
            best = (d, st)
    return best


def _present(data: Any, view: ViewContext) -> Optional[dict]:
    if view.lat is None or view.lon is None:
        return None
    got = nearest(data, view.lat, view.lon)
    if got is None:
        return None
    d, st = got
    out = {"station": st["name"], "provider": st.get("provider", ""), "km": shown_km(d), "month": st["month"],
           "url": f"https://explore.openaq.org/locations/{st['id']}"}
    for p in PARAMS:
        if st.get(p):
            out[p] = {**st[p], "standard_24h": STANDARD_24H[p]}
    return out


def _enabled(cfg: Any) -> bool:
    return bool(getattr(cfg, "openaq_key", ""))


RESEARCHER = Researcher(kind="air", every=timedelta(days=30), run=_run, present=_present, scope="city", enabled=_enabled)
