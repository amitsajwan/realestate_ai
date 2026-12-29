"""A project's profile for its page: highlights (bullet points), the builder's pictures and floor plans (docs/plan/project-pages.md,
"Project profile", 2026-10-15). One more step of the project-page enrichment (areastats.enrich), after the web facts, and only for
projects still being built: once MahaRERA's filed completion date has passed the profile is no longer read (the page keeps what it
had). Each enrichment round reads it again, so it grows and stays current; hot projects without one are enriched first.

For one project (a tower group is read once, on its primary record):
1. sources: the same pages as the web facts (areastats.webfacts: the builder's own site first, then sites naming the project).
2. highlights: ONE model call per page answers a fixed list of topics (TOPICS), each with the sentence it came from. Kept only when
   the sentence is on the page, every number of the bullet is in that sentence and it has no sales words. Published when the
   builder's site says it, or when two sites state the same topic (the first site's wording, both sites as sources). Never prices,
   possession dates or travel times: MahaRERA's dates win, and distances are measured from the project's own pin. Two sites on a
   topic need not say the same thing, so what is shown is decided by `shown_highlights`: a second site counts only if its sentence
   holds the bullet, and a bullet that contradicts MahaRERA's buildings is not shown (the reading stays on the record).
3. pictures: only from the builder's own site, and only from the project's own page there (its address names the project: a home
   page shows other projects). Each picture is downloaded once, checked (size, shape, not a logo or icon, not a near-duplicate),
   sorted into photo or floor plan by its address and alt text, and kept as WebP under uploads/project_media/<regno>/. A plan
   needs plan words ("floor plan", "plan-2bhk") or the look of a drawing. A bare "2 bhk" is a search phrase builders put on
   adverts too, so such a picture waits for a look (picturejudge) and is not shown without one (`vouched_plans`). Portal
   pictures are never taken (watermarked, theirs). Pages say where each picture came from and that renders are artist's
   impressions. When the builder's site has none: the brochure's. AI illustrations (source "ai") were drawn until 2026-11-05
   (`ILLUSTRATE`, off) and are never shown since 2026-12-01. Pictures from other sites' pages (source "web", 2026-10-22) are no longer read (2026-10-29): pages never
   show them (pages.shown_pictures), so the ones stored before stay on the record unread.
Stored on the register record as `profile` = {at, highlights: [{topic, text, official, sources: [{site, url, quote}]}],
photos: [...], plans: [...], read: [{site, url, ok, why}]}; a round that finds nothing keeps the last good highlights or pictures.
`public` is what the pages show.
"""
import base64
import io
import logging
import os
import re
import shutil
from collections import Counter
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional
from urllib.parse import unquote, urljoin, urlparse

import httpx
from PIL import Image

from app.core.areas import AREAS, BY_KEY

from app.modules.photoquality import checks as picture_checks
from app.platform.media import gone, make_small, small_url_of

from . import config, hot, pages, picturejudge, webfacts, websearch
from .text import home_sizes, readable_alt

log = logging.getLogger(__name__)

MEDIA_DIR = Path("uploads") / "project_media"
MAX_PAGES = 4                         # pages read for highlights (the same sources as the web facts)
MAX_HIGHLIGHTS = 8
MAX_PHOTOS = 8
MAX_PLANS = 8
MAX_CANDIDATES = 40                   # pictures downloaded per project, at most
MAX_REJECTED = 200                    # addresses of turned-down pictures a project remembers
MAX_IMAGE_BYTES = 8_000_000
MIN_PHOTO_W, MIN_PHOTO_H = 800, 450
MIN_PLAN_SIDE = 500
KEEP_SIDE = 1600                      # longest side kept
NEAR = 10                             # dHash bits under which two pictures are the same
# Photos only: the same render saved at another crop or size moves more bits (Godrej Ivara's pool render twice, 17 bits apart,
# while its six other pictures sit 25 to 39 apart). Plans keep NEAR: one tower's floor plans look alike to a dHash.
PHOTO_NEAR = 21
ILLUSTRATE = False
SOURCE_RANK = {"builder": 0, "brochure": 1, "web": 2, "ai": 3}   # which copy of a duplicate photo stays, best first
# topic -> label; the model must use one of these
TOPICS: Dict[str, str] = {
    "homes": "Homes on offer (BHK types, sizes)",
    "amenities": "Amenities",
    "clubhouse": "Clubhouse",
    "open_space": "Land and open space",
    "towers": "Towers and floors",
    "design": "Architect and design partners",
    "specifications": "Specifications (flooring, fittings, kitchen)",
    "green": "Green features and certifications",
    "parking": "Parking",
    "security": "Security",
}
# marketing lines a buyer can do nothing with (owner 2026-11-04: keep every specific fact, drop only the empty lines): "Layouts are
# planned for natural light, ventilation, and daily comfort". They stay on the record, unshown, and the writer does not get them.
EMPTY_LINE = re.compile(r"natural light|ventilation|daily comfort|mid to high|multiple amenities|many users|lifestyle|thoughtful|"
                        r"well[- ]planned|spacious", re.I)
NOT_SAID = re.compile(r"₹|\brs\.?\s*\d|\blakh|\bcrore|\bprice|\bpossession|\bminutes?\b|\bmins?\b|\bkm\b|\bkms\b|\bdrive\b|\baway\b", re.I)
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
PLAN = re.compile(r"floor[-_ ]?plan|unit[-_ ]?plan|typical[-_ ]?floor|master[-_ ]?plan|site[-_ ]?plan|layout|cluster[-_ ]?plan|carpet|"
                  r"(?<![a-z])plans?(?![a-z])[^/]{0,30}bhk|bhk[^/]{0,30}(?<![a-z])plans?(?![a-z])", re.I)
BHK = re.compile(r"(?<![a-z\d])[1-5](?:\.5)?[-_ ]?bhk(?![a-z])", re.I)
FLAT_SHARE = 0.75                     # of a picture in its two commonest colours: more is a graphic, not a photo
JUNK = re.compile(r"project[-_]?map|compare[-_]?modal|recommendation|"   # a portal's own page furniture (squareyards /assets/images)
                  r"logo|icon|favicon|sprite|avatar|placeholder|loader|whatsapp|qr[-_]?code|award|certificate|team|director|"
                  r"chairman|testimonial|client|partner[-_]?logo|google[-_]?map|staticmap|badge|arrow|button|flag|blank|pixel|"
                  r"emoji|social|facebook|instagram|youtube|twitter|linkedin", re.I)
EMBEDDED = re.compile(r"""https?://[^\s"'<>()\\]+?\.(?:jpe?g|png|webp)(?=["'?\s\\])""", re.I)
# renders of rooms ("4-bhk-bedroom-1") are photos, not floor plans, unless they say plan or layout
ROOM = re.compile(r"bed\s*room|kitchen|living|foyer|bath|toilet|balcony|dining|lobby|interior", re.I)
SUBPAGE = re.compile(r"gallery|photos?|images|plans?|floor|layout|amenit|walkthrough", re.I)
MAX_SUBPAGES = 3                      # the builder's own gallery / plans pages under the project's page
EXT = re.compile(r"\.(jpe?g|png|webp)(?:$|\?)", re.I)

FetchBytes = Callable[[str], Awaitable[Optional[bytes]]]


# ---- highlights ------------------------------------------------------------------------------------------------------------

SYSTEM = ("You read one web page about a housing project in Pune and pick its main highlights for buyers, for THAT project only "
          "(not other projects on the page, not the builder company). One short bullet per topic, plain words, at most 20 "
          "words, no praise words (best, luxury, premium, world-class...). For each give the topic, the bullet and the exact "
          "sentence from the page it comes from, copied word for word. Topics: " + ", ".join(f"{k} ({v})" for k, v in TOPICS.items()) +
          ". Never prices, offers, possession or completion dates, distances or travel times. Leave out any topic the page does "
          'not state. Answer as JSON: {"highlights": [{"topic": "...", "text": "...", "quote": "..."}]}')

HINTS = re.compile(r"\b(bhk|sq\.?\s*ft|carpet|amenit\w*|club\s*house|clubhouse|pool|gym|garden|park|acres?|open\s*space|towers?|"
                   r"floors?|storey\w*|architect|designed|landscape|interiors?|flooring|vitrified|kitchen|modular|fittings|"
                   r"igbc|leed|green|solar|rain\s*water|parking|security|cctv|residences|apartments|homes|jogging|court|"
                   r"play|deck|lounge|spa)\b", re.I)


def relevant(text: str, name: str, limit: int = webfacts.PAGE_CHARS, regno: str = "") -> str:
    """The lines that can hold a highlight, in page order, up to `limit` characters (`webfacts.fact_lines`: long blocks cut into
    sentences, labels joined to their values, other projects' cards left out)."""
    first = (name or "").split()[:1]
    out, size = [], 0
    for ln in webfacts.fact_lines(text, name, regno):
        if len(ln) < 8 or len(ln) > webfacts.LONG_LINE:
            continue
        if HINTS.search(ln) or (first and first[0].lower() in ln.lower()):
            if size + len(ln) > limit:
                break
            out.append(ln)
            size += len(ln) + 1
    return "\n".join(out)


def bullet_ok(text: str, quote: str, page: str) -> bool:
    """The quote is on the page, every number of the bullet is in the quote, and the bullet has no sales words or banned topics."""
    from .enrich import BANNED   # enrich imports this module
    if not text or len(text) > 160 or BANNED.search(text) or NOT_SAID.search(text) or NOT_SAID.search(quote):
        return False
    if not webfacts.on_page(quote, page):
        return False
    have = {n.replace(",", "") for n in NUM.findall(quote)}
    return all(n.replace(",", "") in have for n in NUM.findall(text))


async def read_highlights(llm, src: dict, name: str, text: str, regno: str = "") -> tuple:
    """(readings, why): [{topic, text, quote, site, url, official}] that passed the checks."""
    part = relevant(text, name, regno=regno)
    if not part:
        return [], "no lines with highlights"
    try:
        out = await llm.json(SYSTEM, f"Project: {name}\nPage: {src['url']}\n\n{part}")
    except Exception as e:
        log.exception("profile: model call failed for %s", src["url"])
        return [], f"model call failed ({type(e).__name__})"
    rows = webfacts.listed(out, "highlights")
    if rows is None:
        return [], webfacts.NO_ANSWER
    readings, refused = [], 0
    for h in rows:
        topic, bullet, quote = str(h.get("topic") or ""), " ".join(str(h.get("text") or "").split()), str(h.get("quote") or "")
        if topic not in TOPICS:
            continue
        if not bullet_ok(bullet, quote, text):
            refused += 1
            continue
        readings.append({"topic": topic, "text": bullet.rstrip("."), "quote": " ".join(quote.split())[:300],
                         "site": src["site"], "url": src["url"], "official": src["official"]})
    return readings, f"{len(readings)} highlights" + (f", {refused} refused" if refused else "")


# a bullet that says what is not known ("Number of towers not specified", 2026-10-22) is not a highlight
VAGUE = re.compile(r"not (?:specified|mentioned|available|disclosed|stated|known)|no (?:specific|information|details)", re.I)


def agree(readings: List[dict]) -> List[dict]:
    """One bullet per topic: the builder's site's, else one two sites both state (the first site's wording), the second in its own
    words: a site copying the first's sentence is the same source (`webfacts.copied`)."""
    out = []
    readings = [r for r in readings if not VAGUE.search(r["text"])]
    for topic in TOPICS:
        rs = [r for r in readings if r["topic"] == topic]
        own = [r for r in rs if r["official"]]
        second = next((r for r in rs[1:] if rs and r["site"] != rs[0]["site"] and not webfacts.copied(r["quote"], rs[0]["quote"])), None)
        if own:
            pick, backing = own[0], [own[0]]
        elif second is not None:
            pick, backing = rs[0], [rs[0], second]
        else:
            continue
        out.append({"topic": topic, "text": pick["text"], "official": bool(own),
                    "sources": [{"site": r["site"], "url": r["url"], "quote": r["quote"]} for r in backing]})
    return out[:MAX_HIGHLIGHTS]


# ---- pictures --------------------------------------------------------------------------------------------------------------

# moved to webfacts (2026-12-04), which follows a builder's home page to the project's page with it
project_page = webfacts.project_page


def _attr(tag: str, name: str) -> str:
    m = re.search(r'\b' + name + r'\s*=\s*("([^"]*)"|\'([^\']*)\')', tag, re.I)
    return (m.group(2) if m.group(2) is not None else m.group(3)) if m else ""


def _largest(srcset: str) -> str:
    best, size = "", -1.0
    for part in srcset.split(","):
        bits = part.strip().split()
        if not bits:
            continue
        w = re.match(r"(\d+(?:\.\d+)?)[wx]$", bits[1]) if len(bits) > 1 else None
        n = float(w.group(1)) if w else 0.0
        if n > size:
            best, size = bits[0], n
    return best


def candidates(raw: str, base: str) -> List[dict]:
    """[{url, alt}] of the pictures a page shows, in page order: og:image first, then <img>/<source> (lazy-load attributes and
    the largest srcset entry too) and links straight to pictures. Logos, icons and other junk are left out."""
    out, seen = [], set()

    def add(src: str, alt: str = "") -> None:
        src = (src or "").strip()
        if not src or src.startswith("data:"):
            return
        url = urljoin(base, src)
        if not url.startswith("http") or not EXT.search(url) or url in seen or JUNK.search(urlparse(url).path + " " + alt):
            return
        seen.add(url)
        out.append({"url": url, "alt": " ".join(alt.split())[:140]})

    for m in re.finditer(r"<meta\b[^>]*>", raw or "", re.I):
        if _attr(m.group(0), "property").lower() in ("og:image", "og:image:url"):
            add(_attr(m.group(0), "content"))
    for m in re.finditer(r"<(img|source)\b[^>]*>", raw or "", re.I):
        tag = m.group(0)
        alt = _attr(tag, "alt") or _attr(tag, "title")
        for a in ("data-src", "data-lazy-src", "data-original", "src"):
            if _attr(tag, a):
                add(_attr(tag, a), alt)
                break
        for a in ("data-srcset", "srcset"):
            if _attr(tag, a):
                add(_largest(_attr(tag, a)), alt)
    for m in re.finditer(r"<a\b[^>]*>", raw or "", re.I):
        add(_attr(m.group(0), "href"), _attr(m.group(0), "title"))
    # pictures a site lists only in its page data and draws by script (godrejproperties.com: one <img> tag, 144 pictures in
    # __NEXT_DATA__, 2026-10-20); named from the file ("1-elevation-view-cmlz..." -> "elevation view")
    for m in EMBEDDED.finditer((raw or "").replace("\\/", "/").replace("\\u002F", "/")):
        url = m.group(0)
        stem = re.sub(r"-[a-z0-9]{20,}.*$", "", urlparse(url).path.rsplit("/", 1)[-1].rsplit(".", 1)[0])
        add(url, " ".join(dict.fromkeys(w for w in re.split(r"[-_]+", stem) if w and not re.fullmatch(r"\d+(x\d+)?", w))))
    return out


def subpages(raw: str, base: str) -> List[str]:
    """Links from the builder's project page to its own gallery or plans pages (lodhagroup.com/.../lodha-camelot-kharadi/plans)."""
    root = urlparse(base)
    stem = root.path.rstrip("/") + "/"
    out = []
    for m in re.finditer(r"<a\b[^>]*>", raw or "", re.I):
        u = urlparse(urljoin(base, _attr(m.group(0), "href")))
        if u.netloc == root.netloc and u.path.startswith(stem) and SUBPAGE.search(u.path[len(stem):]):
            url = f"{u.scheme}://{u.netloc}{u.path}"
            if url not in out:
                out.append(url)
    return out[:MAX_SUBPAGES]


def kind_of(c: dict) -> str:
    """"plan" (its own words say so), "maybe" (only a home size, "2 bhk": a plan, or an advert with the builder's search words
    on it, so a look must say: never its drawing) or "photo"."""
    where = unquote(urlparse(c["url"]).path) + " " + c.get("alt", "")
    if ROOM.search(where) and not re.search(r"plan|layout", where, re.I):
        return "photo"
    return "plan" if PLAN.search(where) else "maybe" if BHK.search(where) else "photo"


async def fetch_bytes(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[bytes]:
    try:
        async with httpx.AsyncClient(timeout=webfacts.TIMEOUT, follow_redirects=True, transport=transport,
                                     headers={"User-Agent": webfacts.UA, "Accept": "image/*"}) as c:
            async with c.stream("GET", url) as r:
                if r.status_code != 200 or not (r.headers.get("content-type") or "").startswith("image/"):
                    return None
                if not websearch.site(str(r.url)).endswith(IMAGE_HOSTS) and not webfacts.same_owner(url, str(r.url)):
                    return None   # the picture's address sent us to another site
                body = b""
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_IMAGE_BYTES:
                        return None
                return body
    except Exception as e:
        log.info("profile: picture %s not read (%s)", url, type(e).__name__)
        return None


def _dhash(im: Image.Image) -> int:
    g = im.convert("L").resize((9, 8), Image.LANCZOS)
    px = list(g.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
    return bits


def flat(im: Image.Image) -> bool:
    """Almost all of it one or two colours: a logo, an icon, a blank tile, a route map or a plan on white, not a photo. Measured on
    368 stored builder photos (2026-11-04): all 18 at 0.73 or more were such, among them nearby hotels' logos on Leela's page."""
    counts = Counter((r // 32, g // 32, b // 32) for r, g, b in im.resize((64, 64)).getdata())
    return sum(n for _, n in counts.most_common(2)) / 4096 >= FLAT_SHARE


def drawn_plan(body: bytes) -> bool:
    """The picture is a floor plan by what it shows (white paper, thin walls, no colour), whatever its file name says. Off with
    PLAN_DETECT=off. Suyog Sweet Home's two 3D plans had hashed file names and were saved as photos."""
    if not config.load().plan_detect:
        return False
    try:
        with Image.open(io.BytesIO(body)) as im:
            im.load()
            return picture_checks.plan_like(im) and not _one_colour_lines(im)
    except Exception:
        return False


def _one_colour_lines(im: Image.Image) -> bool:
    """Nearly all its ink is coloured: a line icon (Sun Emerald's orange jumping child passed the plan test, 2026-12-29). A
    plan's walls are black or grey."""
    px = list(im.convert("RGB").resize((160, 160), Image.BILINEAR).getdata())
    ink = [p for p in px if min(p) < 200]
    return bool(ink) and sum(max(p) - min(p) > 48 for p in ink) > 0.8 * len(ink)


def picture(body: bytes, kind: str) -> Optional[tuple]:
    """(RGB image at most KEEP_SIDE, hash) when it is big enough and of a picture's shape, else None."""
    try:
        im = Image.open(io.BytesIO(body))
        im.load()
        im = im.convert("RGB")
    except Exception:
        return None
    w, h = im.size
    if kind == "plan":
        if min(w, h) < MIN_PLAN_SIDE:
            return None
    elif w < MIN_PHOTO_W or h < MIN_PHOTO_H or not 1.0 <= w / h <= 2.6 or flat(im):   # landscape photos and renders; banners strips out
        return None
    im.thumbnail((KEEP_SIDE, KEEP_SIDE))
    return im, _dhash(im)


def _caption(c: dict, kind: str, name: str) -> str:
    alt = readable_alt(c.get("alt"))   # "DesktopSlider2" or "slide_6.jpg" says nothing: the caption names the project
    if kind == "plan":   # the file's name says which plan more often than the alt text does
        f = unquote(urlparse(c["url"]).path).rsplit("/", 1)[-1]
        if re.search(r"master[-_ ]?pa?la?n", f, re.I):
            return f"{name} master plan"
        m = re.search(r"(\d(?:\.5)?)[-_ ]?bhk([-_ ]?with[-_ ]?study)?", f, re.I)
        if m:
            return f"{name} {m.group(1)} BHK{' with study' if m.group(2) else ''} floor plan"
    if (len(alt) >= 4 and not re.fullmatch(r"(?i)(image|img|photo|banner|slide)?[\s_-]*\d*", alt) and alt.lower() != name.lower()
            and not names_another(alt, name)):
        return alt
    return f"{name} floor plan" if kind == "plan" else name


def names_another(alt: str, name: str) -> bool:
    """True when the alt names some words of this project's name but not all of them: the builder's other project. Lodha
    Camelot's plans page labels its 3 Bed with study plan "Lodha Magnus - 3 Bed Residence with Study Unit Plan" (2026-12-25),
    and a caption copied from it would put another project's name under this project's plan."""
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 2]
    said = set(re.findall(r"[a-z0-9]+", alt.lower()))
    hits = [w for w in words if w in said]
    return bool(hits) and len(hits) < len(words)


# where a builder's site may keep its pictures. A picture anywhere else is not the builder's (2026-11-04: a dead link on Empyrean's
# site redirected to a travel site, and the Taj Mahal went on a Kharadi project's page as the builder's picture)
IMAGE_HOSTS = ("windows.net", "website-files.com", "amazonaws.com", "wixstatic.com", "cloudfront.net", "googleusercontent.com",
               "cloudinary.com", "imagekit.io", "sanity.io", "azureedge.net", "ctfassets.net", "squarespace-cdn.com", "wp.com")
FILE_ADDRESS = re.compile(r"\.(?:jpe?g|png|webp|gif|svg|pdf)(?:\?.*)?$", re.I)


def foreign_picture(url: str, site: str) -> bool:
    """The picture is on a host that is neither the builder's site, a place sites keep pictures, nor a site sharing its name."""
    return not websearch.site(url).endswith(IMAGE_HOSTS) and not webfacts.same_owner(url, "https://" + site)


NOT_ITS_PAGE = "the page is not this project's page"
PUNE_PLACES = re.compile(r"\b(?:pune|pimpri|chinchwad|pcmc|" + "|".join(re.escape(a.name.lower()) for a in AREAS) + r")\b")


def page_problem(s: dict, raw: str, name: str, regno: str, own: frozenset = frozenset(), doc: Optional[dict] = None) -> Optional[str]:
    """Why this page is not the builder's own page for this project, or None when it is. The address names the project, or the
    page prints its MahaRERA number (rohanbuilders.com/pune-homes/abhilasha-4 for "Rohan Abhilasha 4 Phase 1"). Never a parked
    address or a marketer's page, even on a domain with the builder's name. The rest are what the hand check of 2026-12-25 turned
    down: a page printing only other MahaRERA numbers is another project or phase (`own`: the numbers this page stands for), and
    one that prints none of ours and never says Pune may be another firm's project of the same name (a Jamshedpur "Serenity")."""
    if not s.get("official") or not raw:
        return "not the builder's site"
    if s.get("pinned") and not s.get("learned"):   # checked by hand
        return None
    text = webfacts.page_text(raw)
    if webfacts.parked_page(text):
        return "the address is for sale or parked"
    if webfacts.marketer_page(text) or webfacts.marketed_by_other(doc or {"promoter": ""}, text, s["url"]):
        return "the site is a marketer's, not the builder's"
    if s.get("learned"):   # a person took this project's pictures from here before
        return None
    numbers = {str(regno).upper(), *(str(n).upper() for n in own)}
    others = webfacts.other_numbers(text, numbers)
    if others:
        return f"the page prints another MahaRERA number ({others[0]})"
    prints = any(webfacts.prints_regno({"regno": n}, text) for n in numbers)
    if not prints and not project_page(s["url"], name):
        return NOT_ITS_PAGE
    if not prints and not PUNE_PLACES.search(f"{s['url']} {text}".lower()):
        return "the page never says Pune: it may be another firm's project of the same name"
    return None


def builders_page(s: dict, raw: str, name: str, regno: str, own: frozenset = frozenset(), doc: Optional[dict] = None) -> bool:
    return page_problem(s, raw, name, regno, own, doc) is None


# "Bro" on its own is a brochure in a file name: Goel Ganga's "Platinum-Bro-for-Mobile-Version.pdf" (2026-12-25)
BROCHURE_LINK = re.compile(r"brochure|floor[-_ ]?plans?|master[-_ ]?plan|unit[-_ ]?plans?|e[-_ ]?brochure|(?<![a-z])bro(?![a-z])", re.I)
MAX_BROCHURE_LINKS = 4
# a PDF address anywhere in the page or its scripts: buttons that open the file by script, data-href, JSON page data
PDF_IN_PAGE = re.compile(r"""["'(]([^"'<>()]*?\.pdf)(?:[?#][^"'<>()]*)?["')]""", re.I)   # whole, between quotes: names have spaces
ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.I | re.S)


def pdf_url(base: str, link: str) -> str:
    """A link as a fetchable address: Windows slashes turned round (sharadaalliance.com writes images\\pdf\\x.pdf) and spaces
    escaped ("ANP Universe - Brochure.PDF")."""
    link = (link or "").strip().replace("\\/", "/").replace("\\", "/")
    url = urljoin(base, link)
    return url.replace(" ", "%20")


def brochure_links(sources: List[dict], raw_of: Dict[str, str], name: str, regno: str, own: frozenset = frozenset(),
                   doc: Optional[dict] = None) -> List[str]:
    """PDFs the builder's own project page links, on its own site, that name a brochure or plans: the brochure reader
    (propertyfacts.brochure_once) reads each once and its plans reach the page when the brochure prints this project's MahaRERA
    number. The Strand's site hands its brochure to anyone who fills a form; the file is a plain link in its script (2026-12-01).
    A builder's corporate profile or environment report is not a brochure of the project, so the name must say so.
    The project page's own gallery and plans pages (read by `pictures` into raw_of) count as the project page, and a link's
    words count as well as its address: most builders write "Download Brochure" on a link to "/assets/pdf/xyz.pdf" (2026-12-11:
    of 161 hot projects, 155 had their builder's page read and 8 had a brochure found)."""
    out: List[str] = []

    def add(base: str, link: str, words: str) -> None:
        url = pdf_url(base, link)
        path = urlparse(url).path
        if (url.startswith("http") and path.lower().endswith(".pdf") and webfacts.same_owner(base, url)
                and BROCHURE_LINK.search(path + " " + words) and url not in out):
            out.append(url)

    pages_ = [s for s in sources if builders_page(s, raw_of.get(s["url"]) or "", name, regno, own, doc)]
    seen = {s["url"] for s in pages_}
    for s in pages_:   # its subpages (gallery, plans) after it, on the same site
        stem = s["url"].rstrip("/") + "/"
        for url in raw_of:
            if url not in seen and url.startswith(stem):
                seen.add(url)
                pages_.append({**s, "url": url})
    for s in pages_:
        raw = raw_of.get(s["url"]) or ""
        for m in ANCHOR.finditer(raw):
            attrs, inner = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
            words = f"{_attr('<a ' + attrs + '>', 'title')} {inner}"
            for key in ("href", "data-href", "data-pdf", "data-url"):
                if _attr("<a " + attrs + ">", key):
                    add(s["url"], _attr("<a " + attrs + ">", key), words)
        for m in PDF_IN_PAGE.finditer(raw.replace("\\/", "/")):
            add(s["url"], m.group(1), "")
    return out[:MAX_BROCHURE_LINKS]


BROCHURE_MIN_INR = 8_000_000             # owner 2026-12-11: the brochure push is for projects with homes at 80 lakh or more
BROCHURE_FROM = "2027-01-01"
BROCHURE_SEARCH_DAYS = 30


def brochure_target(doc: dict, now: datetime) -> bool:
    """The projects the brochure search is for (owner, 2026-12-11): hot, completing in 2027 or later, homes still unbooked and a
    home priced at 80 lakh or more. Others find a brochure only when their builder's page links it, or when a buyer asked for
    its plans or brochure in the last BROCHURE_SEARCH_DAYS (`brochure_wanted_at`, set by areastats.materials.want)."""
    wanted = doc.get("brochure_wanted_at")
    if isinstance(wanted, datetime) and (now.replace(tzinfo=None) - wanted.replace(tzinfo=None)).days < BROCHURE_SEARCH_DAYS:
        return True
    if int(doc.get("hot_score") or 0) < hot.HOT_MIN:
        return False
    day = str(doc.get("completion_now") or "")[:10]
    if not day or day < BROCHURE_FROM:
        return False
    if int(doc.get("units_total") or 0) <= int(doc.get("units_booked") or 0):
        return False
    prices = [int(v) for r in (doc.get("prices") or {}).get("rows") or [] for v in (r.get("from_inr"), r.get("to_inr")) if v]
    return bool(prices) and max(prices) >= BROCHURE_MIN_INR


def own_domain(sources: List[dict], raw_of: Dict[str, str], name: str, regno: str, own: frozenset = frozenset(),
               doc: Optional[dict] = None) -> str:
    """The builder's own site for this project (its project page read), or ""."""
    for s in sources:
        if builders_page(s, raw_of.get(s["url"]) or "", name, regno, own, doc):
            return urlparse(s["url"]).netloc
    return ""


async def searched_brochures(search: Optional[websearch.Search], domain: str, name: str) -> List[str]:
    """PDFs Google holds on the builder's own site that name the project and a brochure or plans: one search. Many builders
    hand the file out after a form, yet the file itself is public and Google has it. Never a portal's copy: the address must be
    on the builder's site."""
    if search is None or not domain:
        return []
    words = [w for w in re.findall(r"[a-z0-9]+", name.lower()) if len(w) > 2]
    try:
        results = await search(f"site:{domain} {name} brochure pdf")
    except Exception as e:
        log.info("profile: brochure search for %s failed (%s)", name, type(e).__name__)
        return []
    out: List[str] = []
    for r in results:
        link = str(r.get("link") or "")
        path = urlparse(link).path.lower()
        said = f"{path} {r.get('title') or ''}".lower()
        if (path.endswith(".pdf") and webfacts.same_owner(f"https://{domain}/", link) and BROCHURE_LINK.search(said)
                and (not words or any(w in said for w in words)) and link not in out):
            out.append(link.replace(" ", "%20"))
    return out[:MAX_BROCHURE_LINKS]


async def pictures(sources: List[dict], raw_of: Dict[str, str], name: str, regno: str, fetch: FetchBytes,
                   media_dir: Path = MEDIA_DIR, page: Optional[webfacts.Fetch] = None, own: frozenset = frozenset(),
                   doc: Optional[dict] = None, look: Optional[picturejudge.Look] = None,
                   rejected: Optional[Dict[str, str]] = None, checked: Optional[Dict[str, str]] = None) -> tuple:
    """(photos, plans, why): saved pictures from the builder's own project page(s) and its gallery / plans pages. `look` judges
    them by eye (picturejudge); `rejected` ({address: kind}) are the ones turned down before, never fetched again, and gets
    this round's. `checked` ({address: photo or plan}) is what a look has passed: once a project has some, a round that cannot
    look (no key, no room today) takes only those, so what was turned away does not come back through the side door."""
    rejected = {} if rejected is None else rejected
    checked = {} if checked is None else checked
    problems = {s["url"]: page_problem(s, raw_of.get(s["url"]) or "", name, regno, own, doc) for s in sources}
    pages_ = [s for s in sources if problems[s["url"]] is None]
    if not pages_:
        why = next((problems[s["url"]] for s in sources if s.get("official") and raw_of.get(s["url"])
                    and problems[s["url"]] != NOT_ITS_PAGE), None)
        return [], [], "no builder page for the project" + (f": {why}" if why else "")
    if page is not None:   # its own gallery and plans pages first: the main page spends the budget on icons
        subs = []
        for sub in subpages(raw_of[pages_[0]["url"]], pages_[0]["url"]):
            if FILE_ADDRESS.search(sub):   # a picture is not a page; read as one it can be anything the link now redirects to
                continue
            raw = await page(sub)
            if raw:
                raw_of[sub] = raw
                subs.append({**pages_[0], "url": sub})
        pages_ = subs + pages_
    folder = media_dir / re.sub(r"[^A-Za-z0-9]", "", regno).lower()
    tmp = folder.with_name(folder.name + ".new")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    photos, plans, unsure, hashes, tried = [], [], [], [], 0
    rooms = {"photo": (photos, MAX_PHOTOS), "plan": (plans, MAX_PLANS), "maybe": (unsure, MAX_PLANS)}
    for src in pages_:
        for c in candidates(raw_of[src["url"]], src["url"]):
            kind = kind_of(c)
            room, limit = rooms[kind]
            if tried >= MAX_CANDIDATES or len(photos) >= MAX_PHOTOS and len(plans) >= MAX_PLANS:
                break
            if len(room) >= limit or foreign_picture(c["url"], src["site"]) or c["url"] in rejected:
                continue
            tried += 1
            body = await fetch(c["url"])
            if body and kind == "photo" and drawn_plan(body):   # named like a photo (a hashed file name), drawn like a floor plan
                kind, room = "plan", plans
                if len(plans) >= MAX_PLANS:
                    continue
            got = picture(body, "photo" if kind == "photo" else "plan") if body else None
            if got is None:
                continue
            im, h = got
            at = len(room)
            twin = None if kind != "photo" else next((p for p in photos if same_photo(h, _hash_of(p))), None)
            if any(bin(h ^ x).count("1") < NEAR for x in hashes if twin is None or x != _hash_of(twin)):
                continue
            if twin is not None:   # the same render again: the larger copy stays, in the first one's place
                if im.size[0] * im.size[1] <= (twin["width"] or 0) * (twin["height"] or 0):
                    continue
                at = photos.index(twin)
                photos.remove(twin)
                hashes.remove(_hash_of(twin))
                (tmp / twin["file"]).unlink(missing_ok=True)
            hashes.append(h)
            file = f"{h:016x}.webp"
            im.save(tmp / file, "WEBP", quality=82, method=4)
            room.insert(at, {"file": file, "width": im.size[0], "height": im.size[1],
                             "alt": _caption(c, "plan" if kind == "plan" else "photo", name), "image_url": c["url"],
                             "page_url": src["url"], "site": src["site"], "source": "builder",
                             **({"vouched": True} if kind == "plan" else {}),
                             **({"plan_alt": _caption({**c, "alt": ""}, "plan", name)} if kind == "maybe" else {})})   # its alt is search words
    turned_down = ""
    if photos or plans or unsure:
        photos, plans, turned_down = await judged(photos, plans, tmp, look, rejected, checked, unsure)
    if not photos and not plans:
        shutil.rmtree(tmp, ignore_errors=True)
        return [], [], f"no usable pictures ({tried} tried){turned_down}"
    shutil.rmtree(folder, ignore_errors=True)   # the new set replaces the old one
    tmp.rename(folder)
    rel = folder.relative_to(Path("uploads")).as_posix() if folder.is_relative_to(Path("uploads")) else folder.as_posix()
    for p in photos + plans:
        p["path"] = f"{rel}/{p.pop('file')}"
    for p in photos:   # the 640 px copy a phone is sent (the plans are not shown small)
        make_small(folder / Path(p["path"]).name)
    return photos, plans, f"{len(photos)} photos, {len(plans)} floor plans ({tried} tried){turned_down}"


async def judged(photos: List[dict], plans: List[dict], folder: Path, look: Optional[picturejudge.Look],
                 rejected: Dict[str, str], checked: Dict[str, str], unsure: Optional[List[dict]] = None) -> tuple:
    """(photos, plans, note) after the model has looked: what it turns down is deleted and remembered, a plan among the photos
    moves to the plans, and the other way round. No verdict leaves a picture where it was, unless the project has pictures a
    look has passed before (`checked`, which also gets this round's): then only those stay. `unsure` ones (a home size and
    nothing else, kind_of) go nowhere without a verdict: the next round asks again."""
    items = [(x, picturejudge.PHOTO) for x in photos] + [(x, picturejudge.PLAN) for x in plans] + [(x, "") for x in unsure or []]
    images = []
    for x, _ in items:
        with Image.open(folder / x["file"]) as im:
            images.append(im.convert("RGB"))
    found = await look(images) if look is not None else None
    found = found or {}
    strict = not found and bool(checked)
    keep: Dict[str, List[dict]] = {picturejudge.PHOTO: [], picturejudge.PLAN: []}
    dropped: Counter = Counter()
    waiting = 0
    for i, (x, was) in enumerate(items):
        kind, plan_alt = found.get(i), x.pop("plan_alt", None)
        if kind in picturejudge.DROPPED:
            dropped[picturejudge.DROPPED[kind]] += 1
            rejected[x["image_url"]] = kind
            checked.pop(x["image_url"], None)
            (folder / x["file"]).unlink(missing_ok=True)
            continue
        to = picturejudge.KEPT[kind] if kind else checked.get(x["image_url"]) if strict else was
        if not was and to == picturejudge.PHOTO and not _landscape(x):   # a tall or square picture is no photo of ours
            (folder / x["file"]).unlink(missing_ok=True)
            continue
        if to not in keep:
            waiting += 1
            (folder / x["file"]).unlink(missing_ok=True)
            continue
        if kind:
            checked[x["image_url"]] = to
        if to == picturejudge.PLAN and plan_alt:
            x["alt"] = plan_alt
        keep[to].append(x)
    note = "; turned down " + ", ".join(f"{n} {what}" for what, n in sorted(dropped.items())) if dropped else ""
    if waiting:
        note += f"; {waiting} new pictures wait to be looked at"
    return keep[picturejudge.PHOTO][:MAX_PHOTOS], keep[picturejudge.PLAN][:MAX_PLANS], note


def _landscape(x: dict) -> bool:
    return x["width"] >= MIN_PHOTO_W and x["height"] >= MIN_PHOTO_H and 1.0 <= x["width"] / x["height"] <= 2.6


# ---- which stored plans may be shown ---------------------------------------------------------------------------------------
@lru_cache(maxsize=4096)
def _drawn_file(path: str) -> bool:
    """A saved picture (named by its own hash, so it never changes) is drawn like a floor plan."""
    try:
        body = (UPLOADS / path).read_bytes()
    except OSError:
        return False
    return drawn_plan(body)


def vouched_plans(profile: Optional[dict]) -> List[dict]:
    """The stored plans something says are plans (Sun Emerald, 2026-12-29: six adverts, an icon and a yoga picture stood under
    "Floor plans" because the builder's alt text said "2 bhk flats in kharadi"). A builder page's picture needs one of: a look
    that passed it as a plan, plan words or a drawing when it was read, or, for one saved before this rule, plan words in its
    address or in the builder's own words for it, or the drawing itself where those words give no bare home size. Brochure and
    other plans are theirs to check."""
    profile = profile or {}
    checked = {r["url"]: r.get("kind", "") for r in profile.get("checked_pictures") or [] if r.get("url")}
    name = str(profile.get("name") or "").lower()

    def says(p: dict) -> bool:
        url = p.get("image_url")
        if p.get("source") != "builder" or not url:
            return True
        if p.get("vouched") or checked.get(url) == picturejudge.PLAN:
            return True
        alt = str(p.get("alt") or "")
        if name and alt.lower().startswith(name):   # our own caption (_caption), which says "floor plan" whatever the picture is
            alt = ""
        words = f"{unquote(urlparse(url).path)} {alt}"
        if PLAN.search(words):
            return True
        return not BHK.search(words) and bool(p.get("path")) and _drawn_file(p["path"])

    return [p for p in profile.get("plans") or [] if says(p)]


# ---- the builder's brochure, uploaded by an agent (propertyfacts.brochure) -------------------------------------------------
UPLOADS = Path("uploads")
BROCHURE_PLAN_KINDS = ("floor_plan", "master_plan")


def _safe(s: str) -> str:   # as propertyfacts.brochure names a listing's folder
    return re.sub(r"[^A-Za-z0-9_-]", "", str(s))[:64] or "x"


TEXT_PAGE_WHITE = 0.5   # of a brochure page near white: Sukhwani Skylines' pages of words measured 0.71 to 0.75, its page of renders 0.29


def _mostly_paper(pic: Image.Image) -> bool:
    """True for a brochure page that is words on white paper with a small drawing, not a picture filling the page."""
    counts = pic.convert("L").resize((90, 90)).histogram()
    return sum(counts[240:]) >= TEXT_PAGE_WHITE * sum(counts)


async def brochure_pictures(db, regno: str, name: str, media_dir: Path = MEDIA_DIR, uploads: Path = UPLOADS) -> tuple:
    """(photos, plans, why) from the latest read brochure whose MahaRERA number is this project's (MahaRERA returned it), or one
    of its group's registrations. Floor and master plans become plans, renders photos (labelled
    artist's impressions). Only pictures a person ticked in Studio ("confirmed") are taken: a reading the reader made on its
    own, pending, stays off the page (owner, 2026-12-25: what an uploaded brochure puts on a page must be checked first; the
    server trial that day had the reader wrong or short on 3 of 6 brochures). Source "brochure"."""
    q = {"status": "done", "registration.status": "verified",
         "$or": [{"registration.rera_no": regno}, {"registration.group.registrations": regno}]}
    kits = await db.get_collection("brochures").find(q).sort("uploaded_at", -1).limit(3).to_list(3)
    # plans from the newest brochure that has plans, renders from the newest that has renders: a newer edition with renders
    # only (Venkatesh's link now opens one) must not take the plans off the page (Kharadi trial, 2026-12-25)
    got_photos: list = []
    got_plans: list = []
    for kit in kits:
        src = uploads / "brochures" / _safe(kit["listing_id"]) / str(kit.get("sha256") or "")
        out = media_dir / (re.sub(r"[^A-Za-z0-9]", "", regno).lower() + "-brochure")
        photos, plans = [], []
        paper: set = set()
        for im in kit.get("images") or []:
            kind = im.get("kind")
            f = src / f"{_safe(im.get('id'))}.jpg"
            if im.get("state") != "confirmed" or kind not in BROCHURE_PLAN_KINDS + ("render",) or not f.is_file():
                continue
            room = plans if kind in BROCHURE_PLAN_KINDS else photos
            if len(room) >= (MAX_PLANS if room is plans else MAX_PHOTOS) or (got_plans if room is plans else got_photos):
                continue
            try:
                pic = Image.open(f)
                pic.load()
                pic = pic.convert("RGB")
            except Exception:
                continue
            pic.thumbnail((KEEP_SIDE, KEEP_SIDE))
            out.mkdir(parents=True, exist_ok=True)
            # an older brochure's pictures get its file's name in front: two kits both have a "p5"
            file = f"{_safe(im.get('id'))}.webp" if kit is kits[0] else f"{str(kit.get('sha256') or '')[:8]}-{_safe(im.get('id'))}.webp"
            pic.save(out / file, "WEBP", quality=82, method=4)
            if room is photos:
                make_small(out / file)
            configs = " / ".join(im.get("configs") or [])
            alt = (f"{name} {configs} floor plan" if configs and kind == "floor_plan" else f"{name} master plan" if kind == "master_plan"
                   else f"{name} floor plan" if kind == "floor_plan" else f"{name}, artist's impression")
            rel = out.relative_to(Path("uploads")).as_posix() if out.is_relative_to(Path("uploads")) else out.as_posix()
            room.append({"path": f"{rel}/{file}", "width": pic.size[0], "height": pic.size[1],
                         "alt": f"{alt} (page {im.get('page')} of the builder's brochure)", "site": None, "page_url": None,
                         "source": "brochure"})
            if room is photos and _mostly_paper(pic):
                paper.add(room[-1]["path"])
        # the first photo is the project's card and the page's hero: "Welcome to Skylines", a page of words, led Sukhwani Skylines
        # (2026-12-27), so such pages stay in the gallery but come after the ones that are pictures
        photos.sort(key=lambda p: p["path"] in paper)
        got_photos = got_photos or photos
        got_plans = got_plans or plans
        if got_photos and got_plans:
            break
    if got_photos or got_plans:
        return got_photos, got_plans, f"brochure: {len(got_photos)} renders, {len(got_plans)} plans"
    return [], [], "no brochure" if not kits else "brochure has no plans or renders"


# ---- the brochure itself and what it says (owner 2026-12-11: "download button should get us the number") -----------------
# A verified brochure (its MahaRERA number is this project's or its group's) gives the page more than plans: the PDF to download,
# behind the same name-and-mobile form as the plans, and the facts read from it. Facts come in three kinds only, each with the
# page it is on: carpet areas per home type, amenities and specifications. The builder's name, address, possession and tower
# counts are MahaRERA's, never the brochure's: a code read gave "MEET YOUR SOULMATE" as The Strand's promoter, and "22nd floor"
# was its clubhouse, not its height. Amenities read by the code rules were sentence pieces ("brimming with"), so only the
# model's lists are kept. Carpet areas that contradict the page are held, not shown, and the reason stays on the record.
# Like the pictures, only facts a person ticked in Studio ("confirmed") are said: a pending reading is the reader's alone.

BHK_IN = re.compile(r"(\d(?:\.5)?)\s*BHK", re.I)
SQFT = re.compile(r"(\d[\d,]{2,5}(?:\.\d+)?)")
CARPET_MIN, CARPET_MAX = 250, 8000
DIFFERS = 0.15                        # a shared home type whose size is more than this apart is a conflict
MAX_AMENITIES, MAX_SPECS = 24, 12


async def verified_kit(db, regno: str) -> Optional[dict]:
    """The newest brochure kit proved to be this project's (or its group's) by the number printed in it."""
    q = {"status": "done", "registration.status": "verified",
         "$or": [{"registration.rera_no": regno}, {"registration.group.registrations": regno}]}
    kits = await db.get_collection("brochures").find(q).sort("uploaded_at", -1).limit(1).to_list(1)
    return kits[0] if kits else None


async def brochure_file(db, kit: Optional[dict], regno: str, name: str, media_dir: Path = MEDIA_DIR,
                        uploads: Path = UPLOADS) -> Optional[dict]:
    """Our copy of the verified brochure, beside the project's plans: {path, pages, from, source_url, sha256}, or None."""
    if not kit or not kit.get("sha256"):
        return None
    src = uploads / "brochures" / _safe(kit["listing_id"]) / f"{kit['sha256']}.pdf"
    if not src.is_file():
        return None
    out = media_dir / (re.sub(r"[^A-Za-z0-9]", "", regno).lower() + "-brochure")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:60] or "project"
    dest = out / f"{slug}-brochure-{kit['sha256'][:8]}.pdf"
    if not dest.is_file():
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("*-brochure-*.pdf"):   # the builder's newer file replaces the old one
            old.unlink(missing_ok=True)
        shutil.copyfile(src, dest)
    site = str(kit["listing_id"]).startswith("site:")
    job = await db.get_collection("brochure_jobs").find_one({"sha256": kit["sha256"], "url": {"$exists": True}}, {"url": 1}) if site else None
    rel = dest.relative_to(UPLOADS).as_posix() if dest.is_relative_to(UPLOADS) else dest.as_posix()
    return {"path": rel, "pages": int(kit.get("pages") or 0), "from": "builder_site" if site else "agent",
            "source_url": (job or {}).get("url"), "sha256": kit["sha256"]}


def _sqft(value: Any) -> Optional[int]:
    m = SQFT.search(str(value or ""))
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    return int(n) if CARPET_MIN <= n <= CARPET_MAX else None


def _bhk(text: str) -> str:
    m = BHK_IN.search(text or "")
    return f"{m.group(1)} BHK" if m else ""


def page_sizes(doc: dict) -> Dict[str, tuple]:
    """Home types the page already states, with their size range when known: {"2 BHK": (low, high) or ()}."""
    out: Dict[str, tuple] = {}
    for r in (doc.get("prices") or {}).get("rows") or []:
        if _bhk(str(r.get("bhk") or "")):
            out.setdefault(_bhk(str(r.get("bhk"))), ())
    for s in doc.get("home_sizes") or []:
        b = _bhk(str(s.get("bhk") or ""))
        if b and s.get("low") and str(s.get("kind") or "carpet") == "carpet":
            out[b] = (float(s["low"]), float(s.get("high") or s["low"]))
    return out


def brochure_facts(kit: Optional[dict], doc: dict) -> dict:
    """{"carpet": [{bhk, low, high, page}], "amenities": {items, page}, "specs": {items, page}, "held": [reasons]}: what the
    page may say from the brochure: ticked facts only. Carpet areas are kept only when the number is in the words the brochure
    prints, and held when they contradict the page (no home type in common, or a shared one more than DIFFERS apart)."""
    out: dict = {"carpet": [], "amenities": None, "specs": None, "held": []}
    if not kit:
        return out
    sizes: Dict[str, List[tuple]] = {}
    for f in kit.get("facts") or []:
        if f.get("state") != "confirmed":
            continue
        key, quote = f.get("key"), str(f.get("quote") or "")
        if key == "carpet_area":
            bhk, n = _bhk(str(f.get("config") or "")), _sqft(f.get("value"))
            if bhk and n and str(n) in re.sub(r"[,\s]", "", quote):
                sizes.setdefault(bhk, []).append((n, int(f.get("page") or 0)))
        elif key in ("amenities", "specifications") and f.get("by") == "vision" and isinstance(f.get("value"), list):
            slot = "amenities" if key == "amenities" else "specs"
            if out[slot] is None:
                cap, top = (MAX_AMENITIES, 60) if slot == "amenities" else (MAX_SPECS, 140)
                items = list(dict.fromkeys(str(x).strip() for x in f["value"] if 3 <= len(str(x).strip()) <= top))
                items = [x for x in items if x.lower() != str(doc.get("name") or "").lower()][:cap]
                if len(items) >= 2:
                    out[slot] = {"items": items, "page": int(f.get("page") or 0)}
    carpet = [{"bhk": b, "low": min(n for n, _ in v), "high": max(n for n, _ in v), "page": v[0][1]}
              for b, v in sorted(sizes.items(), key=lambda kv: float(kv[0].split()[0]))]
    page = page_sizes(doc)
    if carpet and page:
        if not set(page) & {c["bhk"] for c in carpet}:
            out["held"].append(f"The brochure shows {', '.join(c['bhk'] for c in carpet)}; the page shows {', '.join(sorted(page))}.")
        for c in carpet:
            known = page.get(c["bhk"])
            if known and (abs(c["low"] - known[0]) > DIFFERS * known[0] or abs(c["high"] - known[1]) > DIFFERS * known[1]):
                out["held"].append(f"{c['bhk']}: the brochure says {c['low']}-{c['high']} sq ft carpet, the page {int(known[0])}-{int(known[1])}.")
    out["carpet"] = [] if out["held"] else carpet
    return out


# ---- illustrations: when no site has pictures of the project ---------------------------------------------------------------
# Owner 2026-10-22: "if we don't find images, add illustrative images". Drawn by Cloudflare's FLUX (free tier, ~2 s a picture),
# never called the project: source "ai", and the page says each one is an illustration made by AI. Never drawn as floor plans
# Off from 2026-11-04 (owner: "stop wasting ai"): 289 pictures on 103 pages, none shown on a page in search; the ones drawn stay.
# (a made-up layout of a real registered project would mislead); plans are asked for through the page's form instead.
CF_IMAGE_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell"
NO_TEXT = "Photorealistic architectural visualisation, no text, no letters, no logos, no watermarks, no people's faces in close-up."
Draw = Callable[[str], Awaitable[Optional[bytes]]]


async def cf_draw(prompt: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[bytes]:
    token, account = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if not token or not account:
        return None
    try:
        async with httpx.AsyncClient(timeout=120, transport=transport) as c:
            r = await c.post(CF_IMAGE_URL.format(account=account), headers={"Authorization": f"Bearer {token}"},
                             json={"prompt": f"{prompt} {NO_TEXT}", "steps": 6})
        if r.status_code != 200:
            log.info("profile: illustration not drawn (HTTP %s)", r.status_code)
            return None
        return base64.b64decode(((r.json() or {}).get("result") or {}).get("image") or "") or None
    except Exception as e:
        log.info("profile: illustration not drawn (%s)", type(e).__name__)
        return None


def place_of(doc: dict) -> str:
    area = BY_KEY.get(doc.get("locality") or "")
    return area.name if area else doc.get("place_locality") or doc.get("taluka") or "Pune"


def scenes(doc: dict, place: str) -> List[tuple]:
    """(caption, prompt) for each illustration, from MahaRERA's facts (towers, floors, homes or offices)."""
    t = doc.get("building_totals") or {}
    homes = bool(t.get("units_residential")) or not t.get("units_other")
    floors = t.get("max_floors")
    tall = f"{floors}-storey " if floors and floors > 2 else ""
    many = f"{t['towers']} " if (t.get("towers") or 0) > 1 else "a "
    if not homes:
        return [("Illustration: an office building of this kind",
                 f"Exterior of {many}modern {tall}glass office building in {place}, Pune, India, daytime, street level view."),
                ("Illustration: an office floor of this kind", "Bright modern open-plan office interior in Pune, India, daylight.")]
    return [("Illustration: towers of this kind", f"Exterior of {many}modern {tall}residential apartment tower"
             f"{'s' if (t.get('towers') or 0) > 1 else ''} in {place}, Pune, India, landscaped entrance, golden hour."),
            ("Illustration: a living room of this kind", "Living room of a new Indian apartment, vitrified tile floor, balcony door, "
             "daylight, simple modern furniture."),
            ("Illustration: amenities of this kind", "Rooftop swimming pool and garden deck of a residential tower in Pune, India, "
             "evening, city view.")]


async def illustrations(doc: dict, name: str, regno: str, place: str, draw: Optional[Draw] = None,
                        media_dir: Path = MEDIA_DIR) -> List[dict]:
    """Drawn pictures saved under uploads/project_media/<regno>-ai, [] when none could be drawn."""
    folder = media_dir / (re.sub(r"[^A-Za-z0-9]", "", regno).lower() + "-ai")
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for caption, prompt in scenes(doc, place):
        body = await (draw or cf_draw)(prompt)
        got = picture(body, "photo") if body else None
        if got is None:
            continue
        im, h = got
        file = f"{h:016x}.webp"
        im.save(folder / file, "WEBP", quality=80, method=4)
        rel = folder.relative_to(Path("uploads")).as_posix() if folder.is_relative_to(Path("uploads")) else folder.as_posix()
        out.append({"path": f"{rel}/{file}", "width": im.size[0], "height": im.size[1], "alt": f"{caption} (made by AI, not {name})",
                    "site": None, "page_url": None, "source": "ai"})
    return out


# ---- the step --------------------------------------------------------------------------------------------------------------

async def gather(store, doc: dict, llm, now: datetime, fetch: Optional[webfacts.Fetch] = None,
                 image: Optional[FetchBytes] = None, search: Optional[websearch.Search] = None,
                 media_dir: Path = MEDIA_DIR, draw: Optional[Draw] = None) -> tuple:
    """(step, register fields) for areastats.enrich."""
    if doc.get("cluster_primary"):
        return {"ok": True, "at": now, "checked": "read on the group's primary record"}, {}
    if pages.completion_passed(doc, now.date()) and not pages.buyable(doc, now.date()):
        # a finished project with homes left is still on the buyers' lists (seo.facets), so its pictures are read
        return {"ok": True, "at": now, "checked": "completion date passed: profile no longer read"}, {}
    # no model (no key, or today's budget spent: areastats.budget): the pictures are code and still read; the highlights stay
    # as the last round found them
    deferred = getattr(llm, "deferred", 0)
    exact, name = pages.names(doc)[0], pages.family_name(doc)   # sites write about the whole project (webfacts.gather)
    results = await webfacts.results_for(store, doc, exact, search if search is not None else websearch.provider(), now,
                                          fetch or webfacts.read_page)
    sources = webfacts.sources_for(doc, results, name, limit=webfacts.MAX_TRIES)
    regno = doc.get("regno") or doc["_id"]
    old = doc.get("profile") or {}
    own = {str(regno)}   # every MahaRERA number this page stands for
    if doc.get("cluster_id"):
        async for d in store.db.get_collection("projects").find({"cluster_id": doc["cluster_id"]}, {"regno": 1}):
            own.add(str(d.get("regno") or d["_id"]))
    own = frozenset(own)
    rejected = {r["url"]: r.get("why", "") for r in old.get("rejected") or [] if r.get("url")}
    checked = {r["url"]: r.get("kind", "") for r in old.get("checked_pictures") or [] if r.get("url")}
    try:   # an agent's uploaded brochure of this project (or of its group): the builder's own plans and renders
        b_photos, b_plans, b_why = await brochure_pictures(store.db, regno, exact, media_dir)
    except Exception as e:
        log.exception("profile: brochure pictures failed for %s", regno)
        b_photos, b_plans, b_why = [], [], f"brochure failed ({type(e).__name__})"
    try:   # the verified brochure itself, to download behind the plans form, and what it says
        kit = await verified_kit(store.db, regno)
        b_file = await brochure_file(store.db, kit, regno, exact, media_dir)
        b_facts = brochure_facts(kit, doc)
    except Exception as e:
        log.exception("profile: brochure file or facts failed for %s", regno)
        b_file, b_facts = None, None
    readings, read, raw_of = [], [], {}
    photos, plans, why = [], [], "no web results name the project"
    read_put_off = None
    if sources:
        fetch = fetch or webfacts.read_page
        for src in sources:
            if sum(1 for r in read if r["why"] != "page not read") >= MAX_PAGES:
                break
            raw = await fetch(src["url"])
            if not raw:
                read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": False, "why": "page not read"})
                continue
            text = webfacts.page_text(raw)
            webfacts.confirm_own_site(doc, src, text)
            ok, not_ok = webfacts.about_whole_project(doc, name, text, src)
            if not ok:
                read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": False, "why": not_ok})
                continue
            raw_of[src["url"]] = raw
            if llm is None:
                read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": False, "why": "no model"})
                continue
            got, why_ = await read_highlights(llm, src, name, text, str(regno))
            readings += got
            read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": bool(got), "why": why_})
        read_put_off = llm is None or getattr(llm, "deferred", 0) > deferred   # before the picture judge asks anything
        try:
            photos, plans, why = await pictures(sources, raw_of, name, regno, image or fetch_bytes, media_dir, page=fetch,
                                                own=own, doc=doc, look=picturejudge.looker(llm, name), rejected=rejected,
                                                checked=checked)
        except Exception as e:
            log.exception("profile: pictures failed for %s", regno)
            photos, plans, why = [], [], f"pictures failed ({type(e).__name__})"
    highlights = agree(readings)
    put_off = read_put_off if read_put_off is not None else llm is None or getattr(llm, "deferred", 0) > deferred
    if put_off and old.get("highlights"):   # some pages were not read: the last full reading stands
        highlights = []
    # the builder's site, then the brochure (its plans first: they are the builder's own), then illustrations. Other sites'
    # pictures are not read (2026-10-29): no page shows them, so downloading them was work for nothing
    plans = (b_plans + plans)[:MAX_PLANS]
    photos = photos or b_photos
    why = f"{why}; {b_why}"
    if ILLUSTRATE and not photos and not old.get("photos"):
        try:   # nothing real ever found: illustrations, drawn once
            photos = await illustrations(doc, exact, regno, place_of(doc), draw, media_dir)
            why += f"; {len(photos)} illustrations drawn"
        except Exception as e:
            log.exception("profile: illustrations failed for %s", regno)
            why += f"; illustrations failed ({type(e).__name__})"
    links = brochure_links(sources, raw_of, name, regno, own, doc) if sources else []
    searched_at = old.get("brochure_searched_at")
    if (not links and not old.get("brochure_links") and sources and brochure_target(doc, now)
            and (not isinstance(searched_at, datetime)
                 or (now.replace(tzinfo=None) - searched_at.replace(tzinfo=None)).days >= BROCHURE_SEARCH_DAYS
                 or (isinstance(doc.get("brochure_wanted_at"), datetime)
                     and doc["brochure_wanted_at"].replace(tzinfo=None) > searched_at.replace(tzinfo=None)))):
        domain = own_domain(sources, raw_of, name, regno, own, doc)
        if domain:
            links = await searched_brochures(search if search is not None else websearch.provider(), domain, exact)
            searched_at = now
            why += f"; brochure search on {domain}: {len(links)} found"
    profile = {"at": now, "name": name, "read": read, "pictures": why, "brochure_searched_at": searched_at,
               # a round that finds nothing keeps the last good ones (a builder's site that is down for a day)
               # but never one that came from a site now known to be another project's
               "highlights": highlights or webfacts.without_sites(old.get("highlights"), webfacts.other_project_sites(read)),
               "photos": distinct_photos(photos or [x for x in kept(old.get("photos")) if x.get("image_url") not in rejected]),
               "plans": plans or [x for x in kept(vouched_plans(old)) if x.get("image_url") not in rejected],
               "rejected": [{"url": u, "why": w} for u, w in list(rejected.items())[-MAX_REJECTED:]],
               "checked_pictures": [{"url": u, "kind": k} for u, k in list(checked.items())[-MAX_REJECTED:]],
               "brochure_links": links or old.get("brochure_links") or [],
               "brochure": b_file or old.get("brochure"),
               "brochure_facts": b_facts if b_facts is not None else old.get("brochure_facts")}
    checked = f"{len(highlights)} highlights from {sum(1 for r in read if r['ok'])} of {len(read)} sites; {why}" + webfacts.no_answer_note(read)
    if put_off:
        checked += "; highlights not read: " + ("no LLM key" if llm is None else "the model budget is spent")
    return {"ok": bool(highlights or photos or plans or put_off and profile["highlights"]), "at": now, "checked": checked}, {"profile": profile}


def _hash_of(pic: dict) -> Optional[int]:
    """The picture's dHash: its saved file is named by it (pictures, brochure and AI files are not)."""
    m = re.fullmatch(r"([0-9a-f]{16})\.webp", str(pic.get("path") or pic.get("file") or "").rsplit("/", 1)[-1])
    return int(m.group(1), 16) if m else None


def same_photo(a: Optional[int], b: Optional[int]) -> bool:
    """Two photo hashes close enough to be one render (a recrop or resize of it); unhashed pictures are never the same."""
    return a is not None and b is not None and bin(a ^ b).count("1") < PHOTO_NEAR


def distinct_photos(photos: List[dict]) -> List[dict]:
    """The photos with near-duplicates dropped: of each set of copies the builder's, then the largest, stays, in the place of
    the first copy. Profiles saved before PHOTO_NEAR still hold both copies, so this also runs when a page reads one."""
    groups: List[List[dict]] = []
    for p in photos:
        h = _hash_of(p)
        group = next((g for g in groups if any(same_photo(h, _hash_of(x)) for x in g)), None)
        if group is None:
            groups.append([p])
        else:
            group.append(p)
    return [min(g, key=lambda p: (SOURCE_RANK.get(p.get("source") or "builder", 9),
                                  -(p.get("width") or 0) * (p.get("height") or 0))) for g in groups]


def kept(pics: Optional[List[dict]]) -> List[dict]:
    """Last round's pictures kept when this round found none, except the brochure's: those are read from the kit every round,
    so a page the agent dropped leaves the project page."""
    return [p for p in pics or [] if p.get("source") != "brochure"]


_WORD_NUMBERS = {w: str(n) for n, w in enumerate(("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
                                                  "eleven", "twelve"), 1)}
_WORD_NUMBER = re.compile(r"\b(" + "|".join(_WORD_NUMBERS) + r")\b", re.I)
_NOT_A_TERM = frozenset("a an and are as at by each for from has have in is it its of on or the this to with".split())
_COUNT = r"(\d[\d,]*)"
_TOWERS = re.compile(_COUNT + r"\s+(?:[a-z-]+\s+)?(?:towers?|buildings?|wings?)\b", re.I)
_FLOORS_EACH = re.compile(r"\b(?:each|all)\b[^.;]*?" + _COUNT + r"\s+(?:[a-z-]+\s+)?(?:floors?|stor(?:eys?|ies))\b|"
                          + _COUNT + r"\s+(?:[a-z-]+\s+)?(?:floors?|stor(?:eys?|ies))\s+(?:each|all)\b", re.I)
_SINGLE_TOWER = re.compile(r"\bsingle\b\s+(?:[a-z0-9-]+\s+)?(?:towers?|buildings?)\b", re.I)
_SITTING_IN = re.compile(r"\b(?:located|nestled|situated|set|sits?)\b(?:(?!\b(?:near|close|next|from|off|beside|opposite|towards?|by)\b)[^.;])*?"
                         r"\b(?:in|at)\b(?:(?!\b(?:near|close|next|from|off|beside|opposite|towards?|by)\b)[^.;])*", re.I)
# an area said in a bullet, in the units sites use: 53,171 square meters, 2.5 lakh sq ft, 4 acres
_AREA = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(lakh\s+|lac\s+)?(sq\.?\s*m(?:t|tr|eters?|etres?)?\b|square\s+met(?:er|re)s?|sq\.?\s*ft\b|sq\.?\s*feet|"
                   r"square\s+f(?:ee|oo)t|acres?\b)", re.I)
SQFT_PER = {"m": 10.7639, "f": 1.0, "a": 43560.0}   # by the unit's first letter after "sq"/"square", or acre
LAND_SLACK = 1.05    # the land figure is a site's too, so a bullet must be clearly larger to be called wrong
GREEN_SHARE = 0.75   # gardens, open or green space said to take more of the land than this is the site's size misread as theirs
# what a home buyer's society has: on a building of offices or shops a property site's list of them is another listing's
# (Aastha Business Bay, 28 offices: "Swimming pool, gym, children's play area, clubhouse" from one portal, 2026-11-19)
_HOME_AMENITY = re.compile(r"(?i)\b(?:swimming pool|children'?s? play|kids'? play|play area|clubhouse|club house|jogging track|"
                           r"senior citizen|party lawn|yoga|pet park)\b")
_GREEN = re.compile(r"(?i)\b(?:green|open|landscaped?|gardens?|park|recreation(?:al)?|lawns?)\b")
BACKED_SHARE = 0.5   # of the bullet's words the second site's sentence must hold, as well as every number


def _digits(text: str) -> str:
    return _WORD_NUMBER.sub(lambda m: _WORD_NUMBERS[m.group(1).lower()], text or "")


def _terms(text: str) -> set:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", _digits(text).lower()) if w not in _NOT_A_TERM}


def backed(text: str, quote: str) -> bool:
    """Does this sentence say what the bullet says? Two sites "agreeing" used to mean each said anything on the same topic: "2 towers"
    was backed by "The project consists of 3 towers", "six towers on 1.5 acres" by "It occupies an area of 1 Acre" (2026-11-02).
    A bullet naming home sizes needs a sentence naming the same sizes, no more and no fewer: Vraja Vilas Tower showed "1 BHK"
    (one portal's table, cut after its first row) backed by "The project offers 1, 2, 3, 5 BHK homes", beside a 4 BHK price, and
    221 of 754 such bullets on pages in search had a second site listing other sizes (2026-12-04)."""
    terms = _terms(text)
    numbers = {n.replace(",", "") for n in NUM.findall(_digits(text))}
    if not terms or not numbers <= {n.replace(",", "") for n in NUM.findall(_digits(quote))}:
        return False
    sizes = home_sizes(_digits(text))
    if sizes and home_sizes(_digits(quote)) != sizes:
        return False
    return len(terms & _terms(quote)) / len(terms) >= BACKED_SHARE


def elsewhere(text: str, doc: Optional[dict]) -> bool:
    """A bullet that sits the project in another of our areas. Builders sell a nearby name: Kohinoor Riverdale's own site says "the
    greenest pocket of Kharadi" of a Wagholi project. "Near Kharadi" and a line that also names the project's own place stay."""
    said = _SITTING_IN.search(text or "")
    area = BY_KEY.get((doc or {}).get("locality") or "")
    own = [x.lower() for x in (area.name if area else "", *(area.aliases if area else ()), str((doc or {}).get("pune_place_name") or "")) if x]
    if not said or not own or any(x in text.lower() for x in own):
        return False
    return any(re.search(rf"\b{re.escape(x.lower())}\b", said.group(0), re.I) and not any(x.lower() in o for o in own)
               for a in AREAS for x in (a.name, *a.aliases))


def land_sqft(doc: Optional[dict]) -> Optional[float]:
    """The project's land in sq ft, from its published web facts (webfacts `land_acres`), or None."""
    for f in ((doc or {}).get("web_facts") or {}).get("facts") or []:
        v = f.get("value") if f.get("key") == "land_acres" else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0:
            return float(v) * SQFT_PER["a"]
    return None


def larger_than_land(text: str, doc: Optional[dict]) -> bool:
    """A bullet giving a part of the project (green areas, a clubhouse) more ground than the whole site: Godrej Ivara showed
    "53,171 square meters planned for green and recreational areas" on 12.8 acres (about 51,800 square meters) until 2026-11-13:
    the site's own size read as its gardens'. So green or open ground over GREEN_SHARE of the land is wrong too. Built-up floor
    area can exceed the land, so a bullet about built space is left alone."""
    land = land_sqft(doc)
    if not land or re.search(r"(?i)built[- ]?up|carpet|floor area|saleable|construction|fsi|tower|clubhouse|club house", text or ""):
        return False
    for n, lakh, unit in _AREA.findall(text or ""):
        u = unit.lower()
        per = SQFT_PER["a"] if u.startswith("acre") else SQFT_PER["f"] if re.search(r"ft|fe|foot", u) else SQFT_PER["m"]
        size = float(n.replace(",", "")) * (100000 if lakh else 1) * per
        if size > land * LAND_SLACK or (_GREEN.search(text) and size > land * GREEN_SHARE):
            return True
    return False


def contradicts(text: str, doc: Optional[dict], official: bool = False) -> bool:
    """A bullet MahaRERA's buildings prove wrong: fewer towers than this one registration files, "a single tower" included (more may be the whole project's), or
    one floor count for each tower where the filed towers differ (Godrej Ivara: "each with 43 floors", filed 37 to 43), or taller than
    any filed tower (Kohinoor Riverdale: "6 towers with 30 floors each", filed 28). Not those two on the builder's own site: it counts
    habitable floors where MahaRERA files sanctioned ones (Neco Park Central: "18 habitable"). Or a bullet in another area (`elsewhere`),
    or a home society's amenities (pool, play area, clubhouse) on offices or shops from a property site, not the builder's."""
    if elsewhere(text, doc) or larger_than_land(text, doc):
        return True
    if not official and doc and not pages.homes(doc) and _HOME_AMENITY.search(text or ""):
        return True
    built = (doc or {}).get("buildings") or []
    plain = _digits(text)
    filed = ((doc or {}).get("building_totals") or {}).get("towers")
    if filed and any(int(n.replace(",", "")) < filed for n in _TOWERS.findall(plain)):
        return True
    if filed and filed > 1 and _SINGLE_TOWER.search(plain):   # Dreams Rakshak: "a single 12-floor tower", 2 buildings filed
        return True
    floors = {b["floors"] for b in built if isinstance(b.get("floors"), int) and b["floors"] > 0}
    each = _FLOORS_EACH.search(plain)
    if official or not each or not floors:
        return False
    return len(floors) > 1 or int((each.group(1) or each.group(2)).replace(",", "")) > max(floors)


def shown_highlights(profile: Optional[dict], doc: Optional[dict] = None) -> List[dict]:
    """The highlights a page, the page-text model and the page check use: those MahaRERA does not contradict, each with only the
    sources that say it, so the page's "a property site" or "2 property sites" is true. The record keeps every reading."""
    out = []
    for h in (profile or {}).get("highlights") or []:
        if contradicts(str(h.get("text") or ""), doc, bool(h.get("official"))) or EMPTY_LINE.search(str(h.get("text") or "")):
            continue
        sources = h.get("sources") or []
        if not h.get("official"):
            sources = sources[:1] + [x for x in sources[1:] if backed(str(h.get("text") or ""), str(x.get("quote") or ""))]
        out.append({**h, "sources": sources})
    return out


def lines(profile: Optional[dict], doc: Optional[dict] = None) -> List[str]:
    """The highlights as labelled lines for the page-text model (areastats.enrich.facts_text)."""
    return [f"{TOPICS.get(h['topic'], h['topic'])}: {h['text']} (from {', '.join(s['site'] for s in h['sources'])})"
            for h in shown_highlights(profile, doc)]


def confirmed(h: dict) -> bool:
    """A highlight a page may state: from the builder's own site, or two sites that say it (seo-system rule 9). One property site's
    word stays on the record, for the page-text model and the page check, but not on the page: "(not yet confirmed)" beside an
    amenity read as an unfinished page (outside review of Godrej Ivara, 2026-11-20)."""
    return bool(h.get("official")) or len(h.get("sources") or []) >= 2


def public(profile: Optional[dict], doc: Optional[dict] = None) -> Optional[dict]:
    """What a project page shows: highlights with their sources, pictures with where they came from; None when there is nothing.
    Pictures copied from other sites and AI illustrations stay on the record and are never shown (pages.shown_pictures). Only the builder's site keeps its link: the
    page calls a linked source "the builder's site", which said so of property portals until 2026-11-02."""
    if profile:
        def ours(pics: List[dict]) -> List[dict]:   # the last check, for pictures saved before the reader knew better
            return [p for p in pics if not (p.get("source") == "builder" and p.get("image_url") and p.get("site") and foreign_picture(p["image_url"], p["site"]))]
        profile = {**profile, "photos": ours(pages.shown_pictures(profile.get("photos"))),
                   "plans": ours(pages.shown_pictures(vouched_plans(profile)))}
    facts = (profile or {}).get("brochure_facts") or {}
    said = {"carpet": facts.get("carpet") or [], "amenities": facts.get("amenities"), "specs": facts.get("specs")}
    if not (said["carpet"] or said["amenities"] or said["specs"]):
        said = None
    if not profile or not (profile.get("highlights") or profile.get("photos") or profile.get("plans") or said
                           or (profile.get("brochure") or {}).get("path")):
        return None
    pdf = profile.get("brochure") or {}
    at = profile.get("at")

    def there(p: dict) -> bool:   # a picture whose file is gone is an empty frame on the page
        return bool(p.get("path")) and not gone("/uploads/" + p["path"])

    def pic(p: dict) -> dict:
        small = small_url_of("/uploads/" + p["path"])   # the 640 px copy, once made (projectphotos.sizes backfills the old ones)
        return {"url": "/uploads/" + p["path"], **({"small_url": small} if small else {}), "width": p.get("width"), "height": p.get("height"), "alt": p.get("alt") or "",
                "site": p.get("site"), "page_url": p.get("page_url"), "source": p.get("source") or "builder"}
    return {"read_at": at.date().isoformat() if isinstance(at, datetime) else None,
            "highlights": [{"topic": h["topic"], "text": h["text"], "official": h.get("official", False),
                            "sources": [{"site": s["site"], "url": s["url"] if h.get("official") else None} for s in h.get("sources") or []]}
                           for h in shown_highlights(profile, doc) if confirmed(h)],
            "photos": [pic(p) for p in distinct_photos([p for p in profile.get("photos") or [] if there(p)])],
            "plans": [pic(p) for p in profile.get("plans") or [] if there(p)],
            # the PDF is given only after the plans form (FloorPlansLock): every download is an enquiry
            "brochure": {"url": "/uploads/" + pdf["path"], "pages": pdf.get("pages") or 0} if pdf.get("path") else None,
            "brochure_facts": said}
