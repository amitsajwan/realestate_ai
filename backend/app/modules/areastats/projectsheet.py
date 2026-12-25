"""Avasetu's project sheet: one PDF a buyer can keep, for every project page (owner 2026-12-11: "we create floor plans and PDF
out of them"; "lets see if we can first answer some good leads who asked for big projects").

Of 35 buyers who asked for plans or a brochure, one was sent anything: few builders put a brochure on the open web, and the bot
had nothing to send. Every page has MahaRERA's facts and most have prices, so every page can have this sheet. It is ours, made
only from what the page already shows and how it was checked, never by a model, so it states nothing the page does not:

  page 1   the project, its MahaRERA number(s) and promoter; homes, bookings and the filed completion date (for a page of several
           registrations the whole project's, pages.project_scope, rule 11); the price lines the page shows and how they were
           read (prices.for_chat); amenities and specifications from the builder's own site or brochure (profile.public)
  then     one floor plan a page, each with where it came from: the builder's site, the builder's brochure (with its page), or
           a plan the owner approved (planlibrary). Never a portal's copy or an AI picture (profile.public drops them)
  footer   who made it and from what, the date it was checked, that it is not the builder's brochure, and how to reach us

Given out like the builder's brochure: after the page's floor plans form (an enquiry), and sent by the WhatsApp bot when a buyer
asks and no builder brochure is kept. Drawn with Pillow in the site's Mukta font, saved under
uploads/project_media/<regno>-sheet/<slug>-<hash>.pdf; the hash is of the content, so a sheet is drawn again only when what it
says changes, and older ones are removed.
"""
import hashlib
import json
import logging
import textwrap
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageDraw, ImageFont

from app.core import brand, paths
from app.modules.engage.config import public_whatsapp
from app.modules.newsroom.store import Store

from . import pagefacts, pages, planlibrary, prices as project_prices
from .profile import confirmed, public as profile_public

log = logging.getLogger(__name__)

UPLOADS = Path("uploads")
ADDRESS = "/api/v1/public/register/sheet/{slug}.pdf"   # router.public_sheet
FONTS = Path(__file__).resolve().parent.parent / "creative" / "assets" / "fonts"
W, H = 1240, 1754                  # A4 at 150 dpi
M = 90                             # page margin
NAVY, GOLD, INK, GREY, LINE = brand.NAVY, brand.GOLD, "#1e293b", "#475569", "#e2e8f0"
MAX_PLANS = 8
AMENITY_TOPICS = ("amenities", "clubhouse", "open_space", "green", "parking", "security")
SPEC_TOPICS = ("specifications", "design", "towers")


def _font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Mukta-{weight}.ttf"), size)


def _month(day: Optional[str]) -> str:
    try:
        return datetime.strptime(str(day)[:10], "%Y-%m-%d").strftime("%b %Y")
    except ValueError:
        return ""


def _day(day: str) -> str:
    return datetime.strptime(day, "%Y-%m-%d").strftime("%d %b %Y").lstrip("0")


def booked_note(dated: Optional[dict]) -> str:
    """When the builder's count was last new in our reads: it is filed each quarter, so our read date does not date it."""
    if not dated:
        return "the builder's own count on MahaRERA"
    return (f"the builder's own count on MahaRERA, last changed {_day(dated['on'])}" if dated["changed"]
            else f"the builder's own count on MahaRERA, unchanged since we first read it on {_day(dated['on'])}")


def _local(url: str, uploads: Path) -> Optional[Path]:
    """A picture the page shows (/uploads/...) as the file we keep."""
    if not url.startswith("/uploads/"):
        return None
    f = uploads / url[len("/uploads/"):]
    return f if f.is_file() else None


async def content(db, slug: str, now: datetime, uploads: Path = UPLOADS) -> Optional[dict]:
    """What the sheet says, from what the page shows; None when the slug is no project page."""
    store = Store(db)
    doc = await store.projects.find_one({"page_slug": slug}) or await store.projects.find_one({"old_slugs": slug})
    if doc is None or not pages.in_register(doc):
        return None
    group = [d async for d in store.projects.find({"cluster_id": doc["cluster_id"]})] if doc.get("cluster_id") else []
    primary = next((d for d in group if d["_id"] == doc.get("cluster_primary")), doc)
    scope = pages.project_scope(primary, group) if group else None
    homes = scope.get("units_total") if scope else doc.get("units_total")
    booked = scope.get("units_booked") if scope else pages.booked(doc)
    if scope:
        done = scope.get("completion_last")
        date_line = (f"MahaRERA completion dates: {_month(scope.get('completion_first'))} to {_month(done)}"
                     if scope.get("completion_first") != done else f"MahaRERA completion date: {_month(done)}")
        regnos = scope.get("regnos") or [doc.get("regno")]
    else:
        date_line = f"MahaRERA completion date: {_month(doc.get('completion_now'))}" if doc.get("completion_now") else ""
        regnos = [doc.get("regno") or doc["_id"]]
    facts = []
    if homes:
        of = (scope or {}).get("booked_of") or homes
        dated = scope.get("booked_dated") if scope else pagefacts.booked_dated(doc)
        word = "homes" if pages.homes(primary) else "units (offices or shops)"   # as the page says it (pages.homes)
        facts.append(f"{homes:,} {word}" + (f", {booked:,} of {of:,} booked ({booked_note(dated)})" if booked is not None else ""))
    if scope:
        facts.append(f"{scope['registrations']} MahaRERA registrations (towers or phases)")
    if date_line:
        facts.append(date_line)
    sheet = await project_prices.for_chat(db, doc["page_slug"], now)
    shown = profile_public(primary.get("profile"), doc=primary) or {}
    highlights = [h for h in shown.get("highlights") or [] if confirmed(h) and h.get("official")]
    said = shown.get("brochure_facts") or {}
    amenities = [h["text"] for h in highlights if h["topic"] in AMENITY_TOPICS]
    if said.get("amenities"):
        amenities.append("From the builder's brochure: " + ", ".join(said["amenities"]["items"]))
    specs = [h["text"] for h in highlights if h["topic"] in SPEC_TOPICS]
    specs += [f"{c['bhk']}: {c['low']:,}" + (f" to {c['high']:,}" if c["high"] != c["low"] else "") + " sq ft carpet (builder's brochure)"
              for c in said.get("carpet") or []]
    specs += list((said.get("specs") or {}).get("items") or [])
    plans = []
    for p in await pages.with_owner_plans(db, str(primary["_id"]), list(shown.get("plans") or []) + planlibrary.public(primary)):
        f = _local(p.get("url") or "", uploads)
        if f and str(f) not in {x["file"] for x in plans}:
            # a plan added in the photo tool says who it is credited to, as the page does (projectphotos)
            where = (p.get("credit") or "the builder" if p.get("source") == "manual" else
                     "the builder's brochure" if p.get("source") == "brochure" else
                     f"the builder's website ({p['site']})" if p.get("site") else "the builder's website")
            plans.append({"file": str(f), "caption": p.get("label") or p.get("alt") or "Floor plan", "from": where})
    read_at = shown.get("read_at")
    return {"slug": doc["page_slug"], "regno": doc.get("regno") or doc["_id"], "name": pages.names(primary)[0],
            "place": str(doc.get("pune_place_name") or "").strip(), "promoter": str(doc.get("promoter") or "").strip(),
            "regnos": [r for r in regnos if r], "facts": facts,
            "prices": list((sheet or {}).get("lines") or []), "prices_said": (sheet or {}).get("said") or "",
            "amenities": amenities[:8], "specs": specs[:10], "plans": plans[:MAX_PLANS],
            "path": paths.project_path(doc), "page": f"{brand.SITE}{paths.project_path(doc)}", "checked": _day(str(read_at or now.date().isoformat())[:10]),
            "whatsapp": public_whatsapp()}


# ---- drawing ---------------------------------------------------------------------------------------------------------------

class _Page:
    def __init__(self, title: str):
        self.im = Image.new("RGB", (W, H), "white")
        self.d = ImageDraw.Draw(self.im)
        self.d.rectangle([0, 0, W, 120], fill=NAVY)
        self.d.text((M, 34), brand.NAME, font=_font("Bold", 46), fill="white")
        self.d.text((M + 235, 46), "Project sheet", font=_font("Medium", 30), fill=GOLD)
        right = _font("Regular", 26)
        self.d.text((W - M - self.d.textlength(title, font=right), 50), title, font=right, fill="white")
        self.y = 170

    def room(self, need: int) -> bool:
        return self.y + need < H - 200

    def heading(self, text: str) -> None:
        self.y += 18
        self.d.text((M, self.y), text, font=_font("Bold", 36), fill=NAVY)
        self.y += 54
        self.d.line([M, self.y, W - M, self.y], fill=GOLD, width=3)
        self.y += 18

    def para(self, text: str, size: int = 28, weight: str = "Regular", fill: str = INK, bullet: bool = False, width: int = 0) -> None:
        f = _font(weight, size)
        chars = width or max(20, int((W - 2 * M - (34 if bullet else 0)) / (size * 0.5)))
        lines = textwrap.wrap(text, chars) or [""]
        for i, line in enumerate(lines):
            if bullet and i == 0:
                self.d.ellipse([M + 6, self.y + size * 0.45, M + 18, self.y + size * 0.45 + 12], fill=GOLD)
            self.d.text((M + (34 if bullet else 0), self.y), line, font=f, fill=fill)
            self.y += int(size * 1.45)
        self.y += 6

    def footer(self, c: dict, n: int, total: int) -> None:
        y = H - 170
        self.d.line([M, y, W - M, y], fill=LINE, width=2)
        small = _font("Regular", 21)
        lines = [f"Made by {brand.NAME} from MahaRERA's records and the builder's own website or brochure, as checked on "
                 f"{c['checked']}. This is not the builder's brochure: confirm prices, plans and dates with the builder before you book.",
                 f"{c['page']}" + (f"   ·   WhatsApp {c['whatsapp']}" if c.get("whatsapp") else "")]
        y += 16
        for text in lines:
            for line in textwrap.wrap(text, 98):
                self.d.text((M, y), line, font=small, fill=GREY)
                y += 30
        self.d.text((W - M - 90, H - 60), f"{n} / {total}", font=small, fill=GREY)


def draw(c: dict) -> List[Image.Image]:
    """The sheet's pages as pictures."""
    first = _Page(c["place"] or "Pune")
    first.para(c["name"], size=58, weight="Bold", fill=NAVY, width=34)
    who = ", ".join(x for x in (c["place"], "Pune") if x)
    first.para(who, size=30, fill=GREY)
    first.para(("MahaRERA " + ", ".join(c["regnos"][:6]) + (" and more" if len(c["regnos"]) > 6 else "")), size=26, fill=GREY)
    if c["promoter"]:
        first.para(f"Promoter (as registered with MahaRERA): {c['promoter']}", size=26, fill=GREY)
    if c["facts"]:
        first.heading("At a glance")
        for f in c["facts"]:
            first.para(f, bullet=True)
    first.heading("Prices")
    if c["prices"]:
        for line in c["prices"]:
            first.para(line, bullet=True, weight="Medium")
        if c["prices_said"]:
            first.para(f"Prices {c['prices_said']}.", size=23, fill=GREY)
    else:
        first.para("Not published yet. Ask us on WhatsApp and we will get today's price sheet for you.", fill=GREY)
    pages_ = [first]
    for title, items in (("Amenities", c["amenities"]), ("Specifications and homes", c["specs"])):
        if not items:
            continue
        page = pages_[-1]
        if not page.room(200):
            page = _Page(c["name"][:40])
            pages_.append(page)
        page.heading(title)
        for it in items:
            if not page.room(80):
                page = _Page(c["name"][:40])
                pages_.append(page)
            page.para(it, bullet=True, size=26)
    for i, p in enumerate(c["plans"]):
        page = _Page(c["name"][:40])
        page.heading(f"Floor plan {i + 1} of {len(c['plans'])}" if len(c["plans"]) > 1 else "Floor plan")
        try:
            pic = Image.open(p["file"]).convert("RGB")
        except Exception:
            log.info("projectsheet: plan %s not readable", p["file"])
            continue
        box_w, box_h = W - 2 * M, H - page.y - 330
        pic.thumbnail((box_w, box_h))
        page.im.paste(pic, (M + (box_w - pic.width) // 2, page.y))
        page.y += pic.height + 20
        page.para(p["caption"], size=26, weight="Medium")
        page.para(f"From {p['from']}.", size=22, fill=GREY)
        pages_.append(page)
    if not c["plans"]:
        page = pages_[-1]
        if not page.room(160):
            page = _Page(c["name"][:40])
            pages_.append(page)
        page.heading("Floor plans")
        page.para("We have not found the builder's floor plans yet. Ask us on WhatsApp: we look for them as soon as you ask.",
                  fill=GREY)
    for n, page in enumerate(pages_, 1):
        page.footer(c, n, len(pages_))
    return [p.im for p in pages_]


def digest(c: dict) -> str:
    """The sheet's content key: the same facts give the same file."""
    files = [(p["file"], Path(p["file"]).stat().st_mtime if Path(p["file"]).is_file() else 0) for p in c["plans"]]
    return hashlib.sha256(json.dumps({**c, "plans": files}, sort_keys=True, default=str).encode()).hexdigest()[:10]


async def build(db, slug: str, now: Optional[datetime] = None, uploads: Path = UPLOADS) -> Optional[Path]:
    """The project's sheet as a PDF file, drawn when what it says changed; None when the slug is no project page or we hold
    none of the builder's floor plans (owner 2026-12-11: "without floor plans sheet makes no sense")."""
    now = now or datetime.now(timezone.utc)
    c = await content(db, slug, now, uploads)
    if c is None or not c["plans"]:
        return None
    folder = uploads / "project_media" / f"{''.join(ch for ch in c['regno'].lower() if ch.isalnum())}-sheet"
    path = folder / f"{c['slug']}-{digest(c)}.pdf"
    if path.is_file():
        return path
    pics = draw(c)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    pics[0].save(tmp, "PDF", save_all=True, append_images=pics[1:], resolution=150.0)
    for old in folder.glob("*.pdf"):
        old.unlink(missing_ok=True)
    tmp.replace(path)
    log.info("projectsheet: %s drawn, %d pages", slug, len(pics))
    return path


def url_of(path: Path, uploads: Path = UPLOADS) -> str:
    """The sheet's address under /uploads."""
    return "/uploads/" + path.relative_to(uploads).as_posix()


async def sheet_url(db, slug: str, now: Optional[datetime] = None, uploads: Path = UPLOADS) -> Optional[str]:
    path = await build(db, slug, now, uploads)
    return url_of(path, uploads) if path else None

