"""Health rows for the Admin home: green / amber / red, each with plain-English fix text.

Reads only what the app already records: engage_status (Meta token per channel), calendar_status and newsroom_status (last run),
the environment (enabled and dry-run switches) and a cached AI ping. Never returns tokens or phone numbers.
"""
import time
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Dict, List, Optional, Sequence

from app.platform import heartbeats

OK, WARN, BAD = "ok", "warn", "bad"
AI_TTL_S = 600  # the AI ping is cached for 10 minutes
_ai_cache: Dict = {}


def _iso(dt) -> Optional[str]:
    if isinstance(dt, datetime):
        return dt.isoformat() + ("Z" if dt.tzinfo is None else "")
    return dt


async def default_ai_ping() -> Dict:
    """One tiny call to the configured provider (default_llm)."""
    from app.platform.llm import default_llm
    llm = default_llm()
    if llm is None:
        return {"ok": False, "configured": False}
    try:
        out = await llm.text("You are a health check. Answer with the single word OK.", "Say OK", 15)
    except Exception:
        out = None
    return {"ok": bool(out), "configured": True}


async def ai_status(ping: Callable[[], Awaitable[Dict]] = default_ai_ping, clock: Callable[[], float] = time.time,
                    ttl: float = AI_TTL_S) -> Dict:
    now = clock()
    if _ai_cache.get("at") is not None and now - _ai_cache["at"] < ttl:
        return _ai_cache["value"]
    try:
        value = await ping()
    except Exception:
        value = {"ok": False, "configured": True}
    value = {**value, "checked_at": _iso(datetime.utcnow())}
    _ai_cache.update(at=now, value=value)
    return value


def _row(key: str, label: str, status: str, text: str, fix: str = "") -> Dict:
    return {"key": key, "label": label, "status": status, "text": text, "fix": fix}


def meta_row(key: str, label: str, configured: bool, state: Optional[dict]) -> Dict:
    if not configured:
        return _row(key, label, WARN, f"{label} is not connected yet", "Run deploy/gcp/meta_connect.ps1 to connect the Page")
    if not state:
        return _row(key, label, WARN, "Connected, not checked yet", "It is checked when the comment assistant runs")
    if state.get("reconnect"):
        return _row(key, label, BAD, f"{label} disconnected: Meta rejected our token",
                    "Run deploy/gcp/meta_connect.ps1 to reconnect (docs/META_SETUP.md)")
    if not state.get("ok"):
        return _row(key, label, BAD, f"{label} check failed (Meta error {state.get('code') or '?'})",
                    "Try again later; if it stays red, run deploy/gcp/meta_connect.ps1")
    return _row(key, label, OK, "Connected")


def seo_rows(*, indexnow_on: bool, gsc_on: bool, indexnow: Optional[dict], coverage: Optional[dict],
             pages: Optional[dict], articles_on: bool = False, articles: Optional[dict] = None) -> List[Dict]:
    """Search engines (IndexNow) and Google's index (Search Console coverage), from the seo loop's marks (docs/plan/seo.md)."""
    rows = []
    n = indexnow or {}
    if not indexnow_on:
        rows.append(_row("indexnow", "Bing and IndexNow", WARN, "Off: Bing learns about new pages only when it next crawls",
                         "Set INDEXNOW_KEY in the server settings (docs/plan/seo.md)"))
    elif n.get("failed_at") and (not n.get("at") or n["failed_at"] > n["at"]):
        rows.append(_row("indexnow", "Bing and IndexNow", BAD, f"IndexNow refused our last send (status {n.get('status')})",
                         "Check that /indexnow-key.txt shows the key; tried again every 30 minutes"))
    elif n.get("at"):
        rows.append({**_row("indexnow", "Bing and IndexNow", OK, f"Sending new and changed pages (last round: {n.get('sent', 0)})"),
                     "last_run_at": _iso(n["at"])})
    else:
        rows.append(_row("indexnow", "Bing and IndexNow", OK, "On, has not run yet"))
    c = coverage or {}
    if not gsc_on:
        rows.append(_row("google_index", "Google index", WARN, "Search Console is not connected",
                         "Add the read-only service account key as GSC_SA_KEY_B64 (docs/plan/seo.md)"))
    elif not c.get("inspected"):
        rows.append(_row("google_index", "Google index", OK, "On, first check runs within a day"))
    else:
        share = c.get("indexed", 0) / c["inspected"]
        near = len((pages or {}).get("near_page_one") or [])
        text = f"{c.get('indexed', 0)} of {c['inspected']} checked sitemap pages are in Google" + (f"; {near} pages just off page one" if near else "")
        missing = c.get("missing_by_state") or {}
        top = max(missing.items(), key=lambda kv: kv[1]) if missing else None
        fix = f'Most common reason: "{top[0]}" ({top[1]} pages)' if top else ""
        rows.append({**_row("google_index", "Google index", OK if share >= 0.7 else WARN, text, fix), "last_run_at": _iso(c.get("at"))})
    a = articles or {}
    if not articles_on:
        rows.append(_row("neighbourhoods", "Neighbourhood articles", WARN, "Off: the bot is not finding or writing neighbourhood pages",
                         "Set COMMUNITY_ARTICLES_ENABLED=true in the server settings (docs/plan/seo.md)"))
    elif not a.get("found"):
        rows.append(_row("neighbourhoods", "Neighbourhood articles", OK, "On, finding neighbourhoods on its first run"))
    else:
        text = f"{a.get('published', 0)} published of {a['found']} neighbourhoods found"
        fix = f"Last one held back: {a['last_note']}" if a.get("last_note") else ""
        rows.append(_row("neighbourhoods", "Neighbourhood articles", OK, text, fix))
    return rows


PICTURES_FRESH_DAYS = 400   # a dry season (Feb-Apr) plus slack: a year not refreshed within this is overdue


def pictures_row(on: bool, summary: Optional[Dict]) -> Dict:
    """"Pictures from above" (areastats.pictures, docs/plan/area-pictures.md step 3): on/off, any area with nothing yet,
    and the most overdue area's newest kept year in days (areastats.pictures.AreaPictures.health_summary)."""
    label = "Pictures from above"
    if not on:
        return _row("area_pictures", label, WARN, "Off: area pages show no satellite then-and-now pair",
                    "Set AREA_FROM_ABOVE=true and the Copernicus client id and secret in the server settings")
    s = summary or {}
    if s.get("missing"):
        shown = ", ".join(s["missing"][:3])
        return _row("area_pictures", label, WARN, f"{len(s['missing'])} of {s.get('areas', 8)} areas have no picture yet ({shown})")
    worst = s.get("worst_days")
    if worst is None:
        return _row("area_pictures", label, OK, "On, no picture captured yet")
    if worst > PICTURES_FRESH_DAYS:
        return _row("area_pictures", label, WARN, f"{s.get('worst_area')}'s newest year is {worst} days old",
                    "Read pipeline=area_pictures in the newsroom worker's log")
    return _row("area_pictures", label, OK, f"Newest year within {worst} days for every area")


FROM_ABOVE_STUCK_DAYS = 2   # stopped this long (Gemini not answering, every Copernicus account spent): red, and the watch tells


HELD_HOURS = 48     # a tracker line waiting for the owner longer than this is told
QUIET_DAYS = 21     # a tracker with reference facts and no new report this long: its searches likely stopped answering


def trackers_row(held: List[str], quiet: List[str], stale: List[str], passed: Sequence[str] = ()) -> Dict:
    """Trackers that stopped moving (2026-12-04: Line 3's lines waited a month for the owner, Purandar had no report for 16 days):
    `held` lines waiting for the owner over HELD_HOURS, `quiet` trackers with reference facts and no report in QUIET_DAYS,
    `stale` reference facts (core/pune_infra) not checked in 90 days, `passed` trackers whose status waits for a day that has gone by
    (trackers.date_passed: MHADA's draw "set for December 1" was still on the home page on 23 December 2026)."""
    label = "Trackers"
    parts = [f"{what}: {', '.join(names)}" for what, names in (
        ("waiting for you", held), ("date passed, not confirmed", passed),
        (f"no new report in {QUIET_DAYS} days", quiet), ("facts to check again", stale)) if names]
    if not parts:
        return _row("trackers", label, OK, "Every tracker is moving")
    fix = "; ".join(x for x in ([("Studio > News > Trackers: put the waiting line live or dismiss it") if held else ""]
                                + [("Studio > News > Trackers: write what happened on the day, or that it slipped") if passed else ""]
                                + [("check the tracker's searches in the newsroom log (google_news: searches failed)") if quiet else ""]
                                + [("re-read the sources and edit backend/app/core/data/infra/<tracker>.json, then its checked_on") if stale else ""]) if x)
    return _row("trackers", label, WARN, "; ".join(parts), fix)


def from_above_row(on: bool, mark: Optional[Dict], now: datetime) -> Dict:
    """"Site from above" (areastats.fromabove): pages showing, what the last daily pass did, and why it stopped when it did.
    The pass stops rather than publish without Gemini's lines (owner 2026-11-20), so a stop must be seen."""
    label = "Site from above"
    if not on:
        return _row("from_above", label, WARN, "Off: no Copernicus account, so project pages show no satellite timeline",
                    "Set COPERNICUS_CLIENT_ID and COPERNICUS_CLIENT_SECRET (deploy/gcp/keys.ps1)")
    m = mark or {}
    done, showing = m.get("done") or {}, m.get("showing") or 0
    stopped = m.get("stopped") or {}
    if stopped:
        since = stopped.get("since")
        since = since if not isinstance(since, datetime) or since.tzinfo else since.replace(tzinfo=timezone.utc)
        days = (now - since).total_seconds() / 86400 if isinstance(since, datetime) else 0
        what = {"gemini": "Gemini is not answering", "budget": "no Gemini budget left for it",
                "unusable": "Gemini answers, but not with what was asked", "copernicus": "Copernicus refused every account",
                "aws": "AWS open data did not answer"}.get(stopped.get("reason"), "stopped")
        fix = {"gemini": "Check the Gemini key and the day's Gemini budget (ENRICH_GEMINI_INR_PER_DAY); https://ai.studio/spend",
               "budget": "Raise ENRICH_GEMINI_INR_PER_DAY, or wait: other project work spends the day's rupees first",
               "unusable": "Tell Claude: the prompt or the model's answer changed (areastats/fromabove.py); the log names the pages",
               "aws": "Tried again by itself the next day; if it lasts, set SENTINEL_SOURCE=copernicus to use the accounts"}.get(
            stopped.get("reason"),
            "The month's free quota is spent on every account: it comes back on the 1st, or add an account (keys.ps1)")
        return _row("from_above", label, BAD if days >= FROM_ABOVE_STUCK_DAYS else WARN,
                    f"Stopped {round(days, 1)} days: {what} ({stopped.get('text', '')[:120]}). {showing} pages showing, "
                    f"{done.get('due', 0)} waiting", fix)
    at = m.get("at")
    if not isinstance(at, datetime):
        return _row("from_above", label, OK, "On, not run yet: the first pass comes with the next enrichment round")
    return _row("from_above", label, OK, f"{showing} pages showing; last pass did {done.get('done', 0)}, "
                                         f"{done.get('due', 0)} were waiting, "
                                         + (f"{done['unread']} got no words from Gemini, " if done.get("unread") else "")
                                         + f"{done.get('requests', 0)} "
                                         + ("months read from AWS" if done.get("source") == "aws" else "Copernicus requests"))


FRESH_WARN, FRESH_BAD = 0.7, 0.4   # share of our areas' live project pages re-read in the window (to tune on real readings)


def _ago(seconds: float) -> str:
    h = seconds / 3600
    return f"{round(h)} hours" if h < 48 else f"{round(h / 24)} days"


def loop_row(key: str, label: str, beat: Optional[dict], interval_s: Optional[float], now: datetime, off_fix: str,
             what: str) -> Optional[Dict]:
    """A background loop the pages depend on (docs/plan/seo-system.md 8a, step 1), from its heartbeat: a loop that stopped
    fails quietly (pages keep old dates), so it shows here, not only in `python -m app.worker --check` on the VM. None when the
    loop has nothing to do (`interval_s` None and no off_fix)."""
    if interval_s is None:
        return _row(key, label, WARN, f"Off: {what}", off_fix) if off_fix else None
    age = heartbeats.age_s(beat, now)
    log_fix = "Restart the newsroom worker, then read its log: docker logs gcp-newsroom-1 | grep pipeline=" + key
    if heartbeats.stale(beat, interval_s, now):
        text = f"Stopped: no round for {_ago(age)}" if age is not None else "Has not run since the worker started"
        return {**_row(key, label, BAD, f"{text}; {what}", log_fix), "last_run_at": _iso((beat or {}).get("last_ok_at"))}
    err_at, ok_at = heartbeats._aware((beat or {}).get("last_error_at")), heartbeats._aware((beat or {}).get("last_ok_at"))
    if err_at and (not ok_at or err_at > ok_at):
        return {**_row(key, label, WARN, f"Last round had a problem: {str(beat.get('last_error') or '')[:140]}", log_fix),
                "last_run_at": _iso(ok_at)}
    return {**_row(key, label, OK, "Running"), "last_run_at": _iso(ok_at)}


LOOP_GRACE_S = 30 * 60   # a loop is late only past twice its interval AND this: a reading round runs up to 15 minutes, a deploy
                         # restarts every container, and an alarm that cries wolf is one nobody reads


def loops_row(beats: Dict[str, dict], intervals: Dict[str, Optional[float]], now: datetime) -> Dict:
    """Every background loop the worker runs (`app.worker.expected_intervals`, passed in: no module imports the worker): BAD when
    one has stopped or has failed every round for an hour. A stopped loop fails quietly, so this is the row that says so."""
    stopped, failing = [], []
    for name, interval in sorted(intervals.items()):
        if interval is None:
            continue
        beat, age = beats.get(name), heartbeats.age_s(beats.get(name), now)
        if age is None or age > max(2 * interval, LOOP_GRACE_S):
            stopped.append(f"{name} ({_ago(age)})" if age is not None else f"{name} (never ran)")
            continue
        err_at, ok_at = heartbeats._aware((beat or {}).get("last_error_at")), heartbeats._aware((beat or {}).get("last_ok_at"))
        if err_at and (not ok_at or (err_at > ok_at and (now - ok_at).total_seconds() > LOOP_GRACE_S * 2)):
            failing.append(f"{name}: {str(beat.get('last_error') or '')[:60]}")
    on = sum(1 for v in intervals.values() if v is not None)
    if stopped or failing:
        text = "; ".join(filter(None, [("Stopped: " + ", ".join(stopped)) if stopped else "",
                                       ("Failing: " + "; ".join(failing)) if failing else ""]))
        return _row("loops", "Background loops", BAD, text,
                    "On the VM: sudo docker ps (is the container up?), then sudo docker logs <container> --since 2h")
    return _row("loops", "Background loops", OK, f"All {on} running")


READ_NO_ANSWER_WARN, READ_NO_ANSWER_BAD = 0.2, 0.5   # share of reads with sites found where the model gave no answer
READ_MIN = 10                                        # reads in a day before a share means anything


def reading_row(on: bool, r: Optional[Dict]) -> Optional[Dict]:
    """Project reading, from areastats.owner.reading: the loop can run every round and still read nothing useful (no model
    room, a model that answers nothing). 2026-11-08 to 11-10, 251 reads in a row came out empty and nobody knew."""
    if not on or r is None:
        return None
    label, fix = "Project reading", "Read pipeline=enrich in the newsroom worker's log; the AI keys: deploy/gcp/ai_connect.ps1"
    reads, sites, none = r.get("reads", 0), r.get("with_sites", 0), r.get("no_answer", 0)
    went_in, left = r.get("into_search", 0), r.get("wider_left")
    tail = f"; {went_in} pages went into search" + (f"; {left} more can be read today outside our areas" if left is not None else "")
    if r.get("paid_refusing"):
        return _row("reading", label, BAD,
                    f"Gemini ({', '.join(r['paid_refusing'])}) refuses every call: once the free AI's {r.get('free_calls', 0)} calls "
                    f"are used, projects wait until tomorrow{tail}",
                    "Google may have hit its spending cap: https://ai.studio/spend; else check GEMINI_API_KEY")
    if reads == 0:
        return _row("reading", label, BAD, "No project read in 24 hours", fix)
    share = none / sites if sites >= READ_MIN else 0
    if share >= READ_NO_ANSWER_WARN:
        status = BAD if share >= READ_NO_ANSWER_BAD else WARN
        return _row("reading", label, status, f"The AI gave no answer on {none} of {sites} reads in 24 hours (retried tomorrow){tail}", fix)
    return _row("reading", label, OK, f"{reads} read in 24 hours{tail}")


DESK_QUIET_DAYS = 3                   # waiting this long with nothing read: nobody is at the desk
DESK_REFUSED_WARN, DESK_REFUSED_MIN = 0.20, 5   # refusals past a fifth of the last 3 days' pages, once there are 5 to judge by


def desk_row(d: Optional[Dict]) -> Optional[Dict]:
    """The MahaRERA reading desk (areastats.reads): a person types each captcha, so the row says when nobody has, and when too many
    pages are refused (the wrong page open, or the land section not loaded). None with the desk off."""
    if not d or not d.get("on"):
        return None
    label, fix = "MahaRERA desk", "Open Studio's MahaRERA desk and read the day's list; a refusal's reason is on its row"
    done = d.get("saved_3d", 0) + d.get("refused_3d", 0)
    tail = f"{d.get('saved_today', 0)} read today of {d.get('budget', 0)}; {d.get('waiting', 0)} waiting"
    if d.get("stopped"):
        tail += f"; {d['stopped']} stopped after repeated refusals"
    if d.get("saved_3d", 0) == 0 and d.get("oldest_waiting_days", 0) >= DESK_QUIET_DAYS:
        return _row("maharera_desk", label, WARN, f"Nothing read for {DESK_QUIET_DAYS} days while the list waits ({tail})", fix)
    if done >= DESK_REFUSED_MIN and d.get("refused_3d", 0) / done > DESK_REFUSED_WARN:
        return _row("maharera_desk", label, WARN,
                    f"{d['refused_3d']} of {done} pages refused in 3 days: the wrong page, or the land section had not loaded ({tail})", fix)
    return _row("maharera_desk", label, OK, tail)


SEARCH_LOW = 500                      # searches left: about a batch of 150 projects


def search_row(on: bool, left: Optional[int]) -> Dict:
    """Serper credits. When they run out nothing fails loudly: projects just look as if no site mentions them."""
    if not on:
        return _row("google_search", "Google search (Serper)", WARN, "No key: builder sites, prices and rank checks stop", "Add SERPER_API_KEY with deploy/gcp/keys.ps1")
    if left is None:
        return _row("google_search", "Google search (Serper)", WARN, "Could not read the credits left")
    if left <= 0:
        return _row("google_search", "Google search (Serper)", BAD, f"Out of credits ({left}): no project can find its sites", "Top up at serper.dev")
    if left < SEARCH_LOW:
        return _row("google_search", "Google search (Serper)", WARN, f"{left} searches left", "Top up at serper.dev")
    return _row("google_search", "Google search (Serper)", OK, f"{left} searches left")


YOUTUBE_SIGN_IN_FIX = ("Run backend/scripts/youtube_token.py on a PC, signed in to the channel's Google account, and put the new "
                       "YOUTUBE_REFRESH_TOKEN in the VM's deploy/gcp/.env; the OAuth app must be 'In production' (Google Auth "
                       "Platform > Audience), or Google cancels the sign-in after 7 days")


def youtube_row(on: bool, ready: bool, privacy: str, s: Optional[Dict]) -> Dict:
    """Reels and news videos on our YouTube channel, the last 7 days. Red when uploads fail and none goes out, so the watch tells
    the owner the same day: from 22 Nov to 22 Dec 2026 all 149 failed on a cancelled sign-in with no row to show it."""
    label = "YouTube"
    if not on:
        return _row("youtube", label, WARN, "Off: reels and news videos do not go to YouTube", "Set YOUTUBE_UPLOAD=on")
    if not ready:
        return _row("youtube", label, BAD, "On, but a YouTube key is missing", YOUTUBE_SIGN_IN_FIX)
    if s is None:
        return _row("youtube", label, WARN, "Could not read the uploads")
    sent, failed, err = s.get("sent", 0), s.get("failed", 0), str(s.get("last_error") or "")[:140]
    fix = YOUTUBE_SIGN_IN_FIX if "invalid_grant" in err or "token" in err else "See the media and newsroom worker logs"
    if failed and not sent:
        return _row("youtube", label, BAD, f"{failed} uploads failed in 7 days and none went out: {err}", fix)
    if failed:
        return _row("youtube", label, WARN, f"{sent} uploaded, {failed} failed in 7 days: {err}", fix)
    if privacy != "public":
        return _row("youtube", label, WARN, f"Uploads go out {privacy}: nobody can find them", "Set YOUTUBE_PRIVACY=public")
    return {**_row("youtube", label, OK, f"{sent} uploaded in 7 days"), "last_run_at": _iso(s.get("last_sent_at"))}


DISK_WARN_PCT = 80   # the server's disk: told on the owner's phones from here (ALARM_WARN), with room left to act
DISK_BAD_PCT = 90


def disk_row(used: Optional[int], total: Optional[int]) -> Dict:
    """The server's disk, as every container sees it (Docker's layers sit on the VM's root disk). The site's kept pages filled it
    to 92% in the 12 hours after the 2026-12-04 deploy; the VM's own health check said so only into a log nobody reads."""
    if not used or not total:
        return _row("disk", "Server disk", WARN, "Could not read the disk")
    pct = round(100 * used / total)
    text = f"{pct}% full ({(total - used) / 2**30:.1f} GB free of {total / 2**30:.0f} GB)"
    fix = ("On the VM: sudo docker ps -s (a container's own size), sudo docker system df; "
           "the site's kept pages are capped by FRONTEND_PAGE_CACHE_MB")
    if pct >= DISK_BAD_PCT:
        return _row("disk", "Server disk", BAD, text, fix)
    if pct >= DISK_WARN_PCT:
        return _row("disk", "Server disk", WARN, text, fix)
    return _row("disk", "Server disk", OK, text)


def press_row(enabled: bool, made_this_month: bool, beat: Optional[dict], interval_s: Optional[float], now: datetime,
              month: str) -> Dict:
    """Admin -> Health: whether this month's press story and pitch drafts were made (docs/plan/visibility-base.md
    "one data report a month, pitched to press"). The owner still sends every pitch by hand."""
    if not enabled:
        return _row("press", "Press drafts", WARN, "Off: PRESS_AGENT is not set", "Set PRESS_AGENT=true to turn it on")
    if made_this_month:
        return _row("press", "Press drafts", OK, f"This month's drafts are made ({month})")
    if interval_s is not None and heartbeats.stale(beat, interval_s, now):
        return _row("press", "Press drafts", BAD, "Stopped: the press loop has not run",
                    "Restart the newsroom worker, then read its log: docker logs gcp-newsroom-1 | grep pipeline=press")
    return _row("press", "Press drafts", WARN, f"Not made yet this month ({month}); it runs in the month's first week")


def freshness_row(mark: Optional[dict], window_days: int) -> Dict:
    """How many of our areas' live project pages were re-read lately (seo.freshness): the dated answers that get us cited."""
    m = mark or {}
    label = "Project pages up to date"
    if not m.get("pages"):
        return _row("freshness", label, OK, "First count runs within a day")
    share = m.get("fresh", 0) / m["pages"]
    status = OK if share >= FRESH_WARN else WARN if share >= FRESH_BAD else BAD
    text = f"{m.get('fresh', 0)} of {m['pages']} live project pages in our areas updated in the last {window_days} days ({round(share * 100)}%)"
    old = ", ".join(f"/projects/{o['slug']}" + (f" ({str(o['updated'])[:10]})" if o.get("updated") else " (never)")
                    for o in (m.get("oldest") or [])[:3])
    fix = "" if status == OK else ("Read pipeline=enrich in the newsroom worker's log (MahaRERA down, the model refusing, keys)"
                                   + (f"; oldest: {old}" if old else ""))
    return {**_row("freshness", label, status, text, fix), "last_run_at": _iso(m.get("at"))}


def page_check_row(mark: Optional[dict], now: datetime) -> Dict:
    """The daily page check (seo.review): it fails quietly when it stops, or when the model has no room and only the rules read."""
    m, label = mark or {}, "Page check against sources"
    at = m.get("at")
    if not at:
        return _row("page_check", label, OK, "First check runs within a day")
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    text = f"{m.get('read', 0)} pages read, {m.get('flagged', 0)} with something to look at, {m.get('model', 0)} read by the model"
    if now - at > timedelta(days=3):
        return {**_row("page_check", label, WARN, text, "No check in 3 days: read pipeline=seo step=review in the newsroom worker's log"),
                "last_run_at": _iso(at)}
    fix = "" if m.get("model") else "The model read none of them: the enrichment's budget is spent or its providers are resting"
    return {**_row("page_check", label, OK if m.get("model") else WARN, text, fix), "last_run_at": _iso(at)}


def build_health(*, social, wa, engage, calendar, newsroom, meta: Dict[str, Optional[dict]], cal_run: dict, news_run: dict,
                 controls: dict, ai: dict, dm=None) -> List[Dict]:
    rows = [
        meta_row("facebook", "Facebook", social.configured("facebook_page"), meta.get("facebook")),
        meta_row("instagram", "Instagram", social.configured("instagram"), meta.get("instagram")),
    ]
    if not wa.enabled:
        rows.append(_row("whatsapp", "WhatsApp", WARN, "WhatsApp replies are off", "Run deploy/gcp/whatsapp_connect.ps1 when ready"))
    elif wa.dry_run:
        rows.append(_row("whatsapp", "WhatsApp", WARN, "On, in practice mode: replies are worked out but not sent",
                         "Set WHATSAPP_DRY_RUN=false on the server to send replies"))
    elif not wa.can_send:
        rows.append(_row("whatsapp", "WhatsApp", BAD, "On, but no access token", "Run deploy/gcp/whatsapp_connect.ps1"))
    else:
        rows.append(_row("whatsapp", "WhatsApp", OK, "On and sending replies"))
    if dm is not None:
        if not dm.enabled:
            rows.append(_row("messenger", "Messenger and Instagram DMs", WARN, "DM replies are off",
                             "Subscribe the Page and Instagram to the /messenger/webhook, then set MESSENGER_ENABLED=true"))
        elif dm.dry_run:
            rows.append(_row("messenger", "Messenger and Instagram DMs", WARN, "On, in practice mode: replies are worked out but not sent",
                             "Set MESSENGER_DRY_RUN=false on the server to send replies"))
        elif not dm.can_send:
            rows.append(_row("messenger", "Messenger and Instagram DMs", BAD, "On, but no Page token", "Set META_PAGE_ACCESS_TOKEN"))
        else:
            rows.append(_row("messenger", "Messenger and Instagram DMs", OK, "On and sending replies"))

    if not ai.get("configured", True):
        rows.append(_row("ai", "AI", BAD, "No AI provider is set up", "Run deploy/gcp/ai_connect.ps1 to add an AI key"))
    elif ai.get("ok"):
        rows.append(_row("ai", "AI", OK, "Answering"))
    else:
        rows.append(_row("ai", "AI", BAD, "Not answering right now", "Check the key and the daily limit (deploy/gcp/ai_connect.ps1); checked again in 10 minutes"))

    def runner(key, label, enabled, paused, run, off_fix, extra=""):
        last = run.get("last_run_at")
        if paused:
            return _row(key, label, WARN, "Paused by you", "Use the switch under Controls to resume")
        if not enabled:
            return _row(key, label, WARN, "Switched off on the server", off_fix)
        if run.get("last_error"):
            return _row(key, label, BAD, f"Last run had a problem: {str(run['last_error'])[:140]}", "Open the screen to see which item failed")
        return _row(key, label, OK, ("Running" + extra) if last else "On, has not run yet")

    dry = " (practice mode: nothing is sent)" if social.dry_run else ""
    rows.append(runner("posting", "Posting", calendar.enabled, controls.get("posting_paused"), cal_run,
                       "Set CALENDAR_ENABLED=true on the server", dry))
    engage_run = {"last_run_at": max([s.get("checked_at") for s in meta.values() if s and s.get("checked_at")], default=None)}
    rows.append(runner("comments", "Comments", engage.enabled and bool(engage.page_id), controls.get("comments_paused"), engage_run,
                       "Set ENGAGE_ENABLED=true on the server", " (practice mode: replies not posted)" if engage.dry_run else ""))
    rows.append(runner("news", "News", newsroom.enabled, controls.get("news_paused"), news_run, "Set NEWSROOM_ENABLED=true on the server"))
    for r, run in zip(rows[-3:], (cal_run, engage_run, news_run)):
        r["last_run_at"] = _iso(run.get("last_run_at"))
    return rows


# ---- the checks added by the lead response spec (6 Dec 2026): each would have caught a recent failure on day one -------------------
SWAP_WARN_BYTES = 2**30


def impressions_row(days: List[Dict]) -> Optional[Dict]:
    """Google impressions, whole site, per day (Search Console, 2 days behind): warn under 50% of the 7 days before, bad under 20%
    two days running. None when Search Console is not connected or has under 9 days."""
    if len(days) < 9:
        return None

    def ratio(i: int) -> Optional[float]:
        before = [d["impressions"] for d in days[i - 7:i]]
        avg = sum(before) / 7
        return days[i]["impressions"] / avg if avg >= 20 else None   # a site this small says nothing by percentages
    last, prev = ratio(len(days) - 1), ratio(len(days) - 2)
    d = days[-1]
    if last is None:
        return _row("google_impressions", "Google impressions", OK, f"{d['impressions']} on {d['date']} (too few to compare)")
    text = f"{d['impressions']} on {d['date']}, {round(100 * last)}% of the 7 days before"
    fix = ("Check Search Console > Pages and the robots.txt row; compare with the deploys of the days before (docs/plan/seo-system.md)")
    if last < 0.2 and prev is not None and prev < 0.2:
        return _row("google_impressions", "Google impressions", BAD, text + ", two days running", fix)
    if last < 0.5:
        return _row("google_impressions", "Google impressions", WARN, text, fix)
    return _row("google_impressions", "Google impressions", OK, text)


def robots_blocks_site(text: str) -> bool:
    """Whether robots.txt keeps Googlebot off the whole site: 'Disallow: /' in the Googlebot group, or in * when there is none."""
    groups: Dict[str, List[str]] = {}
    agents: List[str] = []
    rules_seen = False
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (x.strip() for x in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if rules_seen:
                agents, rules_seen = [], False
            agents.append(value.lower())
            for a in agents:
                groups.setdefault(a, [])
        elif field in ("disallow", "allow"):
            rules_seen = True
            for a in agents:
                groups.setdefault(a, []).append(f"{field}:{value}")
    rules = groups.get("googlebot", groups.get("*", []))
    return "disallow:/" in rules and "allow:/" not in rules


def robots_row(status: Optional[int], text: str, watchdog: Optional[Dict] = None) -> Dict:
    """robots.txt loads and lets Googlebot in (fetched by the watch; the outside watchdog's last answer shown with it)."""
    outside = ""
    if watchdog and watchdog.get("at"):
        outside = f"; outside check {'OK' if watchdog.get('ok') else 'FAILED'} {watchdog.get('ago') or ''}".rstrip()
    fix = "Open https://avasetu.in/robots.txt; frontend/app/robots.ts writes it (docs/plan/seo-system.md)"
    if status != 200:
        return _row("robots", "robots.txt", BAD, f"Did not load ({status or 'no answer'}){outside}", fix)
    if robots_blocks_site(text):
        return _row("robots", "robots.txt", BAD, f"Blocks the whole site for Googlebot{outside}", fix)
    return _row("robots", "robots.txt", OK, f"Loads and lets Google in{outside}")


def memory_row(swap_used: Optional[int], oom_kills_day: int) -> Dict:
    """Server memory: warn with over 1 GB of swap in use, bad after an out-of-memory kill in the last 24 hours (15 a day on 4 Dec)."""
    fix = "Studio assistant server_load, or on the VM: free -h; sudo dmesg | grep -i oom (docs/operator/OPERATOR_GUIDE.md)"
    swap = f"swap {swap_used / 2**30:.1f} GB in use" if swap_used is not None else "swap not readable"
    if oom_kills_day:
        return _row("memory", "Server memory", BAD, f"{oom_kills_day} out-of-memory kill(s) in 24 hours; {swap}", fix)
    if swap_used is not None and swap_used > SWAP_WARN_BYTES:
        return _row("memory", "Server memory", WARN, swap, fix)
    return _row("memory", "Server memory", OK, swap)
