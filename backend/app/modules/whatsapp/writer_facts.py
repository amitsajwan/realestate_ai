"""What the AI writer may know beyond the price card (owner, 30 Dec 2026: "Bot knows projects, surroundings, details, user
interactions, clicks"): the project page's details, what our own data holds about the surroundings, and what this lead did on
the site. All read here, nothing stored.

Two rules shape the text. What we do not hold is named as not held, so the model says a consultant will tell them instead of
answering from what it knows about Pune. Site activity is marked private: it may pick the subject of a reply and is never
spoken of (writer.problem refuses a reply that shows we watched)."""
import logging
from datetime import datetime
from typing import List, Optional

from app.platform import when as W

from . import adapters

log = logging.getLogger(__name__)

MAX_WEB, MAX_HIGHLIGHTS, MAX_AMENITIES, MAX_SPECS, MAX_ACTIVITY = 12, 8, 20, 8, 8
# never in our data, whatever the project: said so that the model does not fill them in
NEVER_HELD = ["water supply", "power backup", "maintenance charges", "traffic", "noise", "parking charges", "loan offers"]
TAPPED = {"whatsapp_click": "Tapped WhatsApp", "call_click": "Tapped Call", "share": "Shared", "inquiry": "Sent an enquiry",
          "satellite_open": "Opened the satellite view", "streetview_open": "Opened Street View",
          "site_visit_tap": "Tapped Site visit", "chat_open": "Opened the chat"}


def _details(page: dict) -> List[str]:
    """MahaRERA's and the page's facts. A page for several registrations says the whole project's counts only (CLAUDE.md 11)."""
    out, d = [], page.get("details") or {}
    scope = page.get("project")
    what = "homes" if page.get("homes", True) else "units"
    if page.get("promoter"):
        out.append(f"Builder: {page['promoter']}")
    if scope:
        out.append(f"MahaRERA registrations: {', '.join(scope['regnos'])}")
        if scope.get("units_booked") is not None:
            out.append(f"{scope['units_booked']} of {scope['booked_of']} {what} booked (MahaRERA, whole project)")
        elif scope.get("units_total"):
            out.append(f"{scope['units_total']} {what} (MahaRERA, whole project)")
    else:
        if page.get("regno"):
            out.append(f"MahaRERA number: {page['regno']}")
        total, booked = page.get("units_total"), page.get("units_booked")
        if total and booked is not None and booked <= total:
            out.append(f"{booked} of {total} {what} booked (MahaRERA)")
        if d.get("towers"):
            out.append(f"Buildings filed with MahaRERA: {d['towers']}" + (f", up to {d['max_floors']} floors" if d.get("max_floors") else ""))
    return out


def _more(page: dict) -> List[str]:
    """What the builder's site, the property sites, the brochure and MahaRERA's land sheet say, as the page shows it."""
    out = []
    facts = ((page.get("web_facts") or {}).get("facts") or [])[:MAX_WEB]
    out += [f"{f.get('label')}: {f.get('text')}" for f in facts if f.get("label") and f.get("text")]
    profile = page.get("profile") or {}
    out += [h["text"] for h in (profile.get("highlights") or [])[:MAX_HIGHLIGHTS] if h.get("text")]
    brochure = profile.get("brochure_facts") or {}
    for c in brochure.get("carpet") or []:
        sq = f"{c['low']:,}" if c["low"] == c["high"] else f"{c['low']:,} to {c['high']:,}"
        out.append(f"Carpet area (brochure): {c['bhk']} {sq} sq ft")
    if not brochure.get("carpet"):
        for s in page.get("home_sizes") or []:
            if s.get("low"):
                high = f" to {s['high']}" if s.get("high") and s["high"] != s["low"] else ""
                out.append(f"Size on sites: {s.get('bhk')} {s['low']}{high} sq ft {s.get('kind')}")
    for key, label, top in (("amenities", "Amenities (brochure)", MAX_AMENITIES), ("specs", "Specifications (brochure)", MAX_SPECS)):
        items = (brochure.get(key) or {}).get("items") or []
        if items:
            out.append(f"{label}: {'; '.join(items[:top])}")
    out += [f"{f.get('title')}: {f.get('text')}" for f in page.get("sheet_facts") or [] if f.get("title") and f.get("text")]
    roads = (page.get("roads") or {}).get("rows") or []
    if roads:
        out.append("Roads at the plot (MahaRERA): " + "; ".join(f"{r['width_m']:g} m on the {r['side'].lower()}" for r in roads[:4]))
    return out


def _places(rows: List[dict]) -> List[str]:
    labels = {"metro": "Metro", "hospital": "Hospital", "shopping": "Shopping", "study": "College", "travel": "Travel", "work": "Work"}
    return [f"{labels.get(r['kind'], 'Nearby')}: {r['name']}, about {r['km']:g} km" + (" (being built, not running)" if r.get("running") is False else "")
            for r in rows]


async def project_lines(db, slug: str, area: str, pin: Optional[dict], now: datetime) -> List[str]:
    """Details, surroundings and what is not held for one project page; [] when the page cannot be read. `pin`: its checked position."""
    page = await adapters.project_full(db, slug, now)
    if not page:
        return []
    out = []
    details = [*_details(page), *_more(page)]
    if details:
        out.append("PROJECT DETAILS (as our page has them; builder and property sites can differ from what is built):")
        out += [f"- {x}" for x in details]

    rows, where = adapters.places_near(pin or page.get("map"), (page.get("area") or {}).get("key") or area)
    around = _places(rows)
    around += [f"Work: {h['name']}, about {h['km']:g} km" for h in page.get("commute") or []]
    around += await adapters.surroundings(db, page.get("slug") or slug, now)
    if around:
        out.append(f"SURROUNDINGS (straight-line distances from {where}, not travel times):")
        out += [f"- {x}" for x in around]

    held = " ".join(around).lower()
    missing = [name for name, word in (("schools", "school"), ("hospitals", "hospital"), ("metro", "metro"), ("drive times", "drive times"),
                                       ("malls and shops", "shopping:")) if word not in held]
    said = " ".join(details).lower()
    missing += [name for name, word in (("the project's amenities", "amenit"), ("carpet areas", "sq ft")) if word not in said]
    out.append(f"NOT IN OUR DATA: {', '.join(missing + NEVER_HELD)}. If they ask, say our consultant will tell them. Never answer "
               "these, or name any place or distance not listed here, from your own knowledge.")
    return out


def area_lines(area: str) -> List[str]:
    """What is near the middle of an area, for a chat about no one project."""
    rows, where = adapters.places_near(None, area)
    return [f"NEAR {area} (straight-line distances from {where}):", *(f"- {x}" for x in _places(rows))] if rows else []


def _ago(at: datetime, now: datetime) -> str:
    days = ((now + W.IST).date() - (at + W.IST).date()).days
    return "today" if days <= 0 else "yesterday" if days == 1 else f"{days} days ago"


async def activity_lines(db, lead_id: Optional[str], now: datetime) -> List[str]:
    """What this lead read and tapped on the site, one line a page, the latest first; [] when we saw nothing."""
    try:
        seen = await adapters.site_activity(db, lead_id, now)
        slugs = {e["path"]: adapters.project_slug(e["path"]) for e in seen}
        names = await adapters.page_names(db, [s for s in slugs.values() if s])
    except Exception:
        log.exception("writer: site activity not read")
        return []
    pages: dict = {}
    for e in seen:   # newest first
        label = names.get(slugs[e["path"]]) or e["path"].strip("/").replace("/", " / ").replace("-", " ")
        if not label:
            continue
        row = pages.setdefault(label, {"views": 0, "read_s": 0, "taps": [], "last": e["at"]})
        if e["type"] in TAPPED:
            row["taps"].append(TAPPED[e["type"]])
        else:
            row["views"] += 1
            row["read_s"] += e["read_s"]
    out = []
    for label, row in list(pages.items())[:MAX_ACTIVITY]:
        bits = []
        if row["views"]:
            minutes = round(row["read_s"] / 60)
            bits.append(f"opened {row['views']} time(s)" + (f", about {minutes} min of reading" if minutes else ""))
        bits += list(dict.fromkeys(row["taps"]))
        out.append(f"- {label}: {', '.join(bits)}; last {_ago(row['last'], now)}")
    if not out:
        return []
    return ["PRIVATE, WHAT THEY DID ON OUR SITE (use it only to choose what to talk about; never say or hint that we saw it):", *out]
