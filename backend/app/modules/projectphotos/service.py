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

PHOTOS = "project_photos"
CHANGES = "project_photo_changes"
SETTINGS = "project_photo_settings"
MAX_PER_PROJECT = 20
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
    return {k: doc.get(k) for k in ("id", "regno", "url", "small_url", "width", "height", "order", "main", "kind", "caption",
                                      "taken_on", "source", "source_url", "credit", "added_at", "added_by", "status", "managed")}


async def _all(coll, regno: str) -> list[dict]:
    return await coll.find({"regno": regno}).sort("order", 1).sort("id", 1).to_list(MAX_PER_PROJECT)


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


async def _seed_profile(coll, regno: str, items: list[dict], by: str, now: datetime) -> None:
    rows = await _all(coll, regno)
    known_urls = {d.get("url") for d in rows}
    active = [d for d in rows if d.get("status") == "live"]
    for item in items:
        if item["url"] in known_urls or len(rows) >= MAX_PER_PROJECT:
            continue
        row = {**item, "order": len(active), "main": not active}
        row.update({"managed": False, "added_at": now, "updated_at": now, "updated_by": by})
        await coll.insert_one(row)
        rows.append(row)
        active.append(row)
        known_urls.add(item["url"])


async def list_photos(db, regno: str) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    rows = await _all(db.get_collection(PHOTOS), key)
    known = {d.get("url") for d in rows}
    active_count = sum(d.get("status") == "live" for d in rows)
    i = 0
    for item in await _outside_items(db, project, key):
        if item["url"] not in known and len(rows) < MAX_PER_PROJECT:
            rows.append({**item, "order": active_count + i, "main": active_count + i == 0})
            i += 1
    rows.sort(key=lambda d: (d.get("status") != "live", not d.get("main"), d.get("order", 0)))
    return {"regno": str(project["_id"]), "project": project.get("marketed_name_override") or project.get("name"),
            "limit_per_project": MAX_PER_PROJECT, "items": [_view(d) for d in rows]}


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
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=False, trust_env=False) as client:
            for _ in range(MAX_REDIRECTS + 1):
                _public_https(url)
                async with client.stream("GET", url, headers={"Accept": ", ".join(sorted(IMAGE_TYPES))}) as res:
                    if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("location"):
                        url = urljoin(url, res.headers["location"])
                        continue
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
        raise ProjectPhotoError(f"image_url forwarded more than {MAX_REDIRECTS} times")
    except httpx.HTTPError as e:
        raise ProjectPhotoError("Could not read image_url") from e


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


def _photo_image(raw: bytes, regno: str, photo_id: str) -> dict:
    try:
        saved = keep_photo(raw, f"project_manual/{regno}", photo_id, root=UPLOADS)
    except PhotoError as e:
        raise ProjectPhotoError(str(e)) from e
    return {"url": saved["url"], "small_url": saved["small_url"], "width": saved["width"], "height": saved["height"]}


def _kind(kind: str, caption: str, taken_on: Optional[str]) -> tuple[str, str, Optional[str]]:
    kind = str(kind or "").strip()
    if kind not in {"render", "real"}:
        raise ProjectPhotoError("kind must be render or real")
    caption = " ".join(str(caption or "").split())[:200]
    if not caption:
        caption = "Artist's impression" if kind == "render" else "Project photo"
    if taken_on:
        if kind != "real" or not re.fullmatch(r"\d{4}-\d{2}(?:-\d{2})?", str(taken_on)):
            raise ProjectPhotoError("taken_on is optional, and must be YYYY-MM or YYYY-MM-DD for a real photo")
        try:
            datetime.fromisoformat(str(taken_on) + ("-01" if len(str(taken_on)) == 7 else ""))
        except ValueError as e:
            raise ProjectPhotoError("taken_on is not a valid date") from e
    return kind, caption, taken_on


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
    if len(rows) >= MAX_PER_PROJECT:
        raise ProjectPhotoError(f"This project has reached its {MAX_PER_PROJECT}-photo lifetime limit; hidden photos remain restorable")
    await _daily_room(db, now)
    source, source_url, credit = _source(body.get("source"), body.get("source_url"), body.get("credit"))
    kind, caption, taken_on = _kind(body.get("kind"), body.get("caption"), body.get("taken_on"))
    raw, image_from = await _image(body)
    pid = uuid.uuid4().hex
    stored = _photo_image(raw, key, pid)
    before = await _all(coll, key)
    item = {"id": pid, "regno": key, **stored, "order": len(live), "main": not live, "kind": kind, "caption": caption,
            "taken_on": taken_on, "source": source, "source_url": source_url, "image_from": image_from, "credit": credit,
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
        active = [d for d in rows if d.get("status") == "live"]
        if not any(d.get("id") == photo_id for d in active):
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        ordered = [next(d for d in active if d["id"] == photo_id), *[d for d in active if d["id"] != photo_id]]
        for i, d in enumerate(ordered):
            await coll.update_one({"_id": d["_id"]}, {"$set": {"main": i == 0, "order": i, "updated_at": now, "updated_by": by}})
        return {"main_photo_id": photo_id}
    return await _mutate(db, regno, "photo_set_main", by, now, apply)


async def reorder(db, regno: str, photo_ids: list[str], by: str, now: datetime) -> dict:
    async def apply(coll, key, rows):
        active = [d for d in rows if d.get("status") == "live"]
        ids = [d.get("id") for d in active]
        if len(photo_ids) != len(set(photo_ids)) or set(photo_ids) != set(ids):
            raise ProjectPhotoError("photo_ids must include every live photo exactly once")
        for i, pid in enumerate(photo_ids):
            await coll.update_one({"regno": key, "id": pid, "status": "live"}, {"$set": {"order": i, "main": i == 0,
                                                                                         "updated_at": now, "updated_by": by}})
        return {"order": photo_ids}
    return await _mutate(db, regno, "photo_order", by, now, apply)


async def label(db, regno: str, photo_id: str, body: dict, by: str, now: datetime) -> dict:
    async def apply(coll, key, rows):
        doc = next((d for d in rows if d.get("id") == photo_id and d.get("status") == "live"), None)
        if not doc:
            raise ProjectPhotoError("No live photo with that id belongs to this project")
        kind, caption, taken_on = _kind(body.get("kind", doc.get("kind")), body.get("caption", doc.get("caption")),
                                        body.get("taken_on", doc.get("taken_on")))
        await coll.update_one({"_id": doc["_id"]}, {"$set": {"kind": kind, "caption": caption, "taken_on": taken_on,
                                                                  "updated_at": now, "updated_by": by}})
        return {"photo_id": photo_id, "kind": kind, "caption": caption, "taken_on": taken_on}
    return await _mutate(db, regno, "photo_label", by, now, apply)


async def replace_project(db, regno: str, photo_id: str, body: dict, by: str, now: datetime) -> dict:
    project = await _primary(db, regno)
    key = str(project["_id"])
    await _daily_room(db, now)
    raw, image_from = await _image(body)
    new_image = _photo_image(raw, key, uuid.uuid4().hex)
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
        remain = [d for d in rows if d.get("id") != photo_id and d.get("status") == "live"]
        remain.sort(key=lambda d: (d.get("order", 0), d.get("id", "")))
        for i, item in enumerate(remain):
            await coll.update_one({"_id": item["_id"]}, {"$set": {"order": i, "main": i == 0}})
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
    """Who to credit, without a "Photo:" of its own: the page writes "Photo: <credit>", and a builder's photo taken into the tool
    is credited "Photo: <site>" (_profile_item), so The Strand's page read "Photo: Photo: abodes.thestrand.in" (2026-12-18)."""
    return re.sub(r"^\s*photo\s*:\s*", "", credit or "", flags=re.I) or None


async def public_photos(db, primary_regno: str) -> Optional[list[dict]]:
    setting = await db.get_collection(SETTINGS).find_one({"_id": primary_regno})
    if not setting or not setting.get("curated"):
        return None
    rows = await _all(db.get_collection(PHOTOS), primary_regno)
    rows = [d for d in rows if d.get("status") == "live" and not gone(d["url"])]
    rows.sort(key=lambda d: (not d.get("main"), d.get("order", 0)))
    # a builder's photo taken into the tool was stored with no small copy: the one on disk, once photo_sizes has made it
    return [{"url": d["url"], "small_url": d.get("small_url") or small_url_of(d["url"]), "width": d.get("width"), "height": d.get("height"),
             "alt": d.get("caption") or "Project photo", "site": None, "page_url": None, "source": "manual", "credit": _credit(d.get("credit")), "source_url": d.get("source_url"),
             "photo_kind": d.get("kind"), "taken_on": d.get("taken_on"), "order": d.get("order"), "id": d.get("id")}
            for d in rows]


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
        .to_list(len(curated) * MAX_PER_PROJECT)
    out: dict[str, list[dict]] = {}
    for d in sorted(rows, key=lambda d: (not d.get("main"), d.get("order", 0))):
        if d.get("url"):
            out.setdefault(d["regno"], []).append({"url": d["url"], "alt": d.get("caption") or "", "source": "manual"})
    return out


async def hidden_urls(db, regnos: list[str]) -> dict[str, set[str]]:
    """{regno: the addresses of the photos the owner hid} for the projects whose photos the owner curates. A hidden builder's
    picture is still in the record's own profile, which pages and cards add after the owner's list, so they leave these out:
    hiding one in the photo tool left it on the page (My Home Sanctuary's three builder photos, 2026-12-18)."""
    wanted = [r for r in dict.fromkeys(regnos) if r]
    if not wanted:
        return {}
    curated = {d["_id"] for d in await db.get_collection(SETTINGS).find({"_id": {"$in": wanted}}).to_list(len(wanted))
               if d.get("curated")}
    if not curated:
        return {}
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": sorted(curated)}}).to_list(len(curated) * MAX_PER_PROJECT)
    live = {(d["regno"], d.get("url")) for d in rows if d.get("status") == "live"}
    out: dict[str, set[str]] = {}
    for d in rows:
        if d.get("status") == "removed" and d.get("url") and (d["regno"], d["url"]) not in live:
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
    rows = await db.get_collection(PHOTOS).find({"regno": {"$in": sorted(curated)}}).to_list(len(curated) * MAX_PER_PROJECT)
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
