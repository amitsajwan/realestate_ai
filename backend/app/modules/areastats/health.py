"""The project pages' rows on Studio's Health: the enrichment loop, project reading, Serper's credits, Site from above, the area
pictures, the MahaRERA desk and Google's impressions."""
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.platform.components import BAD, OK, WARN, Component, Round, loop_row, row

from . import enrich, fromabove, landview, owner, reads, sheetchecks, websearch
from .pictures import AreaPictures
from .picturesloop import enabled as pictures_on

log = logging.getLogger(__name__)

COMPONENTS = (
    Component("enrich", "Project page refresh", "facts", needs=("ai",), loops=("project_enrich", "enrich_dispatch")),
    Component("reading", "Project reading", "facts", needs=("gemini", "google_search"), tells=True),
    Component("price_sheets", "Price sheets", "facts", loops=("price_sheets",)),
    Component("from_above", "Site from above", "facts", needs=("gemini",), tells=True),
    Component("area_pictures", "Pictures from above", "facts", needs=("gemini",), loops=("area_pictures",)),
    Component("maharera_desk", "MahaRERA desk", "facts"),
    Component("maharera_figures", "MahaRERA figures", "facts"),
    Component("google_search", "Google search (Serper)", "services", tells=True),
    Component("google_impressions", "Google impressions", "search", tells=True),
)

PICTURES_FRESH_DAYS = 400   # a dry season (Feb-Apr) plus slack: a year not refreshed within this is overdue


def pictures_row(on: bool, summary: Optional[Dict]) -> Dict:
    """"Pictures from above" (areastats.pictures, docs/plan/area-pictures.md step 3): on/off, any area with nothing yet,
    and the most overdue area's newest kept year in days (areastats.pictures.AreaPictures.health_summary)."""
    label = "Pictures from above"
    if not on:
        return row("area_pictures", label, WARN, "Off: area pages show no satellite then-and-now pair",
                    "Set AREA_FROM_ABOVE=true and the Copernicus client id and secret in the server settings")
    s = summary or {}
    if s.get("missing"):
        shown = ", ".join(s["missing"][:3])
        return row("area_pictures", label, WARN, f"{len(s['missing'])} of {s.get('areas', 8)} areas have no picture yet ({shown})")
    worst = s.get("worst_days")
    if worst is None:
        return row("area_pictures", label, OK, "On, no picture captured yet")
    if worst > PICTURES_FRESH_DAYS:
        return row("area_pictures", label, WARN, f"{s.get('worst_area')}'s newest year is {worst} days old",
                    "Read pipeline=area_pictures in the newsroom worker's log")
    return row("area_pictures", label, OK, f"Newest year within {worst} days for every area")


FROM_ABOVE_STUCK_DAYS = 2   # stopped this long (Gemini not answering, every Copernicus account spent): red, and the watch tells


def from_above_row(on: bool, mark: Optional[Dict], now: datetime) -> Dict:
    """"Site from above" (areastats.fromabove): pages showing, what the last daily pass did, and why it stopped when it did.
    The pass stops rather than publish without Gemini's lines (owner 2026-11-20), so a stop must be seen."""
    label = "Site from above"
    if not on:
        return row("from_above", label, WARN, "Off: no Copernicus account, so project pages show no satellite timeline",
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
        return row("from_above", label, BAD if days >= FROM_ABOVE_STUCK_DAYS else WARN,
                    f"Stopped {round(days, 1)} days: {what} ({stopped.get('text', '')[:120]}). {showing} pages showing, "
                    f"{done.get('due', 0)} waiting", fix)
    at = m.get("at")
    if not isinstance(at, datetime):
        return row("from_above", label, OK, "On, not run yet: the first pass comes with the next enrichment round")
    return row("from_above", label, OK, f"{showing} pages showing; last pass did {done.get('done', 0)}, "
                                         f"{done.get('due', 0)} were waiting, "
                                         + (f"{done['unread']} got no words from Gemini, " if done.get("unread") else "")
                                         + f"{done.get('requests', 0)} "
                                         + ("months read from AWS" if done.get("source") == "aws" else "Copernicus requests"))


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
        return row("reading", label, BAD,
                    f"Gemini ({', '.join(r['paid_refusing'])}) refuses every call: once the free AI's {r.get('free_calls', 0)} calls "
                    f"are used, projects wait until tomorrow{tail}",
                    "Google may have hit its spending cap: https://ai.studio/spend; else check GEMINI_API_KEY")
    if reads == 0:
        return row("reading", label, BAD, "No project read in 24 hours", fix)
    broke = r.get("broke", 0)
    share = broke / reads if reads >= READ_MIN else 0
    if share >= READ_NO_ANSWER_WARN:
        status = BAD if share >= READ_NO_ANSWER_BAD else WARN
        return row("reading", label, status, f"Website reading broke on {broke} of {reads} projects in 24 hours (retried tomorrow){tail}", fix)
    share = none / sites if sites >= READ_MIN else 0
    if share >= READ_NO_ANSWER_WARN:
        status = BAD if share >= READ_NO_ANSWER_BAD else WARN
        return row("reading", label, status, f"The AI gave no answer on {none} of {sites} reads in 24 hours (retried tomorrow){tail}", fix)
    return row("reading", label, OK, f"{reads} read in 24 hours{tail}")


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
        return row("maharera_desk", label, WARN, f"Nothing read for {DESK_QUIET_DAYS} days while the list waits ({tail})", fix)
    if done >= DESK_REFUSED_MIN and d.get("refused_3d", 0) / done > DESK_REFUSED_WARN:
        return row("maharera_desk", label, WARN,
                    f"{d['refused_3d']} of {done} pages refused in 3 days: the wrong page, or the land section had not loaded ({tail})", fix)
    return row("maharera_desk", label, OK, tail)


HELD_SHOWN = 8


def figures_row(sheets: Dict[str, dict]) -> Optional[Dict]:
    """The registrations with a figure held back from their page as impossible (sheetchecks.impossible). It never turns amber:
    the filing is MahaRERA's to correct, and nothing here is broken. None before any sheet."""
    if not sheets:
        return None
    held = {r: why for r, why in ((r, sheetchecks.impossible(s)) for r, s in sorted(sheets.items())) if why}
    if not held:
        return row("maharera_figures", "MahaRERA figures", OK, f"No impossible figure in {len(sheets)} sheets")
    shown = "; ".join(f"{r} ({' and '.join(k.replace('_', ' ') for k in why)})" for r, why in list(held.items())[:HELD_SHOWN])
    more = f"; and {len(held) - HELD_SHOWN} more" if len(held) > HELD_SHOWN else ""
    return row("maharera_figures", "MahaRERA figures", OK,
               f"Figures held back from the pages of {len(held)} registration{'s' if len(held) > 1 else ''}: {shown}{more}")


SEARCH_LOW = 500                      # searches left: about a batch of 150 projects


def search_row(on: bool, left: Optional[int]) -> Dict:
    """Serper credits. When they run out nothing fails loudly: projects just look as if no site mentions them."""
    if not on:
        return row("google_search", "Google search (Serper)", WARN, "No key: builder sites, prices and rank checks stop", "Add SERPER_API_KEY with deploy/gcp/keys.ps1")
    if left is None:
        return row("google_search", "Google search (Serper)", WARN, "Could not read the credits left")
    if left <= 0:
        return row("google_search", "Google search (Serper)", BAD, f"Out of credits ({left}): no project can find its sites", "Top up at serper.dev")
    if left < SEARCH_LOW:
        return row("google_search", "Google search (Serper)", WARN, f"{left} searches left", "Top up at serper.dev")
    return row("google_search", "Google search (Serper)", OK, f"{left} searches left")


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
        return row("google_impressions", "Google impressions", OK, f"{d['impressions']} on {d['date']} (too few to compare)")
    text = f"{d['impressions']} on {d['date']}, {round(100 * last)}% of the 7 days before"
    fix = ("Check Search Console > Pages and the robots.txt row; compare with the deploys of the days before (docs/plan/seo-system.md)")
    if last < 0.2 and prev is not None and prev < 0.2:
        return row("google_impressions", "Google impressions", BAD, text + ", two days running", fix)
    if last < 0.5:
        return row("google_impressions", "Google impressions", WARN, text, fix)
    return row("google_impressions", "Google impressions", OK, text)


async def rows(r: Round) -> List[Dict]:
    on = enrich.load().enabled
    out = [loop_row("enrich", "Project page refresh", r.beats.get("project_enrich"), float(enrich.POLL_SECONDS) if on else None, r.now,
                    "Set PROJECT_ENRICH_ENABLED=true in the server settings",
                    "project pages are not re-read, so their dates and facts go old"),
           pictures_row(pictures_on(), await AreaPictures(r.db).health_summary()),
           search_row(websearch.provider() is not None, await websearch.credits()),
           reading_row(on, await owner.reading(r.db, r.now)),
           from_above_row(fromabove.enabled(), await r.db.get_collection("newsroom_status").find_one({"_id": fromabove.MARK}), r.now),
           desk_row(await reads.summary(r.db, r.now)),
           figures_row(await landview.all_sheets(r.db))]
    return [x for x in out if x]
