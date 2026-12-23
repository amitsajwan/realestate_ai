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
  `all_in` (the site's prices include GST, stamp duty and registration: the page must not add them again; not a price that is
  only a round rate times the size, prices.base_price) and `sheet` with
  the day read, so a later model round keeps them while they are fresh. The first site's price for a size comes first; a
  second site only fills the sizes it lacks, and only when the two agree where both price a size and the filled size sits
  in order between the first site's smaller and bigger homes (`fill`).
- A page whose numbers name no record of ours, or name none at all, is kept (with its numbers) and changes nothing.
Sites price a whole project, so a page printing several numbers (Dosti Greenscapes prints four phases) is the whole project's
price, given to each record it names. The site is never named or linked on our pages (prices.public).
"""
import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, NamedTuple, Optional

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

# beyondwalls.com (2026-11-30): ~1,900 Pune project pages, each with the project's MahaRERA number in its FAQ and its flats as
# data ({"name": "2 BHK", "carpet": "855", "final_price": "11200000", "is_active": true}), priced "Total Price = Agreement Price
# + SDR + GST": all-inclusive. Checked against the first site on 55 sizes of 40 projects both list: median the same, 47 within
# 3%, all within 10%. 62 of 102 pages read were projects the first site does not list.
BW_SITE = "beyondwalls.com"
BW_SITEMAP = "https://www.beyondwalls.com/sitemap_project_pune.xml"
BW_OWN = re.compile(r"The MahaRERA numbers? (?:is|are) ([^.]{11,200})\.")
BW_CONF = re.compile(r'\{"id":\d+,"name":"([^"]{1,40})","project_id":(\d+),"bedrooms":[^,]*,"property_type":[^,]*,"carpet":"(\d+)",'
                     r'"final_price":"(\d+)","quoted_price":"\d*","type":"bhk","is_active":(true|false)\}')
BW_NAME = re.compile(r"<title>\s*([^<|]{2,120}?)\s*(?:Price|for Sale|\||-\s*BeyondWalls|</title>)", re.I)
BW_SIZE = re.compile(r"([\d.]+)\s*(BHK|RK)\b", re.I)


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


def parse_bw(raw: str, url: str, now: datetime) -> dict:
    """A beyondwalls.com project page's sheet, in parse's shape. The MahaRERA number(s) from the page's own FAQ answer ("The
    MahaRERA number is P52100028322"), never the other numbers on the page (nearby projects); its flats from the page's data,
    only those of the project whose slug is the page address's (no flats when it cannot be told). A flat no longer offered
    (is_active false) counts as sold out."""
    t = (raw or "").replace('\\"', '"')
    own = BW_OWN.search(t)
    confs = BW_CONF.findall(t)
    # the page's own project: the one whose slug is the address's last part ({"id":4683,"name":...,"slug":"yashada-epic-phase-2"});
    # nearby projects on the page carry flats too, so the most flats is not the page's (a Pimple Nilakh page read its neighbour's)
    own_id = re.search(r'"id":(\d+),"name":"[^"]{1,160}","slug":"' + re.escape(url.rstrip("/").rsplit("/", 1)[-1]) + '"', t)
    pid = own_id.group(1) if own_id else None
    homes, seen = [], set()
    for name, project, carpet, price, active in confs:
        m = BW_SIZE.search(name)
        size = _size(m.group(1), m.group(2)) if m else None
        sqft, inr = int(carpet), int(price)
        if project != pid or not size or not sqft or (size, sqft, inr) in seen or not prices.MIN_INR <= inr <= prices.MAX_INR:
            continue
        if not prices.RATE_PER_SQFT[0] <= inr / sqft <= prices.RATE_PER_SQFT[1]:
            continue
        seen.add((size, sqft, inr))
        shown = f"{inr / 1e7:.2f} Cr" if inr >= 10_000_000 else f"{inr / 1e5:.2f} Lakh"
        # a price that is a round rate times the carpet area is the agreement price alone, whatever the site calls it
        # (prices.base_price; Namrata Vasudha's 343 sq ft at ₹17.15 Lakh, 2026-12-18): it is not marked all inclusive
        bare = prices.base_price(inr, sqft)
        homes.append({"bhk": size, "label": " ".join(name.split()), "carpet_sqft": sqft, "price_inr": inr, "sold_out": active != "true",
                      "all_in": not bare,
                      "quote": f"{name} {sqft} sq.ft. ₹ {shown} " + ("(agreement price, before GST and stamp duty)" if bare
                                                                     else "(Total Price = Agreement Price + SDR + GST)")})
    title = BW_NAME.search(t)
    return {"_id": url, "site": BW_SITE, "name": " ".join(title.group(1).split()) if title else None,
            "regnos": list(dict.fromkeys(REGNO.findall(own.group(1)))) if own else [], "homes": homes,
            "page_updated": None, "read_at": now}


class Site(NamedTuple):
    """A price-sheet site: its Pune list, which addresses on it are project pages, the list's mark and its page reader. The
    first one leads: a size both price keeps the first one's (it dates its pages and marks sold-out flats)."""
    name: str
    sitemap: str
    mark: str
    project_page: Callable[[str], bool]
    parse: Callable[[str, str, datetime], dict]


SITES = (Site(SITE, SITEMAP, MARK_ID, lambda u: "/projects/" in u, parse),
         Site(BW_SITE, BW_SITEMAP, MARK_ID + ":" + BW_SITE, lambda u: "/property/pune/" in u, parse_bw))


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
                    "official": False, "all_in": low.get("all_in", True), "sheet": sheet["read_at"],
                    "sources": [{"site": sheet.get("site") or SITE, "url": sheet["_id"], "official": False, "quote": low["quote"]}]})
    return out


def _site(row: dict) -> Optional[str]:
    return ((row.get("sources") or [{}])[0]).get("site")


def _rank(size: str) -> Optional[float]:
    """How big a kind of home is, for ordering: 1 RK < 1 BHK < 1.5 BHK ...; None for a plot or 'All homes'."""
    if size == "1 RK":
        return 0.5
    m = re.fullmatch(r"([\d.]+) BHK", size)
    return float(m.group(1)) if m else None


def fill(second: List[dict], first: List[dict]) -> List[dict]:
    """The second site's rows that may fill the sizes the first site's sheet lacks. Kera Tranquil (2026-12-06) showed a 3 BHK
    at ₹53.79 L under a ₹68.49 L 2 BHK: the first site priced only its 2 BHKs, the second priced the same 2 BHKs at ₹35.97 L
    (an old list) and called the 815 sq ft duplex a 3 BHK. So when both price a size and differ by more than prices.AGREE
    there, the second site is not believed for this project at all; and a size it fills must start no lower than the first
    site's smaller homes and no higher than its bigger ones."""
    if not first:
        return second
    by = {r["bhk"]: r for r in first}
    for r in second:
        f = by.get(r["bhk"])
        if f and abs(r["from_inr"] - f["from_inr"]) > prices.AGREE * max(r["from_inr"], f["from_inr"]):
            return []
    ranked = [(_rank(f["bhk"]), f["from_inr"]) for f in first if _rank(f["bhk"]) is not None]
    out = []
    for r in second:
        k = _rank(r["bhk"])
        if r["bhk"] in by:
            continue
        if k is not None and any((fk < k and r["from_inr"] < fp) or (fk > k and r["from_inr"] > fp) for fk, fp in ranked):
            continue
        out.append(r)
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
        mine, site = new, sheet.get("site") or SITE
        if site != SITES[0].name:
            # the first site's fresh price for a size stays: this one fills the sizes it lacks, when it agrees (fill); its own
            # rows from an earlier read go, so a sheet that no longer agrees takes its old rows with it
            mine = fill(new, [r for r in kept if r.get("sheet") and _site(r) == SITES[0].name])
            had = [r for r in kept if r.get("sheet") and _site(r) == site]
            if not mine and not had:
                continue
            kept = [r for r in kept if r not in had]
        else:
            # rows another site's sheet filled earlier stay only while they agree with this sheet
            others = [r for r in kept if r.get("sheet") and _site(r) != site]
            kept = [r for r in kept if r not in others] + fill(others, new)
        merged = prices.lay_checked(doc["_id"], prices.overlay(kept, mine), now)
        fields = {"prices": {**old, "at": now, "name": old.get("name") or sheet.get("name"), "rows": merged,
                             "read": old.get("read") or [], "seen": old.get("seen") or []},
                  **prices.history(doc, merged, now)}
        await store.projects.update_one({"_id": doc["_id"]}, {"$set": fields})
        changed += 1
    return changed


async def read_list(fetch_xml: Optional[Fetch] = None, site: Site = SITES[0]) -> List[str]:
    """The site's Pune project pages, from its sitemap."""
    raw = await (fetch_xml or _fetch_xml)(site.sitemap)
    return [u for u in LOC.findall(raw or "") if site.project_page(u)]


async def found_pages(store: Store, site: Site) -> List[str]:
    """The site's project pages the price round already found through Google for our projects (prices.read): a site's own list
    can leave a page out (beyondwalls.com's Pune list had no Ritzz City, 2026-12-01)."""
    out: List[str] = []
    async for d in store.projects.find({"prices.read.site": site.name}, {"prices.read": 1}):
        out += [r["url"] for r in (d.get("prices") or {}).get("read") or []
                if r.get("site") == site.name and r.get("url") and site.project_page(r["url"])]
    return list(dict.fromkeys(out))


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
                limit: int = PER_CYCLE, sites: tuple = SITES) -> dict:
    """One turn per site, the first site first (webfacts keeps the polite gap per site)."""
    out = {"list": 0, "due": 0, "read": 0, "priced": 0, "applied": 0, "failed": 0}
    for site in sites:
        got = await site_cycle(db, now, site, fetch, fetch_xml, limit)
        out = {k: out[k] + got[k] for k in out}
    return out


async def apply_checked(store: Store, now: datetime, checked: Optional[dict] = None) -> int:
    """The owner-checked prices (prices.checked_rows) onto their records when a record's rows differ from them: how many records
    changed. Run each turn of the loop, so a correction shows within POLL_SECONDS of its release, with no page read or model call."""
    changed = 0
    for regno in (prices.CHECKED if checked is None else checked):
        doc = await store.projects.find_one({"_id": regno})
        if not doc:
            continue
        old = doc.get("prices") or {}
        kept = (old.get("rows") or []) if prices.fresh(old.get("at"), now) else []
        merged = prices.lay_checked(regno, kept, now, checked)
        if merged == kept:
            continue
        fields = {"prices": {**old, "at": now, "name": old.get("name") or doc.get("name"), "rows": merged,
                             "read": old.get("read") or [], "seen": old.get("seen") or []},
                  **prices.history(doc, merged, now)}
        await store.projects.update_one({"_id": regno}, {"$set": fields})
        changed += 1
    return changed


async def site_cycle(db, now: datetime, site: Site, fetch: Optional[Fetch] = None, fetch_xml: Optional[Fetch] = None,
                     limit: int = PER_CYCLE) -> dict:
    """One site's turn: its list when a day old, then up to `limit` pages due (never read first, then the oldest), each kept
    and applied. A page that cannot be read is tried again next turn after the others."""
    col = db.get_collection(COLLECTION)
    store = Store(db)
    mark = await col.find_one({"_id": site.mark}) or {}
    urls = mark.get("urls") or []
    at = mark.get("at")
    if not urls or not isinstance(at, datetime) or now - _aware(at) >= timedelta(days=SITEMAP_DAYS):
        got = await read_list(fetch_xml, site)
        if got:
            urls = list(dict.fromkeys(got + await found_pages(store, site)))
            await col.update_one({"_id": site.mark}, {"$set": {"urls": urls, "at": now}}, upsert=True)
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
        sheet = site.parse(raw, url, now)
        await col.update_one({"_id": url}, {"$set": {k: v for k, v in sheet.items() if k != "_id"}, "$unset": {"failed_at": ""}},
                             upsert=True)
        out["read"] += 1
        out["priced"] += bool(rows(sheet))
        out["applied"] += await apply(store, sheet, now)
    return out


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


FAR_OFF_MARK = "prices_far_off"
FAR_OFF_EVERY = timedelta(hours=1)


async def mark_far_off(store: Store, now: datetime) -> int:
    """`prices.far_off` on each record whose price is far too low for its area (prices.odd_list, `hide`), which prices.split then
    keeps off every page, list and chat: how many records changed. It needs the whole register, so it is worked out here once an
    hour and not on a page view. A record is written, and its page dated so its kept copy is remade, only when the prices hidden
    change, not when the area's middle moves a little."""
    last = (await store.get_mark(FAR_OFF_MARK)).get("at")
    if isinstance(last, datetime) and now - _aware(last) < FAR_OFF_EVERY:
        return 0
    docs = await store.projects.find({"prices": {"$exists": True}}).to_list(20000)
    odd = await asyncio.to_thread(prices.odd_list, docs, now)
    want: Dict[str, List[dict]] = {}
    for o in odd:
        if o["hide"] and o["why"] == prices.FAR_BELOW_AREA:
            want.setdefault(o["regno"], []).append({"bhk": o["size"], "from_inr": o["price_inr"], "middle_inr": o["compared_inr"],
                                                    "projects": o["compared_projects"]})
    changed = 0
    for d in docs:
        new, had = want.get(d["_id"], []), (d.get("prices") or {}).get("far_off") or []
        if {(f["bhk"], f["from_inr"]) for f in new} == {(f["bhk"], f["from_inr"]) for f in had}:
            continue
        await store.projects.update_one({"_id": d["_id"]}, {"$set": {"prices.far_off": new, "shown_changed_at": now}})
        changed += 1
    await store.set_mark(FAR_OFF_MARK, at=now, hidden=sum(len(v) for v in want.values()))
    return changed


async def loop() -> None:
    from app.core.database import get_database
    from app.platform.heartbeats import heartbeat
    log.info("price sheets: loop started")
    while True:
        on = enabled()
        try:
            async with heartbeat("price_sheets", get_database, on=on):
                if on:
                    now = datetime.now(timezone.utc)
                    out = await cycle(get_database(), now)
                    out["checked"] = await apply_checked(Store(get_database()), now)
                    out["far_off"] = await mark_far_off(Store(get_database()), now)
                    if out["read"] or out["failed"] or out["checked"] or out["far_off"]:
                        log.info("price sheets: %s", out)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("price sheets: cycle failed")
        await asyncio.sleep(POLL_SECONDS)
