"""Our own page for every project in the MahaRERA register (docs/plan/project-pages.md): /projects/<slug>.

Each register record gets a `page_slug` once ("rohan-abhilasha-4-wagholi") and keeps it. The page shows the record's facts with
their source and read date, and a paragraph written by code from those facts only. A page is `indexable` (sitemap, no noindex)
when it has a filed completion date and a promoter or pincode; bookings are optional and finished projects stay in.

Other modules get a project's page with `page_for(db, regno)`; a project the register does not have yet is added through the watch
list first (areastats.watch), and then has its page at once.
"""
import difflib
import hashlib
import json
import logging
import re
import time
from functools import lru_cache
from dataclasses import dataclass
from statistics import median
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.core import brand, paths, pune_places
from app.core.seo_hold import on_hold
from app.core.config import settings
from app.core.areas import BY_KEY
from app.modules.listings import homes as listing_homes, projectlive
from app.modules.newsroom.store import Store
from app.modules.projectphotos.service import hidden_urls

from app.core import definitions
from app.platform.media import gone
from app.platform.text import share_pct
from . import alternatives, brands, cardphotos, clusters, esripast_view, fromabove_view, landview, pagefacts, plans3d, priceidea, readcheck, sitevisits, stars
from .service import _count, _day
from .text import ascii_text, builder_slug, listing_portal, promoter_key, readable_alt, words

log = logging.getLogger(__name__)

SAME_AREA = 6
SAME_AREA_FINISHED = 10   # a finished project's page has no form: the projects still being built are what it offers
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _place_word(doc: dict) -> str:
    """The place for a slug: "Ranjangaon", not "Khed taluka" (a taluka name is too broad for an address)."""
    name = doc.get("pune_place_name") or ""
    return "" if name.endswith(" taluka") else name


AGENT_WATCH = "agent_projects"   # areastats.watch source: projects agents list


def marketed(doc: dict) -> bool:
    """A project an agent lists. The watch list's `property_facts` source marks every project whose facts were ever gathered, the
    first read of a page outside our areas included (2026-11-08: 34 of 52 such reads were "watched" the same hour), so being
    watched says nothing about who wants the page; an agent's listing does."""
    return AGENT_WATCH in (doc.get("watched_by") or [])


def in_register(d: dict) -> bool:
    """A record that gets a project page: in one of our areas, on a watch list, or anywhere in Pune district."""
    return d.get("locality") in BY_KEY or bool(d.get("watched_by")) or bool(d.get("pune_place"))


def base_slug(doc: dict) -> str:
    """Name words (at most 8) plus the area, e.g. "rohan-abhilasha-4-wagholi"; the area word is not repeated."""
    picked = words(doc.get("name", ""))[:8] or ["project"]
    area = BY_KEY.get(doc.get("locality") or "")
    tail = words(area.name if area else (_place_word(doc) or "pune"))
    if " ".join(tail) not in " ".join(picked):
        picked += tail
    return "-".join(picked)[:80].strip("-")


def address_name(doc: dict) -> Optional[str]:
    """The stable name a page's address is made of (docs/plan/one-project-one-page.md): the owner's name for it, else the name
    sites printing its MahaRERA number sell it under, else the name its registrations share; with the builder's brand in front
    when buyers search it that way and the name lacks it. Never the search name, which the rank loop changes as it tunes titles.
    None when only the registered name is known, or when the name is only place and filler words ("Kharadi New Project", Lodha
    Camelot's registrations): then the address stays as first given."""
    name = next((" ".join(str(v).split()) for v in (doc.get("marketed_name_override"), doc.get("market_name"), doc.get("group_name"))
                 if v and str(v).strip()), None)
    if not name:
        return None
    # what a site adds to the selling name: "Majestique 27 Grand Residences Tower 1 in Balewadi", "Geras Planet of Joy Project"
    bare = re.sub(r"\s+in\s+\S+(?:\s+\S+){0,2}$", "", name, flags=re.I) if len(name.split()) > 3 else name
    last = ""
    while bare != last:
        last, bare = bare, re.sub(r"\s+(?:ph|phase|part|towers?|wing|building|bldg|block)\.?(?:\s+[a-z0-9]{1,3})?$", "",
                                  _REGISTRATION_TAIL.sub("", bare).strip(), flags=re.I)
    name = bare if len(re.findall(r"[a-z0-9]+", bare.lower())) >= 2 else name
    places = set(re.findall(r"[a-z]+", f"{doc.get('pune_place_name') or ''} {doc.get('pune_place') or ''} {doc.get('locality') or ''} "
                                       f"{(BY_KEY.get(doc.get('locality') or '') or None) and BY_KEY[doc['locality']].name or ''}".lower()))
    if not (doc.get("marketed_name_override") or "").strip():
        b = brands.of(doc)
        have = set(re.findall(r"[a-z0-9]+", name.lower()))
        if b and not b.search.search(" ".join(re.findall(r"[a-z0-9]+", name.lower()))) and not have & set(re.findall(r"[a-z0-9]+", brand_word(b).lower())):
            name = f"{brand_word(b)} {name}"
    own = set(re.findall(r"[a-z0-9]+", name.lower())) - places - _GENERIC
    # one word names nothing a buyer types ("Bramha", read off a site); the owner's own name is taken as it is
    if not own or (len(own) < 2 and not (doc.get("marketed_name_override") or "").strip()):
        return None
    return name


def address_slug(doc: dict) -> str:
    """The address a page should have: from its stable name (address_name) when it has one, else from its registered name."""
    name = address_name(doc)
    return base_slug({**doc, "name": name}) if name else base_slug(doc)


RENAME_MARK = "project_renames"
NAME_HOLD_DAYS = 7   # a name read from the web holds this long before the address follows it


def name_held(doc: dict, name: str, now: datetime) -> bool:
    """Whether the address may follow `name`: the owner's own name at once; a name read from the web once it has stood
    NAME_HOLD_DAYS. A page with no record yet (pages before the hold) is taken as having held its current name."""
    if (doc.get("marketed_name_override") or "").strip():
        return True
    seen = doc.get("address_name_seen")
    if seen is None:
        return True
    if seen.get("name") != name:
        return False
    since = seen.get("since")
    if since is None:
        return True
    since = since if since.tzinfo else since.replace(tzinfo=timezone.utc)   # Mongo hands back naive UTC
    return now - since >= timedelta(days=NAME_HOLD_DAYS)


async def rename_addresses(store: Store, now: datetime, limit: Optional[int] = None, docs: Optional[List[dict]] = None) -> dict:
    """Moves up to `limit` (settings.project_renames_per_day) project pages a day to the address their stable name gives
    (address_slug), the pages Google shows least first, so a mistake shows where it matters least and Google sees a trickle. The old
    address stays in `old_slugs` and answers 308; the sitemap, links and Search Console counts follow (searchconsole.page_paths).
    Only a project's own page (a group's primary or a page standing alone). A page moves again only when its address name has
    changed since the move (`address_name_used` is the name the move used), so a corrected name fixes an address that came from a wrong
    one; pages moved before that was recorded are taken as moved by their current name. Never onto an address another page has or
    had, or an agent catalog page's; a page's own old address is free to go back to (the owner reverting a name). A name read from
the web must hold NAME_HOLD_DAYS before the address follows it (`address_name_seen` = {name, since}), so a market name that
changes from day to day never moves a page back and forth; the owner's own name moves it at the next pass. Returns {renamed, left, day}."""
    cap = settings.project_renames_per_day if limit is None else limit
    day = now.date().isoformat()
    mark = await store.get_mark(RENAME_MARK)
    done = int(mark.get("done") or 0) if mark.get("day") == day else 0
    if cap <= done:
        return {"renamed": 0, "left": None, "day": day}
    docs = docs if docs is not None else await store.all_projects()
    holders: dict = {}   # address -> the pages that have or had it
    for d in docs:
        for s in [d.get("page_slug"), *(d.get("old_slugs") or [])]:
            if s:
                holders.setdefault(s, set()).add(d["_id"])
    for d in await store.db.get_collection(clusters.AGENTPROJECTS).find({}, {"slug": 1}).to_list(None):
        if d.get("slug"):
            holders.setdefault(d["slug"], set()).add("agent-catalog")

    def free_for(d: dict, slug: str) -> bool:
        return not (holders.get(slug, set()) - {d["_id"]})

    due = []
    for d in docs:
        if not d.get("page_slug") or d.get("cluster_primary") or not in_register(d):
            continue
        name = address_name(d)
        if name is None:   # no selling name: the address stays (a wrong area is the place check's to fix)
            continue
        seen = d.get("address_name_seen")
        if not name_held(d, name, now):
            if seen.get("name") != name:   # a new name: its hold starts now
                await store.projects.update_one({"_id": d["_id"]}, {"$set": {"address_name_seen": {"name": name, "since": now}}})
            continue
        if seen is None or (seen.get("name") != name and not seen.get("since")):
            # first look, or the owner's name over a recorded one: remembered as held, so the next web change starts a hold
            await store.projects.update_one({"_id": d["_id"]}, {"$set": {"address_name_seen": {"name": name, "since": None}}})
        if d.get("address_from"):
            if d.get("address_name_used") is None:   # moved before the name was recorded: its current name is the one it moved by
                await store.projects.update_one({"_id": d["_id"]}, {"$set": {"address_name_used": name}})
                continue
            if d["address_name_used"] == name:
                continue
        new = address_slug(d)
        was, now_words = set(d["page_slug"].split("-")), set(new.split("-"))
        b = brands.of(d)
        if was <= now_words and now_words - was <= set(re.findall(r"[a-z0-9]+", brand_word(b).lower()) if b else []):
            continue   # only the brand added: not worth a redirect
        if new != d["page_slug"] and free_for(d, new):
            due.append((int(d.get("gsc_impressions") or 0), d.get("regno") or d["_id"], d, new, name))
    due.sort(key=lambda x: (x[0], x[1]))
    renamed = 0
    for _, _, d, new, name in due[:cap - done]:
        if not free_for(d, new):   # two pages wanting one address today: the first takes it
            continue
        old = d["page_slug"]
        olds = [s for s in (d.get("old_slugs") or []) if s != new]
        if old not in olds:
            olds.append(old)
        await store.projects.update_one({"_id": d["_id"]}, {"$set": {"page_slug": new, "address_from": old, "address_at": now,
                                                                     "address_name_used": name, "old_slugs": olds,
                                                                     "address_name_seen": {"name": name, "since": None}}})
        holders.setdefault(new, set()).add(d["_id"])
        renamed += 1
        log.info("project address: %s now at /projects/%s (was %s)", d.get("name"), new, old)
    await store.set_mark(RENAME_MARK, day=day, done=done + renamed, at=now)
    return {"renamed": renamed, "left": max(len(due) - renamed, 0), "day": day}


async def assign_slug(store: Store, doc: dict) -> str:
    """The record's page slug, given once and stored; a clash gets the registration number's last 5 characters."""
    if doc.get("page_slug"):
        return doc["page_slug"]
    slug = base_slug(doc)
    other = await store.projects.find_one({"page_slug": slug})
    if other and other["_id"] != doc["_id"]:
        slug = f"{slug}-{ascii_text(doc['_id'])[-5:]}"
    await store.set_project(doc["_id"], page_slug=slug)
    return slug


async def assign_all(store: Store, docs: Optional[List[dict]] = None) -> int:
    """Give every record in our areas or on the watch list its page slug (cheap: only the ones without one). Returns how many.

    Also recomputes cluster_id and cluster_primary for all docs: which registrations belong to the same project
    (towers, phases) so the primary page can be identified.  The cluster fields are stored but no redirects are
    added here — that is a separate step once the coordinator has reviewed the cluster report.
    """
    all_docs = docs if docs is not None else await store.all_projects()
    n = 0
    for d in all_docs:
        if not d.get("page_slug") and in_register(d):
            await assign_slug(store, d)
            n += 1
    # Recompute cluster membership across all docs (needs all records together)
    from .clusters import assign_clusters
    await assign_clusters(store, all_docs)
    return n


def completion_passed(doc: dict, today: Optional[date] = None) -> bool:
    day = _day(doc.get("completion_now"))
    return bool(day) and day < (today or date.today()).isoformat()


OLD_AFTER_DAYS = definitions.OLD_AFTER_DAYS   # a project whose filed completion date passed longer ago than this is finished: page kept, not worked on


def is_old(doc: dict, today: Optional[date] = None) -> bool:
    """Finished: the filed completion date passed more than OLD_AFTER_DAYS ago. Its page stays (search, resale buyers) but it is left
    out of the /projects lists, the crawler's checks and the monthly MahaRERA re-reads."""
    day = _day(doc.get("completion_now"))
    return bool(day) and day < ((today or date.today()) - timedelta(days=OLD_AFTER_DAYS)).isoformat()


def project_old(doc: dict, scope: Optional[dict], today: Optional[date] = None) -> bool:
    """is_old for what a page stands for: a page for several registrations is finished only when its LAST part's filed date is
    that old. Its own record is one part: Majestique Towers East's is Phase 1 (Dec 2022) while Phases 3 to 7 run to Apr 2029,
    and the place page listed the whole project as "finished more than a year ago" (2026-12-11)."""
    if scope and scope.get("completion_last"):
        return is_old({"completion_now": scope["completion_last"]}, today)
    return is_old(doc, today)


def recency(doc: dict) -> int:
    """Day number of the newest date we hold for the project (registered on, or last modified on MahaRERA); 0 when none."""
    days = [d for d in (_day(doc.get("registered_on")), _day(doc.get("last_modified"))) if d]
    return date.fromisoformat(max(days)).toordinal() if days else 0


# registered this recently: a new launch, the same year the New launches lists and cards use (it was 183 days here, so a project
# registered eight months ago was on Wagholi's New launches list and in its place page's "Early stage" group, 2026-12-12)
NEW_LAUNCH_DAYS = definitions.LAUNCH_DAYS


def stage(doc: dict, today: Optional[date] = None) -> Optional[str]:
    """How far through its filed build time a project is, BY DATES (not measured progress: MahaRERA's quarterly progress
    reports need its login): 'new' (registered within NEW_LAUNCH_DAYS), 'early' (< 40% of the time from registration to the
    filed completion date gone), 'mid' (< 75%), 'advanced', 'passed' (the filed date has passed); None without the dates."""
    now, reg = _day(doc.get("completion_now")), _day(doc.get("registered_on"))
    if not now:
        return None
    t = today or date.today()
    if now < t.isoformat():
        return "passed"
    if not reg or reg >= now:
        return None
    r, c = date.fromisoformat(reg), date.fromisoformat(now)
    if (t - r).days <= NEW_LAUNCH_DAYS:
        return "new"
    f = (t - r).days / (c - r).days
    return "early" if f < 0.4 else "mid" if f < 0.75 else "advanced"


def sold_out(doc: dict) -> bool:
    """Every home booked, as MahaRERA shows it."""
    total, b = home_count(doc), booked_homes(doc)
    return bool(total) and b is not None and b >= total


NEARLY_SOLD = 0.9   # this share of homes booked: few left to sell, so its page and prices are worked on last


def nearly_sold(doc: dict) -> bool:
    """At least NEARLY_SOLD of the homes booked, as MahaRERA shows them."""
    total, b = home_count(doc), booked_homes(doc)
    return bool(total) and b is not None and b >= NEARLY_SOLD * total


OPEN_MIN = definitions.OPEN_MIN   # homes not booked a project needs to be on a buyer's list ("you can still buy"); fewer is sold out or nearly


def open_homes(doc: dict) -> Optional[int]:
    """Homes not booked as MahaRERA shows them; None when the count is unknown."""
    total, b = home_count(doc), booked_homes(doc)
    return max(0, total - b) if total and b is not None else None


# What is sold in a project. One rule, used by every page, form, chat and lead screen (owner, 29 Dec 2026: "why our system don't
# understand commercial or home" - a lead on Raisoni Tech Tower, 17 shops and no home, was asked about BHK).
HOMES, COMMERCIAL, MIXED, UNKNOWN, PLOTS = "homes", "commercial", "mixed", "unknown", "plots"


def use(doc: dict) -> str:
    """What one registration sells, from MahaRERA's filing, the strongest evidence first:
    1. a plotted layout: PLOTS;
    2. its buildings list homes and also shops or offices: MIXED;
    3. its buildings list shops or offices and no home, its number is a PC number, or its type is "Commercial": COMMERCIAL;
    4. its buildings list homes, or its type is "Residential": HOMES; a "Mixed" type: MIXED;
    5. no such filing, but a BHK size or price is published for it: HOMES;
    6. a filed type that names neither (such as "Others"): UNKNOWN, and nothing is assumed: the page claims neither, and the
       forms and chat ask;
    7. else, with no type read yet: HOMES, as almost every registration is."""
    kind = str(doc.get("project_type") or "").lower()
    if "plotted" in kind:
        return PLOTS
    totals = doc.get("building_totals") or {}
    res, other = _count(totals.get("units_residential")), _count(totals.get("units_other"))
    if res and other:
        return MIXED
    if other or "commercial" in kind or clusters.commercial(doc):
        return COMMERCIAL
    if res:
        return HOMES
    if "mixed" in kind:
        return MIXED
    if "residential" in kind:
        return HOMES
    rows = list(doc.get("home_sizes") or []) + list((doc.get("prices") or {}).get("rows") or [])
    if any("bhk" in str(r.get("bhk") or "").lower() for r in rows):
        return HOMES
    return UNKNOWN if kind else HOMES


def project_use(docs: List[dict]) -> str:
    """What a whole project sells, over the registrations its page stands for: homes in one and shops in another is MIXED. A part
    MahaRERA's filing says nothing about does not undo what the others say, except beside shops, where it may well be the homes."""
    found = {use(d) for d in docs}
    if len(found) == 1:
        return found.pop()
    if MIXED in found or {HOMES, COMMERCIAL} <= found:
        return MIXED
    if HOMES in found:
        return HOMES
    return UNKNOWN if UNKNOWN in found else COMMERCIAL if COMMERCIAL in found else PLOTS


def homes(doc: dict) -> bool:
    """False for offices and shops alone, and for plots. The type alone missed AP4 Tech Park ("Others", 0 homes, 104 offices) and
    some registrations carry no type at all (2026-11-03)."""
    return use(doc) not in (COMMERCIAL, PLOTS)


def mixed_units(doc: dict) -> Optional[Tuple[int, int]]:
    """(homes, shops and offices) when one registration holds both, from MahaRERA's buildings: its unit and booked counts then
    cover both, so they are units, not homes (The Strand: 285 units, 160 homes and 125 shops; 163 booked, more than its homes,
    was said as "57% of homes booked", 2026-12-01). None for homes alone or shops alone."""
    t = doc.get("building_totals") or {}
    res, other = _count(t.get("units_residential")), _count(t.get("units_other"))
    return (res, other) if res and other else None


def mixed_use(doc: dict) -> bool:
    """Whether a registration has non-residential units, or MahaRERA identifies it as mixed-use."""
    kind = str(doc.get("project_type") or "").lower()
    totals = doc.get("building_totals") or {}
    return bool(mixed_units(doc) or "mixed" in kind or _count(totals.get("units_other")))


def home_count(doc: dict) -> Optional[int]:
    """The residential count when MahaRERA separates it from shops and offices; never substitute a mixed or commercial unit total."""
    totals = doc.get("building_totals") or {}
    residential = _count(totals.get("units_residential"))
    if residential is not None:
        return residential
    other = _count(totals.get("units_other"))
    if other:
        return None
    if any(x in str(doc.get("project_type") or "").lower() for x in ("commercial", "mixed", "plotted")):
        return None
    return _count(doc.get("units_total"))


def unit_words(doc: dict) -> str:
    """What MahaRERA's count of this registration is of: "homes", "units (homes, shops and offices)" or, for offices and shops
    alone, "units"."""
    if "plotted" in str(doc.get("project_type") or "").lower():
        return "plots"
    if use(doc) in (COMMERCIAL, UNKNOWN):
        return "units"
    kind = str(doc.get("project_type") or "").lower()
    return "units (homes, shops and offices)" if mixed_units(doc) or "mixed" in kind else "homes"


def buyable(doc: dict, today: Optional[date] = None) -> bool:
    """What the "top" lists rank (seo.facets): homes, not finished (is_old), with OPEN_MIN or more not booked. An unknown count
    is not shown as homes a buyer can buy."""
    return homes(doc) and not is_old(doc, today) and (open_homes(doc) or 0) >= OPEN_MIN


def booked(doc: dict) -> Optional[int]:
    """MahaRERA's booked count; mixed-use records include both homes and non-residential units. A 0 after the filed completion
    date means the builder has not reported bookings (a finished project with nothing sold is not what that 0 says)."""
    b = _count(doc.get("units_booked"))
    return None if b == 0 and completion_passed(doc) else b


def booked_homes(doc: dict) -> Optional[int]:
    """The booked count of homes. MahaRERA reports one combined count for mixed-use records, which cannot be split by unit type."""
    if mixed_units(doc) or "mixed" in str(doc.get("project_type") or "").lower():
        return None
    total, sold = home_count(doc), booked(doc)
    return sold if total and sold is not None and sold <= total else None


def indexable(doc: dict) -> bool:
    """In search when the page has a filed completion date and says who or where (promoter or pincode). Bookings are optional;
    finished projects stay in."""
    return bool(_day(doc.get("completion_now")) and (str(doc.get("promoter") or "").strip() or str(doc.get("pincode") or "").strip()))


HIDDEN_SOURCES = ("web", "ai")


def shown_pictures(pics: Optional[List[dict]]) -> List[dict]:
    """The pictures of a project profile (areastats.profile) a buyer page may show: the builder's and the brochure's. Never the
    ones copied from other sites' pages ("web": portals and other agents, 2026-10-29), and never AI illustrations ("ai"): pages
    in search lost them on 2026-10-27, and every other page and card on 2026-12-01 (owner: "no AI illustration", after the
    Kharadi Top list's first card showed one). Both stay on the record, unshown. Alt text that describes nothing (a code, a file
    name, a slider's name: text.readable_alt) is shown as "", and the page names the project instead."""
    return [{**p, "alt": readable_alt(p.get("alt"))} if "alt" in p else p for p in pics or [] if p.get("source") not in HIDDEN_SOURCES]


def own_facts(doc: dict) -> bool:
    """A fact of the project's own beyond the register and our paragraph: prices read, checked web facts, or the builder's
    highlights, or the builder's or brochure's pictures or floor plans. Pictures the page does not show count for nothing: an AI
    illustration is not the project's own, and a picture copied from another site is that site's."""
    profile = doc.get("profile") or {}
    pictures = shown_pictures(profile.get("photos")) or shown_pictures(profile.get("plans"))
    if (doc.get("web_facts") or {}).get("facts") or profile.get("highlights") or pictures:
        return True
    # flat prices and sizes are not shown on a page of offices or shops, so they are no fact of its own there
    return homes(doc) and bool((doc.get("prices") or {}).get("rows") or any(not x.get("one_site") for x in doc.get("home_sizes") or []))


def shown_sizes(sizes: Optional[List[dict]]) -> List[dict]:
    """The home sizes a page may state: the builder's site or two sites that agree (seo-system rule 9), each with its kind of
    area, since carpet and saleable differ by 30-40% and a bare number misleads by that much. One site's size, or one whose kind
    no site states, stays on the record only (outside review of Godrej Ivara, 2026-11-20: "875 to 1,250 sq ft, area kind not
    stated (not yet confirmed)")."""
    return [x for x in sizes or [] if not x.get("one_site") and x.get("kind") and "not stated" not in str(x.get("kind"))]


_SAYS_HOMES = re.compile(r"\b(?:\d(?:\.\d)?\s*-?\s*(?:bhk|rk)|studios?|(?:row|twin)\s*houses?|villas?|bungalows?|plots?|offices?|shops?|showrooms?)\b"
                         r"|\d\s*(?:sq\.?\s*ft|square\s+feet)", re.I)


def search_description(doc: dict) -> Optional[str]:
    """The stored search description: the page doctor's, else the writer's one-line summary, and only one that names a home type
    or a size. "475 homes (470 booked) with completion by 30 Jun 2027" won over the site's own line on VJ Indilife and never
    said they are studios: 3 clicks from 1,958 views (Search Console, 2026-12-24). Never one that calls shops or offices homes."""
    return next((t for t in (doc.get("seo_description"), doc.get("page_summary"))
                 if t and _SAYS_HOMES.search(t) and (homes(doc) or not says_homes(t))), None)


def has_own_content(doc: dict) -> bool:
    """Something on the page beyond the register: written sections or a fact of its own (`own_facts`)."""
    return bool(doc.get("page_text")) or own_facts(doc)


SEARCH_HOLD_DAYS = 30   # a page that has been in search keeps its place in or out this long (docs/plan/search-recovery.md R1)


def searchable(doc: dict, now: Optional[datetime] = None) -> bool:
    """`ready_for_search`, held steady: a page that went into search stays in, and one that then left stays out, for
    SEARCH_HOLD_DAYS from that decision (`search_state` on the record, kept by areastats.enrich). Between 2026-10-26 and 11-05
    the sitemap went from about 13,000 project pages to 243 to 343 and pages went in and out as rounds filled or emptied them;
    a site that keeps changing its mind reads as one not yet settled (search-recovery.md). A page never in search has no
    hold: it goes in once ready. A page held in still leaves at once when it breaks (`must_leave`). A page waiting its turn
    (`search_state` {wait}, from 2026-11-19) is out until `areastats.entry` lets it in: no more than a set number of new pages a
    day, so the site grows steadily instead of doubling during a Google core update."""
    held = doc.get("search_state") or {}
    if held.get("wait"):
        return False
    ready = ready_for_search(doc)
    at = held.get("at")
    if not isinstance(held.get("in"), bool) or not isinstance(at, datetime) or held["in"] == ready:
        return ready
    if held["in"] and must_leave(doc):
        return False
    at = at if at.tzinfo else at.replace(tzinfo=timezone.utc)
    return held["in"] if (now or datetime.now(timezone.utc)) - at < timedelta(days=SEARCH_HOLD_DAYS) else ready


def waiting(doc: dict) -> bool:
    """Ready for search and waiting its turn (`areastats.entry`): not thin, so not read again sooner than a page in search."""
    return bool((doc.get("search_state") or {}).get("wait"))


def must_leave(doc: dict) -> bool:
    """What takes a page out of search whatever its hold: not listable, no written text, or offices or shops described as homes.
    Finishing is not one of them since 2026-12-14 (`ready_for_search`)."""
    return reads_as_homes(doc) or not indexable(doc) or not doc.get("page_text")


def search_state(doc: dict, now: datetime) -> Optional[dict]:
    """The `search_state` to store after a round, or None when it stands: {in, at} when the decision changed. A page never in
    search and not ready gets none, so it has no hold to wait out. A page that would go in (new, or back after its hold) waits
    its turn instead ({wait, at}): `areastats.entry` lets the day's few in, the richest first. One already waiting stays so."""
    held = doc.get("search_state") or {}
    if held.get("wait"):
        return None
    decided = searchable(doc, now)
    if held.get("in") == decided or (not decided and not isinstance(held.get("in"), bool)):
        return None
    return {"wait": True, "at": now} if decided else {"in": False, "at": now}


_HOME_WORDS = re.compile(r"\b(?:homes?|flats?|apartments?|bhk|residential|residents?)\b", re.I)


def says_homes(text: str) -> bool:
    return bool(_HOME_WORDS.search(text or ""))


def reads_as_homes(doc: dict) -> bool:
    """Offices or shops whose written text calls them homes: AP4 Tech Park's line said "offers residential units", written before
    the writer knew the difference. Such a page stays out until the writer has done it again."""
    return not homes(doc) and says_homes(f"{doc.get('page_text') or ''} {doc.get('page_summary') or ''}")


def ready_for_search(doc: dict) -> bool:
    """Asks Google to index the page: a listable page (`indexable`) with written sections AND a fact of its own (`own_facts`).
    11,700 register-only pages in search on a weeks-old domain sank the whole site on 2026-10-26 (seo-system.md section 11).
    Owner 2026-10-31 ("only have online which have proper text"): either one alone was not enough, since 271 of 537 pages in
    search had only a two-line paragraph (median 355 characters) and 26 had no text; a page goes back into search by itself once
    enrichment fills it (`enrich.THIN_RETRY_DAYS`). Pictures copied from other sites never count (663 on 131 pages came from
    portals and other agents, 2026-10-29). The area lists keep showing every listable project. ~~A finished project (`is_old`)
    stays out, even one Google already shows (owner 2026-11-01: "for completed projects we dont need to have SEO")~~ until
    2026-12-14; now a finished project passes the same rule (owner: "for no index ... rule should be only thin pages, if we have
    content and correct even for completed, why not show them"): people still search a finished project by name (Aeropolis
    Phase 2, 113 impressions, fell from 10 to 48 when it left). Its page says it is finished and leads to what is still being
    built nearby; enrichment still skips it, so one with no text or fact of its own stays out as thin. Offices and shops left on 2026-11-03 (24 of 174 project pages in search in
    Kharadi, Upper Kharadi and Wagholi, shown with flat prices) and came back 2026-11-08 (owner: "commercial we can get them on"):
    their pages now say units and show no flat prices, and they pass the same rule, with text that does not call them homes.
    From 2026-11-08 to 11-19 a page outside our areas new to search also had to be fully enriched (model text and 3 of the 4
    kinds of fact); on 11-19 that held back 262 pages with text and a fact of their own while the site had almost no Google
    traffic, so the owner asked for them in ("even 70% enriched"): one rule for all of Pune."""
    if reads_as_homes(doc):
        return False
    return bool(indexable(doc) and doc.get("page_text") and own_facts(doc))


def content_counts(docs: List[dict]) -> dict:
    """What the project pages in search hold, for the owner's Rankings tab: how many have each kind of fact, how many all of them
    (`full`) and the written text's median length. One page per project: a tower's facts are on its group's primary."""
    live = [d for d in docs if searchable(d) and not d.get("cluster_primary")]

    def kinds(d: dict) -> dict:
        profile = d.get("profile") or {}
        return {"prices": bool((d.get("prices") or {}).get("rows")), "facts": bool((d.get("web_facts") or {}).get("facts")),
                "highlights": bool(profile.get("highlights")), "photos": bool(shown_pictures(profile.get("photos"))),
                "plans": bool(shown_pictures(profile.get("plans")))}

    rows = [kinds(d) for d in live]
    sizes = sorted(len(d.get("page_text") or "") for d in live)
    return {"pages": len(live), **{k: sum(r[k] for r in rows) for k in ("prices", "facts", "highlights", "photos", "plans")},
            "full": sum(all(r.values()) for r in rows), "median_text": sizes[len(sizes) // 2] if sizes else 0}


def _latest(stamps: list) -> Optional[str]:
    # Full datetime (not just date) so IndexNow sees the actual change time within the day
    dts = [v if v.tzinfo else v.replace(tzinfo=timezone.utc) for v in stamps if isinstance(v, datetime)]
    return max(dts).isoformat() if dts else None


def page_updated(doc: dict) -> Optional[str]:
    """Our own last change to the page (its text written, or the details read found new facts), full ISO datetime; never
    MahaRERA's dates. The sitemap's lastmod. Not `enriched_at`: a round that finds the same facts changes nothing a reader sees
    (2026-10-27). Not `details_checked_at` either once `details_changed_at` is kept: every re-read moved it, so 59 of 64 Kharadi
    pages said "changed today" on 2026-11-05 with nothing changed, and Google stops trusting a lastmod that always moves. A
    record read before `details_changed_at` existed keeps the old rule until its next read sets it. Going into search counts
    (`search_state` in, at): the page's noindex came off, a change Google must read again, and IndexNow sends only pages dated
    after its last send, so 262 pages let in by a rule change on 2026-11-19 would otherwise never have been sent. The site from
    above counts when it is shown (2026-11-20: 11 pages gained it and still said 17 Nov); a look that found no change does not,
    since the page shows nothing new."""
    stamps = [doc.get("page_text_at")]
    held = doc.get("search_state") or {}
    if held.get("in") is True and isinstance(held.get("at"), datetime):
        stamps.append(held["at"])
    if isinstance(doc.get("details_changed_at"), datetime):
        stamps.append(doc["details_changed_at"])
    elif doc.get("details_ok", True):   # a failed details read changed nothing on the page
        stamps.append(doc.get("details_checked_at"))
    above = doc.get("from_above") or {}
    if above.get("story") and not above.get("none"):   # the site from above went on the page or was renewed (fromabove)
        stamps.append(above.get("at"))
    stamps.append(sitevisits.saved_at(doc))   # a person's note from the site went on the page (2026-11-20)
    stamps.append(doc.get("shown_changed_at"))   # an enrichment round changed what the page shows (enrich, shown_key)
    past = doc.get("esri_past") or {}
    if len(past.get("shown") or []) >= 2:   # a new sharp picture of the site went on the page (areastats.esripast)
        stamps.append(past.get("changed_at"))
    # its MahaRERA land sheet's shown figures changed (landsheet.save); a tower's carries to its project's page (cluster_stamps)
    stamps.append(doc.get("land_sheet_at"))
    # the owner changed its photos in the photo tool (projectphotos), 2026-12-18
    stamps.append(doc.get("photos_changed_at"))
    # the owner approved or rejected a floor plan in the plan library (planlibrary.decide), 2026-12-21
    stamps.append((doc.get("approved_plan_sources") or {}).get("updated_at"))
    # what the page shows from its leading agent listing changed: prices, photos, the agent's note (listingshown), 2026-12-21
    stamps.append(doc.get("listing_shown_at"))
    return _latest(stamps)


# Dates and read stamps a page carries that move with every read although nothing a reader sees changed: left out of
# shown_key, or every round would look like a change (the lesson of 2026-11-05, page_updated).
_RESTLESS = frozenset({"page_updated", "enriched_at", "details_read_at", "read_at", "at", "checked_at", "fetched_at",
                       "searched_at", "seen_at", "last_checked", "read_on"})


def _settled(v: Any) -> Any:
    if isinstance(v, dict):
        return {k: _settled(x) for k, x in v.items() if k not in _RESTLESS}
    if isinstance(v, list):
        return [_settled(x) for x in v]
    return v


async def shown_key(db, slug: Optional[str], now: datetime) -> Optional[str]:
    """A fingerprint of everything the project page shows, without its restless dates: an enrichment round compares it before
    and after, and only a change moves the page's date (`shown_changed_at`, page_updated), so the page is remade within
    minutes (seo.rebuild) while a round that found the same facts leaves the date alone. None when there is no page."""
    if not slug:
        return None
    page = await project_page(db, slug, now)
    if page is None:
        return None
    return hashlib.sha1(json.dumps(_settled(_own(page)), sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _own(page: dict) -> dict:
    """The page without what moves when OTHER projects change: its place among the area's projects (compare_stars) and the
    area's middle land figures. A new sheet next door is no change of this page's own; only its own sheet moves its date
    (land_sheet_at)."""
    out = {k: v for k, v in page.items() if k != "compare_stars"}
    if isinstance(out.get("maharera_land"), dict):
        out["maharera_land"] = {k: v for k, v in out["maharera_land"].items() if k != "area"}
    return out


def last_checked(doc: dict) -> Optional[str]:
    """When we last looked at the page's facts (the text written, or a good details read), changed or not: what the freshness
    count (seo.freshness) measures, as the loops being alive is the question there, not whether the facts moved."""
    stamps = [doc.get("page_text_at")]
    if doc.get("details_ok", True):
        stamps.append(doc.get("details_checked_at"))
    return _latest(stamps)


# ---- the name buyers use -------------------------------------------------------------------------------------------------
_PHASE = re.compile(r"^(?:[a-z]|[ivx]+)$", re.I)


def _brand_fix(name: str, promoter: Optional[str]) -> tuple:
    """("Gera World of Joy M", "Gera") for "Geras World of Joy M" by Gera Developments; (name, None) otherwise."""
    words = name.split()
    first = words[0] if words else ""
    pwords = promoter_key(promoter).split()
    if len(first) > 2 and first[-1] in "sS" and pwords and ascii_text(first[:-1]) == pwords[0]:
        return " ".join([first[:-1]] + words[1:]), first[:-1]
    return name, None


_SMALL = {"OF", "AND", "AT", "THE", "IN", "ON", "BY", "FOR"}
_ROMAN = re.compile(r"(?i)^(i|ii|iii|iv|v|vi|vii|viii|ix|x|xi|xii)$")


def nice_case(name: str) -> str:
    """A name MahaRERA filed in capitals as buyers write it: "MY HOME UPPER KHARADI" -> "My Home Upper Kharadi". Kept as they
    are: a name with any small letter, roman numerals (II), letters with digits (E1), single letters (A), codes with no vowel
    (VTP). The legal name stays an alias (search, "Filed on MahaRERA as")."""
    if re.search(r"[a-z]", name) or not re.search(r"[A-Z]{3}", name):
        return name

    def word(m: re.Match) -> str:
        w = m.group(0)
        if w == "S" and name[m.start() - 1:m.start()] in ("'", "’"):   # "KINGS’S GRACE" read "Kings’S Grace" on the page
            return "s"
        if len(w) == 1 or _ROMAN.match(w) or not re.search(r"[AEIOUY]", w):
            return w
        if w in _SMALL and m.start() > 0:
            return w.lower()
        return w[0] + w[1:].lower()
    # a run of letters on its own (not glued to digits: E1, 3BHK stay)
    return re.sub(r"(?<![A-Za-z0-9])[A-Z]+(?![A-Za-z0-9])", word, name)


def _base(name: str) -> str:
    """Trailing single-letter / roman phase tokens off ("Gera World of Joy M" -> "Gera World of Joy"); two words always kept."""
    words = name.split()
    while len(words) > 2 and _PHASE.match(words[-1]):
        words.pop()
    return " ".join(words)


def names(doc: dict) -> tuple:
    """(marketed_name, aliases): the name buyers google and its variants (base without phase, "Gera's ..." possessive, legal)."""
    legal = " ".join((doc.get("name") or "").split())
    fixed, brand_word = _brand_fix(nice_case(legal), doc.get("promoter"))
    # a page that stands for several towers or phases is named after the project they share, not after one tower (rank-loop R0)
    group = _brand_fix(" ".join((doc.get("group_name") or "").split()), doc.get("promoter"))[0] if doc.get("group_name") else ""
    marketed = " ".join((doc.get("marketed_name_override") or "").split()) or group or fixed
    variants = [marketed, _base(marketed), group, fixed, _base(fixed)]
    if brand_word:
        variants += [f"{brand_word}'s" + v[len(brand_word):] for v in (fixed, _base(fixed))]
    variants.append(legal)
    seen, aliases = set(), []
    for v in variants:
        if v and v.lower() not in seen:
            seen.add(v.lower())
            aliases.append(v)
    return marketed, aliases


# the company words after a brand's name: buyers search "Godrej Ivara", not "Godrej Properties Ivara"
_BRAND_TAIL = re.compile(r"\s+(?:properties|developments|developers|group|realty|realtors|lifespaces|spaces|schemes|estates|housing|"
                         r"landmarks|engineers|corp|builders)$", re.I)


def brand_word(b: "brands.Brand") -> str:
    """What buyers put before a project's name for the brand: "Godrej Properties" -> "Godrej", "Shapoorji Pallonji (Joyville)" ->
    "Shapoorji Pallonji"."""
    short = re.sub(r"\s*\([^)]*\)", "", b.name).strip()
    while (cut := _BRAND_TAIL.sub("", short)) != short:
        short = cut
    return short


def branded_name(doc: dict) -> Optional[str]:
    """The project's name with its builder's brand in front, as buyers search it, when the name lacks the brand: Kolte Patil's
    "Life Republic" filed by Kolte Patil I-Ven Townships is searched as "Kolte Patil Life Republic". On 2026-11-06 a portal
    ranked "Sonigara The Unicorn" over our "The Unicorn Building C Wing C1 & C2" (docs/plan/rival-housiey-ravet.md L4). Only a
    brand the record joins by its promoter (brands.of): a promoter is often a company formed for one plot ("Manjari Housing
    Projects LLP"), whose words no buyer types. None when the owner set the name by hand, when the brand is unknown, or when any
    of the brand's words is already in the name ("Rohan Abhilasha", "Ganga Florentina", "Joyville Hinjawadi")."""
    if (doc.get("marketed_name_override") or "").strip():
        return None
    b = brands.of(doc)
    if not b:
        return None
    name = names(doc)[0]
    have = set(re.findall(r"[a-z0-9]+", name.lower()))
    word = brand_word(b)
    if b.search.search(" ".join(re.findall(r"[a-z0-9]+", name.lower()))) or have & set(re.findall(r"[a-z0-9]+", word.lower())):
        return None
    return f"{word} {name}"


# what MahaRERA adds to one registration of a project: "Part 3", "Phase-9", "Tower C and Tower D", a trailing "Project". A bare
# "Tower" stays: it is part of the name in "Lake Tower" and "Gera Avive Towers".
# "Phase4" and "Part2" run together (only with a number: "Wings" is a name); "A Building" and "C Wing" have the letter first.
_REGISTRATION_TAIL = re.compile(r"[\s,:\-–]*(?:\b(?:part|phase|ph|towers?|wing|block|building|bldg|stage|sector)\b[\s.\-]*(?:no\b[\s.]*)?(?:[ivx]+|\d+|[a-z]\d?)"
                                r"(?:\s*(?:to|and|&|,|-)\s*(?:(?:towers?|wing|building)\s*)?(?:\d+|[a-z]\d?))*"
                                r"|\b(?:part|phase|ph)\d+|\b[a-z]\s+(?:wing|building|bldg|block)|\bproject)\s*$", re.I)


def family_name(doc: dict) -> str:
    """The name of the whole project, which sites use for all its registrations: "Pristine O2 World Part 3" -> "Pristine O2
    World". The marketed name when what is left would match other things: one word ("Lake"), or only place words ("Kharadi
    Pune", which is an address on every page about the area)."""
    marketed = names(doc)[0]
    short, last = marketed, ""
    while short != last:
        last, short = short, _REGISTRATION_TAIL.sub("", short).strip()
    words = re.findall(r"[a-z0-9]+", short.lower())
    places = set(re.findall(r"[a-z0-9]+", f"pune {doc.get('pune_place_name') or ''} {doc.get('pune_place') or ''} {doc.get('locality') or ''}".lower()))
    # "Hinjewadi Phase 3": a place in another spelling with a phase number is still a place, and a search for it finds the
    # area's overview pages (Lodha Sylvan, 2026-12-11): the cut name must keep a word no place or part label has
    own = [w for w in words if w not in places and w not in _PLACE_WORDS and w not in _PART_WORDS and not w.isdigit() and len(w) > 1]
    return short if len(words) >= 2 and own else marketed


_PLACE_WORDS = frozenset(w for p in pune_places.PLACES for al in (p.name, *p.aliases) for w in re.findall(r"[a-z0-9]+", al.lower()))
_PART_WORDS = frozenset({"phase", "ph", "part", "tower", "towers", "wing", "block", "building", "bldg", "stage", "sector", "new",
                         "project", "i", "ii", "iii", "iv", "v"})


# words a registration's name carries that say nothing of which project it is ("Kharadi New Project - Tower 3", Lodha Camelot's
# towers on MahaRERA; "Kharadi Pune P1", Lodha's others)
_GENERIC = frozenset({"new", "project", "projects", "residential", "residency", "housing", "scheme", "township", "pune", "p",
                      "east", "west", "north", "south", "annexe", "annex", "road", "the"})


def place_only_name(doc: dict) -> bool:
    """The whole project's name (`family_name`) is only the place and words any project could carry, with no marketed name set:
    no site prints it, so prices, web facts and the top list's one-row-per-project cannot find or join its registrations. The
    fix is a marketed name or a confirmed group by hand (scripts/place_only_names.py lists them for every place)."""
    if (doc.get("marketed_name_override") or "").strip() or (doc.get("group_name") or "").strip():
        return False
    short, last = names(doc)[0], ""
    while short != last:   # the registration's tail off, as family_name does ("Kharadi Pune Phase I - Tower 1 to 4")
        last, short = short, _REGISTRATION_TAIL.sub("", short).strip()
    words_ = set(re.findall(r"[a-z]+", short.lower()))
    places = set(re.findall(r"[a-z]+", f"{doc.get('pune_place_name') or ''} {doc.get('pune_place') or ''} {doc.get('locality') or ''}".lower()))
    return bool(words_) and words_ <= places | _GENERIC


def _long(day: Optional[str]) -> Optional[str]:
    if not day:
        return None
    y, m, d = day.split("-")
    return f"{int(d)} {_MONTHS[int(m) - 1]} {y}"


def paragraph(doc: dict, scope: Optional[dict] = None) -> str:
    """Plain sentences from the record's facts only: no adjectives, no prices, nothing the register does not say. `scope`
    (project_scope): the page stands for several registrations, so its counts and dates are the whole project's."""
    area = BY_KEY.get(doc.get("locality") or "")
    place = doc.get("pune_place_name")
    where = (f"in {area.name}, Pune" if area else f"in {place}, Pune district" if place
             else ("in Pune district" + (f" (pincode {doc['pincode']})" if doc.get("pincode") else "")))
    who = f" by {doc['promoter']}" if doc.get("promoter") else ""
    regno = doc.get("regno") or doc["_id"]
    read = doc.get("details_checked_at")
    when = f" when we read the record on {_long(read.date().isoformat())}" if isinstance(read, datetime) else ""
    if scope:
        out = [f"{names(doc)[0] or 'This project'} is a project{who} {where}, registered with MahaRERA in "
               f"{scope['registrations']} parts (towers or phases): {', '.join(scope['regnos'])}."]
        first, last = scope["completion_first"], scope["completion_last"]
        if first and last and first != last:
            out.append(f"Its parts have filed completion dates from {_long(first)} to {_long(last)}.")
        elif first:
            out.append(f"Its filed completion date is {_long(first)}.")
        part = (f"all {scope['registrations']} parts" if scope["booked_counted"] == scope["registrations"]
                else f"{scope['booked_counted']} of its {scope['registrations']} parts")
        if scope["units_booked"] is not None:
            out.append(f"{scope['units_booked']} of {scope['booked_of']} homes were booked{when}, across {part}.")
        elif (mixed := scope.get("mixed_unit_bookings")) and mixed.get("booked_counted"):
            mixed_when = f" as read on {_long(mixed['read_on'])}" if mixed.get("read_on") else ""
            out.append(f"MahaRERA reports {mixed['units_booked']} of {mixed['booked_of']} units booked{mixed_when} across "
                       f"{mixed['booked_counted']} of {mixed['registrations']} registrations; these combined counts do not "
                       "separate homes from shops or offices.")
        elif scope.get("mixed_counted"):
            out.append("MahaRERA has no usable combined booking count for the project's mixed-use registrations.")
        elif scope["units_total"]:
            out.append(f"MahaRERA lists {scope['units_total']} homes; bookings were not reported{when}.")
        if scope["completion_passed"]:
            out.append("The filed completion dates have passed: ask for the occupancy certificate (OC).")
        out.append("Check the MahaRERA record before you book, and ask the builder for the agreement's possession date in writing.")
        return " ".join(out)
    out = [f"{names(doc)[0] or 'This project'} is a project{who} {where}, registered with MahaRERA as {regno}."]
    now, first = _day(doc.get("completion_now")), _day(doc.get("completion_at_registration"))
    if now and first and now != first:
        out.append(f"Its filed completion date is {_long(now)}; at registration it was {_long(first)}.")
        if extension_months(doc):
            out.append(f"{EXTENSION_NOTE}; {'that is the whole change' if not months_later(doc) else 'that is part of the change'}.")
    elif now:
        out.append(f"Its filed completion date is {_long(now)}.")
    total, sold = _count(doc.get("units_total")), booked(doc)
    word, mix = unit_words(doc), mixed_units(doc)
    split = f" ({mix[0]} homes, {mix[1]} shops or offices)" if mix else ""
    if total and sold is not None and sold <= total:
        out.append(f"{sold} of {total} {word.split(' (')[0]}{split} were booked{when}.")
    elif total:
        out.append(f"MahaRERA lists {total} {word.split(' (')[0]}{split}; bookings were not reported{when}.")
    if completion_passed(doc):
        out.append("The filed completion date has passed: ask for the occupancy certificate (OC).")
    out.append("Check the MahaRERA record before you book, and ask the builder for the agreement's possession date in writing.")
    return " ".join(out)


# MahaRERA Order 66/2026 (7 Aug 2026, West Asia conflict, force majeure): 4 months added by MahaRERA itself, without the builder
# asking, to every project registered before 1 Aug 2026 whose date fell on or after 28 Feb 2026 (so is now on or after 28 Jun
# 2026). On 19 Oct 2026 about 9 in 10 such records in our register were exactly 4 months later than their registration date.
EXTENSION_MONTHS = 4
EXTENSION_REGISTERED_BEFORE = "2026-08-01"
EXTENSION_DATES_FROM = "2026-06-28"
EXTENSION_NOTE = "MahaRERA added 4 months to most projects' dates in August 2026 (Order 66/2026)"


def extension_months(doc: dict) -> int:
    """The months of MahaRERA's 2026 blanket extension in the record's filed date (0 when it does not apply)."""
    reg, now = _day(doc.get("registered_on")), _day(doc.get("completion_now"))
    return EXTENSION_MONTHS if reg and reg < EXTENSION_REGISTERED_BEFORE and now and now >= EXTENSION_DATES_FROM else 0


def months_later(doc: dict) -> Optional[int]:
    """Whole months the builder moved the filed completion date later since registration, net of MahaRERA's 2026 blanket
    extension (`extension_months`); 0 when it did not; None when unknown."""
    now, first = _day(doc.get("completion_now")), _day(doc.get("completion_at_registration"))
    if not now or not first:
        return None
    (y1, m1, d1), (y2, m2, d2) = (map(int, first.split("-")), map(int, now.split("-")))
    n = (y2 - y1) * 12 + (m2 - m1) - (1 if d2 < d1 - 3 else 0)
    return max(0, n - extension_months(doc)) if now > first else 0


def extension_only(doc: dict) -> bool:
    """The filed completion date changed and MahaRERA's 2026 blanket extension is the whole change: the builder moved nothing,
    so the page must not say the date moved."""
    now, first = _day(doc.get("completion_now")), _day(doc.get("completion_at_registration"))
    return bool(now and first and now != first and extension_months(doc) and months_later(doc) == 0)


def _months_apart(a: str, b: str) -> Optional[int]:
    """Whole months from one filed date to another, a month end staying a month end ("2030-10-31" to "2031-02-28" is 4); None
    when the days do not line up. The same rule as the pages' monthsApart (frontend/lib/site/register.ts)."""
    try:
        da, db = date.fromisoformat(a[:10]), date.fromisoformat(b[:10])
    except (TypeError, ValueError):
        return None
    last = lambda d: ((d.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)).day  # noqa: E731
    aligned = da.day == db.day or (db.day == last(db) and da.day >= db.day) or (da.day == last(da) and db.day == last(db))
    return (db.year - da.year) * 12 + db.month - da.month if aligned else None


def completion_moves(doc: dict) -> List[dict]:
    """[{seen_on, from, to, blanket, source, on}]: every change of the filed completion date, oldest first. MahaRERA keeps only
    today's date on the record, so the history is what we saw change (`completion_history`, areastats.refresh; source 'read')
    and, from its open extensions answer, the moves made before we read the record (`maharera_extensions`; source 'maharera',
    `on` its date when MahaRERA gives one). A move in both is said once, as read. `blanket`: the change is MahaRERA's 2026
    extension (EXTENSION_MONTHS later, on a project registered before the order, from a date the order covers, or filed under
    the order), so the page does not say the builder moved it."""
    reg = _day(doc.get("registered_on"))
    blanket_seen = [False]

    def blanket(a: str, b: str, filed: bool = False) -> bool:
        hit = not blanket_seen[0] and (filed or (bool(reg) and reg < EXTENSION_REGISTERED_BEFORE and a >= EXTENSION_DATES_FROM
                                                 and _months_apart(a, b) == EXTENSION_MONTHS))
        blanket_seen[0] = blanket_seen[0] or hit
        return hit

    read = []
    for h in sorted((h for h in doc.get("completion_history") or [] if isinstance(h, dict)),
                    key=lambda h: str(h.get("seen_at") or "")):
        a, b = _day(h.get("from")), _day(h.get("to"))
        if a and b and a != b:
            read.append((a, b, h.get("seen_at")))
    seen = {(a, b) for a, b, _ in read}
    filed = sorted(((a, b, x) for x in doc.get("maharera_extensions") or [] if isinstance(x, dict)
                    and (a := _day(x.get("from"))) and (b := _day(x.get("to"))) and a != b and (a, b) not in seen),
                   key=lambda t: (t[0], t[1]))
    out = []
    for a, b, x in filed:   # before anything we read: MahaRERA's own history starts at registration, ours in October 2026
        # never "seen_on": we did not see it change, and the newsroom's date stories say when we saw one
        out.append({"seen_on": None, "from": a, "to": b, "blanket": blanket(a, b, x.get("kind") == "blanket"),
                    "source": "maharera", "on": _day(x.get("on"))})
    for a, b, at in read:
        out.append({"seen_on": at.date().isoformat() if isinstance(at, datetime) else _day(at), "from": a, "to": b,
                    "blanket": blanket(a, b), "source": "read", "on": None})
    return out


def _served(d: dict) -> bool:
    return bool(d.get("page_slug")) and in_register(d)


def can_host(d: dict) -> bool:
    """A record a cluster's other registrations may point at: it has a page we serve AND search may list it.

    Every reader of R0 asks this one question, so a tower never gives its page up to a record that is not in the sitemap:
    `listing`, `hubs`, `seo.targets` and `seo.doctor` all stand a member aside only behind a primary that passes this, and
    `primary_of` follows the member's 301 only to one that still does. `clusters._primary_for` ranks on it too, so when any
    tower of the project has a page search may list, that is the one that hosts the others (docs/plan/seo-review.md D1)."""
    return _served(d) and indexable(d)


MOVED_MIN = definitions.MOVED_MIN_MONTHS     # months later (net of blanket extensions) that count as a moved date: smaller shifts are paperwork
RECORD_MIN = 5    # projects with both dates before a builder's record is stated as a record


def price_family(doc: dict) -> Any:
    """What one price belongs to, so an area counts each project's price once: the price sheet's page when its prices came from
    one (areastats.sheets gives a page printing four MahaRERA numbers to four records: Solitaire World's World One to Four made
    Bibwewadi's "4.5 BHK about ₹9.25 - 10.5 Cr (4 projects)" one project counted four times, 2026-11-30), else the project's
    whole name and builder (sites price a project, not one registration), else the record."""
    rows = (doc.get("prices") or {}).get("rows") or []
    url = next((s["url"] for r in rows if r.get("sheet") for s in r.get("sources") or [] if s.get("url")), None)
    if url:
        return url
    return (family_name(doc).lower(), builder_key(doc)) if family_name(doc) else doc["_id"]


def keep_first(doc: dict) -> tuple:
    """Which record of one priced project a list or table keeps, best first: the one Google shows most (Search Console
    impressions; the page an agent's listing points its canonical to gathers them), then the one with most homes, then by name."""
    return (-int(doc.get("gsc_impressions") or 0), -int(_count(doc.get("units_total")) or 0), str(doc.get("name") or ""))


def one_price_each(docs: List[dict]) -> List[dict]:
    """`docs` with one record per price_family (keep_first picks which), in their first record's place."""
    best: Dict[Any, dict] = {}
    order: List[Any] = []
    for d in docs:
        k = price_family(d)
        if k not in best:
            order.append(k)
            best[k] = d
        elif keep_first(d) < keep_first(best[k]):
            best[k] = d
    return [best[k] for k in order]


def builder_key(doc: dict) -> str:
    """The builder page a record belongs to (/builders/<key>): its brand (areastats.brands), else its MahaRERA promoter."""
    return _builder_key(str(doc.get("promoter") or ""), str(doc.get("name") or ""))


@lru_cache(maxsize=65536)
def _builder_key(promoter: str, name: str) -> str:
    # remembered: every project page asks it for all ~13k records (4.5 s uncached on the VM, 2026-10-20)
    from . import brands
    b = brands.of({"promoter": promoter, "name": name})
    return b.slug if b else builder_slug(promoter)


def delivery(mine: List[dict]) -> dict:
    """A builder's date record over its projects: {with_dates, moved_later, avg_months_later, record_ok}. Moved = the filed
    completion date is MOVED_MIN+ months later than at registration, net of MahaRERA's blanket extensions (the 2026 order;
    the 2020-21 COVID extensions are not in these dates: 72% of projects being built then show no move, no 6/9-month spike,
    checked on the register 2026-10-20). record_ok: enough projects with both dates to state it."""
    with_dates = [m for m in (months_later(d) for d in mine) if m is not None]
    moved = [m for m in with_dates if m >= MOVED_MIN]
    return {"with_dates": len(with_dates), "moved_later": len(moved),
            "avg_months_later": round(sum(moved) / len(moved)) if moved else None, "record_ok": len(with_dates) >= RECORD_MIN}


DATE_MOVES_SHOWN = 5


def date_moves(docs: List[dict], today: date) -> dict:
    """An area's possession dates, for the MahaRERA tracker's report (docs/plan/visibility-base.md step 3): among home projects
    still being built (each project once: group primaries) with both filed dates, how many the builder moved MOVED_MIN+ months
    later (net of MahaRERA's 2026 blanket extension, as `delivery`), how many changed by the extension alone, the median move,
    and the biggest moves with both dates. {with_dates, moved, extension_only, median_months, biggest: [...]}."""
    building = [d for d in docs if not d.get("cluster_primary") and homes(d) and _day(d.get("completion_now"))
                and _day(d.get("completion_at_registration")) and not completion_passed(d, today)]
    moves = [(m, d) for d in building if (m := months_later(d)) is not None and m >= MOVED_MIN]
    moves.sort(key=lambda x: (-x[0], card_name(x[1]).lower()))
    return {"with_dates": len(building), "moved": len(moves), "extension_only": sum(1 for d in building if extension_only(d)),
            "median_months": round(median(m for m, _ in moves)) if moves else None,
            "biggest": [{"name": card_name(d), "page": paths.project_path(d) if d.get("page_slug") else None,
                         "regno": d.get("regno") or d["_id"], "months": m, "from": _day(d.get("completion_at_registration")),
                         "to": _day(d.get("completion_now"))} for m, d in moves[:DATE_MOVES_SHOWN]]}


COMPARE_MIN = definitions.COMPARE_MIN   # other projects in the area before a comparison with them is stated
COMPARE_AGE_DAYS = 365   # homes booked is set against projects registered within this of this one: a launch against a project
                         # selling for three years would only say how old each is


def area_compare(doc: dict, others: List[dict], place: Optional[str], today: Optional[date] = None) -> Optional[dict]:
    """This project against the other projects still being built in its area, from the register alone (no model): the share of
    homes booked against those registered within COMPARE_AGE_DAYS of it, and its filed date move against how many of them moved
    theirs. The portals show each project's own numbers; none sets a project beside its area, and the comparison is what a buyer
    cannot read anywhere else (docs/plan/seo-system.md 8b). Each part is None with fewer than COMPARE_MIN projects to compare
    with; None when neither can be said. `others`: the area's records, each project once (group primaries), this one left out.
    No ₹ per sq ft comparison (owner 2026-11-03): sites mix carpet and super built-up areas, which differ by 30-40%, so a gap
    between two published rates may be only the measure."""
    if not place:
        return None
    t = today or date.today()
    building = [d for d in others if homes(d) and _day(d.get("completion_now")) and not completion_passed(d, t)]

    def pct(d: dict) -> Optional[float]:
        total, b = home_count(d), booked_homes(d)
        return 100 * b / total if total and b is not None and b <= total else None

    def few(d: dict) -> bool:
        # one sale in a handful of homes is a big share and says nothing about demand (definitions.COMPARE_MIN_HOMES)
        # no home count (shops and homes MahaRERA does not separate) is not few homes: `pct` is None for those and leaves them out
        n = home_count(d)
        return n is not None and n < definitions.COMPARE_MIN_HOMES

    booked_part = None
    mine, reg = pct(doc), _day(doc.get("registered_on"))
    if mine is not None and reg and not few(doc):
        r = date.fromisoformat(reg)
        near = [p for d in building if not few(d) and (p := pct(d)) is not None and _day(d.get("registered_on"))
                and abs((date.fromisoformat(_day(d.get("registered_on"))) - r).days) <= COMPARE_AGE_DAYS]
        if len(near) >= COMPARE_MIN:
            booked_part = {"pct": round(mine), "area_pct": round(median(near)), "projects": len(near)}

    moved_part = None
    later = months_later(doc)
    if later is not None:
        theirs = [m for m in (months_later(d) for d in building) if m is not None]
        if len(theirs) >= COMPARE_MIN:
            moved_part = {"months": later, "area_moved": sum(1 for m in theirs if m >= MOVED_MIN), "area_with_dates": len(theirs)}

    if not (booked_part or moved_part):
        return None
    return {"place": place, "booked": booked_part, "moved": moved_part}


MAP_SIZE = (960, 540)   # the location picture (areastats.locmap)
MAP_MOVED = 0.0005      # degrees (~50 m): a pin that moved this much gets a new location picture


def checked_pin(d: dict) -> Optional[tuple]:
    """(lat, lon) of the project as the area maps (`map_pin`, auto or approved) or the page's location check (a Google
    position the places step passed) have it; None when neither is checked."""
    mp = d.get("map_pin") or {}
    if mp.get("status") in ("auto", "approved") and mp.get("lat") is not None and mp.get("lon") is not None:
        return float(mp["lat"]), float(mp["lon"])
    g = d.get("geo") or {}
    if own_position(d):
        return float(g["lat"]), float(g["lon"])
    return None


def own_position(d: dict) -> bool:
    """The places step passed a position measured on the project itself (its Google pin). An area's or a pincode's centre also
    passes that step (it is near the pincode) but says nothing about the project: 96 Arrcade showed "Position checked" and work
    hubs measured from Kharadi's centre while it is in Charholi (2026-11-01)."""
    g = d.get("geo") or {}
    checked = (((d.get("enrichment") or {}).get("steps") or {}).get("places") or {}).get("ok")
    return bool(checked) and g.get("located_from") == "google" and g.get("lat") is not None and g.get("lon") is not None


def location_picture(d: dict) -> Optional[dict]:
    """The street map drawn around the project's pin (areastats.locmap): {url, width, height}, only while the pin is where it
    was drawn."""
    m = d.get("location_map") or {}
    pin = checked_pin(d)
    if not m.get("path") or pin is None or abs((m.get("lat") or 0) - pin[0]) >= MAP_MOVED             or abs((m.get("lon") or 0) - pin[1]) >= MAP_MOVED:
        return None
    return {"url": "/uploads/" + m["path"], "width": MAP_SIZE[0], "height": MAP_SIZE[1]}


def builder_logo(docs: List[dict]) -> Optional[dict]:
    """The builder's logo from the first of its records that has one (areastats.logos): {url, width, height, tone, site}."""
    for d in docs:
        x = d.get("builder_logo")
        # a logo read from a listing portal is the portal's, not the builder's (Housiey's on Yashodha East Rise, 2026-12-06)
        if isinstance(x, dict) and x.get("status") == "found" and x.get("path") and not listing_portal(x.get("site")):
            return {"url": "/uploads/" + x["path"], "width": x.get("width"), "height": x.get("height"),
                    "tone": x.get("tone") or "dark", "site": x.get("site")}
    return None


def track_record(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> Optional[dict]:
    """The builder's (brand's, else promoter's) projects in our register, towers and phases counted once: how many, how many
    moved their completion date later and by how much. `ix`: the shared load's index (load_index), when `docs` is that load."""
    key = builder_key(doc)
    if not key:
        return None
    from . import brands
    mine = builder_projects(key, docs, ix)
    b = brands.BY_SLUG.get(key)
    return {"name": b.name if b else doc.get("promoter"), "slug": key, "count": len(mine), **delivery(mine),
            # read once per builder (areastats.logos) and stored on all its records: the first record that has it
            "logo": builder_logo(mine),
            "projects": [{"name": d.get("name", ""), "regno": d.get("regno") or d["_id"], "slug": d["page_slug"] if _served(d) else None,
                          "completion_now": _day(d.get("completion_now")), "months_later": months_later(d),
                          "this": d["_id"] == doc["_id"]} for d in mine[:30]]}


def builder_projects(key: str, docs: List[dict], ix: Optional["LoadIndex"] = None) -> List[dict]:
    """A builder's records (brand's, else promoter's), towers and phases counted once (a member of a group whose primary hosts
    the page is left out), soonest filed date first: what track_record and the builder's row of "How it compares" count."""
    hosted = ix.hosted if ix else {d["_id"] for d in docs if can_host(d)}
    candidates = ix.by_builder.get(key, []) if ix else [d for d in docs if builder_key(d) == key]
    mine = [d for d in candidates if not (d.get("cluster_primary") in hosted and d.get("cluster_primary") != d["_id"])]
    mine.sort(key=lambda d: (_day(d.get("completion_now")) or "9999", d.get("name", "")))
    return mine


def details(doc: dict) -> dict:
    """The 'Project details' grid: MahaRERA's buildings totals and the record's own numbers (None where unknown)."""
    t = doc.get("building_totals") or {}
    total, sold = _count(doc.get("units_total")), booked(doc)
    return {"towers": t.get("towers"), "max_floors": t.get("max_floors"),
            "units_total": total or t.get("units_total"), "units_residential": t.get("units_residential"),
            "units_other": t.get("units_other"), "units_booked": sold,
            "units_booked_dated": pagefacts.booked_dated(doc),
            "booked_pct": share_pct(sold, total) if total and sold is not None and sold <= total else None,
            "registered_on": _day(doc.get("registered_on")), "completion_moved_months": months_later(doc),
            "extension_months": extension_months(doc)}


CHECK_LABELS = {"maharera_general": "MahaRERA record", "buildings": "Buildings and wings", "places": "Location",
                "text": "Description"}


def checks(doc: dict) -> List[dict]:
    """What the enrichment checked for this page, step by step: {key, label, ok, at, note}; empty before the first round."""
    steps = (doc.get("enrichment") or {}).get("steps") or {}
    out = []
    for key, label in CHECK_LABELS.items():
        st = steps.get(key)
        if not st:
            continue
        note = st.get("checked") or ""
        if key == "text":
            note = "written from the gathered facts; every number checked against them" if st.get("ok") else "kept our own paragraph"
        at = st.get("at")
        out.append({"key": key, "label": label, "ok": bool(st.get("ok")),
                    "at": at.date().isoformat() if isinstance(at, datetime) else None, "note": note[:160]})
    return out


def checked_count(doc: dict) -> Optional[int]:
    """How many of the enrichment checks passed (0 to 4); None before the crawler's first round on this project."""
    steps = (doc.get("enrichment") or {}).get("steps")
    if not steps:
        return None
    return sum(1 for k in CHECK_LABELS if (steps.get(k) or {}).get("ok"))


def status_flag(doc: dict) -> Optional[str]:
    """MahaRERA's status when it is a buyer's warning: deregistered, abeyance or lapsed. None when Active or unread."""
    name = "".join(str(doc.get("maharera_status") or "").casefold().split()).replace("-", "")
    if doc.get("maharera_deregistered") or name == "deregistered":
        return "deregistered"
    if doc.get("maharera_abeyance") or name == "abeyance":
        return "abeyance"
    if name == "lapsed":
        return "lapsed"
    return None


def view(doc: dict, same_area: List[dict], docs: Optional[List[dict]] = None, ix: Optional["LoadIndex"] = None,
         scope: Optional[dict] = None) -> dict:
    area = BY_KEY.get(doc.get("locality") or "")
    read = doc.get("details_checked_at")
    geo = doc.get("geo") or {}
    own = own_position(doc)
    non_residential = mixed_use(doc)
    unit_total = _count(doc.get("units_total"))
    unit_booked = booked(doc)
    valid_unit_bookings = bool(unit_total and unit_booked is not None and unit_booked <= unit_total)
    mixed_bookings = scope.get("mixed_unit_bookings") if scope and scope.get("mixed_counted") else None
    if mixed_bookings is None and non_residential:
        mixed_bookings = {"scope": "registration", "units_total": unit_total,
                          "units_counted": int(unit_total is not None),
                          "units_booked": unit_booked if valid_unit_bookings else None,
                          "booked_of": unit_total if valid_unit_bookings else None,
                          "booked_counted": int(valid_unit_bookings), "registrations": 1,
                          "booked_dated": pagefacts.booked_dated(doc) if valid_unit_bookings else None,
                          "read_on": _day(read) if isinstance(read, datetime) else None}
    return {
        "details": details(doc),
        "buildings": [{k: b.get(k) for k in ("name", "wing", "floors", "units_residential", "units_other", "units_total")}
                      for b in doc.get("buildings") or []],
        # a position only when it was measured on the project and the check put it near the pincode's centre
        "map": {"lat": geo["lat"], "lon": geo["lon"]} if own else None,
        "map_from": geo.get("located_from") if own else None,
        # a street map around the pin, for the hero when the project has no picture (areastats.locmap)
        "location_picture": location_picture(doc),
        # the site from above, year by year and month by month (areastats.fromabove), only at the page's own pin
        "from_above": fromabove_view.public_view(doc, (geo["lat"], geo["lon"]) if own else None),
        # Esri's sharp past pictures at the same pin, about one a year (areastats.esripast): release numbers and dates only
        "esri_past": esripast_view.public_view(doc, (geo["lat"], geo["lon"]) if own else None),
        # what a person saw at the site, dated and signed (areastats.sitevisits): never model-written
        "site_visit": sitevisits.public(doc),
        "checks": checks(doc), "text_checked": bool(doc.get("page_text")),
        "builder": track_record(doc, docs, ix) if docs is not None else None,
        "place": doc.get("place_locality") or None, "taluka": doc.get("taluka") or None,
        "slug": doc.get("page_slug"), "path": paths.project_path(doc), "name": doc.get("name", ""), "regno": doc.get("regno") or doc["_id"],
        "promoter": doc.get("promoter") or None, "pincode": doc.get("pincode") or None,
        "builder_slug": builder_key(doc) or None,
        "area": {"key": area.key, "slug": area.slug, "name": area.name} if area else None,
        "pune_place": {"key": doc["pune_place"], "name": doc.get("pune_place_name")} if doc.get("pune_place") else None,
        "completion_now": _day(doc.get("completion_now")), "completion_at_registration": _day(doc.get("completion_at_registration")),
        "units_total": home_count(doc), "units_booked": booked_homes(doc), "completion_passed": completion_passed(doc),
        # MahaRERA's status when it is a warning (deregistered / in abeyance): the page leads with it; None when Active
        "maharera_status": status_flag(doc),
        "status_read_at": _day(doc.get("maharera_status_at")),
        "stage": stage(doc), "sold_out": sold_out(doc), "extension_only": extension_only(doc),
        # offices or shops only: the page says units, not homes, and shows no flat prices
        # homes, commercial (shops and offices alone), mixed, unknown or plots: the page, its forms and the chat follow it
        "use": use(doc),
        "homes": homes(doc),
        "mixed_use": non_residential, "mixed_unit_bookings": mixed_bookings,
        # what changed, as we read it over time (docs/plan/seo-system.md 8b, H1): MahaRERA shows only today's values
        "booked_readings": [] if mixed_units(doc) else pagefacts.booked_readings(doc),
        "booked_dated": None if mixed_units(doc) else pagefacts.booked_dated(doc), "completion_moves": completion_moves(doc),
        "details_read_at": read.date().isoformat() if isinstance(read, datetime) and doc.get("details_ok") else None,
        "listed_or_updated": _day(doc.get("last_modified")), "maharera_url": doc.get("source_url") or None,
        # the enriched text (model-written from gathered facts, checked) when there is one, else the code-written paragraph
        # from the writer's version 4 on, page_text is its sections (shown under "About"): the paragraph is the code's own then
        "paragraph": (doc.get("page_text") if int(doc.get("page_text_version") or 1) < 4 else None) or paragraph(doc, scope),
        "indexable": searchable(doc),
        # finished (is_old): the page drops its enquiry form and leads with the projects still being built nearby
        "finished": is_old(doc),
        "marketed_name": names(doc)[0], "aliases": names(doc)[1], "page_updated": page_updated(doc),
        # how people search for the page (seo.targets, rank-loop R1): leads the title and H1; the legal name stays in the body
        "search_name": lead(doc, "search_name"),
        # the name the sites printing its MahaRERA number sell it under (seo.marketname): after search_name, before branded_name
        "market_name": lead(doc, "market_name"),
        # the place those sites put it in when it is not ours ("Kharadi" for a Wagholi pincode): the title says both, the page which is which
        "market_place": doc.get("market_place") or None,
        "market_sites": (doc.get("market_read") or {}).get("place_sites") or None,
        # the name with the builder's brand in front when the name lacks it (L4): after the market name, before the marketed name
        "branded_name": branded_name(doc),
        # "People also ask" questions answered from our facts (seo.questions, R4), each with its source and its topic:
        # the topic is what lets the page drop its own question on a topic a real one already covers
        "faq": [{k: f.get(k) for k in ("q", "a", "source", "topic")} for f in doc.get("seo_faq") or []],
        # a search description from facts: the page doctor's (R3, when the page was seen but not clicked) first, measured;
        # else the page writer's one-line summary (enrich.TEXT_VERSION 2)
        # and only one that says what homes there are: with neither, the site writes its own from the page's facts
        "search_description": search_description(doc),
        # the writer's sections under the paragraph: {heading, text}, checked with it (enrich.SECTIONS)
        "sections": (doc.get("page_sections") or []) if doc.get("page_text") and int(doc.get("page_text_version") or 1) < 6 else [],
        # each kind of home's size, as sites state it, with its kind of area (enrich.home_sizes): only the ones the page may state
        "home_sizes": [{k: x.get(k) for k in ("bhk", "low", "high", "kind", "official", "one_site", "sites")} for x in shown_sizes(doc.get("home_sizes"))],
        # the facts taken together (enrich.buyer_read): shown with its date and that it comes from MahaRERA's data
        "read": {k: (doc.get("page_read") or {}).get(k) for k in ("text", "on")} if (doc.get("page_read") or {}).get("text") else None,
        # the points at the top of the page from the writer's version 6 on (enrich.write_points): {heading, text, facts}
        # `facts`: the fact sheet keys the point used, so the site can tell a land point from the code's own (landPoint)
        "points": [{"label": x.get("heading"), "text": x.get("text"), "facts": list(x.get("facts") or [])}
                   for x in doc.get("page_sections") or []]
                  if doc.get("page_text") and int(doc.get("page_text_version") or 1) >= 6 else [],
        "same_promoter": same_promoter(doc, docs, ix) if docs is not None else [],
        "enriched_at": doc["enriched_at"].date().isoformat() if isinstance(doc.get("enriched_at"), datetime) else None,
        # links into other pages say how people search for them (rank-loop R5): search_name, else the marketed name
        "same_area": [{"name": card_name(s), "slug": s["page_slug"], "completion_now": _day(s.get("completion_now"))}
                      for s in same_area],
        "source": "MahaRERA public records",
    }


SAME_PROMOTER = 8


def same_promoter(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> List[dict]:
    """Up to 8 other pages by the same promoter, active (not finished) first: {name, marketed_name, slug, completion_now}."""
    return [{"name": d.get("name", ""), "marketed_name": names(d)[0], "search_name": lead(d, "search_name"), "market_name": lead(d, "market_name"), "branded_name": branded_name(d), "slug": d["page_slug"], "path": paths.project_path(d),
             "completion_now": _day(d.get("completion_now"))} for d in promoter_pages(doc, docs, ix)]


def promoter_pages(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> List[dict]:
    """The records behind same_promoter, in its order."""
    key = promoter_key(doc.get("promoter"))
    if not key:
        return []
    served = ix.served_by_promoter.get(key, []) if ix else [d for d in docs if _served(d) and promoter_key(d.get("promoter")) == key]
    served = sorted(served, key=lambda d: (is_old(d), d.get("name", "")))
    # each one by the page it is shown on: a tower or phase answers 301 to its project's page, and that page linked its own towers
    # (2026-11-10: 275 "Page with redirect" in Search Console, Vanaya's page linking its 6 merged towers back to itself)
    seen = {primary_of(doc, docs, ix).get("page_slug")}
    mine = []
    for d in served:
        p = primary_of(d, docs, ix)
        if p.get("page_slug") and p["page_slug"] not in seen:
            seen.add(p["page_slug"])
            mine.append(p)
    return mine[:SAME_PROMOTER]


def shown_name(d: dict) -> str:
    """The name a project's page leads with, and every link and card into it: how people search for it (seo.targets), else the
    name the sites printing its number sell it under (seo.marketname), else with its brand in front, else its marketed name.
    The owner's own name (Studio, SEO, Names) comes before all of them. The site's lib/site/register.ts displayName is the same
    order: it gets no search or market name while the owner's name is set (`lead`), so it falls to marketed_name, which is it."""
    return owner_name(d) or d.get("search_name") or d.get("market_name") or branded_name(d) or names(d)[0]


def owner_name(d: dict) -> Optional[str]:
    return " ".join((d.get("marketed_name_override") or "").split()) or None


def lead(d: dict, field: str) -> Optional[str]:
    """`search_name` or `market_name` as sent to the site: none while the owner's own name is set, so it leads every page."""
    return None if owner_name(d) else d.get(field) or None


def card_name(d: dict) -> str:
    """The name a project's card in another page's list shows."""
    return shown_name(d)


def _one_per_name(docs: List[dict], doc: dict) -> List[dict]:
    """The first card of each shown name, and none named as the page itself: two registrations of one project that no cluster
    merged showed as "Lodha Camelot" twice with two prices on Godrej Ivara's page (2026-11-13), which reads as a page nobody
    checked. The other stays on its own page and in the area lists."""
    seen = {card_name(doc).strip().lower()}
    out = []
    for d in docs:
        key = card_name(d).strip().lower()
        if key not in seen:
            seen.add(key)
            out.append(d)
    return out


def _similar(doc: dict, docs: List[dict]) -> List[dict]:
    """Other indexable projects in the same area still being built or finished within a year (not `is_old`), the closest
    completion year first. For a finished project the ones still being built come first, soonest possession first, then the
    ones just finished (owner 2026-11-01: its page shows what a buyer can still book instead)."""
    key = "locality" if doc.get("locality") else "pune_place" if doc.get("pune_place") else None
    if key is None:
        return []
    year = int((_day(doc.get("completion_now")) or "0")[:4] or 0)
    others = [d for d in docs if d["_id"] != doc["_id"] and d.get(key) == doc[key] and d.get("page_slug") and indexable(d)
              and not is_old(d)]
    # a shop or office buyer is offered shops and offices, a home buyer never a building with no home in it
    mine = use(doc)
    if mine == COMMERCIAL:
        others = [d for d in others if use(d) in (COMMERCIAL, MIXED)]
    elif mine in (HOMES, MIXED):
        others = [d for d in others if use(d) != COMMERCIAL]
    if is_old(doc):
        today = date.today().isoformat()
        others.sort(key=lambda d: (_day(d.get("completion_now")) < today, _day(d.get("completion_now")), d.get("name", "")))
        return _one_per_name(others, doc)[:SAME_AREA_FINISHED]
    others.sort(key=lambda d: (abs(int(_day(d.get("completion_now"))[:4]) - year) if year else 0, d.get("name", "")))
    return _one_per_name(others, doc)[:SAME_AREA]


def _web_source(src: Any, builders: bool) -> Any:
    """One source of a web fact as a page may show it: a link only for the builder's own site."""
    if not isinstance(src, dict):
        return src
    return {**src, "url": src.get("url") if builders or src.get("official") else None}


def web_public(web: Optional[dict]) -> Optional[dict]:
    """What a project page shows of `web_facts` (areastats.webfacts): the published facts with their sources and the read date;
    never the sites that disagree. Only the builder's site keeps its link: the page calls a linked source "the builder's site",
    which said so of property portals until 2026-11-02 (as profile.public)."""
    if not web or not web.get("facts"):
        return None
    at = web.get("at")
    return {"read_at": at.date().isoformat() if isinstance(at, datetime) else None,
            # value: the number the cautions work from ('homes per acre'); without it a page with land acres answered 500
            "facts": [{**{k: f.get(k) for k in ("key", "label", "value", "text", "official")},
                       "sources": [_web_source(x, bool(f.get("official")) and i == 0) for i, x in enumerate(f.get("sources") or [])]}
                      for f in web["facts"]]}


def group_primary(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> dict:
    """The record a tower group's shared facts are kept on (the doc itself when it is alone or the primary)."""
    want = doc.get("cluster_primary")
    if not want:
        return doc
    return ix.by_id.get(want, doc) if ix else next((d for d in docs if d["_id"] == want), doc)


async def web_facts_for(db, regno: str) -> Optional[dict]:
    """The published web facts for a registration (its tower group's), or None."""
    store = Store(db)
    doc = await store.project((regno or "").strip().upper())
    if doc is None:
        return None
    if doc.get("cluster_primary"):
        doc = await store.project(doc["cluster_primary"]) or doc
    return pagefacts.against_register(web_public(doc.get("web_facts")), pagefacts.filed_floors([doc]))


async def profile_for(db, regno: str) -> Optional[dict]:
    """The public profile (highlights, pictures, floor plans) for a registration (its tower group's), or None."""
    from .profile import public as profile_public
    from . import planlibrary
    store = Store(db)
    doc = await store.project((regno or "").strip().upper())
    if doc is None:
        return None
    if doc.get("cluster_primary"):
        doc = await store.project(doc["cluster_primary"]) or doc
    out = profile_public(doc.get("profile"), doc=doc) or {"plans": [], "photos": [], "highlights": []}
    from app.modules.projectphotos.service import public_photos as manual_project_photos
    manual = await manual_project_photos(db, str(doc["_id"]))
    if manual is not None:
        out["photos"] = manual + await _unhidden(db, str(doc["_id"]), out.get("photos"))
    plans = planlibrary.public(doc)
    out["plans"] = await with_owner_plans(db, str(doc["_id"]), (out.get("plans") or []) + plans)
    return out if out["plans"] or out.get("photos") or out.get("highlights") else None


async def with_owner_plans(db, regno: str, plans: Optional[list]) -> list:
    """A project's plans as its page shows them: the owner's from the photo tool first (projectphotos.public_plans), then the
    builder's and the approved library's, each address once, less any the owner hid, with the master and site plans last. The page,
    the WhatsApp bot (materials) and the project sheet all read this, so a buyer is sent the plans the page shows."""
    from app.modules.projectphotos.plans import SITE_KINDS
    from app.modules.projectphotos.service import public_plans
    out, seen = await public_plans(db, regno), set()
    if plans:
        out += await _unhidden(db, regno, plans)
    out = [p for p in out if p.get("url") and not (p["url"] in seen or seen.add(p["url"]))]
    return sorted(out, key=lambda p: p.get("photo_kind") in SITE_KINDS)


async def _unhidden(db, regno: str, photos: Optional[list]) -> list:
    """The record's own pictures less those the owner hid in the photo tool (projectphotos.hidden_urls)."""
    hidden = (await hidden_urls(db, [regno])).get(regno) or set()
    return [p for p in photos or [] if p.get("url") not in hidden]


def primary_of(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> dict:
    """The page a registration is shown on: its cluster's primary when that one is a page search may list (tower and phase
    pages answer 301 to it, docs/plan/rank-loop.md R0), else its own."""
    want = doc.get("cluster_primary")
    if not want:
        return doc
    p = ix.by_id.get(want) if ix else next((d for d in docs if d["_id"] == want), None)
    return p if p is not None and can_host(p) else doc


def towers(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> List[dict]:
    """Every registration of the project a primary page stands for (towers, phases), its own first: MahaRERA facts each."""
    cid = doc.get("cluster_id")
    if not cid:
        return []
    mine = list(ix.by_cluster.get(cid, [])) if ix else [d for d in docs if d.get("cluster_id") == cid]
    if len(mine) < 2:
        return []
    mine.sort(key=lambda d: (d["_id"] != doc["_id"], _day(d.get("completion_now")) or "9999", d.get("name", "")))
    return [{"regno": d.get("regno") or d["_id"], "name": d.get("name", ""), "completion_now": _day(d.get("completion_now")),
             "completion_at_registration": _day(d.get("completion_at_registration")), "units_total": home_count(d),
             "units_booked": booked_homes(d), "booked_dated": pagefacts.booked_dated(d), "registered_on": _day(d.get("registered_on")),
             "mixed_use": mixed_use(d), "filed_units_total": _count(d.get("units_total")),
             "filed_units_booked": booked(d), "filed_booked_dated": pagefacts.booked_dated(d),
             "units_read_on": _day(d.get("details_checked_at")),
             "maharera_url": d.get("source_url") or None}
            for d in mine]


def project_scope(doc: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> Optional[dict]:
    """The whole project a page stands for when it hosts several registrations (towers, phases): the one place its counts and
    dates are worked out, for the page, its FAQ and opening, the list cards and the fact sheet. None when the page is one
    registration's: a project registered once, or a cluster whose primary cannot host (each registration keeps its own page).

    The page's own record is one of the registrations, so its `units_total`, `units_booked` and `completion_now` are one part's.
    Read alone they said one wing's figures as the project's on 85 of 88 such pages (2026-11-12: Venkatesh Vanaya 168 of 745).
    Homes are summed over the registrations that report a count (a 0 is one that has not reported yet); bookings over those
    that report both, against those registrations' homes (`booked_of`), so "X of Y booked" compares like with like."""
    if doc.get("cluster_primary") or not can_host(doc):
        return None
    rows = towers(doc, docs, ix)
    if len(rows) < 2:
        return None
    counted = [t for t in rows if (t["units_total"] or 0) > 0]
    both = [t for t in counted if t["units_booked"] is not None and t["units_booked"] <= t["units_total"]]
    dates = sorted(t["completion_now"] for t in rows if t["completion_now"])
    today = date.today().isoformat()
    # the newest day any part's count was new, and whether any moved: the parts' counts are filed apart, on the builder's dates
    seen = [t["booked_dated"] for t in both if t.get("booked_dated")]
    booked_dated = {"on": max(s["on"] for s in seen), "changed": any(s["changed"] for s in seen)} if seen else None
    filed_counted = [t for t in rows if t["filed_units_total"] is not None]
    filed_booked = [t for t in filed_counted if t["filed_units_booked"] is not None
                    and t["filed_units_booked"] <= t["filed_units_total"]]
    filed_dates = [t["units_read_on"] for t in filed_booked if t.get("units_read_on")]
    filed_dated = [t["filed_booked_dated"] for t in filed_booked if t.get("filed_booked_dated")]
    mixed_counted = sum(1 for t in rows if t["mixed_use"])
    mixed_bookings = ({"scope": "project", "units_total": sum(t["filed_units_total"] for t in filed_counted) if filed_counted else None,
                       "units_counted": len(filed_counted),
                       "units_booked": sum(t["filed_units_booked"] for t in filed_booked) if filed_booked else None,
                       "booked_of": sum(t["filed_units_total"] for t in filed_booked) if filed_booked else None,
                       "booked_counted": len(filed_booked), "registrations": len(rows),
                       "booked_dated": {"on": max(x["on"] for x in filed_dated), "changed": any(x["changed"] for x in filed_dated)}
                       if filed_dated else None,
                       "read_on": max(filed_dates) if filed_dates else None}
                      if mixed_counted else None)
    return {"registrations": len(rows), "regnos": [t["regno"] for t in rows],
            "units_total": sum(t["units_total"] for t in counted) or None, "units_counted": len(counted),
            "units_booked": sum(t["units_booked"] for t in both) if both else None,
            "booked_of": sum(t["units_total"] for t in both) or None, "booked_counted": len(both), "booked_dated": booked_dated,
            "mixed_counted": mixed_counted, "mixed_unit_bookings": mixed_bookings,
            "completion_first": dates[0] if dates else None, "completion_last": dates[-1] if dates else None,
            # every part's date has passed: only then is the project's "completion date passed"
            "completion_passed": bool(dates) and len(dates) == len(rows) and dates[-1] < today}


async def project_scopes(db) -> Dict[str, dict]:
    """{record id: project_scope} for every page that stands for several registrations, from the shared load: for readers that
    go over every page (the chat's knowledge index) and must say each project's own counts."""
    docs = await Store(db).shared_projects()
    ix = load_index(docs)
    return {d["_id"]: s for d in docs if d.get("cluster_id") and (s := project_scope(d, docs, ix))}


def card_counts(row_doc: dict, scope: Optional[dict]) -> dict:
    """What a list card says about a project that may stand for several registrations: for one, the record's own homes and
    bookings; for several, the whole project's (`registrations` says how many), its earliest filed date as `completion_now` with
    the latest as `possession_to` (a card reads "possession from"), sold out only when every part is, and no stage: the parts
    are at different stages. Spread it after the record's own fields so it wins."""
    if not scope:
        return {"units_total": home_count(row_doc), "units_booked": booked_homes(row_doc)}
    whole_booked = scope["units_booked"] is not None
    out = {"units_total": scope["booked_of"] if whole_booked else scope["units_total"],
           "units_booked": scope["units_booked"] if whole_booked else None, "registrations": scope["registrations"],
           "completion_now": scope["completion_first"], "stage": None,
           "sold_out": whole_booked and scope["booked_counted"] == scope["registrations"] and scope["units_booked"] == scope["booked_of"]}
    if scope["completion_last"] and scope["completion_last"] != scope["completion_first"]:
        out["possession_to"] = scope["completion_last"]
    return out


def cluster_stamps(docs: List[dict]) -> dict:
    """{cluster_id: the newest page_updated of its members}, in one pass (lists call cluster_updated thousands of times)."""
    out: dict = {}
    for d in docs:
        cid = d.get("cluster_id")
        s = page_updated(d) if cid else None
        if s and (cid not in out or s > out[cid]):
            out[cid] = s
    return out


def cluster_updated(doc: dict, docs: List[dict], stamps: Optional[dict] = None) -> Optional[str]:
    """A page's own last change; for a primary, the newest of its members' (a tower read changes the merged page too).
    Pass `stamps` (cluster_stamps) when calling it for many pages."""
    cid = doc.get("cluster_id")
    if not cid:
        return page_updated(doc)
    return (stamps if stamps is not None else cluster_stamps(docs)).get(cid) or page_updated(doc)


# ---- whole-register figures, worked out once per shared load ----------------------------------------------------------------
# Store.shared_projects hands every public request the same list of ~13k records for SHARED_SECONDS. What is worked out over
# all of it (which records host a page, each builder's and promoter's records, the cluster dates, the area price floors, a
# list's rows) is the same for every request in that time. Working it out again per request held the API's one event loop for
# a second or more per list and ~150 ms per project page on the VM: a crawl reading the area sitemaps kept project pages past
# the site's 5 s wait, and Google was answered 500 for 1 in 12 of them (2026-11-08). Kept for the current list only; the
# shared list is read-only, so the figures hold as long as it does.
_LOAD: Dict[str, Any] = {"docs": None, "memo": {}}


def forget_load() -> None:
    """Let the kept figures go (the shared list is about to be read again: newsroom Store.shared_projects, via app/wiring.py)."""
    _LOAD["docs"], _LOAD["memo"] = None, {}


def per_load(docs: List[dict], key: Tuple, build: Callable[[], Any]) -> Any:
    """`build()` once for this list of records (by identity: the shared load), then the same answer until the list changes."""
    if _LOAD["docs"] is not docs:
        _LOAD["docs"], _LOAD["memo"] = docs, {}
    memo = _LOAD["memo"]
    if key not in memo:
        memo[key] = build()
    return memo[key]


def path_index(docs: List[dict]) -> Dict[str, str]:
    """{page slug: its final address} for every project page in the load, old slugs too (`addresses`, once per load):
    core.paths.fill_project_paths gives lists their links from it."""
    return per_load(docs, ("path_index",), lambda: addresses(docs))


async def with_paths(db, data: Any) -> Any:
    """`data` with every project it names by slug alone given its address, so the site links /pune/<place>/<slug> and never the
    /projects/<slug> that only forwards (core.paths.fill_project_paths)."""
    return paths.fill_project_paths(data, path_index(await Store(db).shared_projects()))


@dataclass
class LoadIndex:
    """The shared load looked up by what project pages ask of it, each list in the load's own order (the scans it replaces)."""
    by_id: Dict[str, dict]
    hosted: set
    by_builder: Dict[str, List[dict]]
    served_by_promoter: Dict[str, List[dict]]
    by_cluster: Dict[str, List[dict]]
    by_area: Dict[Tuple[str, Any], List[dict]]
    stamps: dict


def _build_index(docs: List[dict]) -> LoadIndex:
    ix = LoadIndex(by_id={}, hosted=set(), by_builder={}, served_by_promoter={}, by_cluster={}, by_area={}, stamps=cluster_stamps(docs))
    for d in docs:
        ix.by_id.setdefault(d["_id"], d)   # the first, as next() over the list found it
        if can_host(d):
            ix.hosted.add(d["_id"])
        ix.by_builder.setdefault(builder_key(d), []).append(d)
        if _served(d):
            ix.served_by_promoter.setdefault(promoter_key(d.get("promoter")), []).append(d)
        if d.get("cluster_id"):
            ix.by_cluster.setdefault(d["cluster_id"], []).append(d)
        for field in ("locality", "pune_place"):
            if d.get(field):
                ix.by_area.setdefault((field, d[field]), []).append(d)
    return ix


def load_index(docs: List[dict]) -> LoadIndex:
    """The index of the shared load (Store.shared_projects), built once per load. Only for that list: other callers' lists may
    change between calls."""
    return per_load(docs, ("index",), lambda: _build_index(docs))


_LAND_FACTS = {"homes_per_acre", "land_acres", "open_space_pct"}
_LAND_WORDS = re.compile(r"\bacres?\b|\bopen space\b", re.I)


def _without_land_words(out: dict) -> None:
    """The plot's figures are held back as impossible (landview.project_land), so words written from them go too."""
    def says(*texts) -> bool:
        return any(_LAND_WORDS.search(str(t)) for t in texts if t)

    out["points"] = [x for x in out.get("points") or []
                     if not (_LAND_FACTS & set(x.get("facts") or []) or says(x.get("label"), x.get("text")))]
    out["sections"] = [x for x in out.get("sections") or [] if not says(x.get("heading"), x.get("text"))]
    if says((out.get("read") or {}).get("text")):
        out["read"] = None
    if says(out.get("search_description")):
        out["search_description"] = None


def _without_home_words(out: dict) -> None:
    """Words written about shops and offices before the writer knew the difference call them homes: they are not shown."""
    def says(*texts) -> bool:
        return any(says_homes(str(t)) for t in texts if t)

    out["points"] = [x for x in out.get("points") or [] if not says(x.get("label"), x.get("text"))]
    out["sections"] = [x for x in out.get("sections") or [] if not says(x.get("heading"), x.get("text"))]
    if says((out.get("read") or {}).get("text")):
        out["read"] = None


def _area_of(doc: dict) -> tuple:
    """(field, display name) of the area a page's rate is for: its Pune place when it has one, else its locality."""
    if doc.get("pune_place"):
        return "pune_place", doc.get("pune_place_name") or doc["pune_place"]
    if doc.get("locality"):
        area = BY_KEY.get(doc["locality"])
        return "locality", area.name if area else doc["locality"]
    return None, None


area_of = _area_of   # the area a page is compared within: its rate, its stars, and the land-sheet worklist's areas


# ---- how it compares (docs/plan/maharera-sheets.md; areastats.stars places, this works the measures out) ------------------
def builder_kept(key: str, docs: List[dict], ix: Optional["LoadIndex"] = None) -> dict:
    """The builder's date record (`delivery`) over its projects, once per shared load."""
    return per_load(docs, ("delivery", key), lambda: delivery(builder_projects(key, docs, ix)))


def members(d: dict, docs: List[dict], ix: Optional["LoadIndex"] = None) -> List[dict]:
    """The records a page stands for: its project's registrations when it hosts several (project_scope), else itself."""
    if project_scope(d, docs, ix) is None:
        return [d]
    cid = d["cluster_id"]
    return list(ix.by_cluster.get(cid, [d])) if ix else [x for x in docs if x.get("cluster_id") == cid]


def _months_since(day: str, today: date) -> int:
    r = date.fromisoformat(day)
    return (today.year - r.year) * 12 + today.month - r.month - (1 if today.day < r.day else 0)


def pace(regs: List[dict], today: date) -> Optional[dict]:
    """Selling pace: the share of homes booked a year since registration, {per_year, booked, of, months}. Over the registrations
    that report homes and bookings and their registration date, weighted by homes and age (a part of 100 homes counts for less
    than one of 1,000); each counted as at least PACE_MIN_MONTHS old, so a launch's first weeks do not read as a race. None
    without such a registration."""
    num = den = of = 0
    oldest: Optional[int] = None
    for m in regs:
        total, b, reg = home_count(m), booked_homes(m), _day(m.get("registered_on"))
        if not total or b is None or b > total or not reg:
            continue
        months = _months_since(reg, today)
        num, of = num + b, of + total
        den += total * max(months, definitions.PACE_MIN_MONTHS) / 12
        oldest = months if oldest is None else max(oldest, months)
    if not den:
        return None
    return {"per_year": num / den, "booked": num, "of": of, "months": max(oldest or 0, 0)}


def date_kept(regs: List[dict], today: date) -> Tuple[Optional[int], Optional[str]]:
    """(months, None): the most any registration moved its filed date later since registration, net of MahaRERA's 2026 blanket
    extension (months_later), over the registrations with both dates registered at least LAUNCH_DAYS ago; (None, reason)
    otherwise: 'too_new' when only a newer one has the dates, else 'no_figure'. A date a few months old has had no time to move."""
    cut = (today - timedelta(days=definitions.LAUNCH_DAYS)).isoformat()
    moved: List[int] = []
    young = False
    for m in regs:
        reg = _day(m.get("registered_on"))
        if not (_day(m.get("completion_now")) and _day(m.get("completion_at_registration")) and reg):
            continue
        if reg > cut:
            young = True
            continue
        x = months_later(m)
        if x is not None:
            moved.append(x)
    if moved:
        return max(moved), None
    return None, "too_new" if young else "no_figure"


def project_measures(d: dict, docs: List[dict], ix: Optional["LoadIndex"], sheets: Dict[str, dict], today: date) -> dict:
    """What "How it compares" sets beside the area for one page: {key: (value, reason)} for the four project rows (values
    rounded as the page says them, so a tie on the page is a tie in the order), its whole land figures and its builder."""
    regs = members(d, docs, ix)
    land = landview.project_land(regs, sheets, d.get("regno") or d["_id"])
    if land is None:
        space = room = (None, "no_figure")
    elif not landview.whole(land):
        space = room = (None, "not_every_registration_read")
    else:
        space = (land["open_space_per_home_sqm"], None if land["open_space_per_home_sqm"] is not None else "no_figure")
        room = (land["homes_per_acre"], None if land["homes_per_acre"] is not None else "no_figure")
    p = pace(regs, today)
    # a project of few homes says its count and is not ranked: one sale in 3 homes is no pace (definitions.COMPARE_MIN_HOMES)
    selling = ((None, "few_homes") if p["of"] < definitions.COMPARE_MIN_HOMES else (round(100 * p["per_year"]), None)) if p \
        else (None, "no_figure")
    return {"open_space": space, "room": room, "date_kept": date_kept(regs, today),
            "selling_pace": selling, "pace": p,
            "land": land if landview.whole(land) else None, "builder": builder_key(d), "cluster": d.get("cluster_id")}


def compare_pool(area_docs: List[dict], docs: List[dict], ix: Optional["LoadIndex"], today: date) -> List[dict]:
    """The area's projects "How it compares" sets a page beside: each project once (a group's primary or a record alone), homes,
    with a page, not finished (project_old: a finished project is neither rated nor compared with)."""
    return [d for d in area_docs if not d.get("cluster_primary") and homes(d) and in_register(d)
            and not project_old(d, project_scope(d, docs, ix), today)]


def area_measures(field: str, value: Any, docs: List[dict], ix: Optional["LoadIndex"], sheets: Dict[str, dict],
                  today: date) -> Dict[str, dict]:
    """{record id: project_measures} over the area's compare_pool, once per shared load, day and sheet read: every page of the
    area asks for the same, and working it out per page view would scan the area each time."""
    def build() -> Dict[str, dict]:
        area_docs = ix.by_area.get((field, value), []) if ix else [d for d in docs if d.get(field) == value]
        return {d["_id"]: project_measures(d, docs, ix, sheets, today) for d in compare_pool(area_docs, docs, ix, today)}
    return per_load(docs, ("measures", field, value, today, landview.version()), build)


def _kept_share(rec: dict) -> Optional[int]:
    """The share (percent) of a builder's projects with both dates that kept their filed date; None without a record."""
    if not rec.get("record_ok") or not rec.get("with_dates"):
        return None
    return round(100 * (rec["with_dates"] - rec["moved_later"]) / rec["with_dates"])


def _first_upper(text: str) -> str:
    """The first letter only: str.capitalize() lowers the rest, and the page read "(maharera added 4 months)" (2026-12-22)."""
    return text[:1].upper() + text[1:]


def _months_text(m: int, extension: int = 0) -> str:
    if m == 0 and extension:
        return f"builder has not moved it (MahaRERA added {extension} months)"
    return "not moved" if m == 0 else f"moved {m} month{'s' if m != 1 else ''} later"


def compare_stars(doc: dict, scope: Optional[dict], docs: List[dict], ix: Optional["LoadIndex"], sheets: Dict[str, dict],
                  today: date) -> Optional[dict]:
    """"How it compares with other {place} projects" (CompareStars): the page beside the other projects in its area on open
    space a home, homes an acre, its filed date kept, selling pace and its builder's record. None for offices or shops and for a
    finished project; a row has no stars with fewer than COMPARE_MIN peers that have the figure (areastats.stars)."""
    if not homes(doc) or project_old(doc, scope, today):
        return None
    field, place = _area_of(doc)
    if not field:
        return None
    measures = area_measures(field, doc[field], docs, ix, sheets, today)
    mine = measures.get(doc["_id"]) or project_measures(doc, docs, ix, sheets, today)
    others = [m for k, m in measures.items() if k != doc["_id"] and not (doc.get("cluster_id") and m["cluster"] == doc["cluster_id"])]
    every = [mine, *others]

    def values(key: str, among: List[dict]) -> List[Any]:
        return [m[key][0] for m in among if m[key][0] is not None]

    def middle(key: str) -> Optional[float]:
        xs = values(key, every)
        return median(xs) if xs else None

    rows = []
    v, why = mine["open_space"]
    sqft = (mine["land"] or {}).get("open_space_per_home_sqft")
    med = middle("open_space")
    rows.append(stars.row("open_space", v, values("open_space", others), f"{v:g} m² ({sqft} sq ft) a home" if v is not None else None,
                          why, f"The middle {place} project: {med:.1f} m² a home" if med is not None else None))
    v, why = mine["room"]
    med = middle("room")
    rows.append(stars.row("room", v, values("room", others), f"{v} homes an acre" if v is not None else None, why,
                          f"The middle {place} project: {round(med)} homes an acre" if med is not None else None))
    v, why = mine["date_kept"]
    med = middle("date_kept")
    # registered under a year ago: how far its date moved is still a fact, only too early to set beside the others
    young = [x for m in members(doc, docs, ix) if (x := months_later(m)) is not None] if why == "too_new" else []
    date_regs = members(doc, docs, ix)
    ext = max((extension_months(m) for m in date_regs if extension_only(m)), default=0)
    young_ext = max((extension_months(m) for m in date_regs if extension_only(m)), default=0) if young else 0
    rows.append(stars.row("date_kept", v, values("date_kept", others),
                          (_first_upper(_months_text(v, ext)) + ("" if v == 0 and ext else " since registration")) if v is not None else None, why,
                          f"The middle {place} project: {_months_text(round(med))}" if med is not None else None,
                          figure_text=(_first_upper(_months_text(max(young), young_ext)) + ("" if max(young) == 0 and young_ext else " since registration")) if young else None))
    v, why = mine["selling_pace"]
    med = middle("selling_pace")
    p = mine["pace"] or {}
    rows.append(stars.row("selling_pace", v, values("selling_pace", others),
                          f"{v}% of its homes booked a year ({p.get('booked')} of {p.get('of')} so far)" if v is not None else None,
                          why, f"The middle {place} project: {round(med)}% a year" if med is not None else None,
                          figure_text=f"{p.get('booked')} of {p.get('of')} homes booked so far" if why == "few_homes" else None))
    key = mine["builder"]
    rec = builder_kept(key, docs, ix) if key else {}
    v = _kept_share(rec) if key else None
    theirs = [s for k in sorted({m["builder"] for m in others if m["builder"]} - {key})
              if (s := _kept_share(builder_kept(k, docs, ix))) is not None]
    med = median(theirs + ([v] if v is not None else [])) if theirs or v is not None else None
    kept = rec.get("with_dates", 0) - rec.get("moved_later", 0) if rec else 0
    rows.append(stars.row("builder_record", v, theirs,
                          f"{kept} of {rec.get('with_dates')} of its Pune projects kept their date" if v is not None else None,
                          "builder_few_projects" if key else "no_figure",
                          f"The middle builder in {place}: {round(med)}% kept their date" if med is not None else None,
                          figure_text=(f"{kept} of {rec['with_dates']} of its Pune projects kept their date"
                                       if rec.get("with_dates") else None)))
    return stars.block(place, field, doc[field], scope, doc.get("regno") or doc["_id"], today.isoformat(), rows)


def area_land(doc: dict, docs: List[dict], ix: Optional["LoadIndex"], sheets: Dict[str, dict], today: date) -> Optional[dict]:
    """The area's middle project with a land sheet (MahaReraLand.area), once COMPARE_MIN projects there have the figure."""
    field, place = _area_of(doc)
    if not field or not homes(doc):
        return None
    lands = [m["land"] for m in area_measures(field, doc[field], docs, ix, sheets, today).values() if m["land"]]
    out = landview.area_land(lands)
    return {"place": place, **out} if out else None


def complaints_view(regs: List[dict], main_regno: Optional[str] = None) -> Optional[dict]:
    """MahaRERA complaints as a page would say them (ProjectComplaints): the whole project's when every registration was read,
    else one registration's: the page's own, or the first that was read. `regno` and `registered_on` are that registration's, so
    the page never prints one registration's complaints under another's number (Kohinoor Riverdale printed Phase II's 7 under
    P52100056021, 2026-12-22). For the whole project `regno` is None and the date is the first registration's. Public counts only;
    never names, contacts or complaint text."""
    read = [r for r in regs if isinstance(r.get("maharera_complaints"), dict)]
    if not read:
        return None
    whole = len(regs) > 1 and len(read) == len(regs)
    if not whole:
        read = sorted(read, key=lambda r: (r.get("regno") or r["_id"]) != main_regno)[:1]
    c = [r["maharera_complaints"] for r in read]
    bk = [booked(r) for r in read]
    days = [x.date().isoformat() for r in read if isinstance(x := r.get("complaints_read_at"), datetime)]
    since = [_day(r.get("registered_on")) for r in read]
    return {"scope": "project" if whole else "registration",
            "regno": None if whole else read[0].get("regno") or read[0]["_id"],
            "registered_on": min(since) if all(since) else None, **{k: sum(int(x.get(k) or 0) for x in c) for k in
                                                                ("count", "decided", "heard", "other")},
            "read_on": max(days) if days else None, "booked": sum(bk) if all(b is not None for b in bk) else None}


def takes_interest(doc: dict) -> bool:
    """A buyer may express interest in it (tracking/eoi.py): registered, no warning on the registration and not long finished."""
    return in_register(doc) and not status_flag(doc) and not is_old(doc)


async def interest_project(db, slug: str) -> Optional[dict]:
    """{slug, name, regno} of the page a buyer expresses interest in, or None when there is no such page or it takes none."""
    projects = Store(db).projects
    doc = await projects.find_one({"page_slug": slug}) or await projects.find_one({"old_slugs": slug})
    if doc is None or not takes_interest(doc):
        return None
    return {"slug": doc["page_slug"], "name": names(doc)[0], "regno": doc.get("regno") or doc["_id"]}


async def chat_brief(db, slug: str) -> Optional[dict]:
    """A project page as the website chat sees it: the name shown on the page, its area, the MahaRERA number and the page's own
    paragraph. One record is read, never the whole register (a chat message must stay cheap). None when the slug is not a page."""
    projects = Store(db).projects
    doc = await projects.find_one({"page_slug": slug}) or await projects.find_one({"old_slugs": slug})   # a renamed page's old address
    if doc is None or not in_register(doc):
        return None
    slug = doc["page_slug"]
    area = BY_KEY.get(doc.get("locality") or "")
    # a page for several registrations: its group's records only (a handful), so the chat says the whole project's counts
    group = [d async for d in Store(db).projects.find({"cluster_id": doc["cluster_id"]})] if doc.get("cluster_id") else []
    return {"slug": slug, "name": names(doc)[0], "regno": doc.get("regno") or doc["_id"],
            "url": brand.site() + paths.project_path(doc),
            "area": area.name if area else (doc.get("pune_place_name") or None),
            "paragraph": paragraph(doc, project_scope(doc, group) if group else None), "use": project_use(group or [doc]),
            "takes_interest": takes_interest(doc)}


async def page_links(db, slugs: List[str]) -> Dict[str, dict]:
    """{slug: {name, url}} for the project pages these addresses name (a renamed page's old address too), in one read: Studio's
    message list names each conversation's project (owner 2026-12-06: "messages don't have the link of projects")."""
    want = list(dict.fromkeys(s for s in slugs if s))
    if not want:
        return {}
    out: Dict[str, dict] = {}
    async for doc in Store(db).projects.find({"$or": [{"page_slug": {"$in": want}}, {"old_slugs": {"$in": want}}]}):
        if not in_register(doc) or not doc.get("page_slug"):
            continue
        link = {"name": names(doc)[0], "url": brand.site() + paths.project_path(doc)}
        for s in [doc["page_slug"], *(doc.get("old_slugs") or [])]:
            if s in want:
                out.setdefault(s, link)
    return out


async def project_page(db, slug: str, now: Optional[datetime] = None) -> Optional[dict]:
    """The page for a slug. A tower's slug gets its project's primary page, whose own slug the frontend redirects to (301).
    `now` is for the prices' freshness (tests); the clock otherwise."""
    store = Store(db)
    # a page whose place word was wrong ("96-arrcade-kharadi") keeps its old address, and the frontend redirects it to the new one
    doc = await store.projects.find_one({"page_slug": slug}) or await store.projects.find_one({"old_slugs": slug})
    if doc is None or not in_register(doc):
        return None
    docs = await store.shared_projects()   # ~13k records: the same-area list and the builder's track record
    ix = load_index(docs)                    # looked up, not scanned, per page (see per_load)
    doc = primary_of(doc, docs, ix)
    key = "locality" if doc.get("locality") else "pune_place"
    peers = [d for d in ix.by_area.get((key, doc[key]), []) if not d.get("cluster_primary")] if doc.get(key) else []
    similar = _similar(doc, peers)
    scope = project_scope(doc, docs, ix)
    out = view(doc, similar, docs, ix, scope)
    out["towers"] = towers(doc, docs, ix)
    out["project"] = scope
    out["use"] = project_use(members(doc, docs, ix))   # the whole project's: homes in one registration, shops in another
    out["homes"] = out["use"] not in (COMMERCIAL, PLOTS)
    if out["use"] == COMMERCIAL:
        # shops and offices alone: nothing is "combined with homes", and the filed counts are the units' own
        out["mixed_use"], out["mixed_unit_bookings"] = False, None
        if not scope:
            total = _count((doc.get("building_totals") or {}).get("units_other")) or _count(doc.get("units_total"))
            sold = booked(doc)
            out["units_total"] = total
            out["units_booked"] = sold if total and sold is not None and sold <= total else None
    out["page_updated"] = cluster_updated(doc, docs, ix.stamps)
    group = group_primary(doc, docs, ix)
    # a count on the builder's or a property site said with its scope: the whole project's, or this registration's
    # less any fact MahaRERA's filed buildings disprove (a floor count far from the tallest tower filed)
    filed = [doc, *(ix.by_cluster.get(doc.get("cluster_id"), []) if ix and doc.get("cluster_id") else [])]
    out["web_facts"] = pagefacts.with_scope(pagefacts.against_register(web_public(group.get("web_facts")), pagefacts.filed_floors(filed)),
                                            out["details"])
    from .profile import public as profile_public
    from . import planlibrary
    # no AI pictures on any page (owner 2026-11-04); they stay on the record
    out["profile"] = profile_public(group.get("profile"), doc=group)
    from app.modules.projectphotos.service import public_photos as manual_project_photos
    manual = await manual_project_photos(db, str(group["_id"]))
    if manual is not None:
        profile = out["profile"] or {"plans": [], "photos": [], "highlights": []}
        profile["photos"] = manual + await _unhidden(db, str(group["_id"]), profile.get("photos"))
        out["profile"] = profile
    approved_plans = planlibrary.public(group)
    profile = out["profile"] or {"plans": [], "photos": [], "highlights": []}
    profile["plans"] = await with_owner_plans(db, str(group["_id"]), (profile.get("plans") or []) + approved_plans)
    if out["profile"] or profile["plans"]:
        out["profile"] = profile
    out["plans_3d"] = plans3d.public(group.get("plans_3d"))   # 3D drawings of its checked floor plans
    from .prices import homes_only, ideas, public as prices_public, starts   # asked prices per home size, from the builder's site or two sites
    # the area's records, each project once (its group's primary record): its prices for the rate and the usual band per size
    field, place = _area_of(doc)
    mine = doc.get("cluster_primary") or doc["_id"]
    area_docs = ix.by_area.get((field, doc[field]), []) if field else []
    others = [d for d in area_docs if not d.get("cluster_primary") and d["_id"] != mine and d.get("prices")]
    selling = one_price_each([d for d in others if not is_old(d, (now or datetime.now(timezone.utc)).date())])
    # the bands buyers read are on one footing, all inclusive (prices.all_in); the floor below keeps the prices as read
    area_bands = priceidea.area_bands(starts(d.get("prices"), now, on_all_in=True) for d in selling)
    # an overall price far under the area's cheapest homes is a studio's, an office's or a booking amount (VJ IndiLife's "35 Lacs*
    # Onwards", headed "Studio Apartments, Office Space" on the site, read as "Homes from ₹35 L", 2026-11-03)
    floor = priceidea.overall_floor(priceidea.area_bands(starts(d.get("prices"), now) for d in selling))
    out["prices"] = homes_only(prices_public(group.get("prices"), now), floor)
    # the compare list: each other project's lowest published price and the sizes it is priced for
    for row, s in zip(out["same_area"], similar):
        shown = homes_only(prices_public(s.get("prices"), now), floor)
        row.update(pagefacts.card_price(shown))   # the price as quoted, whether it is all in, and on the all-in footing
        row["bhk"] = pagefacts.sizes_label(shown)
    # a project an agent sells leads its own page with the agent's sheet, so its card says the same: Lodha Camelot's card on Godrej
    # Ivara's page said "4 BHK from ₹2.6 Cr" from the sites while its page and the hot banner said "3 & 4 BHK from ₹2.25 Cr" (2026-11-27)
    await agent_prices(db, out["same_area"], similar, ix)
    # a project 90% or more booked leads with similar projects that still sell (areastats.alternatives); only while it is being built
    out["alternatives"] = None if is_old(doc, (now or datetime.now(timezone.utc)).date()) or not homes(doc) else await _alternatives(
        db, doc, scope, out, peers, docs, ix, now, lambda d: homes_only(prices_public(d.get("prices"), now), floor))
    # the builder's other projects the same way, from their size rows only: they may be in another area, whose overall prices
    # this area's floor cannot judge (a studio or booking amount read as "Homes from")
    for row, s in zip(out["same_promoter"], promoter_pages(doc, docs, ix)):
        shown = prices_public(s.get("prices"), now)
        sized = {**shown, "rows": [r for r in shown["rows"] if r.get("bhk") != "All homes"]} if shown else None
        row.update(pagefacts.card_price(sized))
        row["bhk"] = pagefacts.sizes_label(sized)
    out["area_rate"] = pagefacts.area_rate(place, (prices_public(d.get("prices"), now) for d in one_price_each(others)))
    # this project beside the rest of its area: booked share and date move (the area's records, each project once)
    neighbours = [d for d in area_docs if not d.get("cluster_primary") and d["_id"] != mine]
    # the comparison is one record's booked share and date move: for a page of several registrations it would set one part
    # beside the area as if it were the project, so it is left out there
    out["area_compare"] = None if scope else area_compare(doc, neighbours, place, (now or datetime.now(timezone.utc)).date())
    # the rounded price idea (areastats.priceidea): the sizes one site prices, and the area's usual band per size
    own = group.get("prices")
    read = (own or {}).get("at")
    out["price_idea"] = priceidea.view(ideas(own, now), area_bands, place, read.date().isoformat() if isinstance(read, datetime) else None,
                                       priceidea.sizes_said(group))
    if out["price_idea"] and out["prices"]:
        # where each published size's starting price sits among the area's, and whether its size or rate says why
        out["price_idea"]["position"] = priceidea.position(
            out["prices"]["rows"], [starts(d.get("prices"), now, on_all_in=True) for d in selling],
            [(prices_public(d.get("prices"), now) or {}).get("rows") or [] for d in selling])
    if not out["homes"]:
        # offices or shops: a flat price read under the whole project's name is its homes' price (Ganga Altus Building G showed
        # "2 & 3 BHK from ₹85 L"), and an area's rate or booked share is about homes
        out["prices"] = out["price_idea"] = out["area_rate"] = out["area_compare"] = None
        out["home_sizes"] = []
    # homes booked lately: summed over the registrations for a project in several (each keeps its own dated readings)
    sales_regs = [r for r in members(doc, docs, ix) if booked_homes(r) is not None]
    out["sales"] = pagefacts.sales_of(sales_regs) if scope else (pagefacts.sales(doc) if sales_regs else None)
    out["commute"] = pagefacts.commute(out["map"])
    # MahaRERA's land sheets (landsheet, read by a person past the captcha): the land block, the roads at the plot, and the page
    # beside its area (How it compares). Read whole once a minute (landview.all_sheets), never per page.
    today = (now or datetime.now(timezone.utc)).date()
    sheets = await landview.all_sheets(db)
    regs = members(doc, docs, ix)
    land = landview.project_land(regs, sheets, out["regno"])
    if land is not None and landview.whole(land):
        land["area"] = area_land(doc, docs, ix, sheets, today)
    out["maharera_land"] = land
    plotted = bool(land and land.get("plotted")) or "plotted" in str(doc.get("project_type") or "").lower()
    out["plotted"] = plotted
    if plotted:
        out["homes"], out["use"] = False, PLOTS
        out["prices"] = out["price_idea"] = out["area_rate"] = None
        out["home_sizes"] = []
        out["search_description"] = None
        out["paragraph"] = f"{names(doc)[0]} is a plotted layout registered with MahaRERA."
        out["sections"] = out["points"] = []
        # the page's own web facts, read here: `web` was first set below, so every plotted page answered 500 (2026-12-18)
        web = out["web_facts"]
        out["web_facts"] = None if not web else {**web, "facts": [f for f in web.get("facts") or [] if f.get("key") != "land_acres"]}
    if land is not None and land.get("land_held"):
        _without_land_words(out)
    if out["use"] == COMMERCIAL:
        _without_home_words(out)
    out["roads"] = landview.roads(regs, sheets, out["regno"])
    out["sheet_facts"] = landview.page_facts(regs, sheets)
    out["compare_stars"] = compare_stars(doc, scope, docs, ix, sheets, today)
    # a home count in the writer's words that no registration of the page has is older than the record, or a slip: left out
    totals = [(scope or {}).get("units_total"), (scope or {}).get("booked_of"), (land or {}).get("homes"),
              *(home_count(r) or _count(r.get("units_total")) for r in regs),
              # the filed total is the page's own only for homes and shops together; Palm Drive files 200 and has 106 homes
              *(_count(r.get("units_total")) for r in regs if mixed_units(r))]
    out["points"] = [x for x in out["points"] if any(f == "web_homes_total" for f in x["facts"])
                     or not readcheck.another_home_count(f"{x['label']}. {x['text']}", totals)]
    if readcheck.another_home_count(out["search_description"], totals):
        out["search_description"] = None
    if out["read"]:   # stored words, checked against the figures this view shows
        pace = next((r for r in (out["compare_stars"] or {}).get("rows") or [] if r["key"] == "selling_pace"), None)
        mixed = out.get("mixed_unit_bookings") or {}
        counts = [(scope["units_booked"], scope["booked_of"]) if scope else (out["units_booked"], out["units_total"]),
                  (mixed.get("units_booked"), mixed.get("booked_of"))]
        if not readcheck.agrees(out["read"]["text"], counts=counts,
                                places=(_area_of(doc)[1], doc.get("pune_place_name"), (out.get("area") or {}).get("name")), pace=pace):
            out["read"] = None
    if definitions.COMPLAINTS_SHOWN:   # read and kept; the key is absent while the switch is off
        out["complaints"] = complaints_view(regs, out["regno"])
    web = out["web_facts"]
    if land is not None and web:
        # MahaRERA's filed land wins over a site's (webfacts promises it): one figure per page
        drop = {"land_acres"} | ({"open_space_pct"} if land["open_space_pct"] is not None else set())
        facts = [f for f in web.get("facts") or [] if f.get("key") not in drop]
        out["web_facts"] = {**web, "facts": facts} if facts else None
    from .cautions import cautions   # 'Check before you book' (docs/plan/project-pages.md)
    # the sites' land still serves the density line when MahaRERA's covers only one registration of several
    out["cautions"] = cautions(doc, out["towers"], web, land=land)
    try:   # the neighbourhood guide nearest the project (rank-loop R5): a link both ways
        from .hubs import near_guide
        out["near_guide"] = await near_guide(db, doc)
    except Exception:
        out["near_guide"] = None
    # one tower of a project marketed under several registrations (Lodha Camelot): name it and link the whole project, only
    # when that project is live on a public page (agentprojects.groups.public_group; drafts never show)
    from app.modules.agentprojects.groups import public_group
    out["group"] = _group_at_final_address(await public_group(db, out["regno"]), docs, ix)
    return out


def _group_at_final_address(group: Optional[dict], docs: List[dict], ix: "LoadIndex") -> Optional[dict]:
    """The marketed project's link at its page's final address: its catalog address (/projects/lodha-camelot) answers 308 to the
    register page of its registrations (docs/plan/one-project-one-page.md 1e), so the link names that page under its place."""
    if not group or not str(group.get("path") or "").startswith(paths.OLD_PROJECT_ROOT + "/"):
        return group
    for regno in group.get("regnos") or []:
        d = ix.by_id.get(regno)
        home = primary_of(d, docs, ix) if d is not None else None
        if home is not None and home.get("page_slug") and paths.project_place(home):
            return {**group, "path": paths.project_path(home)}
    return group


def _alt_card(d: dict, docs: List[dict], ix: "LoadIndex", price_of: Callable[[dict], Optional[dict]], near: bool) -> dict:
    """One card of the alternatives block: the whole project's counts and date (card_counts), its lowest price and sizes."""
    shown = price_of(d)
    counts = card_counts(d, project_scope(d, docs, ix))
    share = alternatives.share(counts["units_total"], counts["units_booked"])
    return {"name": card_name(d), "slug": d["page_slug"], "path": paths.project_path(d), "bhk": pagefacts.sizes_label(shown),
            **pagefacts.card_price(shown), "completion_now": counts.get("completion_now") or _day(d.get("completion_now")),
            "units_total": counts["units_total"], "units_booked": counts["units_booked"],
            "sold_out": counts["sold_out"] if "sold_out" in counts else sold_out(d),
            "booked_pct": share_pct(share, 1) if share is not None else None, "near": near,
            "area": d.get("pune_place_name") or (BY_KEY[d["locality"]].name if d.get("locality") in BY_KEY else None)}


async def _alternatives(db, doc: dict, scope: Optional[dict], out: dict, peers: List[dict], docs: List[dict], ix: "LoadIndex",
                        now: Optional[datetime], price_of: Callable[[dict], Optional[dict]]) -> Optional[dict]:
    """{booked_pct, area, cards} when the project is 90% or more booked (or sold out), else None. The cards come from its own
    area first, then the places next to it, so a buyer who came for a sold-out project still finds homes nearby. `price_of`
    is a record's published prices as the page's other cards show them (homes only, under the area's floor)."""
    counts = card_counts(doc, scope)
    sold = counts["sold_out"] if "sold_out" in counts else sold_out(doc)
    if not alternatives.shows(counts["units_total"], counts["units_booked"], sold):
        return None
    share = alternatives.share(counts["units_total"], counts["units_booked"])
    today = (now or datetime.now(timezone.utc)).date()

    def ok(d: dict) -> bool:
        return (d["_id"] != doc["_id"] and not d.get("cluster_primary") and bool(d.get("page_slug")) and indexable(d)
                and not is_old(d, today) and homes(d))

    own = _one_per_name([d for d in peers if ok(d)], doc)
    cards = [_alt_card(d, docs, ix, price_of, False) for d in own]
    me = {"bhk": pagefacts.sizes_label(out.get("prices")), **pagefacts.card_price(out.get("prices")),
          "completion_now": counts.get("completion_now") or _day(doc.get("completion_now"))}
    picked = alternatives.pick(me, cards)
    if len(picked) < alternatives.CARDS:
        seen = {d["_id"] for d in own}
        near = [d for k in alternatives.near_places(doc.get("pune_place"))
                for d in ix.by_area.get(("pune_place", k), []) if ok(d) and d["_id"] not in seen]
        more = [_alt_card(d, docs, ix, price_of, True) for d in _one_per_name(near, doc)]
        picked = alternatives.pick(me, cards + more)
    # an agent's live sheet is the card's price, as on the other lists (agent_prices); the rows were picked on the sites' prices
    by_slug = {d["page_slug"]: d for d in docs if d.get("page_slug")}
    await agent_prices(db, picked, [by_slug[c["slug"]] for c in picked], ix)
    _, place = _area_of(doc)
    return {"booked_pct": share_pct(share, 1) if share is not None else 100, "area": place, "cards": picked}


def _regnos(d: dict, ix: Optional["LoadIndex"]) -> List[str]:
    """Every MahaRERA number a page stands for: its registrations' when it is one of several, else its own."""
    cid = d.get("cluster_id")
    group = (ix.by_cluster.get(cid) if ix and cid else None) or [d]
    return list(dict.fromkeys(x.get("regno") or x["_id"] for x in [d, *group]))


async def agent_prices(db, rows: List[dict], docs: List[dict], ix: Optional["LoadIndex"] = None) -> None:
    """Sets price_from and bhk on each card row (rows[i] is docs[i]'s card) from the most complete live listing of any of its
    registrations, when an agent sells it; a card with no such listing keeps the sites' prices."""
    regnos = {id(d): _regnos(d, ix) for d in docs}
    live = await projectlive.live_for_projects(db, (r for rs in regnos.values() for r in rs))
    if not live:
        return
    for row, d in zip(rows, docs):
        listing = projectlive.best([x for r in regnos[id(d)] for x in live.get(r, [])])
        low, sizes = projectlive.card_price(listing)
        if low:
            inc = bool(listing.get("price_all_in"))   # House Deal's sheets are all-inclusive (2026-11-30)
            row.update({"price_from": low, "price_all_in": inc, "price_cmp": pagefacts.all_in(low, inc)})
            row["bhk"] = sizes or row.get("bhk")


def _sold_by(listing: Optional[dict]) -> List[dict]:
    """The sale prices on a seller's listing, as price rows: [{bhk, from_inr, all_in, sqft, seller}]. A rent is not a price."""
    if not listing or listing.get("transaction") == "rent":
        return []
    inc = bool(listing.get("price_all_in"))
    return [{"bhk": r["label"], "from_inr": int(r["price_inr"]), "all_in": inc, "sqft": r.get("carpet_sqft"), "seller": True}
            for r in listing_homes.rows(listing) if r.get("price_inr") and r["label"].endswith(" BHK")]


async def mark_seller_prices(db, docs: List[dict]) -> int:
    """Puts on each shared record an agent sells the agent's prices (`seller_rows`), and takes them off the others, so a list
    quotes what the project's page leads with: Amco Equa's page said ₹59.99 L, the seller's, while Wagholi's "Top 5" said
    ₹49.05 L, the sites' (2027-01-02). Returns a key that changes when any of them does, for answers kept per load."""
    ix = load_index(docs)
    live = await projectlive.live_for_projects(db, (r for d in docs for r in _regnos(d, ix)))
    marked = []
    for d in docs:
        rows = _sold_by(projectlive.best([x for r in _regnos(d, ix) for x in live.get(r, [])])) if live else []
        if rows:
            d["seller_rows"] = rows
            marked.append((d.get("regno") or d.get("_id"), tuple((r["bhk"], r["from_inr"], r["all_in"]) for r in rows)))
        else:
            d.pop("seller_rows", None)
    return hash(tuple(marked))


def with_seller_prices(rows: List[dict], d: dict) -> List[dict]:
    """A project's published price rows with its seller's own in place of the sizes the seller sells, by the rule its page uses
    (the site's pagePrice): the seller's sheet, and the published price of any other size."""
    sold = d.get("seller_rows")
    if not sold:
        return rows
    theirs = {r["bhk"] for r in sold}
    return [r for r in rows if str(r.get("bhk", "")).endswith(" BHK") and r["bhk"] not in theirs] + sold


async def page_for(db, regno: str) -> Optional[dict]:
    """{slug, path, url, indexable} for a project in the register (in our areas or watched); None when it is not there."""
    store = Store(db)
    doc = await store.project((regno or "").strip().upper())
    if doc is None or not in_register(doc):
        return None
    slug = await assign_slug(store, doc)
    path = paths.project_path(doc, slug)
    return {"slug": slug, "path": path, "url": f"{brand.SITE}{path}", "indexable": searchable(doc)}


def addresses(docs: List[dict]) -> Dict[str, str]:
    """Every project page's address by slug, its old slugs too (they answer 308 to the page): what the site's proxy reads to send
    `/projects/<slug>` to `/pune/<place>/<slug>` (core/paths.py). Pages with no place keep `/projects/<slug>` and are left out.

    A tower or phase whose project page stands for it (primary_of) is sent straight to that page, not to its own address, which
    would answer 308 again: every value here is a final address, one hop from any key (Google: redirect to the final page)."""
    out: Dict[str, str] = {}
    ix = load_index(docs)
    for d in docs:
        slug = d.get("page_slug")
        if not slug or not in_register(d):
            continue
        home = primary_of(d, docs, ix)
        if home is not d and home.get("page_slug") and paths.project_place(home):
            path = paths.project_path(home)
        elif paths.project_place(d):
            path = paths.project_path(d)
        else:
            continue
        for old in d.get("old_slugs") or []:
            out.setdefault(old, path)
        out[slug] = path
    return out


async def listing(db, area: Optional[str] = None, only_indexable: bool = True, limit: int = 2000,
                  place: Optional[str] = None, now: Optional[datetime] = None) -> List[dict]:
    """Pages for the sitemap, area pages and search: {slug, regno, name, area, place, place_name, promoter, completion_now,
    checked, active, indexable}, newest listed first. `area` is one of our covered areas; `place` any Pune place (key or slug)."""
    every = await Store(db).shared_projects()
    sellers = await mark_seller_prices(db, every)
    # the sitemaps, area pages and lists ask the same few questions many times a minute: one answer per shared load (per_load)
    # `now` dates the prices (45 days, prices.KEEP_DAYS); the clock by default, a fixed day in tests
    items = [dict(x) for x in per_load(every, ("listing", sellers, area, only_indexable, limit, place, now),
                                       lambda: _listing(every, area, only_indexable, limit, place, now))]
    # The owner's selected image wins on every public list/card too, then the selling agent's, as on the project page; this read
    # is outside the per-load register cache so a photo correction appears on the next request (cardphotos, the one picture source
    # every card shares)
    regnos = [str(x.get("regno") or "") for x in items if x.get("regno")]
    lead = await cardphotos.lead_pictures(db, regnos) if regnos else {}
    hidden = await hidden_urls(db, regnos) if regnos else {}
    for item in items:
        got = lead.get(str(item.get("regno") or ""))
        if got:
            item["photo"] = got[0]["url"]
        elif item.get("photo") in hidden.get(str(item.get("regno") or ""), ()):
            item["photo"] = None   # the builder's picture the owner hid: the card draws what it draws with none
    return items


def _listing(every: List[dict], area: Optional[str], only_indexable: bool, limit: int, place: Optional[str],
             now: Optional[datetime] = None) -> List[dict]:
    ix = load_index(every)
    served = ix.hosted
    # a tower or phase whose project has a page search may list is not a page of its own (it answers 301 to it)
    docs = [d for d in every if _served(d) and d.get("cluster_primary") not in served]
    if area:
        key = (BY_KEY.get(area) or next((a for a in BY_KEY.values() if a.slug == area), None))
        docs = [d for d in docs if key and d.get("locality") == key.key]
    if place:
        want = place.strip().lower().replace("-", "_")
        docs = [d for d in docs if d.get("pune_place") == want]
    if only_indexable:
        docs = [d for d in docs if indexable(d)]
    docs.sort(key=lambda d: (_day(d.get("last_modified")) or "", d.get("name", "")), reverse=True)
    stamps = load_index(every).stamps
    from .prices import floor_for, homes_only, overall_floors, price_from, public as shown_prices
    floors = per_load(every, ("floors", now), lambda: overall_floors(every, now))

    def finder(d: dict) -> dict:
        """What the home finder filters on (owner 2026-10-30): each size's lowest published price, months the builder moved the
        filed date, and the checked map position."""
        rows = (homes_only(shown_prices(d.get("prices"), now), floor_for(d, floors)) or {}).get("rows") or []
        rows = with_seller_prices(rows, d)
        geo = d.get("geo") or {}
        placed = own_position(d)
        photo = next((p for p in shown_pictures((d.get("profile") or {}).get("photos")) if p.get("path") and not gone("/uploads/" + p["path"])), None)
        # all_in: the home finder's budget and price sort compare every price on the all-inclusive footing (2026-11-30)
        return {"homes": [{"bhk": r["bhk"], "from_inr": r["from_inr"], "all_in": bool(r.get("all_in"))} for r in rows],
                "months_later": months_later(d),
                **{k: v for k, v in pagefacts.card_price({"rows": rows}).items() if k != "price_from"},
                "map": {"lat": geo["lat"], "lon": geo["lon"]} if placed else None,
                # the card's picture: the first one a page may show (never one copied from another site), as the area map's
                "photo": "/uploads/" + photo["path"] if photo else None}

    def item(d: dict) -> dict:
        scope = project_scope(d, every, ix) if d.get("cluster_id") else None
        return {**finder(d), "slug": d["page_slug"], "path": paths.project_path(d), "regno": d.get("regno") or d["_id"], "name": d.get("name", ""), "marketed_name": names(d)[0],
             "search_name": lead(d, "search_name"),
             "market_name": lead(d, "market_name"),
             "branded_name": branded_name(d),
             "area": d.get("locality"), "units_total": _count(d.get("units_total")), "units_booked": booked(d),
             "place": d.get("pune_place"), "place_name": d.get("pune_place_name"),
             "promoter": d.get("promoter") or None, "completion_now": _day(d.get("completion_now")),
             "checked": checked_count(d), "checks_total": len(CHECK_LABELS), "active": not project_old(d, scope),
             "listed_or_updated": _day(d.get("last_modified")), "stage": stage(d), "sold_out": sold_out(d),
             # the lowest asked price we publish (areastats.prices), else None; a seller's own where an agent sells it
             "price_from": min(r["from_inr"] for r in with_seller_prices(
                 (homes_only(shown_prices(d.get("prices"), now), floor_for(d, floors)) or {}).get("rows") or [], d))
             if d.get("seller_rows") else price_from(d, now, floors=floors),
             "page_updated": cluster_updated(d, every, stamps),   # our own last change (the sitemap's lastmod; a primary: its newest tower), never MahaRERA's dates
             # `only_indexable` keeps every listable page for the area lists; this flag is the stricter one search sees
             "indexable": searchable(d),
             # last, so it wins: a card whose page stands for several registrations says the whole project (card_counts)
             **(card_counts(d, scope) if scope else {})}

    return [item(d) for d in docs[:limit]]


# ---- search by the names buyers type -------------------------------------------------------------------------------------
SEARCH_TTL = 60
_search_cache: dict = {}


def _norm(text: Optional[str]) -> str:
    return " ".join(words(text))


def clear_search_cache() -> None:
    _search_cache.clear()


async def _search_rows(db) -> List[dict]:
    hit = _search_cache.get(id(db))
    if hit and hit[0] > time.monotonic():
        return hit[1]
    rows = []
    for d in await Store(db).shared_projects():
        if not _served(d):
            continue
        marketed, aliases = names(d)
        regno = d.get("regno") or d["_id"]
        rows.append({"out": {"slug": d["page_slug"], "path": paths.project_path(d), "name": d.get("name", ""), "marketed_name": marketed, "regno": regno,
                             "promoter": d.get("promoter") or None,
                             "area": d.get("locality") if d.get("locality") in BY_KEY else None,
                             "place_name": d.get("pune_place_name"), "completion_now": _day(d.get("completion_now")),
                             "units_total": home_count(d), "units_booked": booked_homes(d),
                             "checked": checked_count(d), "checks_total": len(CHECK_LABELS), "active": not is_old(d),
                             "months_later": months_later(d)},
                     "regno": _norm(regno).replace(" ", ""),
                     "names": [n for n in dict.fromkeys(_norm(x) for x in [d.get("name"), marketed, *aliases]) if n],
                     "hay": " ".join(_norm(x) for x in [d.get("name"), marketed, *aliases, d.get("promoter"),
                                                        d.get("pune_place_name"), regno])})
    _search_cache[id(db)] = (time.monotonic() + SEARCH_TTL, rows)
    return rows


def _score(row: dict, q: str) -> int:
    flat = q.replace(" ", "")
    if flat == row["regno"]:
        return 100
    if flat in row["regno"]:
        return 80
    if any(n.startswith(q) for n in row["names"]):
        return 60
    if any(f" {q}" in f" {n}" for n in row["names"]):   # a word of the name: "ivara" is Godrej Ivara before Bhide Nivara
        return 55
    if q in row["hay"]:
        return 50
    return 30 if all(w in row["hay"] for w in q.split()) else 0


async def search(db, q: str, limit: int = 20) -> List[dict]:
    """Projects matching what a buyer typed (registration number, name, marketed name, alias, promoter, place), best first.
    Each hit carries months_later (the project check's pill: areastats/check.py)."""
    qn = _norm(q)
    if len(qn.replace(" ", "")) < 2:
        return []
    scored = [(s, r) for r in await _search_rows(db) if (s := _score(r, qn))]
    scored.sort(key=lambda x: (-x[0], not x[1]["out"]["active"], x[1]["out"]["marketed_name"].lower()))
    return [r["out"] for _, r in scored[:limit]]


NEAR = 0.86   # "bhosle galaxy" is Bhosale Galaxy; "green park" is not Green Pearl


async def named(db, text: str) -> Optional[dict]:
    """The one project whose whole name `text` is, a letter or two out as buyers type it; None when no name is that near, or two
    projects' are. For a chat, which opens the project at once: `search` offers a list to pick from."""
    q = _norm(text)
    if len(q.split()) < 2 or len(q) < 7:
        return None
    near = []
    for r in await _search_rows(db):
        best = max((difflib.SequenceMatcher(None, q, n).ratio() for n in r["names"] if abs(len(n) - len(q)) <= 4), default=0)
        if best >= NEAR:
            near.append((best, r["out"]))
    near.sort(key=lambda x: -x[0])
    if not near or (len(near) > 1 and near[0][0] - near[1][0] < 0.04):
        return None
    return near[0][1]


async def from_space(db) -> List[dict]:
    """Every project page showing its site from space (areastats.fromabove), newest look first: {slug, path, name, place, story,
    video {src, poster, from, to, months}, picture, updated, indexable}. For the video sitemap and the "from space" hub page, the
    thing no other site shows (owner 2026-11-20: "it can be our selling point"). `indexable` is the project page's own search
    state (`searchable`): a watch page follows its project page, so the video sitemap lists only those in search."""
    out = []
    for d in await Store(db).shared_projects():
        if not d.get("from_above") or not _served(d) or not own_position(d):
            continue
        view = fromabove_view.public_view(d, (d["geo"]["lat"], d["geo"]["lon"]))
        if view is None:
            continue
        area = BY_KEY.get(d.get("locality") or "")
        out.append({"slug": d.get("page_slug"), "path": paths.project_path(d), "name": names(d)[0], "place": area.name if area else d.get("pune_place_name"),
                    "story": view["story"], "video": view["video"], "picture": view["frames"][-1]["src"],
                    "years": [view["frames"][0]["year"], view["frames"][-1]["year"]], "updated": view["updated"],
                    "seasons": len(view["seasons"]), "indexable": searchable(d)})
    return sorted(out, key=lambda x: (x["updated"] or "", x["name"]), reverse=True)


async def _searched_places(db) -> Optional[set]:
    """Slugs of the places people search for: their page or lists were shown by Google in 28 days, or a search we were shown for
    names them (a page out of search is never shown itself, so without this it could not come back). None before a reading."""
    from .demand import DEMAND
    from .searchconsole import MARK
    seen = (await Store(db).get_mark(MARK)).get("place_searches")
    if not seen:
        return None
    out = {slug for slug, n in seen.items() if n}
    said = await db.get_collection(DEMAND).find({"gsc.impressions": {"$gt": 0}}).to_list(None)
    phrases = [f" {d.get('phrase') or d['_id']} " for d in said if (d.get("gsc") or {}).get("impressions")]
    for p in pune_places.PLACES:
        if p.zone == pune_places.Z_OUT and p.slug not in out and any(f" {p.name.lower()} " in x for x in phrases):
            out.add(p.slug)
    return out


async def places(db) -> List[dict]:
    """Pune places with at least one project page, with counts, in the zone order of app/core/pune_places.py; talukas last.
    `current`: being built or finished within a year (not is_old), the projects a buyer of a new home looks at. `indexable`:
    project pages in search (`searchable`); a place page asks Google to index it only when it has one (2026-10-27: a place
    page listing only register-only projects is one template with different numbers). A place far from the city (the Pune district
    zone: Junnar, Velhe taluka) that nobody searched for in Google's last 28 days counts none, so its page is noindex, follow and
    out of the sitemap, the home page and the place lists; its projects' own pages are not touched, and it comes back with its
    first search (`_searched_places`). Until Search Console has been read this way, every place stays as it is."""
    from app.core import pune_places
    searched = await _searched_places(db)
    counts: dict = {}
    every = await Store(db).shared_projects()
    served = {d["_id"] for d in every if can_host(d)}
    for d in every:
        if d.get("page_slug") and d.get("pune_place"):
            c = counts.setdefault(d["pune_place"], {"name": d.get("pune_place_name") or d["pune_place"], "projects": 0, "indexable": 0,
                                                    "current": 0})
            c["projects"] += 1
            # as the place page counts them (place_list): one per project, a tower on its primary's page (home said 136, page 110)
            c["current"] += 1 if _served(d) and d.get("cluster_primary") not in served and not is_old(d) else 0
            c["indexable"] += 1 if searchable(d) else 0
    zones = list(dict.fromkeys(p.zone for p in pune_places.PLACES))
    out = []
    for p in pune_places.PLACES:
        if p.key in counts:
            out.append({"key": p.key, "slug": p.slug, "name": p.name, "zone": p.zone, "spellings": list(pune_places.spellings(p)),
                        # the searched spelling joins the title only once the title hold ends: shipped now, on by itself then
                        "title_name": p.name if on_hold(datetime.now(timezone.utc)) else pune_places.title_name(p.key, p.name),
                        **{k: counts[p.key][k] for k in ("projects", "indexable", "current")}})
    for key, c in sorted(counts.items()):
        if key not in pune_places.BY_KEY:
            out.append({"key": key, "slug": key.replace("_", "-"), "name": c["name"], "zone": pune_places.Z_OUT,
                        "projects": c["projects"], "indexable": c["indexable"], "current": c["current"]})
    if searched is not None:
        for r in out:
            if r["zone"] == pune_places.Z_OUT and r["slug"] not in searched:
                r["indexable"], r["unsearched"] = 0, True   # its /commute, /rent and /schools leave search with it
    order = {z: i for i, z in enumerate(zones)}
    return sorted(out, key=lambda r: order.get(r["zone"], 99))
