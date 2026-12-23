"""The page_rebuild loop: the public site's kept pages are remade when they change, one at a time, never by a visit.

The site keeps every page a day (frontend lib/site/api KEEP_S) and a crawler or buyer always gets the kept copy, so a crawl never
costs a render (Googlebot reading 4 pages at a time while renders were slow took the site down, 2026-11-17). This loop is what
keeps the copies true. Every INTERVAL_S it reads the public sitemap, whose dates are each page's own last change
(areastats.pages.page_updated, places and lists by their newest project), and compares it with the copy of the sitemap it kept:
- a page whose date moved, or that entered the sitemap, is remade once its date is SETTLE old (the site and the backend each keep
  some lists for 5 minutes; a render inside that window would keep the old figures for a day);
- a page that left the sitemap (now noindex, gone, moved) is remade once, so its kept copy stops saying it is in search;
- every page not remade for a day is remade at night (NIGHT, IST), for what changes with no date of its own: an area's counts, a
  list's order, "possession in N months";
- a project whose leading agent listing now shows something else (a price, a photo, the agent's note) is dated by
  areastats.listingshown at the start of each round, so it is remade within about two rounds instead of at night;
- a new site container has made no page yet (it answers with the last one's copies), so every page is remade on it, at any hour.

- a project whose shown name changed (areastats shown_changed_at, after the copy of its page was made) also has the pages that
  write its name as link text remade at once: its place's list, its builder's page and the project pages of up to NEIGHBOURS
  neighbours whose "similar projects" list it (names_elsewhere). At most EXTRA_MAX of these per round, so a bulk run cannot flood it.
  The site's revalidatePath of each page also drops the fetches that page made (Next docs, revalidatePath: "Page A (/blog): Shows
  fresh data (page re-rendered)"), so the link text is new on the first render.

"Remade" is: POST the page's address to the site's /internal/rebuild (the kept copy expires), then GET it so it is made now, by
us, not by the next visitor. Both go to each running site container by its address (during a deploy two run, each with its own
pages). The GET must answer a page made just now (x-nextjs-cache MISS or REVALIDATED); a kept one (HIT) means the address was not
the one the page is kept under, and the page is not counted as remade. One page at a time, resting as long as the render took,
and none while the machine is busy (load above LOAD_MAX on its 2 CPUs), so the site's visitors always come first.

IndexNow (indexnow.py) sends a changed page only once this loop has remade it at its new date, so Bing never reads "changed" off a
page still showing the old copy. The copy of the sitemap is kept in newsroom_status (`page_rebuild`), through the newsroom Store.

Off outside a deployment (PUBLIC_SITE_URL not https) and with PAGE_REBUILD=off.
"""
import asyncio
import logging
import os
import socket
import time
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import httpx

from app.modules.newsroom.store import Store

from app.core import paths as site_paths
from app.modules.areastats import listingshown
from app.modules.areastats.pages import _similar, builder_key, indexable

from . import indexnow
from .config import Config, load

log = logging.getLogger(__name__)

INTERVAL_S = 600
ROUND_S = 480                       # a round stops in time for the next one
SETTLE = timedelta(minutes=6)
DAILY = timedelta(hours=24)
NIGHT = (0, 6)                      # IST hours in which the daily remake runs (the site's quietest)
LOAD_MAX = 1.5                      # the 1-minute load average above which only changed pages are remade (frontend proxy.ts
                                    # SHED_LOAD turns robots away above the same mark, so warming gets the room)
WARM_REST = 4                       # a cold or nightly remake rests this many times its render (2 until 2026-12-04;
                                    # owner: warm at half the speed)
EXTRA_MAX = 50                      # pages remade per round because a name they show as link text changed
NEIGHBOURS = 6                      # project pages remade for one renamed project (the "similar projects" block's size)
PEERS_MAX = 600
MARK = "page_rebuild"
USER_AGENT = "avasetu-rebuild"      # frontend proxy.ts REBUILD_UA: not logged as a visit
MADE = ("MISS", "REVALIDATED")
STALE_READS, STALE_WAIT_S = 5, 3.0   # a render already under way gets up to 15 s to finish
IST = ZoneInfo("Asia/Kolkata")


def enabled() -> bool:
    return load().rebuild_on


def frontends(cfg: Config) -> List[str]:
    """Every running site container's address (docker's DNS answers a service name with all of them)."""
    try:
        infos = socket.getaddrinfo(cfg.frontend_host, cfg.frontend_port, socket.AF_INET, socket.SOCK_STREAM)
    except OSError:
        return []
    return sorted({i[4][0] for i in infos})


# ---- the kept copy of the sitemap -------------------------------------------------------------------------------------------
# {url: {"m": lastmod ISO or None, "at": when last remade, "c": when remade at this lastmod first (IndexNow sends from it)}}
Snapshot = Dict[str, dict]


async def read_snapshot(store: Store) -> Tuple[Snapshot, Dict[str, str]]:
    mark = await store.get_mark(MARK)
    pages = {p["u"]: {"m": p.get("m"), "at": _utc(p.get("at")), "c": _utc(p.get("c"))} for p in mark.get("pages") or [] if p.get("u")}
    return pages, dict(mark.get("started") or {})


async def write_snapshot(store: Store, pages: Snapshot, started: Dict[str, str], **fields) -> None:
    await store.set_mark(MARK, pages=[{"u": u, **v} for u, v in pages.items()], started=started, **fields)


def _utc(d):
    return d.replace(tzinfo=timezone.utc) if isinstance(d, datetime) and d.tzinfo is None else d


def _iso(d: Optional[datetime]) -> Optional[str]:
    return d.astimezone(timezone.utc).isoformat() if d else None


# ---- what is due ------------------------------------------------------------------------------------------------------------
CHANGED, LEFT, COLD, DAILY_PASS = "changed", "left", "cold", "daily"


def due(sitemap: List[Tuple[str, Optional[datetime]]], pages: Snapshot, now: datetime, night: bool) -> List[Tuple[str, str]]:
    """[(url, why)] in the order to remake them: changed and new pages (settled), pages that left the sitemap, pages a new container
    has never made, then, at night, every page not remade for a day. With no record yet (the loop's first round) every page is
    one a container has never made: the whole site is warmed at the pace of COLD, not rushed through as changed."""
    live = dict(sitemap)
    changed, cold, daily = [], [], []
    for u, d in live.items():
        have = pages.get(u)
        if not pages:
            cold.append(u)
        elif have is None or have.get("m") != _iso(d):
            if d is None or now - d >= SETTLE:
                changed.append((d or now, u))
        elif have.get("at") is None:
            cold.append(u)
        elif night and now - have["at"] >= DAILY:
            daily.append((have["at"], u))
    left = [u for u in pages if u not in live]
    return ([(u, CHANGED) for _, u in sorted(changed, reverse=True)] + [(u, LEFT) for u in left]
            + [(u, COLD) for u in cold] + [(u, DAILY_PASS) for _, u in sorted(daily)])


async def names_elsewhere(store: Store, path: str, since: Optional[datetime]) -> List[str]:
    """The pages that show a project's name as link text, when its name changed after `since` (when its own page was last made):
    its place's list, its builder's page, and the neighbours whose "similar projects" block lists it. [] for anything else."""
    slug = site_paths.project_slug(path)
    if not slug or since is None:
        return []
    doc = await store.projects.find_one({"page_slug": slug})
    changed = _utc(doc.get("shown_changed_at")) if doc else None
    if not changed or changed <= since:
        return []
    out = []
    place = site_paths.project_place(doc)
    if place:
        out.append(site_paths.place_path(place))
    builder = builder_key(doc)
    if builder:
        out.append(f"/builders/{builder}")
    key = "locality" if doc.get("locality") else "pune_place" if doc.get("pune_place") else None
    if key:
        peers = await store.projects.find({key: doc[key]}).to_list(PEERS_MAX)
        peers = [d for d in peers if d.get("page_slug") and indexable(d)]
        near = [d for d in peers if d["_id"] != doc["_id"] and any(x["_id"] == doc["_id"] for x in _similar(d, peers + [doc]))]
        out += [site_paths.project_path(d) for d in near[:NEIGHBOURS]]
    return out


def is_night(now: datetime) -> bool:
    return NIGHT[0] <= now.astimezone(IST).hour < NIGHT[1]


def busy() -> bool:
    try:
        return os.getloadavg()[0] > LOAD_MAX
    except OSError:
        return False


# ---- one round --------------------------------------------------------------------------------------------------------------
async def remake(c: httpx.AsyncClient, ips: List[str], cfg: Config, path: str,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> Tuple[bool, float, str]:
    """Remake one page on every container: (made, seconds the render took, what went wrong)."""
    headers = {"User-Agent": USER_AGENT, **({"X-Internal-Token": cfg.internal_token} if cfg.internal_token else {})}
    took = 0.0
    for ip in ips:
        base = f"http://{ip}:{cfg.frontend_port}"
        r = await c.post(base + "/internal/rebuild", json={"paths": [path]}, headers=headers)
        if r.status_code != 200:
            return False, took, f"rebuild answered {r.status_code}"
        t0 = time.monotonic()
        page = await c.get(base + path, headers={"User-Agent": USER_AGENT})
        took = max(took, time.monotonic() - t0)
        cache = page.headers.get("x-nextjs-cache", "")
        # STALE: a render of it was already under way (a visit's, or the first since the container started), and the old copy
        # was served meanwhile. Read it again once that render is done: then a kept copy made after our expiry is the new one.
        for _ in range(STALE_READS):
            if page.status_code != 200 or cache != "STALE":
                break
            await sleep(STALE_WAIT_S)
            page = await c.get(base + path, headers={"User-Agent": USER_AGENT})
            cache = page.headers.get("x-nextjs-cache", "")
            if cache == "HIT":
                cache = "REVALIDATED"
        if page.status_code >= 500:
            return False, took, f"page answered {page.status_code}"
        if page.status_code == 200 and cache and cache not in MADE:
            return False, took, f"page came from the kept copy ({cache}): not the address it is kept under"
    return True, took, ""


async def run_once(store: Store, now: datetime, *, transport: Optional[httpx.AsyncBaseTransport] = None,
                   ips: Optional[List[str]] = None, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                   is_busy: Callable[[], bool] = busy, clock: Callable[[], float] = time.monotonic) -> Optional[dict]:
    """One round. None when switched off or no site container answers."""
    cfg = load()
    if not cfg.rebuild_on:
        return None
    ips = frontends(cfg) if ips is None else ips
    if not ips:
        return None
    start = clock()
    host = urlparse(indexnow.site()).netloc
    # an agent's listing changed what its project page shows: the record is dated now and the page remade once it settles
    try:
        await listingshown.stamp(store.db, now)
    except Exception:
        log.exception("page_rebuild: listing changes not read")
    pages, started = await read_snapshot(store)
    out = {CHANGED: 0, LEFT: 0, COLD: 0, DAILY_PASS: 0, "names": 0, "failed": 0}
    headers = {"User-Agent": USER_AGENT, **({"X-Internal-Token": cfg.internal_token} if cfg.internal_token else {})}
    async with httpx.AsyncClient(timeout=60, transport=transport, follow_redirects=True) as c:
        # a container that started since the last round has made no pages (it answers with the last one's copies, frontend
        # cache-handler.js, since 2026-12-23): each one is made again (COLD)
        now_started = {}
        for ip in ips:
            r = await c.get(f"http://{ip}:{cfg.frontend_port}/internal/rebuild", headers=headers)
            if r.status_code != 200:
                log.warning("page_rebuild: the site at %s answered %s; no round", ip, r.status_code)
                return {"error": f"site answered {r.status_code}"}
            now_started[ip] = str(r.json().get("started") or "")
        if set(now_started.values()) - set(started.values()):
            for v in pages.values():
                v["at"] = None
            log.info("page_rebuild: a new site container (%s): every page is made again", ", ".join(now_started))
        started = now_started
        sitemap = [(u, d) for u, d in await indexnow.read_sitemap(c, indexnow.sitemap_url()) if urlparse(u).netloc == host]
        live = dict(sitemap)
        work = due(sitemap, pages, now, is_night(now))
        extra: List[str] = []
        for u, why in work:
            if clock() - start > ROUND_S:
                break
            if why in (COLD, DAILY_PASS) and is_busy():
                break   # changed pages go on while the machine is busy; the rest waits for a quieter round
            path = urlparse(u).path or "/"
            if why == CHANGED and pages.get(u) and len(extra) < EXTRA_MAX:
                try:
                    extra += await names_elsewhere(store, path, pages[u].get("at"))
                except Exception:
                    log.exception("page_rebuild: pages showing the name of %s not found", path)
            made, took, err = await remake(c, ips, cfg, path, sleep)
            if not made:
                out["failed"] += 1
                log.warning("page_rebuild: %s not remade: %s", path, err)
                if "answered 5" in err:
                    break   # the site or its API is in trouble: no more renders this round
                continue
            out[why] += 1
            if why == LEFT:
                pages.pop(u, None)
            else:
                m, prev = _iso(live.get(u)), pages.get(u)
                if prev is None and why == COLD:
                    remade_at = live.get(u)   # the first round: IndexNow sends it by its own date, as before this loop
                elif prev is None or prev.get("m") != m:
                    remade_at = now
                else:
                    remade_at = prev.get("c")
                pages[u] = {"m": m, "at": now, "c": remade_at}
            # a changed page rests as long as its render (half of one CPU at most); warming a new container or the nightly pass
            # rests WARM_REST times as long: ~2,300 pages take hours, not minutes, and the visitors keep the machine (2026-12-04)
            await sleep(max(1.0, took * (WARM_REST if why in (COLD, DAILY_PASS) else 1)))
        # pages that show a renamed project's name as link text: once each, never one this round already remade
        own = {urlparse(u).path or "/" for u, _ in work}
        for path in list(dict.fromkeys(extra))[:EXTRA_MAX]:
            if path in own or clock() - start > ROUND_S:
                continue
            made, took, err = await remake(c, ips, cfg, path, sleep)
            if not made:
                out["failed"] += 1
                log.warning("page_rebuild: %s not remade: %s", path, err)
                if "answered 5" in err:
                    break
                continue
            out["names"] += 1
            await sleep(max(1.0, took))
        # the home page lists projects and areas: made again when any of them changed this round
        if out[CHANGED] and "/" not in {urlparse(u).path for u, w in work if w == CHANGED}:
            made, took, err = await remake(c, ips, cfg, "/", sleep)
            if not made:
                log.warning("page_rebuild: / not remade: %s", err)
    await write_snapshot(store, pages, started, last_round=now, last=out)
    return out


def confirmed_since(pages: Snapshot, since: Optional[datetime]) -> set:
    """Pages remade at a new date after `since`: what IndexNow may send."""
    return {u for u, v in pages.items() if v.get("c") and (since is None or v["c"] > since)}


async def loop() -> None:
    from app.core.database import get_database
    from app.platform.heartbeats import heartbeat
    from app.platform.startup import after_boot

    log.info("page_rebuild: loop started")
    await after_boot("page_rebuild")   # a new container remakes every page: not while it is getting its first visitors
    while True:
        try:
            async with heartbeat(MARK, get_database, on=enabled()) as hb:
                if enabled():
                    out = await run_once(Store(get_database()), datetime.now(timezone.utc))
                    if out:
                        log.info("page_rebuild: %s", out)
                        if "error" in out:
                            hb.failed(out["error"])
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("page_rebuild: round failed")
        await asyncio.sleep(INTERVAL_S)
