"""Owner-managed project photos for the Studio assistant (docs/plan/project-pages.md).

Manual photos live apart from the enrichment snapshot, so the builder-site reader cannot overwrite an owner's corrections.
Every mutation stores before and after snapshots; files are immutable and a remove only hides a record.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
import re
import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urljoin, urlparse, urlunsplit

import httpx
from app.modules.agentprojects.service import indexable
from app.modules.listings import projectlive
from app.modules.newsroom.store import Store
from app.platform.media import gone, keep_photo, PhotoError, small_url_of, UPLOADS

from . import plans
from .plans import CAPS, FLOOR_PLAN, KINDS, MAX_ROWS, PLAN_TYPES, SITE_KINDS, is_photo, kind_of, section_of

PHOTOS = "project_photos"
CHANGES = "project_photo_changes"
SETTINGS = "project_photo_settings"
MAX_PER_DAY = 400   # uploads and replacements a day (IST); raised from 200 with the assistant's photo day, 2026-12-18
MAX_BYTES = 10 * 1024 * 1024
REGNO = re.compile(r"^[A-Za-z0-9_-]{4,40}$")
PHOTO_ID = re.compile(r"^[a-f0-9]{32}$")
IST = timezone(timedelta(hours=5, minutes=30))
SOURCES = {"builder_site", "builder_maps_post", "own_photo"}
# AVIF too: builders' sites serve it (Pillow 11.3 reads it), and every upload is saved as WebP whatever it came as
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/avif"}
# the site's own agent site (the site's NEXT_PUBLIC_DEFAULT_AGENT_SLUG): a project page shows no listing photos of it
HOUSE_AGENT = "avasetu"
MAX_REDIRECTS = 3   # a builder's image address that forwards to its CDN (Nivaan's, 2026-12-17): each hop checked again
# How the image fetch introduces itself. A bare client name and an Accept line with no wildcard is what site firewalls turn away:
# K Raheja Corp's site answered every plan with HTTP 406 (2026-12-25) though the same files open in any browser. So the fetch names
# itself as a bot with a browser's Accept line and the builder's page as Referer (hotlink rules look for it), and only a refusal
# (403 or 406) is asked once more as a browser, the way newsroom.adapters reads sites that refuse bots.
FETCH_AGENTS = ("Mozilla/5.0 (compatible; AvasetuBot/1.0; +https://avasetu.in)",
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36")
FETCH_ACCEPT = "image/avif,image/webp,image/png,image/jpeg,image/*;q=0.8,*/*;q=0.5"
REFUSED = (403, 406)
RIGHTS = ("builder_permission", "own", "licensed")
PLAN_QUALITY = 92   # a plan's room names and sizes are small print, and 82 (a photo's) smears them
# what a plan says about itself, beside its caption; a photo carries none of them
PLAN_FIELDS = ("plan_type", "unit_type", "bhk", "tower", "size_sqft", "regno_part", "unit_type_key")


class ProjectPhotoError(ValueError):
    pass


def _day(now: datetime) -> str:
    return now.astimezone(IST).date().isoformat()


async def _primary(db, regno: str) -> dict:
    if not REGNO.fullmatch(regno or ""):
        raise ProjectPhotoError("Enter a valid MahaRERA registration number")
    doc = await Store(db).project(regno.strip().upper())
    if not doc:
        raise ProjectPhotoError("No project has this MahaRERA registration")
    if doc.get("cluster_primary"):
        doc = await Store(db).project(doc["cluster_primary"]) or doc
    return doc


def _view(doc: dict) -> dict:
    out = {k: doc.get(k) for k in ("id", "regno", "url", "small_url", "width", "height", "order", "main", "kind", "caption",
                                     "taken_on", "source", "source_url", "credit", "added_at", "added_by", "status", "managed",
                                     "rights", "section_order", "migrated_from", *PLAN_FIELDS)}
    out["kind"] = kind_of(doc) or None
    if not is_photo(doc):
        out["main"] = False
    return out


def _in_order(rows: list[dict]) -> list[dict]:
    return sorted((d for d in rows if d.get("status") == "live"), key=lambda d: (d.get("order", 0), d.get("id", "")))


async def _settle(coll, live: list[dict], now: datetime, by: str) -> None:
    """Write the order these live rows stand in, each one's place inside its own section, and the main picture: the first photo.
    A plan is never main, so a project with only plans has no main picture (its page opens on the builder's pictures, or none)."""
    main_id = next((d["id"] for d in live if is_photo(d)), None)
    places: dict[str, int] = {}
    for i, d in enumerate(live):
        name = section_of(d)
        want = {"order": i, "section_order": places.get(name, 0), "main": d["id"] == main_id}
        places[name] = want["section_order"] + 1
        if any(d.get(k) != v for k, v in want.items()):
            await coll.update_one({"_id": d["_id"]}, {"$set": {**want, "updated_at": now, "updated_by": by}})


async def _all(coll, regno: str) -> list[dict]:
    return await coll.find({"regno": regno}).sort("order", 1).sort("id", 1).to_list(MAX_ROWS)


async def _dated(db, regno: str, now: datetime) -> None:
    """The project's page says it changed: its sitemap date moves (areastats.pages.page_updated) and the site's kept copy, kept a
    day, is made again within minutes (seo.rebuild). Without it a new main photo waited for the nightly remake (Vivaan Park, a
    main photo set at 7:36 PM on 2026-12-17 still showed the clubhouse that night)."""
    await Store(db).set_project(regno, photos_changed_at=now)


async def _save_change(changes, regno: str, action: str, before: list, after: list, by: str, now: datetime,
                       curated_before: bool, curated_after: bool) -> str:
    change_id = uuid.uuid4().hex
    await changes.insert_one({"_id": change_id, "regno": regno, "action": action, "by": by, "at": now,
                              "before": before, "after": after, "curated_before": curated_before,
                              "curated_after": curated_after, "reverted": False})
    return change_id


async def _restore(coll, regno: str, snapshot: list, now: datetime, by: str) -> None:
    current = await _all(coll, regno)
    wanted = {d["id"]: d for d in snapshot}
    for doc in current:
        if doc["id"] not in wanted:
            await coll.update_one({"_id": doc["_id"]}, {"$set": {"status": "removed", "main": False,
                                                                      "updated_at": now, "updated_by": by}})
    for pid, doc in wanted.items():
        saved = {k: v for k, v in doc.items() if k != "_id"}
        await coll.replace_one({"_id": doc.get("_id", pid)}, {**saved, "updated_at": now, "updated_by": by}, upsert=True)


def _profile_pictures(project: dict) -> list[dict]:
    from app.modules.areastats.profile import public as profile_public
    profile = profile_public(project.get("profile"), doc=project) or {}
    return [p for p in profile.get("photos") or [] if p.get("url") and p.get("source", "builder") == "builder"]


async def _listing_pictures(db, regno: str) -> list[dict]:
    """The photos of the selling agent's live listing, which the project page shows before the builder's
    (propertyfacts.router.with_sheet), so the tool lists them too and the owner can set, order or hide them. They were outside it:
    House Deal's pictures, taken from their own site (scripts/house_deal_sync.py), opened Birla EVAM on a pool deck and Gulmohar
    City on an advert banner with no way to change either (2026-12-18)."""
    listing = projectlive.best(await projectlive.live_for_project(db, regno))
    if not listing:
        return []
    profile = await db.get_collection("agent_public_profiles").find_one({"agent_id": listing.get("agent_id"), "is_public": True})
    if not profile or not indexable(profile) or profile.get("slug") == HOUSE_AGENT:
        return []
    b = profile.get("branding_data") or {}
    agent = (b.get("business_name") or profile.get("agent_name") or profile.get("slug") or "").strip()
    return [{"url": u, "agent": agent} for u in projectlive.photo_paths(listing)]


def _profile_id(regno: str, url: str) -> str:
    return hashlib.sha256((regno + "\0" + url).encode()).hexdigest()[:32]


def _profile_item(regno: str, p: dict, order: int, main: bool) -> dict:
    site = (p.get("site") or "").strip()
    credit = f"Photo: {site}" if site else "Photo: the builder's website"
    return {"id": _profile_id(regno, p["url"]), "regno": regno, "url": p["url"], "small_url": None,
            "width": p.get("width"), "height": p.get("height"), "order": order, "main": main, "kind": "unknown",
            "caption": p.get("alt") or "Project photo from the builder's website", "taken_on": None, "source": "builder_site",
            "source_url": p.get("page_url"), "credit": credit, "added_at": None, "added_by": "builder_profile",
            "status": "live", "managed": False, "image_from": "builder_profile"}


def _listing_item(regno: str, p: dict, order: int, main: bool) -> dict:
    agent = p.get("agent") or "the selling agent"
    return {"id": _profile_id(regno, p["url"]), "regno": regno, "url": p["url"], "small_url": None, "width": None, "height": None,
            "order": order, "main": main, "kind": "unknown", "caption": f"Project photo from {agent}'s listing", "taken_on": None,
            "source": "agent_listing", "source_url": None, "credit": f"Photo: {agent}'s listing", "added_at": None,
            "added_by": "agent_listing", "status": "live", "managed": False, "image_from": "agent_listing"}


async def _outside_items(db, project: dict, regno: str) -> list[dict]:
    """The pictures the page shows that the tool did not add, in the page's order (RegisterProjectPage): the selling agent's
    listing photos, then the builder's. Each once; order and main are set where they join the list."""
    items = [_listing_item(regno, p, 0, False) for p in await _listing_pictures(db, regno)]
    items += [_profile_item(regno, p, 0, False) for p in _profile_pictures(project)]
    seen: set = set()
    return [x for x in items if not (x["url"] in seen or seen.add(x["url"]))]


def _room(rows: list[dict], item: dict) -> bool:
    """Room for one more in the item's section (plans.CAPS). Hidden rows count: they can come back."""
    name = section_of(item)
    return sum(section_of(d) == name for d in rows) < CAPS[name]


async def _seed_profile(coll, regno: str, items: list[dict], by: str, now: datetime) -> None:
    rows = await _all(coll, regno)
    known_urls = {d.get("url") for d in rows}
    active = [d for d in rows if d.get("status") == "live"]
    for item in items:
        if item["url"] in known_urls or not _room(rows, item):
            continue
        row = {**item, "order": len(active), "main": is_photo(item) and not any(is_photo(d) for d in active)}
        row.update({"managed": False, "added_at": now, "updated_at": now, "updated_by": by})
        await coll.insert_one(row)
        rows.append(row)
        active.append(row)
        known_urls.add(item["url"])


async def source_pages(db, regno: str, limit: int = 3) -> list[str]:
    """The builder pages a person (the owner, or the owner's assistant) took this project's shown pictures from. The
    enrichment reads them as the builder's own, so a site found by hand is not looked for again (2026-12-25)."""
    rows = await db.get_collection(PHOTOS).find({"regno": regno, "status": "live", "source": "builder_site"}).to_list(200)
    out: list[str] = []
    for d in rows:
        url = str(d.get("source_url") or "")
        if d.get("added_by") in ("builder_profile", "agent_listing") or not url.startswith("http"):
            continue
        if re.search(r"\.(?:jpe?g|png|webp|avif|pdf)(?:\?.*)?$", url, re.I) or url in out:
            continue
        out.append(url)
    return out[:limit]


async def list_photos(db, regno: str) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    rows = await _all(db.get_collection(PHOTOS), key)
    known = {d.get("url") for d in rows}
    active_count = sum(d.get("status") == "live" for d in rows)
    i = 0
    has_main = any(d.get("status") == "live" and d.get("main") and is_photo(d) for d in rows)
    for item in await _outside_items(db, project, key):
        if item["url"] not in known and _room(rows, item):
            main = not has_main and is_photo(item)
            has_main = has_main or main
            rows.append({**item, "order": active_count + i, "main": main})
            i += 1
    rows.sort(key=lambda d: (d.get("status") != "live", not d.get("main"), d.get("order", 0)))
    live = _in_order(rows)
    return {"regno": str(project["_id"]), "project": project.get("marketed_name_override") or project.get("name"),
            "limits": dict(CAPS), "items": [_view(d) for d in rows],
            # the live ids of each section in its own order, so nobody has to read the kinds to know what shows where
            "groups": {name: [d["id"] for d in live if section_of(d) == name] for name in CAPS}}


async def _image(body: dict) -> tuple[bytes, str]:
    encoded = body.get("image_base64")
    if isinstance(encoded, str) and encoded:
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as e:
            raise ProjectPhotoError("image_base64 must be valid base64 image data") from e
        if len(raw) > MAX_BYTES:
            raise ProjectPhotoError("Image must be 10 MB or smaller")
        return raw, "base64"
    url = str(body.get("image_url") or "").strip()
    if not url:
        raise ProjectPhotoError("Provide image_base64 or image_url")
    page = str(body.get("source_url") or "").strip()
    referer = {"Referer": page} if urlparse(page).scheme == "https" else {}
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False, trust_env=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                _public_https(url)
                for n, agent in enumerate(FETCH_AGENTS):
                    headers = {"User-Agent": agent, "Accept": FETCH_ACCEPT, "Accept-Language": "en-IN,en;q=0.9", **referer}
                    async with client.stream("GET", url, headers=headers) as res:
                        if res.status_code in REFUSED and n + 1 < len(FETCH_AGENTS):
                            continue   # a firewall's refusal of the bot: asked once more as a browser
                        got = await _read_image(res, url)
                        break
                if got[0] is None:   # forwarded: the next address is checked and asked in turn
                    url = got[1]
                    continue
                return got
        raise ProjectPhotoError(f"image_url forwarded more than {MAX_REDIRECTS} times")
    except httpx.HTTPError as e:
        raise ProjectPhotoError("Could not read image_url") from e


async def _read_image(res, url: str) -> tuple:
    """One answer of the image fetch: (None, next address) when it forwards, else (bytes, the address they came from)."""
    if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("location"):
        return None, urljoin(url, res.headers["location"])
    if res.status_code != 200:
        raise ProjectPhotoError(f"image_url returned HTTP {res.status_code}")
    ctype = (res.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if ctype not in IMAGE_TYPES:
        raise ProjectPhotoError("Only JPEG, PNG, WebP and AVIF images are accepted")
    if int(res.headers.get("content-length") or 0) > MAX_BYTES:
        raise ProjectPhotoError("Image must be 10 MB or smaller")
    chunks, size = [], 0
    async for chunk in res.aiter_bytes():
        size += len(chunk)
        if size > MAX_BYTES:
            raise ProjectPhotoError("Image must be 10 MB or smaller")
        chunks.append(chunk)
    if not chunks:
        raise ProjectPhotoError("Image address returned an empty file")
    return b"".join(chunks), url


def _public_https(url: str) -> None:
    """Refuse an address that is not public HTTPS on the internet, or that is a Google user's photo: checked for the address
    given and again for every address it forwards to, so a redirect cannot lead to a private or internal machine."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ProjectPhotoError("image_url must be a public HTTPS image address")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".local", ".internal")):
        raise ProjectPhotoError("Private image addresses are not allowed")
    if host == "googleusercontent.com" or host.endswith((".googleusercontent.com", ".ggpht.com")) or host == "places.googleapis.com":
        raise ProjectPhotoError("Google user and Places photos cannot be copied into Avasetu; use the Maps fallback with its attribution instead")
    try:
        addresses = {ipaddress.ip_address(x[4][0]) for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
    except (OSError, ValueError) as e:
        raise ProjectPhotoError("Could not resolve image_url") from e
    if not addresses or any(not ip.is_global for ip in addresses):
        raise ProjectPhotoError("image_url must resolve only to public internet addresses")


def _source(source: str, source_url: Optional[str], credit: str) -> tuple[str, Optional[str], str]:
    source = str(source or "").strip()
    if source not in SOURCES:
        raise ProjectPhotoError("source must be builder_site, builder_maps_post or own_photo; Google user photos are not accepted")
    source_url = (source_url or "").strip() or None
    if source != "own_photo" and not source_url:
        raise ProjectPhotoError("source_url is required for builder_site and builder_maps_post")
    if source_url:
        parsed = urlparse(source_url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ProjectPhotoError("source_url must be an HTTPS page that documents the photo source")
        host = parsed.hostname.lower()
        if source == "builder_maps_post" and not (host == "maps.app.goo.gl" or host.endswith(".google.com") and "/maps" in parsed.path):
            raise ProjectPhotoError("builder_maps_post must link to the builder's own Google Maps listing")
        source_url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    credit = " ".join(str(credit or "").split())[:160]
    if not credit:
        raise ProjectPhotoError("credit is required")
    return source, source_url, credit


def _photo_image(raw: bytes, regno: str, photo_id: str, kind: str = "") -> dict:
    try:
        saved = keep_photo(raw, f"project_manual/{regno}", photo_id, root=UPLOADS,
                           **({} if is_photo({"kind": kind}) else {"quality": PLAN_QUALITY}))
    except PhotoError as e:
        raise ProjectPhotoError(str(e)) from e
    return {"url": saved["url"], "small_url": saved["small_url"], "width": saved["width"], "height": saved["height"]}


def _kind(kind: str, caption: str, taken_on: Optional[str]) -> tuple[str, str, Optional[str]]:
    kind = str(kind or "").strip()
    if kind not in KINDS:
        raise ProjectPhotoError("kind must be one of: " + ", ".join(KINDS))
    caption = " ".join(str(caption or "").split())[:200]
    if plans.OPENS.match(caption) and kind not in SITE_KINDS:
        kind = FLOOR_PLAN
    if not caption:
        caption = {"render": "Artist's impression", **plans.NAMES}.get(kind, "Project photo")
    if not is_photo({"kind": kind}) and taken_on:
        raise ProjectPhotoError("taken_on is for a real photo, not a plan")
    if taken_on:
        if kind != "real" or not re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", str(taken_on)):
            raise ProjectPhotoError("taken_on is optional, and must be YYYY-MM or YYYY-MM-DD for a real photo")
        try:
            datetime.fromisoformat(str(taken_on) + ("-01" if len(str(taken_on)) == 7 else ""))
        except ValueError as e:
            raise ProjectPhotoError("taken_on is not a valid date") from e
    return kind, caption, taken_on


def _text(value, limit: int = 40) -> Optional[str]:
    return " ".join(str(value or "").split())[:limit] or None


def _plan_facts(kind: str, given: dict, caption: str) -> dict:
    """What a floor plan says about itself: its home type ("2 BHK"), tower, size and whether it is one home or a whole floor. What
    the owner sends wins; what they leave out is read from the caption ("Floor plan: 2 BHK, Tower A"). A photo carries none of it,
    and a master or site plan is of the whole site, so it only names its registration."""
    sent = {k: given.get(k) for k in PLAN_FIELDS if given.get(k) not in ("", None)}
    allowed = PLAN_FIELDS if kind == FLOOR_PLAN else ("tower", "regno_part") if kind in SITE_KINDS else ()
    wrong = [k for k in sent if k not in allowed and k != "bhk"]
    if wrong:
        raise ProjectPhotoError(f"{', '.join(wrong)}: only for a floor plan (kind floor_plan)")
    if kind not in (FLOOR_PLAN, *SITE_KINDS):
        return {k: None for k in PLAN_FIELDS}
    said = plans.read_caption(caption) if kind == FLOOR_PLAN else {}
    out = {k: _text(sent.get(k) or said.get(k)) for k in ("unit_type", "tower", "plan_type", "unit_type_key")}
    if out["plan_type"] not in (None, *PLAN_TYPES):
        raise ProjectPhotoError("plan_type must be unit or typical_floor")
    if kind == FLOOR_PLAN and not out["plan_type"] and out["unit_type"]:
        out["plan_type"] = "unit"
    out["bhk"] = plans.bhk_of(out["unit_type"])
    out["regno_part"] = str(sent["regno_part"]).strip().upper() if sent.get("regno_part") else None
    if out["regno_part"] and not REGNO.fullmatch(out["regno_part"]):
        raise ProjectPhotoError("regno_part must be the MahaRERA registration the plan belongs to")
    size = sent.get("size_sqft", said.get("size_sqft"))
    if size is not None:
        try:
            size = int(round(float(size)))
        except (TypeError, ValueError, OverflowError) as e:
            raise ProjectPhotoError("size_sqft must be a number of square feet") from e
        if not plans.SQFT[0] <= size <= plans.SQFT[1]:
            raise ProjectPhotoError(f"size_sqft must be between {plans.SQFT[0]} and {plans.SQFT[1]}")
    return {**out, "size_sqft": size}


def _rights(value, source: str) -> str:
    """Why we may show it: the builder's permission for what is theirs, our own otherwise, unless the owner says it is licensed."""
    value = str(value or "").strip() or ("own" if source == "own_photo" else "builder_permission")
    if value not in RIGHTS:
        raise ProjectPhotoError("rights must be builder_permission, own or licensed")
    return value


def _full(kind: str) -> ProjectPhotoError:
    name = section_of({"kind": kind})
    return ProjectPhotoError(f"This project has reached its limit of {CAPS[name]} {plans.SAID[name]}s; hidden ones count, and can be shown again")


async def _daily_room(db, now: datetime) -> None:
    n = await db.get_collection(CHANGES).count_documents({"at": {"$gte": datetime.fromisoformat(_day(now)).replace(tzinfo=IST).astimezone(timezone.utc)},
                                                         "action": {"$in": ["photo_upload", "photo_replace"]}})
    if n >= MAX_PER_DAY:
        raise ProjectPhotoError(f"The daily photo upload limit ({MAX_PER_DAY}) has been reached")


async def upload(db, regno: str, body: dict, by: str, now: datetime) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    coll, changes = db.get_collection(PHOTOS), db.get_collection(CHANGES)
    rows = await _all(coll, key)
    settings = db.get_collection(SETTINGS)
    setting = await settings.find_one({"_id": key})
    curated_before = bool(setting and setting.get("curated"))
    await _seed_profile(coll, key, await _outside_items(db, project, key), by, now)
    rows = await _all(coll, key)
    live = [d for d in rows if d.get("status") == "live"]
    await _daily_room(db, now)
    source, source_url, credit = _source(body.get("source"), body.get("source_url"), body.get("credit"))
    kind, caption, taken_on = _kind(body.get("kind"), body.get("caption"), body.get("taken_on"))
    if not _room(rows, {"kind": kind}):
        raise _full(kind)
    plan = _plan_facts(kind, body, caption)
    rights = _rights(body.get("rights"), source)
    raw, image_from = await _image(body)
    pid = uuid.uuid4().hex
    stored = _photo_image(raw, key, pid, kind)
    before = await _all(coll, key)
    item = {"id": pid, "regno": key, **stored, "order": len(live),
            "section_order": sum(section_of(d) == section_of({"kind": kind}) for d in live),
            "main": is_photo({"kind": kind}) and not any(is_photo(d) for d in live), "kind": kind, "rights": rights,
            "caption": caption, "taken_on": taken_on, **plan, "source": source, "source_url": source_url, "image_from": image_from, "credit": credit,
            "status": "live", "added_at": now, "added_by": by, "updated_at": now, "updated_by": by}
    await coll.insert_one(item)
    await settings.update_one({"_id": key}, {"$set": {"curated": True, "updated_at": now, "updated_by": by}}, upsert=True)
    after = await _all(coll, key)
    change_id = await _save_change(changes, key, "photo_upload", before, after, by, now, curated_before, True)
    await _dated(db, key, now)
    return {"photo": _view(item), "change_id": change_id}


async def _mutate(db, regno: str, action: str, by: str, now: datetime, fn) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    coll, changes = db.get_collection(PHOTOS), db.get_collection(CHANGES)
    settings = db.get_collection(SETTINGS)
    setting = await settings.find_one({"_id": key})
    curated_before = bool(setting and setting.get("curated"))
    before = await _all(coll, key)
    await _seed_profile(coll, key, await _outside_items(db, project, key), by, now)
    result = await fn(coll, key, await _all(coll, key))
    await settings.update_one({"_id": key}, {"$set": {"curated": True, "updated_at": now, "updated_by": by}}, upsert=True)
    after = await _all(coll, key)
    change_id = await _save_change(changes, key, action, before, after, by, now, curated_before, True)
    await _dated(db, key, now)
    return {**result, "change_id": change_id}


async def set_main(db, regno: str, photo_id: str, by: str, now: datetime) -> dict:
    async def apply(coll, key, rows):
        active = _in_order(rows)
        chosen = next((d for d in active if d.get("id") == photo_id), None)
        if not chosen:
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        if not is_photo(chosen):
            raise ProjectPhotoError("A plan cannot be the main picture; it shows in the page's Floor plans section")
        await _settle(coll, [chosen, *[d for d in active if d["id"] != photo_id]], now, by)
        return {"main_photo_id": photo_id}
    return await _mutate(db, regno, "photo_set_main", by, now, apply)


async def reorder(db, regno: str, photo_ids: list[str], by: str, now: datetime) -> dict:
    """The order of the whole project, or of one or more whole sections (every photo, or every floor plan): the rest keep theirs."""
    async def apply(coll, key, rows):
        active = _in_order(rows)
        by_id = {d["id"]: d for d in active}
        named = {section_of(by_id[i]) for i in photo_ids if i in by_id}
        moving = [d["id"] for d in active if section_of(d) in named]
        if len(photo_ids) != len(set(photo_ids)) or set(photo_ids) != set(moving):
            raise ProjectPhotoError("photo_ids must include every live photo exactly once (or every live plan, to order the plans)")
        turn = iter(photo_ids)
        await _settle(coll, [by_id[next(turn)] if section_of(d) in named else d for d in active], now, by)
        return {"order": photo_ids}
    return await _mutate(db, regno, "photo_order", by, now, apply)


async def label(db, regno: str, photo_id: str, body: dict, by: str, now: datetime) -> dict:
    async def apply(coll, key, rows):
        doc = next((d for d in rows if d.get("id") == photo_id and d.get("status") == "live"), None)
        if not doc:
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        kind = body.get("kind", doc.get("kind"))
        taken_on = body.get("taken_on", doc.get("taken_on"))
        if kind in KINDS and not is_photo({"kind": kind}) and "taken_on" not in body:
            taken_on = None   # a photo turned into a plan drops the date it was taken
        kind, caption, taken_on = _kind(kind, body.get("caption", doc.get("caption")), taken_on)
        name = section_of({"kind": kind})
        if section_of(doc) != name and not _room(rows, {"kind": kind}):
            raise _full(kind)
        # a plan keeps what it said unless told otherwise; its old facts go when it becomes another kind of picture, and what was
        # read from the old caption goes when the caption changes
        kept = {k: doc.get(k) for k in PLAN_FIELDS} if kind_of(doc) == kind and "caption" not in body else {}
        plan = _plan_facts(kind, {**kept, **{k: v for k, v in body.items() if k in PLAN_FIELDS}}, caption)
        change = {"kind": kind, "caption": caption, "taken_on": taken_on, **plan}
        if "rights" in body:
            change["rights"] = _rights(body["rights"], doc.get("source") or "")
        await coll.update_one({"_id": doc["_id"]}, {"$set": {**change, "updated_at": now, "updated_by": by}})
        await _settle(coll, _in_order(await _all(coll, key)), now, by)
        return {"photo_id": photo_id, **change}
    return await _mutate(db, regno, "photo_label", by, now, apply)


async def replace_project(db, regno: str, photo_id: str, body: dict, by: str, now: datetime) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    await _daily_room(db, now)
    raw, image_from = await _image(body)
    old = next((d for d in await _all(db.get_collection(PHOTOS), key) if d.get("id") == photo_id), {})
    new_image = _photo_image(raw, key, uuid.uuid4().hex, kind_of(old))
    async def apply(c, row_key, rows):
        doc = next((d for d in rows if d.get("id") == photo_id and d.get("status") == "live"), None)
        if not doc:
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        await c.update_one({"_id": doc["_id"]}, {"$set": {**new_image, "image_from": image_from,
                                                                "updated_at": now, "updated_by": by}})
        return {"photo_id": photo_id, "photo": {**_view(doc), **new_image}}
    return await _mutate(db, key, "photo_replace", by, now, apply)


async def remove(db, regno: str, photo_id: str, by: str, now: datetime) -> dict:
    async def apply(coll, key, rows):
        doc = next((d for d in rows if d.get("id") == photo_id and d.get("status") == "live"), None)
        if not doc:
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        await coll.update_one({"_id": doc["_id"]}, {"$set": {"status": "removed", "main": False,
                                                                  "updated_at": now, "updated_by": by}})
        await _settle(coll, _in_order(await _all(coll, key)), now, by)
        return {"removed_photo_id": photo_id, "hidden": True}
    return await _mutate(db, regno, "photo_remove", by, now, apply)


async def revert(db, change_id: str, by: str, now: datetime) -> dict:
    changes, coll = db.get_collection(CHANGES), db.get_collection(PHOTOS)
    change = await changes.find_one({"_id": change_id})
    if not change:
        raise ProjectPhotoError("No photo change with that id")
    if change.get("reverted"):
        raise ProjectPhotoError("That photo change has already been undone")
    before = await _all(coll, change["regno"])
    settings = db.get_collection(SETTINGS)
    setting = await settings.find_one({"_id": change["regno"]})
    curated_before = bool(setting and setting.get("curated"))
    await _restore(coll, change["regno"], change.get("before") or [], now, by)
    if change.get("curated_before"):
        await settings.update_one({"_id": change["regno"]}, {"$set": {"curated": True, "updated_at": now, "updated_by": by}}, upsert=True)
    else:
        await settings.update_one({"_id": change["regno"]}, {"$set": {"curated": False, "updated_at": now, "updated_by": by}}, upsert=True)
    after = await _all(coll, change["regno"])
    undo_id = await _save_change(changes, change["regno"], "photo_revert", before, after, by, now,
                                 curated_before, bool(change.get("curated_before")))
    await _dated(db, change["regno"], now)
    await changes.update_one({"_id": change_id}, {"$set": {"reverted": True, "reverted_by": by, "reverted_at": now,
                                                               "revert_change_id": undo_id}})
    return {"undid": change_id, "undo_change_id": undo_id, "regno": change["regno"], "photos": [_view(d) for d in after]}


def _credit(credit: Optional[str]) -> Optional[str]:
    """Who to credit, without a "Photo:" or "Plan:" of its own: the page writes "Photo: <credit>" under a photo and "Plan: <credit>"
    under a plan, and a builder's photo taken into the tool is credited "Photo: <site>" (_profile_item), so The Strand's page read
    "Photo: Photo: abodes.thestrand.in" (2026-12-18). The night run of 2026-12-25 credited its plans "Plan: Duville Estates", which
    the Floor plans section would have shown as "Plan: Plan: Duville Estates"."""
    return re.sub(r"^\s*(?:(?:photo|plan)\s*:\s*)+", "", credit or "", flags=re.I) or None


async def public_photos(db, primary_regno: str) -> Optional[list[dict]]:
    setting = await db.get_collection(SETTINGS).find_one({"_id": primary_regno})
    if not setting or not setting.get("curated"):
        return None
    rows = await _all(db.get_collection(PHOTOS), primary_regno)
    rows = [d for d in rows if d.get("status") == "live" and is_photo(d) and not gone(d["url"])]
    rows.sort(key=lambda d: (not d.get("main"), d.get("order", 0)))
    # a builder's photo taken into the tool was stored with no small copy: the one on disk, once photo_sizes has made it
    return [{"url": d["url"], "small_url": d.get("small_url") or small_url_of(d["url"]), "width": d.get("width"), "height": d.get("height"),
             "alt": d.get("caption") or "Project photo", "site": None, "page_url": None, "source": "manual", "credit": _credit(d.get("credit")), "source_url": d.get("source_url"),
             "photo_kind": d.get("kind"), "taken_on": d.get("taken_on"), "order": d.get("order"), "id": d.get("id")}
            for d in rows]


async def public_plans(db, primary_regno: str) -> list[dict]:
    """The owner's plans for the page's Floor plans section, floor plans first and then the master and site plans, each in the
    tool's order: shaped like the builder's plans (areastats.profile) so the section shows them first, with what each one says and
    its credit. Never in the gallery (public_photos) or on a card (main_photos)."""
    setting = await db.get_collection(SETTINGS).find_one({"_id": primary_regno})
    if not setting or not setting.get("curated"):
        return []
    rows = _in_order(await _all(db.get_collection(PHOTOS), primary_regno))
    rows = [d for d in rows if not is_photo(d) and not gone(d["url"])]
    rows.sort(key=lambda d: kind_of(d) != FLOOR_PLAN)
    out = []
    for d in rows:
        # a row from before the kind existed ("Floor plan: 2 BHK, Tower A") is read from its caption until the migration has run
        said = plans.read_caption(d.get("caption")) if kind_of(d) == FLOOR_PLAN else {}
        d = {**d, **{k: d.get(k) or said.get(k) for k in ("plan_type", "unit_type", "tower", "size_sqft")}}
        if d["plan_type"] == "typical_floor" and plans.several_types(d.get("caption")):
            d["unit_type"] = None   # saved as its first type before the caption rule knew better (2026-12-25)
        out.append({"url": d["url"], "small_url": d.get("small_url") or small_url_of(d["url"]), "width": d.get("width"),
                    "height": d.get("height"), "alt": plans.alt(d), "label": plans.label(d), "site": None, "page_url": None,
                    "source": "manual", "credit": _credit(d.get("credit")), "source_url": d.get("source_url"),
                    "photo_kind": kind_of(d), "plan_type": d.get("plan_type"), "unit_type": d.get("unit_type"),
                    "bhk": plans.bhk_of(d.get("unit_type")), "tower": d.get("tower"), "size_sqft": d.get("size_sqft"),
                    "regno_part": d.get("regno_part"), "id": d.get("id")})
    return out


async def main_photos(db, regnos: list[str]) -> dict[str, list[dict]]:
    """{regno: its owner-chosen photos as its page shows them, main first} for the projects whose photos the owner curates: the
    cards of a list lead with the same picture as each project's page (public_photos), read in two queries, not two per card."""
    wanted = [r for r in dict.fromkeys(regnos) if r]
    if not wanted:
        return {}
    curated = {d["_id"] for d in await db.get_collection(SETTINGS).find({"_id": {"$in": wanted}}).to_list(len(wanted))
               if d.get("curated")}
    if not curated:
        return {}
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": sorted(curated)}, "status": "live"}) \
        .to_list(len(curated) * MAX_ROWS)
    out: dict[str, list[dict]] = {}
    for d in sorted(rows, key=lambda d: (not d.get("main"), d.get("order", 0))):
        if d.get("url") and is_photo(d) and not gone(d["url"]):   # an empty frame on a card, as on the page
            out.setdefault(d["regno"], []).append({"url": d["url"], "alt": d.get("caption") or "", "source": "manual"})
    return out


async def planned(db, regnos: list[str]) -> set[str]:
    """The registrations with a floor plan of the owner's on their page; a master or site plan alone is no floor plan."""
    wanted = [r for r in dict.fromkeys(regnos) if r]
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": wanted}, "status": "live"}).to_list(None) if wanted else []
    return {d["regno"] for d in rows if kind_of(d) == FLOOR_PLAN and not gone(d["url"])}


async def hidden_urls(db, regnos: list[str]) -> dict[str, set[str]]:
    """{regno: the addresses of the photos the owner hid} for the projects whose photos the owner curates. A hidden builder's
    picture is still in the record's own profile, which pages and cards add after the owner's list, so they leave these out:
    hiding one in the photo tool left it on the page (My Home Sanctuary's three builder photos, 2026-12-18). A builder's picture
    the owner marked a plan is named here too: the page shows it in Floor plans (public_plans), not again among the
    photos or on a card."""
    wanted = [r for r in dict.fromkeys(regnos) if r]
    if not wanted:
        return {}
    curated = {d["_id"] for d in await db.get_collection(SETTINGS).find({"_id": {"$in": wanted}}).to_list(len(wanted))
               if d.get("curated")}
    if not curated:
        return {}
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": sorted(curated)}}).to_list(len(curated) * MAX_ROWS)
    live = {(d["regno"], d.get("url")) for d in rows if d.get("status") == "live" and is_photo(d)}
    out: dict[str, set[str]] = {}
    for d in rows:
        plan = d.get("status") == "live" and not is_photo(d)
        if (plan or d.get("status") == "removed") and d.get("url") and (d["regno"], d["url"]) not in live:
            out.setdefault(d["regno"], set()).add(d["url"])
    return out


async def taken_urls(db, regnos: list[str]) -> dict[str, set[str]]:
    """{regno: every picture address the tool holds, shown or hidden} for the projects whose photos the owner curates. Once the
    tool holds the selling agent's listing photos, the page and the cards show them from the tool, in the owner's order and less
    the hidden ones, not again from the listing (propertyfacts.with_sheet, areastats.cardphotos)."""
    wanted = [r for r in dict.fromkeys(regnos) if r]
    if not wanted:
        return {}
    curated = {d["_id"] for d in await db.get_collection(SETTINGS).find({"_id": {"$in": wanted}}).to_list(len(wanted))
               if d.get("curated")}
    if not curated:
        return {}
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": sorted(curated)}}).to_list(len(curated) * MAX_ROWS)
    out: dict[str, set[str]] = {}
    for d in rows:
        if d.get("url"):
            out.setdefault(d["regno"], set()).add(d["url"])
    return out


async def taken_for(db, regno: str) -> set[str]:
    """`taken_urls` for one registration, read under its cluster's primary as the tool keeps it."""
    doc = await Store(db).project((regno or "").strip().upper()) if REGNO.fullmatch(regno or "") else None
    key = str((doc or {}).get("cluster_primary") or (doc or {}).get("_id") or regno)
    return (await taken_urls(db, [key])).get(key) or set()


async def history(db, since: datetime, limit: int = 200) -> list[dict]:
    rows = await db.get_collection(CHANGES).find({"at": {"$gte": since}}).sort("at", -1).limit(limit).to_list(limit)
    return [{"change_id": d["_id"], "regno": d["regno"], "action": d["action"], "by": d.get("by"), "at": d.get("at"),
             "reverted": bool(d.get("reverted")), "revert_change_id": d.get("revert_change_id"),
             "before": [_view(x) for x in d.get("before") or []], "after": [_view(x) for x in d.get("after") or []]}
            for d in rows]


MIGRATED = ("kind", "plan_type", "unit_type", "tower", "size_sqft")


async def plan_rows(db, regno: Optional[str] = None) -> list[dict]:
    """The live uploads whose caption says they are a plan and whose kind does not yet: what the migration would move, and to
    what. The builder-site reader's pictures are not here: it named photos wrongly before, so those are only reported
    (scripts/move_floor_plans.py) for the owner to relabel."""
    found = []
    for d in await db.get_collection(PHOTOS).find({"status": "live", **({"regno": regno} if regno else {})}).to_list(None):
        said = plans.read_caption(d.get("caption"))
        if said and d.get("managed") is not False and d.get("kind") not in (FLOOR_PLAN, *SITE_KINDS):
            found.append({"id": d["id"], "regno": d["regno"], "url": d.get("url"), "caption": d.get("caption"),
                          "main": bool(d.get("main")), "order": d.get("order", 0), "from": d.get("kind"),
                          **{k: said.get(k) for k in MIGRATED}})
    return sorted(found, key=lambda x: (x["regno"], x["order"], x["id"]))


async def move_plans(db, reviewed: dict[str, dict], by: str, now: datetime) -> dict:
    """Give each reviewed plan its own kind. `reviewed` is {photo id: what the eye check read off the plan}: only those rows move
    (docs/plan/project-pages.md: nothing moves on its caption alone), and a value read off the picture wins over the caption's.
    The order stays, a plan that was the main picture gives its place to the next photo, and the old caption is kept in
    `migrated_from`. One change a project in the ledger, so photo_revert undoes it. A second run finds nothing left to move."""
    coll, changes = db.get_collection(PHOTOS), db.get_collection(CHANGES)
    todo: dict[str, list[dict]] = {}
    for row in await plan_rows(db):
        if row["id"] in reviewed:
            todo.setdefault(row["regno"], []).append({**row, **{k: v for k, v in reviewed[row["id"]].items() if k in MIGRATED and v}})
    # everything is checked before anything is written: one bad value in the reviewed list must not leave half the projects moved
    facts = {}
    for found in todo.values():
        for row in found:
            if row["kind"] not in (FLOOR_PLAN, *SITE_KINDS):
                raise ProjectPhotoError(f"{row['id']}: a plan's kind must be floor_plan, master_plan or site_plan")
            given = {k: row[k] for k in MIGRATED[1:]} if row["kind"] == FLOOR_PLAN else {}
            facts[row["id"]] = _plan_facts(row["kind"], given, row["caption"] or "")
    moved = {}
    for regno, found in todo.items():
        before = await _all(coll, regno)
        for row in found:
            await coll.update_one({"regno": regno, "id": row["id"]}, {"$set": {
                **facts[row["id"]], "kind": row["kind"], "taken_on": None, "migrated_from": row["caption"],
                "updated_at": now, "updated_by": by}})
        await _settle(coll, _in_order(await _all(coll, regno)), now, by)
        setting = await db.get_collection(SETTINGS).find_one({"_id": regno})
        curated = bool(setting and setting.get("curated"))
        moved[regno] = {"photos": [row["id"] for row in found],
                        "change_id": await _save_change(changes, regno, "photo_label", before, await _all(coll, regno), by, now, curated, curated)}
        await _dated(db, regno, now)
    return {"projects": len(moved), "plans": sum(len(v["photos"]) for v in moved.values()), "moved": moved}
