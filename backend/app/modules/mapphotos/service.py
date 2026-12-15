"""Photos from Google Maps on a project's page, read fresh from Google on a visitor's tap (docs/plan/map-photos.md).

Google's terms shape all of it. Nothing of a photo is kept: not the picture, not its name (Google says photo names expire), not
the address Google hands back for it. Only the place id is kept (`map_photo_switches`), which the terms allow for good. Each
photo is shown with its authors' names and links, a link to it on Google Maps and "Google Maps" as the source, apart from our own
pictures. The key never reaches the page: the picture is asked with `skipHttpRedirect`, so Google answers with a plain
googleusercontent.com address and the browser loads only that.

What it costs. Place Details asked for `photos` alone is the free IDs-only SKU (2026-12-14 pricing); every photo is a billed
Place Details Photos request ($2.10 per 1,000 on India pricing after 7,000 free a month). So nothing is asked until a person taps
the button, robots are refused, and four caps hold the bill: BATCH photos a tap, SESSION_PHOTOS a visit (owner 2026-12-14: 10),
IP_PHOTOS an hour from one address, and DAY_PHOTOS a day for the whole site (kept in `map_photo_days`, so a restart does not
reset it). The Google Cloud console's own daily quota is the last net under all of them.

Which projects show them (owner 2026-12-15: "switch on where we have a correct pin"): every project with a pin propertyfacts found
under its strict rules (`project_pins`, through the `place_of` callback wiring.py passes in), unless the owner turned it off in
Studio. The first tap on a project asks Google once what the place is (`types`) and keeps the answer as an automatic switch
(`by: "auto"`): a place typed as a sales or corporate office is turned off, since its photos are of the office, not the
building. A pin that moves to another place is asked again. The owner's own on or off always wins."""
import logging
import re
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Deque, Dict, List, Optional, Sequence, Tuple

import httpx

from app.modules.tracking import device
from app.modules.tracking.service import is_bot

log = logging.getLogger(__name__)

SWITCHES = "map_photo_switches"   # one per registration number the owner decided; _id = the number
DAYS = "map_photo_days"           # photos asked of Google per day (IST), _id = "2026-12-14"

DETAILS = "https://places.googleapis.com/v1/places/{id}"
MEDIA = "https://places.googleapis.com/v1/{name}/media"
PHOTO_FIELDS = "photos"           # alone: the free IDs-only SKU; googleMapsUri would make it a billed Pro call
TYPE_FIELDS = "types"             # asked once, when the owner turns a project on
MAX_WIDTH = 1200

BATCH = 3                         # photos a tap
SESSION_PHOTOS = 10               # a visit's photos, across every page (owner 2026-12-14)
IP_PHOTOS = 30                    # from one address in IP_WINDOW_S
IP_WINDOW_S = 3600.0
DAY_PHOTOS = 230                  # the site's photos a day: ~7,000 a month, the free allowance
SESSION_TTL_S = 6 * 3600.0
IST = timezone(timedelta(hours=5, minutes=30))

OFFICE_TYPES = frozenset({"real_estate_agency", "corporate_office"})   # as propertyfacts.pin: a sales office is not the site
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
REGNO = re.compile(r"^[A-Za-z0-9_-]{4,40}$")

# find_places(db, q, limit) -> [{regno, place_id, place, address, project}]: the project pins propertyfacts keeps (wiring.py)
FindPlaces = Callable[[Any, str, int], Awaitable[List[dict]]]
# place_of(db, regnos) -> the first found pin among a page's registrations, as one find_places item, or None
PlaceOf = Callable[[Any, Sequence[str]], Awaitable[Optional[dict]]]
AUTO = "auto"


async def _no_place(db, regnos: Sequence[str]) -> Optional[dict]:
    return None


class MapPhotoError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class Counter:
    """Photos given per key in a sliding window, in memory: the API is one process, and a restart only forgives a few."""

    def __init__(self, window: float, clock: Callable[[], float] = time.monotonic):
        self.window, self.clock = window, clock
        self.hits: Dict[str, Deque[Tuple[float, int]]] = defaultdict(deque)

    def used(self, key: str) -> int:
        q, now = self.hits[key], self.clock()
        while q and now - q[0][0] > self.window:
            q.popleft()
        if not q:
            self.hits.pop(key, None)
            return 0
        return sum(n for _, n in q)

    def add(self, key: str, n: int) -> None:
        if n > 0:
            self.hits[key].append((self.clock(), n))


SESSIONS = Counter(SESSION_TTL_S)
ADDRESSES = Counter(IP_WINDOW_S)


def is_robot(user_agent: Optional[str]) -> bool:
    return is_bot(user_agent) or device.is_headless(user_agent)


def _photo(p: dict, uri: str) -> dict:
    """One photo as the page shows it: the plain picture address, its size at MAX_WIDTH, who took it, and its Maps link."""
    w, h = int(p.get("widthPx") or 0), int(p.get("heightPx") or 0)
    width = min(w, MAX_WIDTH) if w else MAX_WIDTH
    height = round(h * width / w) if w and h else round(width * 3 / 4)
    authors = [{"name": (a.get("displayName") or "").strip(), "url": a.get("uri") or None}
               for a in p.get("authorAttributions") or [] if (a.get("displayName") or "").strip()]
    return {"image": uri, "width": width, "height": height, "authors": authors, "maps_url": p.get("googleMapsUri") or None}


class MapPhotos:
    """The switches, the caps and the calls to Google. `transport` is for tests."""

    def __init__(self, db, key: Optional[str], now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 sessions: Counter = SESSIONS, addresses: Counter = ADDRESSES, timeout: float = 8.0,
                 transport: Optional[httpx.AsyncBaseTransport] = None, place_of: PlaceOf = _no_place):
        self.db, self.place_of = db, place_of
        self.switches = db.get_collection(SWITCHES)
        self.days = db.get_collection(DAYS)
        self.key, self.now, self.timeout, self.transport = (key or "").strip(), now, timeout, transport
        self.sessions, self.addresses = sessions, addresses

    # ---- Google -----------------------------------------------------------------------------------------------------------
    async def _get(self, url: str, fields: Optional[str] = None, params: Optional[dict] = None) -> Optional[dict]:
        """The key goes in a header, never the address, so no log line ever carries it."""
        headers = {"X-Goog-Api-Key": self.key}
        if fields:
            headers["X-Goog-FieldMask"] = fields
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as c:
                r = await c.get(url, headers=headers, params=params)
        except httpx.HTTPError as e:
            log.warning("google map photos: %s", type(e).__name__)
            return None
        if r.status_code != 200:
            log.warning("google map photos: answered %s %s", r.status_code, r.text[:200])
            return None
        try:
            got = r.json()
        except ValueError:
            return None
        return got if isinstance(got, dict) else None

    async def _photos_of(self, place_id: str) -> Optional[List[dict]]:
        got = await self._get(DETAILS.format(id=place_id), PHOTO_FIELDS)
        if got is None:
            return None
        return [p for p in got.get("photos") or [] if isinstance(p, dict) and isinstance(p.get("name"), str)]

    async def _picture(self, name: str) -> Optional[str]:
        got = await self._get(MEDIA.format(name=name), params={"maxWidthPx": MAX_WIDTH, "skipHttpRedirect": "true"})
        uri = (got or {}).get("photoUri")
        return uri if isinstance(uri, str) and uri.startswith("https://") else None

    # ---- the day's count ----------------------------------------------------------------------------------------------------
    def _day(self) -> str:
        return self.now().astimezone(IST).date().isoformat()

    async def today(self) -> int:
        doc = await self.days.find_one({"_id": self._day()})
        return int((doc or {}).get("photos") or 0)

    async def _count(self, n: int) -> None:
        if n > 0:
            await self.days.update_one({"_id": self._day()}, {"$inc": {"photos": n}, "$set": {"at": self.now()}}, upsert=True)

    async def _fetch(self, place_id: str, start: int, n: int) -> Tuple[List[dict], int]:
        """(up to n photos from `start`, how many the place has); Google failing gives none, and the page leaves the section out."""
        listed = await self._photos_of(place_id)
        if not listed:
            return [], 0
        out = []
        for p in listed[start:start + n]:
            uri = await self._picture(p["name"])
            if uri:
                out.append(_photo(p, uri))
        await self._count(len(out))
        return out, len(listed)

    # ---- the page -----------------------------------------------------------------------------------------------------------
    async def _office(self, place_id: str) -> Optional[List[str]]:
        """The office types Google gives the place ([] when none), or None when Google did not answer."""
        got = await self._get(DETAILS.format(id=place_id), TYPE_FIELDS)
        return None if got is None else sorted(OFFICE_TYPES & set(got.get("types") or []))

    async def decide(self, regnos: Sequence[str], ask: bool) -> Optional[dict]:
        """The place a page's photos come from ({place_id, place}), or None when it shows none. The owner's switch wins; else the
        found pin, with its automatic office check. `ask`: may call Google for that check (a tap); without it (the page asking
        whether to offer the button) a pin not checked yet counts as on, and the tap checks it."""
        ids = [r for r in regnos if isinstance(r, str) and REGNO.match(r)][:20]
        if not ids or not self.key:
            return None
        sws = await self.switches.find({"_id": {"$in": ids}}).to_list(len(ids))
        owner = [d for d in sws if d.get("by") != AUTO]
        if owner:
            on = [d for d in owner if d.get("on") and d.get("place_id")]
            return on[0] if on and not any(not d.get("on") for d in owner) else None
        pin = await self.place_of(self.db, ids)
        if not pin or not pin.get("place_id"):
            return None
        auto = next((d for d in sws if d["_id"] == pin["regno"] and d.get("place_id") == pin["place_id"]), None)
        if auto is not None:
            return auto if auto.get("on") else None
        if not ask:
            return pin
        office = await self._office(pin["place_id"])
        if office is None:
            return None                       # asked again on the next tap
        doc = {"on": not office, "by": AUTO, "place_id": pin["place_id"], "place": pin.get("place") or "",
               "address": pin.get("address") or "", "project": pin.get("project") or "", "at": self.now(),
               "why": f"Google lists the place as a {office[0].replace('_', ' ')}" if office else ""}
        await self.switches.update_one({"_id": pin["regno"]}, {"$set": doc}, upsert=True)
        return doc if doc["on"] else None

    async def shown(self, regnos: Sequence[str], user_agent: Optional[str]) -> dict:
        """Whether the page offers the button: the project shows photos, the visitor is not a robot, and today's photos are not
        spent. No call to Google."""
        if is_robot(user_agent):
            return {"on": False}
        return {"on": bool(await self.decide(regnos, ask=False)) and await self.today() < DAY_PHOTOS}

    async def photos(self, regnos: Sequence[str], session: str, ip: str, user_agent: Optional[str], start: int = 0) -> dict:
        """The next photos for a visitor's tap: BATCH at most, inside the session, address and day caps. `left` is what the
        session may still see; `next` the index a "More" tap asks from, or None."""
        none = {"photos": [], "next": None, "left": 0}
        if is_robot(user_agent) or not SESSION_ID.match(session or ""):
            return none
        left = SESSION_PHOTOS - self.sessions.used(session)
        n = min(BATCH, left, IP_PHOTOS - self.addresses.used(ip or "?"), DAY_PHOTOS - await self.today())
        if n <= 0 or start < 0 or start > 20:
            return {**none, "left": max(left, 0)}
        sw = await self.decide(regnos, ask=True)
        if not sw:
            return {**none, "left": max(left, 0)}
        got, total = await self._fetch(sw["place_id"], start, n)
        self.sessions.add(session, len(got))
        self.addresses.add(ip or "?", len(got))
        left -= len(got)
        nxt = start + n if got and start + n < total and left > 0 else None
        return {"photos": got, "next": nxt, "left": max(left, 0), "place": sw.get("place") or ""}

    # ---- the owner ----------------------------------------------------------------------------------------------------------
    async def preview(self, regno: str, place_id: str, n: int = SESSION_PHOTOS) -> List[dict]:
        """What a project's page would show, for the owner to judge before turning it on. Counts towards the day's photos."""
        if not self.key:
            raise MapPhotoError("No Google Maps key is set", 503)
        if DAY_PHOTOS - await self.today() <= 0:
            raise MapPhotoError("Today's Google photos are used up; try again tomorrow", 429)
        got, _ = await self._fetch(place_id, 0, min(n, DAY_PHOTOS - await self.today()))
        return got

    async def set(self, regno: str, on: bool, place: Optional[dict], by: str, force: bool = False) -> dict:
        """The owner turns a project's Google photos on or off; it then stays as they said. On needs its kept pin, and a place
        Google does not type as an office unless `force` (the owner looked at the photos and wants them anyway)."""
        if not REGNO.match(regno or ""):
            raise MapPhotoError("Not a registration number")
        now = self.now()
        if not on:
            await self.switches.update_one({"_id": regno}, {"$set": {"on": False, "at": now, "by": by, "why": "",
                                                                     **({k: place.get(k) or "" for k in ("place", "address", "project")} if place else {}),
                                                                     **({"place_id": place["place_id"]} if place and place.get("place_id") else {})}},
                                           upsert=True)
            return await self.switches.find_one({"_id": regno}) or {"_id": regno, "on": False}
        if not place or not place.get("place_id"):
            raise MapPhotoError("This project has no Google Maps pin to show photos from", 404)
        if not self.key:
            raise MapPhotoError("No Google Maps key is set", 503)
        got = await self._get(DETAILS.format(id=place["place_id"]), TYPE_FIELDS)
        if got is None:
            raise MapPhotoError("Google Maps did not answer; try again", 502)
        office = sorted(OFFICE_TYPES & set(got.get("types") or []))
        if office and not force:
            raise MapPhotoError(f"Google lists this place as a {office[0].replace('_', ' ')}: its photos would be of the office, "
                                "not the building", 409)
        doc = {"on": True, "place_id": place["place_id"], "place": place.get("place") or "", "address": place.get("address") or "",
               "project": place.get("project") or "", "at": now, "by": by, "why": ""}
        await self.switches.update_one({"_id": regno}, {"$set": doc}, upsert=True)
        return {"_id": regno, **doc}

    async def decided(self) -> List[dict]:
        """Every switch kept: the owner's, and the automatic ones the first taps made, the latest first."""
        return await self.switches.find({}).sort("at", -1).to_list(500)

    async def status_of(self, regnos: Sequence[str]) -> Dict[str, dict]:
        return {d["_id"]: d for d in await self.switches.find({"_id": {"$in": list(regnos)}}).to_list(len(regnos) or 1)}


def view(doc: dict) -> dict:
    """A switch as Studio shows it."""
    at = doc.get("at")
    return {"regno": doc["_id"], "on": bool(doc.get("on")), "auto": doc.get("by", AUTO) == AUTO, "why": doc.get("why") or "",
            "place": doc.get("place") or "", "address": doc.get("address") or "",
            "project": doc.get("project") or "", "place_id": doc.get("place_id") or None,
            "maps_url": f"https://www.google.com/maps/place/?q=place_id:{doc['place_id']}" if doc.get("place_id") else None,
            "at": at.isoformat() if isinstance(at, datetime) else None}
