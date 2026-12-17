"""Keeps the project register complete for the area stats, a little at a time (one `step` per newsroom cycle).

The newsroom reads only the newest Pune projects, so on its own the register never holds the older projects in our areas, nor
their completion dates. Each step:
1. sweep: reads `pages` pages of one of our pincodes' MahaRERA listing (policy.AREA_PINCODES and SHARED_PINCODES), in turn, so
   every project in our areas reaches the register and its Last Modified date stays fresh (about 250 pages in all on
   2026-10-04: a full round in about 10 days at 3 pages a cycle, 8 cycles a day);
2. relabel: records whose area changed with the rules get the new one (411047 projects were Wagholi, are Lohegaon);
   discover: one project number seen in Google results that we lack is looked up on MahaRERA by name (areastats.discover);
   a found one joins the watch list in the next part;
3. details: reads MahaRERA's project API for up to `details` records: completion dates and homes booked, again every
   DETAILS_MAX_AGE_DAYS because builders file updates (every SELLING_MAX_AGE_DAYS for a project still selling, so its dated
   sold count is a true record of how fast it sells: MahaRERA keeps no such history, so we build it). A changed completion date is appended to the record's
   `completion_history` ({from, to, seen_at}), which the date-watch reels (calendar/delay_reels.py) read. A changed homes-booked
   count is also kept, dated, in `booked_history` (how fast a project sells: areastats.hot).
Requests are spaced by PAUSE seconds: MahaRERA is a public service and must not feel us.

It catches up on its own: while the first sweep round is not done, or more records wait for details than one step reads, a step
uses the bigger CATCHUP_* batches (still PAUSE apart), then drops back to the gentle sizes. The sweep's place is kept in the
database, so a deploy or restart only pauses it; nothing has to be started by hand (scripts/area_backfill.py stays for a
one-off full run). Watched projects outside our areas (areastats.watch) get their details refreshed too.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.core import pune_places
from app.core.areas import BY_KEY
from app.modules.agentprojects import maharera as project_api
from app.modules.newsroom import register
from app.modules.newsroom.policy import AREA_PINCODES, SHARED_PINCODES
from app.modules.newsroom.sources import maharera as search
from app.modules.newsroom.store import PLACED, Store
from app.platform import trace

from . import discover
from . import pages as project_pages  # not `pages`: step() takes a `pages` batch size
from . import readings
from . import watch as watchlist

log = logging.getLogger(__name__)

SWEEP_PAGES = 3
DETAILS_PER_STEP = 15
CATCHUP_PAGES = 10              # while behind: about 10 x 2 s of searches and 50 x 2 s of project reads per step
CATCHUP_DETAILS = 50
DETAILS_MAX_AGE_DAYS = 30
SELLING_MAX_AGE_DAYS = 7          # a project still selling: read weekly so the dated sold count is a true record of its pace
OLD_DETAILS_MAX_AGE_DAYS = 180   # finished projects (pages.is_old): their record rarely changes
DETAILS_RETRY_DAYS = 1  # after a failed read
PAUSE = 2.0  # seconds between MahaRERA requests; tests set it to 0
SKIP_AFTER_MISSES = 3  # a sweep page still empty after this many steps is skipped until the next round
MARK = "area_sweep"  # newsroom_status document: where the sweep is
BOOKED_HISTORY = readings.BOOKED_HISTORY  # kept here for older callers; the rule lives in areastats.readings
EXTRAS_PER_STEP = 15             # records a step also reads MahaRERA's extensions and complaints for (two more requests each)
COMPLAINTS_MAX_AGE_DAYS = 30
COMPLAINTS_KEPT = 50            # the newest complaints kept with their number, date and status; the counts cover all
DETAIL_FIELDS = ("project_type", "registered_on", "completion_at_registration", "completion_now", "units_total", "units_booked")


def pincodes() -> List[str]:
    """Our areas' pincodes first (they matter most), then the rest of Pune district."""
    ours = sorted(set(AREA_PINCODES) | set(SHARED_PINCODES))
    return ours + [p for p in pune_places.ALL_PINCODES if p not in ours]


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


async def sweep(store: Store, get, now: datetime, pages: int = SWEEP_PAGES) -> dict:
    """Read the next `pages` pages of the pincode sweep into the register. Returns counts; `round_done` when it wrapped."""
    mark, pins = await store.get_mark(MARK), pincodes()
    pin = mark.get("pincode") if mark.get("pincode") in pins else pins[0]
    page, last, misses = int(mark.get("page") or 1), int(mark.get("last") or 0), int(mark.get("misses") or 0)
    out = {"pages": 0, "empty": 0, "new": 0, "updated": 0, "round_done": False}
    for i in range(max(0, pages)):
        if i:
            await asyncio.sleep(PAUSE)
        total, projects = await search.read_pincode_page(get, pin, page)
        out["pages"] += 1
        if not projects:  # the site's flaky "No Records Found", after retries: it is struggling, so stop for this step
            out["empty"] += 1
            misses += 1
            if misses < SKIP_AFTER_MISSES:
                break  # the same page next step
            misses, last = 0, last or page  # a page that keeps failing is skipped; the next round reads it again
        else:
            misses = 0
            got = await store.record_projects(register.records(projects, now))
            out["new"], out["updated"] = out["new"] + got["new"], out["updated"] + got["updated"]
            last = search.last_page(total) if total else max(last, page)
        if page >= last:
            nxt = pins[(pins.index(pin) + 1) % len(pins)]
            if nxt == pins[0]:
                out["round_done"] = True
                await store.set_mark(MARK, round_done_at=now)
            pin, page, last = nxt, 1, 0
        else:
            page += 1
        if not projects:
            break
    await store.set_mark(MARK, pincode=pin, page=page, last=last, misses=misses, at=now)
    return out


async def fill_promoters(store: Store, get, pause: float = PAUSE, dry_run: bool = False) -> dict:
    """Blank promoters in our areas, read again from each project's card (scripts/fill_promoters.py). Writes only a blank promoter:
    the card parser leaves an individual blank, so a person is never named. {read, filled, no_card, names: [(regno, promoter)]}"""
    blank = [d for d in await store.all_projects() if d.get("locality") and not str(d.get("promoter") or "").strip()]
    out = {"read": 0, "filled": 0, "no_card": 0, "names": []}
    for d in blank:
        if out["read"]:
            await asyncio.sleep(pause)
        out["read"] += 1
        cards = await search.search_by_name(get, d.get("name") or "")
        card = next((c for c in cards or [] if c.regno == d["_id"]), None)
        if card is None:
            out["no_card"] += 1
        elif card.promoter:
            out["filled"] += 1
            out["names"].append((d["_id"], card.promoter))
            if not dry_run:
                await store.set_project(d["_id"], promoter=card.promoter)
    return out


async def relabel(store: Store, docs: Optional[List[dict]] = None) -> int:
    """Give each record the area the current rules say (None when it is no longer ours); returns how many changed."""
    changed = 0
    for d in docs if docs is not None else await store.all_projects():
        where = register.locality_of(d.get("name", ""), d.get("pincode", ""), d.get("regno") or d["_id"])
        area, how = (where or (None, "not in our areas"))
        if d.get("locality_from") in PLACED and how != "checked by hand":
            continue   # placed by where it is (placement) or what the sources say (placecheck): the pincode rules do not move it
            # back; a hand placement wins
        place = register.place_fields(d.get("name", ""), d.get("pincode", ""), d["_id"], d.get("taluka", ""))
        if d.get("locality") != area or d.get("locality_from") != how or any(d.get(k) != v for k, v in place.items()):
            extra = {}
            was = d.get("pune_place_name")
            if was and was != place["pune_place_name"] and was.lower() in str(d.get("page_text") or "").lower():
                # text written for the old place (Moshi for a Khed record now in Alandi, 2026-12-11) is written again; it stays
                # shown until then, so the page keeps its place in search, as placecheck does for a shared pincode
                extra["page_text_version"] = 1
            await store.set_project(d["_id"], locality=area, locality_from=how, **place, **extra)
            changed += 1
    return changed


def _selling(d: dict) -> bool:
    """A project with homes still to sell: MahaRERA's count has some booked and some unsold (0 <= booked < total). Its sold
    count is the one field that keeps moving, so we read it weekly (SELLING_MAX_AGE_DAYS) to keep a true record of how fast it
    sells. No portal keeps this history, so starting the clock early is the point (docs/plan/avasetu-intelligence.md)."""
    total, booked = d.get("units_total"), d.get("units_booked")
    return isinstance(total, int) and isinstance(booked, int) and 0 <= booked < total


def _wait_days(d: dict, now: datetime) -> int:
    if not d.get("details_ok"):
        return DETAILS_RETRY_DAYS
    if project_pages.is_old(d, now.date()):   # finished: its record rarely changes, even with unsold resale stock
        return OLD_DETAILS_MAX_AGE_DAYS
    return SELLING_MAX_AGE_DAYS if _selling(d) or _late(d, now) else DETAILS_MAX_AGE_DAYS


def _late(d: dict, now: datetime) -> bool:
    """The filed completion date has passed within the last year: its page says "possession was due, check status" and buyers
    search "<project> possession status", so MahaRERA's newer date or completion is read weekly and before the rest."""
    return project_pages.completion_passed(d, now.date()) and not project_pages.is_old(d, now.date())


def _due(d: dict, now: datetime) -> bool:
    at = d.get("details_checked_at")
    if not isinstance(at, datetime):
        return True
    return now - _aware(at) >= timedelta(days=_wait_days(d, now))


def _wanted(d: dict) -> bool:
    """A record whose details we keep: one in Pune district (our areas first: see `details`), or one a source watches."""
    return d.get("locality") in BY_KEY or bool(d.get("pune_place")) or watchlist.is_watched(d)


async def behind(store: Store, now: datetime, docs: Optional[List[dict]] = None) -> bool:
    """True while the register is still filling: the first sweep round is not done, or more records wait for details than a
    gentle step reads."""
    if not (await store.get_mark(MARK)).get("round_done_at"):
        return True
    docs = docs if docs is not None else await store.all_projects()
    return sum(1 for d in docs if _wanted(d) and _due(d, now)) > DETAILS_PER_STEP


def complaint_kind(status: Optional[str]) -> str:
    """'decided' (an order was passed), 'heard' (before a bench, a hearing's record approved) or 'other' (filed, withdrawn,
    anything else), from MahaRERA's complaint status."""
    s = str(status or "").lower()
    if "order" in s:
        return "decided"
    if any(w in s for w in ("bench", "roznama", "hearing", "heard", "adjourn")):
        return "heard"
    return "other"


def complaints_summary(items: List[dict]) -> dict:
    """{count, decided, heard, other, items}: what is kept of MahaRERA's complaints on the record (numbers, dates and statuses
    only, never names; public counts are controlled by definitions.COMPLAINTS_SHOWN)."""
    kinds = [complaint_kind(x.get("status")) for x in items]
    return {"count": len(items), **{k: kinds.count(k) for k in ("decided", "heard", "other")},
            "items": items[:COMPLAINTS_KEPT]}


def _extensions_due(d: dict, fields: dict) -> bool:
    """Never read, or MahaRERA's record changed in a way an extension shows: a newer certificate or a new filed date."""
    if not isinstance(d.get("extensions_read_at"), datetime):
        return True
    cert = fields.get("maharera_certificate_at")
    return (bool(cert) and cert != d.get("maharera_certificate_at")) or fields.get("completion_now") != d.get("completion_now")


def _complaints_due(d: dict, now: datetime) -> bool:
    at = d.get("complaints_read_at")
    return not isinstance(at, datetime) or now - _aware(at) >= timedelta(days=COMPLAINTS_MAX_AGE_DAYS)


async def _extras(d: dict, mid: int, regno: str, fields: dict, now: datetime, fetch_extensions: Optional[project_api.Fetch],
                  fetch_complaints: Optional[project_api.Fetch], out: dict) -> dict:
    """MahaRERA's extensions and complaints for one record, when due: the fields to set. A failed read keeps the old fields and
    their read dates (counted in out["extras_failed"]); it never marks the details read as failed."""
    got: dict = {}
    for name, fetch, due, parse in (
            ("extensions", fetch_extensions, _extensions_due(d, fields),
             lambda body: project_api.parse_extensions(body, regno, mid)),
            ("complaints", fetch_complaints, _complaints_due(d, now), lambda body: project_api.parse_complaints(body, mid))):
        if fetch is None or not due:
            continue
        await asyncio.sleep(PAUSE)
        try:
            rows = parse(await fetch(mid))
        except Exception as e:
            log.warning("areastats: MahaRERA %s %s (%s): %s", name, mid, regno, e)
            rows = None
        if rows is None:
            out["extras_failed"] = out.get("extras_failed", 0) + 1
            trace.event(log, "register", regno, name, trace.FALLBACK, reason="no_answer")
            continue
        if name == "extensions":
            got.update(maharera_extensions=rows, extensions_read_at=now)
        else:
            got.update(maharera_complaints=complaints_summary(rows), complaints_read_at=now)
    return got


async def details(store: Store, fetch: project_api.Fetch, now: datetime, limit: int = DETAILS_PER_STEP,
                  docs: Optional[List[dict]] = None, fetch_status: Optional[project_api.Fetch] = None,
                  fetch_extensions: Optional[project_api.Fetch] = None,
                  fetch_complaints: Optional[project_api.Fetch] = None) -> dict:
    """Fill completion dates and homes from MahaRERA's project API for the records that need it most (never read first, newest
    first). When `fetch_status` is given, each read also keeps MahaRERA's current status (Active / Lapsed / deregistered / in abeyance),
    the buyer's red flag the page shows when it is not Active. With `fetch_extensions` / `fetch_complaints`, up to
    EXTRAS_PER_STEP records being built (not is_old) also get MahaRERA's date extensions (the possession history before we read
    the record) and complaints (aggregate counts shown, never names or complaint text)."""
    docs = docs if docs is not None else await store.all_projects()
    due = [d for d in docs if _wanted(d) and _due(d, now)]
    # our areas and watched projects first, then the rest of Pune; within each, a passed possession date first (_late), then
    # never read first, newest first
    due.sort(key=lambda d: (not (d.get("locality") in BY_KEY or watchlist.is_watched(d)), not _late(d, now),
                            isinstance(d.get("details_checked_at"), datetime), -project_pages.recency(d),
                            _aware(d["details_checked_at"]) if isinstance(d.get("details_checked_at"), datetime) else now))
    out = {"read": 0, "failed": 0}
    extras = 0
    for i, d in enumerate(due[:max(0, limit)]):
        if i:
            await asyncio.sleep(PAUSE)
        mid, regno = register.maharera_id(d.get("source_url", "")), d.get("regno") or d["_id"]
        fields = None
        details_error: Optional[str] = None
        if mid is None:
            details_error = "no_id"
        else:
            body = await fetch(mid)
            if body is None:
                details_error = "no_answer"
            else:
                try:
                    got = project_api.parse_general(body, regno, mid)
                    fields = {k: got[k] for k in DETAIL_FIELDS} if got else None
                    if fields is not None and got.get("certificate_at"):
                        fields["maharera_certificate_at"] = got["certificate_at"]   # landsheet's worklist reads it
                    if fields is None:
                        details_error = "no_answer"
                except project_api.MahaReraError as e:
                    log.warning("areastats: MahaRERA project %s (%s): %s", mid, regno, e)
                    details_error = str(e)[:120]  # "refused": keep the short reason
                except Exception as e:
                    log.warning("areastats: MahaRERA project %s (%s): unexpected: %s", mid, regno, e)
                    details_error = "other"
        if fields is None:
            out["failed"] += 1
            trace.event(log, "register", regno, "details", trace.FAILED, reason=details_error)
            await store.set_project(d["_id"], details_checked_at=now, details_ok=False, details_error=details_error)
            continue
        out["read"] += 1
        trace.event(log, "register", regno, "details", trace.OK)
        move = readings.date_move(d, fields, now)
        if move:   # the builder filed a new date: kept as history for the date-watch reels
            await store.add_date_move(d["_id"], move)
            out["moved"] = out.get("moved", 0) + 1
        status_fields: dict = {}
        if fetch_status is not None and mid is not None:   # MahaRERA's open current-status answer (second request, spaced)
            await asyncio.sleep(PAUSE)
            st = project_api.parse_status(await fetch_status(mid), mid)
            if st is not None:
                status_fields = {"maharera_status": st["status"], "maharera_deregistered": st["deregistered"],
                                 "maharera_abeyance": st["abeyance"], "maharera_status_at": now}
                if st["deregistered"] or st["abeyance"] or str(st.get("status") or "").casefold() == "lapsed":
                    out["flagged"] = out.get("flagged", 0) + 1
        extra: dict = {}
        if (fetch_extensions or fetch_complaints) and extras < EXTRAS_PER_STEP and not project_pages.is_old(d, now.date()) \
                and (_extensions_due(d, fields) or _complaints_due(d, now)):
            extras += 1
            extra = await _extras(d, mid, regno, fields, now, fetch_extensions, fetch_complaints, out)
        changed = {**readings.details_changed(d, fields, now), **readings.extras_changed(d, extra, now)}
        await store.set_project(d["_id"], **fields, details_checked_at=now, details_ok=True, details_error=None,
                                **_booked(d, fields, now), **changed, **status_fields, **extra)
    return out


_booked = readings.booked  # moved to areastats.readings, which enrich shares


async def step(store: Store, get, fetch: project_api.Fetch, now: datetime, pages: Optional[int] = None,
               limit: Optional[int] = None, fetch_status: Optional[project_api.Fetch] = None,
               fetch_extensions: Optional[project_api.Fetch] = None, fetch_complaints: Optional[project_api.Fetch] = None) -> dict:
    """One round: sweep, relabel, the watch list, details, page slugs for new records. Batch sizes follow `behind` unless given. A failing part is logged
    and never stops the others."""
    catching_up = (pages is None or limit is None) and await behind(store, now)
    pages = pages if pages is not None else (CATCHUP_PAGES if catching_up else SWEEP_PAGES)
    limit = limit if limit is not None else (CATCHUP_DETAILS if catching_up else DETAILS_PER_STEP)
    out: dict = {"mode": "catch-up" if catching_up else "steady"}
    for name, part in (("sweep", lambda: sweep(store, get, now, pages)), ("relabel", lambda: relabel(store)),
                       ("discover", lambda: discover.resolve(store, get, now)), ("watch", lambda: watchlist.sync(store, now)), ("details", lambda: details(store, fetch, now, limit, fetch_status=fetch_status,
                                                                                       fetch_extensions=fetch_extensions,
                                                                                       fetch_complaints=fetch_complaints)),
                       ("pages", lambda: project_pages.assign_all(store)),
                       # after the groups: a page moves to its selling name's address, a few a day (one-project-one-page.md 1c)
                       ("addresses", lambda: project_pages.rename_addresses(store, now))):
        try:
            out[name] = await part()
        except Exception as e:
            log.exception("areastats: %s failed", name)
            trace.event(log, "rera", "register", name, trace.FAILED, reason=f"{type(e).__name__}: {e}")
            out[name] = None
            continue
        trace.event(log, "rera", "register", name, _outcome(name, out[name]), mode=out["mode"], **_counts(out[name]))
    return out


def _outcome(part: str, got) -> str:
    """ok, or fallback when MahaRERA gave empty sweep pages or project reads failed (the next step tries them again)."""
    if part == "sweep" and isinstance(got, dict) and got.get("empty"):
        return trace.FALLBACK
    if part == "details" and isinstance(got, dict) and (got.get("failed") or got.get("extras_failed")):
        return trace.FALLBACK
    return trace.OK


def _counts(got) -> dict:
    return dict(got) if isinstance(got, dict) else {"changed": got} if isinstance(got, int) else {}


async def status(store: Store, now: datetime) -> List[str]:
    """Is the register being kept up? Lines for `python -m app.worker --check` (WARN marks something to look at)."""
    from . import enrich
    docs = await store.all_projects()
    ours = [d for d in docs if d.get("locality") in BY_KEY]
    wanted = [d for d in docs if _wanted(d)]
    mark = await store.get_mark(MARK)
    lines = []
    at, done = mark.get("at"), mark.get("round_done_at")
    if isinstance(at, datetime):
        hours = (now - _aware(at)).total_seconds() / 3600
        lines.append(f"{'WARN ' if hours > 24 else 'OK   '}rera sweep: at pincode {mark.get('pincode')} page {mark.get('page')}, "
                     f"moved {hours:.1f}h ago" + (f"; last full round {(now - _aware(done)).days}d ago" if isinstance(done, datetime)
                                                   else "; first round not finished"))
    else:
        lines.append("WARN rera sweep: never ran (it runs inside the newsroom cycle: NEWSROOM_ENABLED with the maharera source)")
    cutoff = now - timedelta(hours=24)
    recent_ok = sum(1 for d in wanted if d.get("details_ok") and
                    isinstance(d.get("details_checked_at"), datetime) and _aware(d["details_checked_at"]) >= cutoff)
    recent_failed = [d for d in wanted if d.get("details_ok") is False and
                     isinstance(d.get("details_checked_at"), datetime) and _aware(d["details_checked_at"]) >= cutoff]
    old_failed = sum(1 for d in wanted if d.get("details_ok") is False and
                     isinstance(d.get("details_checked_at"), datetime) and _aware(d["details_checked_at"]) < cutoff)
    never = sum(1 for d in wanted if not isinstance(d.get("details_checked_at"), datetime))
    due = sum(1 for d in wanted if _due(d, now))
    # count recent failure reasons
    from collections import Counter
    reason_counts = Counter(d.get("details_error") or "unknown" for d in recent_failed)
    reason_str = (", ".join(f"{v} {k}" for k, v in reason_counts.most_common()) + "; " if reason_counts else "")
    backlog_str = f"; {old_failed} failed before (retrying {DETAILS_RETRY_DAYS}d, not a warning)" if old_failed else ""
    lines.append(f"{'WARN ' if len(recent_failed) > recent_ok else 'OK   '}rera details: {len(ours)} projects in our areas, "
                 f"{len(wanted) - len(ours)} watched; last 24h ok {recent_ok}, failed {len(recent_failed)} ({reason_str}never read {never}, "
                 f"due now {due}){backlog_str}")
    with_page = [d for d in docs if d.get("page_slug")]
    lines.append(f"{'WARN ' if len(with_page) < len(wanted) else 'OK   '}rera pages: {len(with_page)} of {len(wanted)} kept projects have a page")
    targets = [d for d in docs if enrich._ours(d)]
    enriched = [d for d in targets if isinstance(d.get("enriched_at"), datetime)]
    texts = sum(1 for d in targets if d.get("page_text"))
    urgent = await store.db.get_collection(enrich.REQUESTS).count_documents({})
    last = max((_aware(d["enriched_at"]) for d in enriched), default=None)
    on = enrich.load().enabled
    lines.append(f"{'OK   ' if on else 'OFF  '}enrichment: {len(enriched)} of {len(targets)} pages enriched, {texts} with model text, "
                 f"{urgent} urgent waiting" + (f", last {(now - last).total_seconds() / 3600:.1f}h ago" if last else ", none yet")
                 + ("" if on else " (PROJECT_ENRICH_ENABLED is off)"))
    if on and urgent and last and (now - last) > timedelta(hours=1):
        lines[-1] = "WARN " + lines[-1][5:] + " — urgent requests are waiting and nothing was enriched in the last hour"
    return lines
