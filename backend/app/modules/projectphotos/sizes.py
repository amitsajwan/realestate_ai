"""The `photo_sizes` background loop: gives every picture a project page shows a small copy, so a phone is sent 640 px, not 1,600.

Photos made through `platform.media.keep_photo` (the owner's, the area's) always had a `-small.webp`. The two sources that
did not are the selling agent's listing photos (JPEGs in uploads/images, `listings.media`) and the builder's pictures (WebP
files the project record's `profile.photos` points at). New ones now get their small copy when they are saved
(`photoquality.store.process_file`, `areastats.profile`); this loop makes it for the ones kept before, and for any a saving
step missed. It writes files only, never a collection, so no module's write rule is touched. Docs: docs/plan/project-pages.md.

A cycle is idempotent: a picture with its copy costs one stat, so a finished backfill is cheap to leave running every day.
Always on: it calls no paid service and no network.
"""
import asyncio
import logging
from pathlib import Path
from typing import AsyncIterator, Optional
from urllib.parse import urlparse

from app.modules.listings import projectlive
from app.modules.newsroom.store import Store
from app.platform.media import UPLOADS, display_url, make_small, small_path

from .service import PHOTOS

log = logging.getLogger(__name__)

INTERVAL_S = 6 * 3600
PER_CYCLE = 400   # copies made in one cycle: a decode and a save each, kept gentle for the worker's CPU; the rest wait for the next


def _under(root: Path, url: Optional[str]) -> Optional[Path]:
    """The file on disk behind one of our /uploads addresses (relative or absolute), or None for any other address."""
    path = urlparse(url or "").path
    return root / path[len("/uploads/"):] if path.startswith("/uploads/") and ".." not in path else None


async def listing_files(db, root: Path) -> AsyncIterator[Path]:
    """The photo files of every live listing: the shown copy (the enhanced one when the agent chose it) and the original."""
    seen: set = set()
    async for listing in db.get_collection("listings").find({"status": {"$in": list(projectlive.LIVE_STATES)}}):
        for m in listing.get("media") or []:
            if not isinstance(m, dict) or (m.get("kind") or "image") != "image":
                continue
            for url in (display_url(m), m.get("url")):
                f = _under(root, url)
                if f is not None and f not in seen:
                    seen.add(f)
                    yield f


async def profile_files(db, root: Path) -> AsyncIterator[Path]:
    """The builder's picture files of every project record that has some."""
    for doc in await Store(db).projects.find({"profile.photos": {"$exists": True}}).to_list(20000):
        for p in (doc.get("profile") or {}).get("photos") or []:
            if isinstance(p, dict) and p.get("path") and p.get("source", "builder") in ("builder", "brochure"):
                yield root / str(p["path"])


async def curated_files(db, root: Path) -> AsyncIterator[Path]:
    """The photos the owner chose for a page: a builder's picture taken into the tool may be on no profile any more, so its page
    sent phones the full file (The Strand's 367 KB main photo, 2026-12-22)."""
    for d in await db.get_collection(PHOTOS).find({"status": "live"}).to_list(20000):
        f = _under(root, d.get("url"))
        if f is not None:
            yield f


def _has_small(f: Path) -> bool:
    small = small_path(f)
    return small.is_file() and f.is_file() and small.stat().st_mtime >= f.stat().st_mtime


async def cycle(db, root: Path = UPLOADS, limit: int = PER_CYCLE) -> dict:
    """Make the missing small copies, at most `limit`. {"checked", "made", "left"}: `left` says the next cycle has more to do."""
    out = {"checked": 0, "made": 0, "left": False}
    for source in (listing_files, profile_files, curated_files):
        async for f in source(db, root):
            out["checked"] += 1
            if f.stem.endswith("-small") or _has_small(f):
                continue
            if out["made"] >= limit:
                out["left"] = True
                return out
            if await asyncio.to_thread(make_small, f):
                out["made"] += 1
    return out


async def loop() -> None:
    from app.core.database import get_database
    from app.platform.heartbeats import heartbeat
    from app.platform.startup import after_boot
    log.info("photo sizes: loop started")
    await after_boot("photo_sizes")   # a decode and a save per picture: after the site is up, not with it
    while True:
        left = False
        try:
            async with heartbeat("photo_sizes", get_database):
                out = await cycle(get_database())
                left = out["left"]
                if out["made"]:
                    log.info("photo sizes: %s", out)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("photo sizes: cycle failed")
        await asyncio.sleep(60 if left else INTERVAL_S)   # a long backfill carries on in a minute, a finished one waits
