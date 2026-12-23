"""The SEO rows of Studio's Health: IndexNow, Google's index, the seo loop, page freshness and the daily page check, from the
marks the seo loop leaves in `newsroom_status` (docs/plan/seo.md)."""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.modules.areastats.searchconsole import key as gsc_key
from app.platform.components import BAD, OK, WARN, Component, Round, iso, loop_row, row

from . import freshness, review
from .indexnow import key as indexnow_key
from .runner import INTERVAL_S, enabled

COMPONENTS = (
    Component("indexnow", "Bing and IndexNow", "search"),
    Component("page_rebuild", "Saved pages remade", "search", loops=("page_rebuild",)),
    Component("google_index", "Google index", "search"),
    Component("seo", "SEO loop", "search", loops=("seo",)),
    Component("freshness", "Project pages up to date", "search"),
    Component("page_check", "Page check against sources", "search", needs=("ai",)),
)


def index_rows(*, indexnow_on: bool, gsc_on: bool, indexnow: Optional[dict], coverage: Optional[dict],
               pages: Optional[dict]) -> List[Dict]:
    """Search engines (IndexNow) and Google's index (Search Console coverage), from the seo loop's marks (docs/plan/seo.md)."""
    rows = []
    n = indexnow or {}
    if not indexnow_on:
        rows.append(row("indexnow", "Bing and IndexNow", WARN, "Off: Bing learns about new pages only when it next crawls",
                         "Set INDEXNOW_KEY in the server settings (docs/plan/seo.md)"))
    elif n.get("failed_at") and (not n.get("at") or n["failed_at"] > n["at"]):
        rows.append(row("indexnow", "Bing and IndexNow", BAD, f"IndexNow refused our last send (status {n.get('status')})",
                         "Check that /indexnow-key.txt shows the key; tried again every 30 minutes"))
    elif n.get("at"):
        rows.append({**row("indexnow", "Bing and IndexNow", OK, f"Sending new and changed pages (last round: {n.get('sent', 0)})"),
                     "last_run_at": iso(n["at"])})
    else:
        rows.append(row("indexnow", "Bing and IndexNow", OK, "On, has not run yet"))
    c = coverage or {}
    if not gsc_on:
        rows.append(row("google_index", "Google index", WARN, "Search Console is not connected",
                         "Add the read-only service account key as GSC_SA_KEY_B64 (docs/plan/seo.md)"))
    elif not c.get("inspected"):
        rows.append(row("google_index", "Google index", OK, "On, first check runs within a day"))
    else:
        share = c.get("indexed", 0) / c["inspected"]
        near = len((pages or {}).get("near_page_one") or [])
        text = f"{c.get('indexed', 0)} of {c['inspected']} checked sitemap pages are in Google" + (f"; {near} pages just off page one" if near else "")
        missing = c.get("missing_by_state") or {}
        top = max(missing.items(), key=lambda kv: kv[1]) if missing else None
        fix = f'Most common reason: "{top[0]}" ({top[1]} pages)' if top else ""
        rows.append({**row("google_index", "Google index", OK if share >= 0.7 else WARN, text, fix), "last_run_at": iso(c.get("at"))})
    return rows


FRESH_WARN, FRESH_BAD = 0.7, 0.4   # share of our areas' live project pages re-read in the window (to tune on real readings)


def freshness_row(mark: Optional[dict], window_days: int) -> Dict:
    """How many of our areas' live project pages were re-read lately (seo.freshness): the dated answers that get us cited."""
    m = mark or {}
    label = "Project pages up to date"
    if not m.get("pages"):
        return row("freshness", label, OK, "First count runs within a day")
    share = m.get("fresh", 0) / m["pages"]
    status = OK if share >= FRESH_WARN else WARN if share >= FRESH_BAD else BAD
    text = f"{m.get('fresh', 0)} of {m['pages']} live project pages in our areas updated in the last {window_days} days ({round(share * 100)}%)"
    old = ", ".join(f"/projects/{o['slug']}" + (f" ({str(o['updated'])[:10]})" if o.get("updated") else " (never)")
                    for o in (m.get("oldest") or [])[:3])
    fix = "" if status == OK else ("Read pipeline=enrich in the newsroom worker's log (MahaRERA down, the model refusing, keys)"
                                   + (f"; oldest: {old}" if old else ""))
    return {**row("freshness", label, status, text, fix), "last_run_at": iso(m.get("at"))}


def page_check_row(mark: Optional[dict], now: datetime) -> Dict:
    """The daily page check (seo.review): it fails quietly when it stops, or when the model has no room and only the rules read."""
    m, label = mark or {}, "Page check against sources"
    at = m.get("at")
    if not at:
        return row("page_check", label, OK, "First check runs within a day")
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    text = f"{m.get('read', 0)} pages read, {m.get('flagged', 0)} with something to look at, {m.get('model', 0)} read by the model"
    if now - at > timedelta(days=3):
        return {**row("page_check", label, WARN, text, "No check in 3 days: read pipeline=seo step=review in the newsroom worker's log"),
                "last_run_at": iso(at)}
    fix = "" if m.get("model") else "The model read none of them: the enrichment's budget is spent or its providers are resting"
    return {**row("page_check", label, OK if m.get("model") else WARN, text, fix), "last_run_at": iso(at)}


async def rows(r: Round) -> List[Dict]:
    names = ["indexnow", "gsc_coverage", "gsc_pages", freshness.MARK, review.MARK]
    marks = {d["_id"]: d for d in await r.db.get_collection("newsroom_status").find({"_id": {"$in": names}}).to_list(len(names))}
    loop = loop_row("seo", "SEO loop", r.beats.get("seo"), float(INTERVAL_S) if enabled() else None, r.now, "",
                    "rankings, coverage and IndexNow are not being updated")
    return index_rows(indexnow_on=indexnow_key() is not None, gsc_on=gsc_key() is not None, indexnow=marks.get("indexnow"),
                      coverage=marks.get("gsc_coverage"), pages=marks.get("gsc_pages")) + ([loop] if loop else []) + [
        freshness_row(marks.get(freshness.MARK), freshness.WINDOW.days), page_check_row(marks.get(review.MARK), r.now)]
