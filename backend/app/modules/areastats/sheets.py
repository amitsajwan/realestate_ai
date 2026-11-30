"""Price sheets read from a property site's project pages, matched by MahaRERA number (owner 2026-11-30: "get as many prices
we can", after 590 of 1,272 project pages in search showed no price).

Why this site, and why code reads it: housiey.com lists about 900 Pune projects, each page printing the project's MahaRERA
number(s) and a full price sheet, one line per carpet size ("• 827 sq. ft. – ₹84.05 Lacs (all-inclusive)"), with sold-out sizes
marked and the day the page was last updated. The price round (areastats.prices) only reaches it when Google shows it among a
project's first results, and then needs a second site to agree; it was read for 441 projects and gave prices on 366. Against
another site for the same size its prices sat at a median of the same, 75% within 15% (2026-11-30). Three AI chats asked for
the same ten projects copied it with errors (two wrong prices, sizes missing, pages missed), so this module reads the page
itself: no model, every number read by code from the page's own line.

- `cycle`: the site's Pune list (its sitemap) once a day, then up to PER_CYCLE project pages not read for REFRESH_DAYS, read
  politely (robots.txt, webfacts.SITE_GAP_S apart), parsed and kept in `price_sheets` (one document per page: the data
  source, so a sheet is read once and every record it names takes it), and applied at once.
- `apply`: each MahaRERA number the page prints names a register record; its group's primary record (the page buyers see)
  gets the sheet's rows in `prices` (prices.overlay: the builder's own price for a size stays first). The rows are marked
  `all_in` (the site's prices include GST, stamp duty and registration: the page must not add them again) and `sheet` with
  the day read, so a later model round keeps them while they are fresh.
- A page whose numbers name no record of ours, or name none at all, is kept (with its numbers) and changes nothing.
Sites price a whole project, so a page printing several numbers (Dosti Greenscapes prints four phases) is the whole project's
price, given to each record it names. The site is never named or linked on our pages (prices.public).
"""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, Optional

import httpx

from app.core.config import settings
from app.modules.newsroom.store import Store

from . import prices, webfacts

log = logging.getLogger(__name__)

SITE = "housiey.com"
SITEMAP = "https://housiey.com/sitemaps/projects-pune.xml"
COLLECTION = "price_sheets"
MARK_ID = "_sitemap"                   # the list's own document in COLLECTION: its URLs and when it was read
SITEMAP_DAYS = 1
REFRESH_DAYS = 14                      # a sheet is read again after this; prices.KEEP_DAYS lets its rows show 45 days
PER_CYCLE = 40                         # pages a cycle (2 s apart: under two minutes)
POLL_SECONDS = 600                     # ~5,700 pages a day at most: the whole list in a few hours, then only what is due

Fetch = Callable[[str], Awaitable[Optional[str]]]

REGNO = re.compile(r"\bP(?:[RMP]\d{13}|\d{11})\b")
RELATED = "Explore Related Projects"   # what follows is other projects' cards, each with its own prices
SECTION = re.compile(r"all-inclusive price of an? ([\d.]+)\s*(BHK|RK)\b([^?]{0,40}?) in ", re.I)
BULLET = re.compile(r"•\s*(\d[\d,]*)\s*sq\.\s*ft\.\s*[–-]\s*₹\s*([\d.,]+)\s*(Cr|Crores?|Lacs?|Lakhs?|L)\b\s*\(all-inclusive\)", re.I)
SOLD = re.compile(r"(\d[\d,]*)\s*sqft\s*Sold Out", re.I)
UPDATED = re.compile(r"Last updated:?\s*([A-Z][a-z]{2,8}\s+\d{1,2},\s*\d{4})")
NAME = re.compile(r'"@type"\s*:\s*"RealEstateListing"\s*,\s*"name"\s*:\s*"([^"]{2,120})"')
LOC = re.compile(r"<loc>\s*([^<\s]+)\s*</loc>")


def enabled() -> bool:
    return settings.price_sheets


def _inr(num: str, unit: str) -> int:
    v = float(num.replace(",", ""))
    return round(v * (1e7 if unit.lower().startswith("cr") else 1e5))


def _day(s: str) -> Optional[str]:
    for fmt in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(" ".join(s.replace(",", ", ").split()), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _size(num: str, kind: str) -> Optional[str]:
    size = "1 RK" if kind.upper() == "RK" else f"{num.rstrip('0').rstrip('.') if '.' in num else num} BHK"
    return size if size in prices.SIZES else None


def parse(raw: str, url: str, now: datetime) -> dict:
    """The page's sheet: {_id: url, site, name, regnos, homes: [{bhk, label, carpet_sqft, price_inr, sold_out, quote}],
    page_updated, read_at}. Only the project's own part of the page (before the related projects' cards) is read, a size line
    only under its home type's heading, and a price outside prices.MIN_INR..MAX_INR or prices.RATE_PER_SQFT is left out
    (a misread unit). Homes are [] when the page has no sheet."""
    text = " ".join(webfacts.page_text(raw).split())
    own = text.split(RELATED, 1)[0]
    sold = {int(x.replace(",", "")) for x in SOLD.findall(own)}
    starts = list(SECTION.finditer(own))
    homes, seen = [], set()
    for i, m in enumerate(starts):
        size = _size(m.group(1), m.group(2))
        if not size:
            continue
        label = " ".join(f"{size} {m.group(3).strip()}".split())
        part = own[m.end(): starts[i + 1].start() if i + 1 < len(starts) else len(own)]
        for b in BULLET.finditer(part):
            sqft, inr = int(b.group(1).replace(",", "")), _inr(b.group(2), b.group(3))
            if (label, sqft, inr) in seen or not prices.MIN_INR <= inr <= prices.MAX_INR:
                continue
            if not prices.RATE_PER_SQFT[0] <= inr / sqft <= prices.RATE_PER_SQFT[1]:
                continue
            seen.add((label, sqft, inr))
            homes.append({"bhk": size, "label": label, "carpet_sqft": sqft, "price_inr": inr, "sold_out": sqft in sold,
                          "quote": b.group(0)})
    name = NAME.search(raw or "")
    updated = UPDATED.search(text)
    return {"_id": url, "site": SITE, "name": name.group(1) if name else None,
            "regnos": list(dict.fromkeys(REGNO.findall(own))), "homes": homes,
            "page_updated": _day(updated.group(1)) if updated else None, "read_at": now}


def rows(sheet: dict) -> List[dict]:
    """The sheet as `prices` rows: per size the lowest and highest price of the homes not sold out, the line of the lowest as
    the quote (prices.public reads the size from it). [] when nothing is left to buy."""
    per: Dict[str, List[dict]] = {}
    for h in sheet.get("homes") or []:
        if not h.get("sold_out"):
            per.setdefault(h["bhk"], []).append(h)
    out = []
    for size in prices.SIZES:
        hs = sorted(per.get(size) or [], key=lambda h: h["price_inr"])
        if not hs:
            continue
        low, high = hs[0], hs[-1]
        out.append({"bhk": size, "from_inr": low["price_inr"], "to_inr": high["price_inr"] if high["price_inr"] > low["price_inr"] else None,
                    "official": False, "all_in": True, "sheet": sheet["read_at"],
                    "sources": [{"site": SITE, "url": sheet["_id"], "official": False, "quote": low["quote"]}]})
    return out


async def apply(store: Store, sheet: dict, now: datetime) -> int:
    """The sheet's rows on each record its numbers name (on the group's primary record, once): how many records changed."""
    new = rows(sheet)
    if not new:
        return 0
    done, changed = set(), 0
    for regno in sheet.get("regnos") or []:
        doc = await store.projects.find_one({"_id": regno})
        if doc and doc.get("cluster_primary") and doc["cluster_primary"] != doc["_id"]:
            doc = await store.projects.find_one({"_id": doc["cluster_primary"]}) or doc
        if not doc or doc["_id"] in done:
            continue
        done.add(doc["_id"])
        old = doc.get("prices") or {}
        kept = (old.get("rows") or []) if prices.fresh(old.get("at"), now) else []
        merged = prices.overlay(kept, new)
        fields = {"prices": {**old, "at": now, "name": old.get("name") or sheet.get("name"), "rows": merged,
                             "read": old.get("read") or [], "seen": old.get("seen") or []},
                  **prices.history(doc, merged, now)}
        await store.projects.update_one({"_id": doc["_id"]}, {"$set": fields})
        changed += 1
    return changed


async def read_list(fetch_xml: Optional[Fetch] = None) -> List[str]:
    """The site's Pune project pages, from its sitemap."""
    raw = await (fetch_xml or _fetch_xml)(SITEMAP)
    return [u for u in LOC.findall(raw or "") if "/projects/" in u]


async def _fetch_xml(url: str) -> Optional[str]:
    if not await webfacts.robots_allow(url):
        return None
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"User-Agent": webfacts.UA}) as c:
            r = await c.get(url)
            return r.text if r.status_code == 200 else None
    except Exception as e:
        log.info("price sheets: list not read (%s)", type(e).__name__)
        return None


async def cycle(db, now: datetime, fetch: Optional[Fetch] = None, fetch_xml: Optional[Fetch] = None,
                limit: int = PER_CYCLE) -> dict:
    """One turn: the list when a day old, then up to `limit` pages due (never read first, then the oldest), each kept and
    applied. A page that cannot be read is tried again next turn after the others."""
    col = db.get_collection(COLLECTION)
    store = Store(db)
    mark = await col.find_one({"_id": MARK_ID}) or {}
    urls = mark.get("urls") or []
    at = mark.get("at")
    if not urls or not isinstance(at, datetime) or now - _aware(at) >= timedelta(days=SITEMAP_DAYS):
        got = await read_list(fetch_xml)
        if got:
            urls = got
            await col.update_one({"_id": MARK_ID}, {"$set": {"urls": urls, "at": now}}, upsert=True)
    read_at = {d["_id"]: d.get("read_at") async for d in col.find({"_id": {"$in": urls}}, {"read_at": 1})}
    due_before = now - timedelta(days=REFRESH_DAYS)
    due = [u for u in urls if not isinstance(read_at.get(u), datetime) or _aware(read_at[u]) < due_before]
    due.sort(key=lambda u: (u in read_at, _aware(read_at[u]) if isinstance(read_at.get(u), datetime) else now))
    fetch = fetch or webfacts.read_page
    out = {"list": len(urls), "due": len(due), "read": 0, "priced": 0, "applied": 0, "failed": 0}
    for url in due[:limit]:
        raw = await fetch(url)
        if not raw:
            out["failed"] += 1
            await col.update_one({"_id": url}, {"$set": {"failed_at": now}}, upsert=True)
            continue
        sheet = parse(raw, url, now)
        await col.update_one({"_id": url}, {"$set": {k: v for k, v in sheet.items() if k != "_id"}, "$unset": {"failed_at": ""}},
                             upsert=True)
        out["read"] += 1
        out["priced"] += bool(rows(sheet))
        out["applied"] += await apply(store, sheet, now)
    return out


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def loop() -> None:
    from app.core.database import get_database
    from app.platform.heartbeats import heartbeat
    log.info("price sheets: loop started")
    while True:
        on = enabled()
        try:
            async with heartbeat("price_sheets", get_database, on=on):
                if on:
                    out = await cycle(get_database(), datetime.now(timezone.utc))
                    if out["read"] or out["failed"]:
                        log.info("price sheets: %s", out)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("price sheets: cycle failed")
        await asyncio.sleep(POLL_SECONDS)
