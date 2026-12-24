"""What Google already shows of our project pages (Search Console), so enrichment starts with the pages people see.

Once a day (inside the enrichment loop) it reads impressions, clicks and average position per page for the last 28 days and
stores them on the register record behind each /projects/<slug> page (`gsc_impressions`, `gsc_clicks`, `gsc_position`,
`gsc_read_at`), and the search phrases behind them (query and page) for areastats.demand, with the dated readings
(`gsc_history`) and the impressions of the 28 days before (`gsc_impressions_prev`), so areastats.hot sees searches rising.
Pages of any kind that sit just off page one (`near_page_one`: position NEAR_FIRST to NEAR_LAST with at least
NEAR_MIN_IMPRESSIONS) are kept on the mark, most seen first; enrichment takes such project pages before the others.
Read-only access through a service account the owner added in Search Console as a Restricted user. Its key lives only in the
VM's environment (GSC_SA_KEY_B64: the key file, base64), never in git or chat. Without a key this does nothing.
"""
import base64
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Set
from urllib.parse import quote, urlparse

import httpx
from jose import jwt

from app.modules.newsroom.store import Store
from app.core import paths

log = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
API = "https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
DAYS = 28
WEEK = 7                             # the owner's weekly numbers: 7 full days against the 7 before them
WEEK_LAG = 3                         # newest full day: "final" data can still lack the day before yesterday
ROWS = 5000                          # most rows Search Console returns per call
READ_EVERY = timedelta(hours=24)
HISTORY = 60         # daily readings kept per project: enough to compare with 28 days ago
MARK = "gsc_pages"   # newsroom_status document: when we last read, and the pages just off page one
NEAR_FIRST, NEAR_LAST = 8.0, 20.0    # average positions: bottom of page one to the end of page two
NEAR_MIN_IMPRESSIONS = 20
NEAR_KEEP = 50


def near_page_one(position, impressions) -> bool:
    """Seen often enough and ranked where a better page most often moves it onto page one."""
    return position is not None and NEAR_FIRST <= float(position) <= NEAR_LAST and int(impressions or 0) >= NEAR_MIN_IMPRESSIONS


def key() -> Optional[dict]:
    raw = (os.environ.get("GSC_SA_KEY_B64") or "").strip()
    if not raw:
        return None
    try:
        return json.loads(base64.b64decode(raw))
    except Exception:
        log.warning("searchconsole: GSC_SA_KEY_B64 is not a base64 service-account key")
        return None


def site() -> str:
    return os.environ.get("GSC_SITE") or "sc-domain:avasetu.in"


async def token(sa: dict, client: httpx.AsyncClient) -> str:
    now = int(time.time())
    assertion = jwt.encode({"iss": sa["client_email"], "scope": SCOPE, "aud": sa["token_uri"], "iat": now, "exp": now + 3600},
                           sa["private_key"], algorithm="RS256")
    r = await client.post(sa["token_uri"], data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion})
    r.raise_for_status()
    return r.json()["access_token"]


async def _rows(sa: dict, today: date, dimensions: List[str], transport: Optional[httpx.AsyncBaseTransport] = None,
                first: int = DAYS + 2, last: int = 2) -> List[dict]:
    """Rows from `first` days ago to `last` days ago."""
    async with httpx.AsyncClient(timeout=30, transport=transport) as c:
        bearer = await token(sa, c)
        body = {"startDate": (today - timedelta(days=first)).isoformat(), "endDate": (today - timedelta(days=last)).isoformat(),
                "dimensions": dimensions, "rowLimit": ROWS}
        r = await c.post(API.format(site=quote(site(), safe="")), json=body, headers={"Authorization": f"Bearer {bearer}"})
        r.raise_for_status()
    return r.json().get("rows") or []


async def query_rows(sa: dict, today: date, transport: Optional[httpx.AsyncBaseTransport] = None) -> List[dict]:
    """[{query, page, impressions, clicks, position}] over the last DAYS days: the searches that showed our pages."""
    return [{"query": (row.get("keys") or ["", ""])[0], "page": (row.get("keys") or ["", ""])[1],
             "impressions": int(row.get("impressions") or 0), "clicks": int(row.get("clicks") or 0),
             "position": float(row.get("position") or 0)}
            for row in await _rows(sa, today, ["query", "page"], transport) if len(row.get("keys") or []) == 2]


async def page_counts(sa: dict, today: date, transport: Optional[httpx.AsyncBaseTransport] = None,
                      first: int = DAYS + 2, last: int = 2) -> Dict[str, dict]:
    """{path: {"impressions", "clicks", "position"}} for our pages over the last DAYS days (Search Console lags about 2 days)."""
    out = {}
    for row in await _rows(sa, today, ["page"], transport, first, last):
        path = urlparse((row.get("keys") or [""])[0]).path.rstrip("/")
        pos = row.get("position")
        out[path] = {"impressions": int(row.get("impressions") or 0), "clicks": int(row.get("clicks") or 0),
                     "position": round(float(pos), 1) if pos is not None else None}
    return out


async def week_counts(sa: dict, today: date, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[tuple]:
    """({path: counts} of the last WEEK full days, {path: counts} of the WEEK before), or None when they could not be read. A 28-day
    total rises for weeks after a new site's empty days leave it, whatever Google is doing: clicks read +467 on 2026-11-07 in a week
    when project pages' clicks fell 40%."""
    try:
        end = WEEK_LAG + WEEK - 1
        return (await page_counts(sa, today, transport, end, WEEK_LAG),
                await page_counts(sa, today, transport, end + WEEK, WEEK_LAG + WEEK))
    except Exception:
        log.exception("searchconsole: reading the weekly numbers failed")
        return None


async def daily_totals(sa: dict, today: date, days: int = 12, transport: Optional[httpx.AsyncBaseTransport] = None) -> List[dict]:
    """[{date, impressions, clicks}] for the whole site, one row a day, oldest first, up to 2 days ago (Admin > Health's Google
    impressions row: the 12 to 23 Nov 2026 drop, about 2,000 a day to about 70, ran 12 days before anyone noticed)."""
    rows = await _rows(sa, today, ["date"], transport, days + 2, 2)
    out = [{"date": (r.get("keys") or [""])[0], "impressions": int(r.get("impressions") or 0), "clicks": int(r.get("clicks") or 0)}
           for r in rows if r.get("keys")]
    return sorted(out, key=lambda r: r["date"])


def page_paths(doc: dict) -> List[str]:
    """Every address a record's page has had: its own, then the ones it was renamed from (`old_slugs`, which answer 308 to it),
    each under its place (/pune/<place>/<slug>, from 2026-12-04) and at the old /projects/<slug>. Google reports a moved page under
    both for weeks, so its counts are the sum (docs/plan/one-project-one-page.md 1b, core/paths.py)."""
    slugs = list(dict.fromkeys(x for x in [doc.get("page_slug"), *(doc.get("old_slugs") or [])] if x))
    new = [paths.project_path(doc, s) for s in slugs]
    return list(dict.fromkeys([*new, *(f"{paths.OLD_PROJECT_ROOT}/{s}" for s in slugs)]))


def summed(counts: Dict[str, dict], addrs: List[str]) -> Optional[dict]:
    """One page's counts over its addresses: impressions and clicks added, the position weighted by impressions. None when no
    address has a row."""
    rows = [counts[p] for p in addrs if counts.get(p)]
    if not rows:
        return None
    if len(rows) == 1:
        return rows[0]
    shown = sum(int(r.get("impressions") or 0) for r in rows)
    placed = [(float(r["position"]), int(r.get("impressions") or 0)) for r in rows if r.get("position") is not None]
    weight = sum(w for _, w in placed)
    pos = round(sum(p * w for p, w in placed) / weight, 1) if weight else (placed[0][0] if placed else None)
    return {"impressions": shown, "clicks": sum(int(r.get("clicks") or 0) for r in rows), "position": pos}


def place_searches(counts: Dict[str, dict], project_pages: Set[str]) -> Dict[str, int]:
    """{place slug: impressions in the last DAYS days} of a place's own page and its lists, at the present and the old address.
    A project's page is left out: a search for one project is no search for its place. areastats.pages.places keeps a place far
    from the city out of search while nobody searches for it (2026-12-24)."""
    out: Dict[str, int] = {}
    for path, c in counts.items():
        if path in project_pages:
            continue
        for root in (paths.OLD_PLACE_ROOT, paths.ROOT):
            if path.startswith(root + "/"):
                slug = path[len(root) + 1:].split("/")[0]
                out[slug] = out.get(slug, 0) + int(c.get("impressions") or 0)
                break
    return out


def _plain(counts: Optional[dict]) -> dict:
    return {"impressions": int((counts or {}).get("impressions") or 0), "clicks": int((counts or {}).get("clicks") or 0)}


def _previous(hist: list, now: datetime) -> int:
    """Impressions of the 28 days before the current 28: the latest reading at least DAYS old (0 when there is none yet)."""
    old = [h for h in hist if isinstance(h.get("at"), datetime)
           and now - (h["at"] if h["at"].tzinfo else h["at"].replace(tzinfo=timezone.utc)) >= timedelta(days=DAYS)]
    return int(old[-1].get("impressions") or 0) if old else 0


async def refresh(store: Store, now: datetime, transport: Optional[httpx.AsyncBaseTransport] = None, force: bool = False) -> Optional[dict]:
    """Read Search Console at most once per READ_EVERY and store the counts on project records. None when skipped."""
    sa = key()
    if sa is None:
        return None
    last = (await store.get_mark(MARK)).get("at")
    if not force and isinstance(last, datetime) and now - (last if last.tzinfo else last.replace(tzinfo=timezone.utc)) < READ_EVERY:
        return None
    counts = await page_counts(sa, now.date(), transport)
    weeks = await week_counts(sa, now.date(), transport)
    updated = 0
    projects = await store.all_projects()
    for d in projects:
        addrs = page_paths(d)
        c = summed(counts, addrs)
        if c or d.get("gsc_impressions"):
            c = c or {"impressions": 0, "clicks": 0, "position": None}
            hist = (list(d.get("gsc_history") or []) + [{"at": now, "impressions": c["impressions"]}])[-HISTORY:]
            fresh = {}
            if weeks:
                fresh = {"gsc_week": _plain(summed(weeks[0], addrs)), "gsc_week_before": _plain(summed(weeks[1], addrs))}
            await store.set_project(d["_id"], gsc_impressions=c["impressions"], gsc_clicks=c["clicks"], gsc_position=c.get("position"),
                                    gsc_read_at=now, gsc_history=hist, gsc_impressions_prev=_previous(hist, now), **fresh)
            updated += 1
    near = sorted(({"path": p or "/", **c} for p, c in counts.items() if near_page_one(c.get("position"), c["impressions"])),
                  key=lambda x: -x["impressions"])[:NEAR_KEEP]
    phrases = 0
    try:   # the searches behind those pages, for areastats.demand; a failure here never loses the page counts above
        from . import demand
        phrases = await demand.from_gsc(store, await query_rows(sa, now.date(), transport), now)
    except Exception:
        log.exception("searchconsole: reading the search phrases failed")
    # a reading with no page at all is a failed or empty answer, never "nobody searched": the places keep their last reading
    seen = {"place_searches": place_searches(counts, {a for d in projects for a in page_paths(d)})} if counts else {}
    await store.set_mark(MARK, at=now, pages=len(counts), projects=updated, near_page_one=near, phrases=phrases, **seen)
    return {"pages": len(counts), "projects": updated, "phrases": phrases}
