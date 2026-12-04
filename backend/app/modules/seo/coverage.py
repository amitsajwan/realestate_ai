"""Is Google actually indexing our sitemap pages? Search Console's URL Inspection API, most of Google's daily allowance.

Once a day (inside the seo loop, app/modules/seo/runner.py) it inspects up to PER_DAY sitemap pages, PARALLEL at a time: pages
never inspected first, then those inspected longest ago, so the whole sitemap (~11,000 pages) is covered about once a week
(Google allows 2,000 a day and 600 a minute; the rest is left for the owner's own inspections). A sitemap read that comes back
with less than SHORT of the pages the last day counted (the index is served stale for up to 10 minutes after a deploy) does
not count as the day's run: the next round reads it again. A sitemap still short after SHORT_WAIT has really shrunk and is
counted (2026-10-27 we cut it from 13,178 pages to 345, and the check skipped itself for a week). Each answer
is kept in `seo_index` ({_id: url, state, verdict, crawled, checked_at, in_sitemap}) and the summary on the `gsc_coverage` mark: how many
current sitemap pages are indexed, the same per child sitemap (`by_sitemap`: area-kharadi, core, builders...: listed, inspected,
indexed, so the lagging area gets the Request-indexing turns first), the same for project pages alone (`projects`: an area's row
mixes them with its list pages), why the others are not (count per Search Console state, e.g. "Crawled - currently not
indexed") and up to EXAMPLES of them, for the Admin health row. Same read-only service account as searchconsole.py
(GSC_SA_KEY_B64); without it this does nothing.
"""
import asyncio
import logging
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

import httpx

from app.modules.areastats import searchconsole
from app.modules.newsroom.store import Store

from . import indexnow

log = logging.getLogger(__name__)

API = "https://searchconsole.googleapis.com/v1/urlInspection/index:inspect"
PER_DAY = 1800
PARALLEL = 4
SHORT = 0.5
SHORT_WAIT = timedelta(hours=2)
EVERY = timedelta(hours=24)
COLLECTION = "seo_index"
MARK = "gsc_coverage"
EXAMPLES = 20
LISTED = "in_sitemap"   # False once a page has left the sitemap: a list under its bar is noindex then, not one to ask Google for
# a project page in a sitemap, at its new address under its place or its old one (core/paths.py)
PROJECT_PAGE = re.compile(r"^https?://[^/]+/(?:pune/[a-z0-9-]+/(?!(?:new-launches|top|ready-to-move|all|[1-9]-bhk|possession-\d{4}|by-[a-z0-9-]+|under-50-lakh|50-lakh-to-1-crore|1-to-2-crore|above-2-crore|schools|commute|rent)$)|projects/(?!upcoming$|area/))[a-z0-9-]+$")


def _aware(d) -> Optional[datetime]:
    if not isinstance(d, datetime):
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def pick(db, urls: List[str], n: int) -> List[str]:
    """Up to n of `urls`: never inspected first (sitemap order), then the longest ago."""
    seen = {d["_id"]: _aware(d.get("checked_at")) for d in await db.get_collection(COLLECTION).find({}).to_list(None)}
    fresh = [u for u in urls if u not in seen]
    old = sorted((u for u in urls if u in seen), key=lambda u: seen[u] or datetime.min.replace(tzinfo=timezone.utc))
    return (fresh + old)[:n]


async def save(db, url: str, result: dict, now: datetime) -> None:
    s = (result.get("inspectionResult") or {}).get("indexStatusResult") or {}
    fields = {"state": s.get("coverageState") or "Unknown", "verdict": s.get("verdict") or "VERDICT_UNSPECIFIED",
              "crawled": s.get("lastCrawlTime"), "checked_at": now}
    coll = db.get_collection(COLLECTION)
    if await coll.find_one({"_id": url}):
        await coll.update_one({"_id": url}, {"$set": fields})
    else:
        await coll.insert_one({"_id": url, **fields})


async def mark_listed(db, urls: List[str]) -> None:
    """Note which inspected pages the sitemap lists today. A page keeps its last answer after it leaves the sitemap (the
    summary skips it), but nothing should offer it for a Request-indexing: it is noindex or redirects now."""
    coll = db.get_collection(COLLECTION)
    await coll.update_many({"_id": {"$in": urls}}, {"$set": {LISTED: True}})
    await coll.update_many({"_id": {"$nin": urls}}, {"$set": {LISTED: False}})


async def indexed_paths(db) -> Set[str]:
    """The paths the last checks found indexed (areastats.launches times new launches by them)."""
    docs = await db.get_collection(COLLECTION).find({"verdict": "PASS"}, {"_id": 1}).to_list(None)
    return {urlparse(d["_id"]).path.rstrip("/") for d in docs}


def by_sitemap(where: Dict[str, str], docs: List[dict]) -> List[dict]:
    """[{sitemap, listed, inspected, indexed}] per child sitemap, the least indexed share first."""
    rows: Dict[str, dict] = defaultdict(lambda: {"listed": 0, "inspected": 0, "indexed": 0})
    for name in where.values():
        rows[name]["listed"] += 1
    for d in docs:
        r = rows[where[d["_id"]]]
        r["inspected"] += 1
        r["indexed"] += 1 if d.get("verdict") == "PASS" else 0
    out = [{"sitemap": k, **v} for k, v in rows.items()]
    out.sort(key=lambda r: (r["indexed"] / r["inspected"] if r["inspected"] else 1.0, -r["listed"]))
    return out


def project_pages(urls: List[str], docs: List[dict]) -> dict:
    """{listed, inspected, indexed, missing_by_state} for the project pages of the sitemap alone."""
    mine = [d for d in docs if PROJECT_PAGE.match(d["_id"])]
    missing = [d for d in mine if d.get("verdict") != "PASS"]
    return {"listed": sum(1 for u in urls if PROJECT_PAGE.match(u)), "inspected": len(mine), "indexed": len(mine) - len(missing),
            "missing_by_state": dict(Counter(d.get("state") or "Unknown" for d in missing).most_common())}


async def summary(db, urls: List[str], where: Optional[Dict[str, str]] = None) -> dict:
    """Coverage of the pages in the sitemap now (pages since dropped from it are not counted)."""
    current = set(urls)
    docs = [d for d in await db.get_collection(COLLECTION).find({}).to_list(None) if d["_id"] in current]
    indexed = [d for d in docs if d.get("verdict") == "PASS"]
    missing = sorted((d for d in docs if d.get("verdict") != "PASS"), key=lambda d: d["_id"])
    return {"sitemap": len(urls), "inspected": len(docs), "indexed": len(indexed),
            "missing_by_state": dict(Counter(d.get("state") or "Unknown" for d in missing).most_common()),
            "not_indexed": [{"url": d["_id"], "state": d.get("state")} for d in missing[:EXAMPLES]],
            "by_sitemap": by_sitemap(where or {u: "sitemap" for u in urls}, docs), "projects": project_pages(urls, docs)}


async def run_once(store: Store, now: datetime, transport: Optional[httpx.AsyncBaseTransport] = None,
                   force: bool = False) -> Optional[dict]:
    """Inspect today's batch and store the summary. None when switched off or already done today."""
    sa = searchconsole.key()
    if sa is None:
        return None
    last = _aware((await store.get_mark(MARK)).get("at"))
    if not force and last is not None and now - last < EVERY:
        return None
    async with httpx.AsyncClient(timeout=30, transport=transport, follow_redirects=True) as c:
        where = {u: name for name, u, _ in await indexnow.read_sitemaps(c, indexnow.sitemap_url())}
        urls = list(where)
        before = int((await store.get_mark(MARK)).get("sitemap") or 0)
        if not force and len(urls) < before * SHORT:
            since = _aware((await store.get_mark(MARK)).get("short_since"))
            if since is None:
                await store.set_mark(MARK, short_since=now)
            if since is None or now - since < SHORT_WAIT:
                log.warning("coverage: sitemap lists %s pages, %s yesterday; read again next round", len(urls), before)
                return None
            log.warning("coverage: sitemap has listed under %s pages since %s; counting it as the real size", int(before * SHORT), since)
        bearer = await searchconsole.token(sa, c)
        await mark_listed(store.db, urls)
        todo = await pick(store.db, urls, PER_DAY)
        done, stop = 0, False

        async def inspect(url: str) -> None:
            nonlocal done, stop
            if stop:
                return
            res = await c.post(API, json={"inspectionUrl": url, "siteUrl": searchconsole.site()},
                               headers={"Authorization": f"Bearer {bearer}"})
            if res.status_code == 429:   # quota: keep what we have, carry on tomorrow
                stop = True
                return
            res.raise_for_status()
            await save(store.db, url, res.json(), now)
            done += 1

        for i in range(0, len(todo), PARALLEL):
            if stop:
                log.warning("coverage: Search Console quota reached after %s pages", done)
                break
            await asyncio.gather(*(inspect(u) for u in todo[i:i + PARALLEL]))
    out = await summary(store.db, urls, where)
    await store.set_mark(MARK, at=now, checked_today=done, short_since=None, **out)
    return {"checked": done, "indexed": out["indexed"], "inspected": out["inspected"], "sitemap": out["sitemap"]}
