"""Facts about a project from the web: the builder's own site and the sites that rank for the project on Google
(docs/plan/project-pages.md, "From the web"). One more step of the project-page enrichment (areastats.enrich).

For one project (a tower group is read once, on its primary record):
1. sources: the Google results stored for the project (areastats.websearch, `web_search_results`); when there are none and a
   results provider is configured, ONE search "<name buyers use> <area> Pune" is made and stored. The builder's own site comes
   first (`official`: its domain is the builder's word, alone or with "group", "developers", ...; a microsite such as
   "lodhacamelot.in" is not by its address alone, but `confirm_own_site` takes it as the builder's once its page proves it), then
   other sites whose result names the project, in Google's order: up to MAX_SOURCES pages that answer, out of MAX_TRIES.
2. each page is read once (`read_page`: only what its robots.txt allows, SITE_GAP_S between reads of one site; a plain GET, size
   and time capped; a page drawn by script is read from its own scripts, `with_script`) and cut to the lines that can hold a
   fact (`relevant`, over `fact_lines`: long blocks cut into sentences, labels joined to their values, other projects' cards
   left out).
3. ONE model call per page answers a fixed list of facts (KEYS), each with the sentence it came from.
4. checks: the sentence must be on the page (`on_page`) and the value must be in that sentence. A fact is published when the
   builder's site says it, or when two sites agree (`agree`; numbers within 5%; a site copying the other's sentence is one source). Sites that disagree publish nothing and the
   disagreement is kept for the owner. Text facts (architect, partners) need the builder's site. MahaRERA's record always wins:
   nothing here touches its dates, bookings or registration numbers, and possession dates are not read at all.
Stored on the register record as `web_facts` = {at, facts: [{key, label, value, text, official, sources: [{site, url, quote}]}],
disagree: [{key, readings}], read: [{site, url, ok, why}]}; `pages.web_public` is what the pages show.
"""
import asyncio
import html
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from app.core.areas import AREAS, BY_KEY

from . import brands, pages, websearch
from .text import PORTAL_NAMES, listing_portal

log = logging.getLogger(__name__)

MAX_SOURCES = 4                       # pages read per project
MAX_TRIES = 8                         # pages tried (portals often refuse a reader): the next result is tried instead
# never tried (measured 2026-11-04 on 277 projects): housing.com, 99acres.com and ghar.tv refused all 407 reads, each one a try
# lost; nobroker.in gave 7 usable pages of 117 and propertypistol.com none of 30, each read paid for
SKIP_SITES = ("housing.com", "99acres.com", "ghar.tv", "nobroker.in", "propertypistol.com")
MAX_BYTES = 2_000_000
PAGE_CHARS = 9000                     # what one model call reads from a page
TIMEOUT = 15
UA = "Mozilla/5.0 (compatible; AvasetuBot/1.0; +https://avasetu.in)"
BOT = "AvasetuBot"                    # the name a site's robots.txt rules us by
ROBOTS_TTL_S = 3600                   # a site's robots.txt is read again after this
SITE_GAP_S = 2.0                      # two reads of one site are at least this far apart (the areas run in parallel)
LONG_LINE = 600                       # a line longer than this is cut into its sentences
LABEL_CHARS = 40                      # a label ("Land Area") and the value under it ("14 Acres") are each at most this long
COPY_CHARS = 40                       # a shared sentence this long or longer is one site copying another
# key -> (label, kind): "int" and "num" are compared within TOLERANCE, "text" needs the builder's own site
KEYS: Dict[str, tuple] = {
    "towers": ("Towers", "int"),
    "floors": ("Floors per tower (highest)", "int"),
    "land_acres": ("Land", "num"),
    "open_space_pct": ("Open space", "num"),
    "homes_total": ("Homes in the project", "int"),
    "clubhouse_sqft": ("Clubhouse", "int"),
    "architect": ("Architect", "text"),
    "partners": ("Design and service partners", "text"),
}
TOLERANCE = 0.05
OFFICIAL_SUFFIXES = ("", "group", "developers", "developer", "realty", "homes", "properties", "builders", "corp", "constructions",
                     "infra", "estates", "living", "lifespaces", "landmarks", "associates", "buildcon", "spaces", "promoters")
COMPANY_WORDS = {"private", "pvt", "limited", "ltd", "llp", "and", "the", "group", "developers", "developer", "developments", "builders",
                 "constructions", "construction", "buildcon", "realty", "properties", "associates", "promoters", "estates", "infra",
                 "homes", "landmarks", "spaces", "lifespaces", "housing", "enterprises", "corporation", "company", "co"}
REGNO = re.compile(r"\bP[RMPC]?\d{11,13}\b")
MAX_REGNOS = 8                        # a project's own page lists its phases; more than this is a list of projects
MARKETER_WORDS = re.compile(r"(?i)authori[sz]ed marketing partner|marketing partner of|for informational purposes only|"
                            # "managed by a RERA authorized [partner]", the name left blank (Palm Drive, Austin Lush, 2026-12-25)
                            r"managed by (?:a |an )?(?:maha)?rera[- ]authori[sz]ed|(?:maha)?rera[- ]authori[sz]ed (?:channel |marketing )?partner")
MARKETED_BY = re.compile(r"(?i)\bmarketed by\s*:?\s*([a-z0-9&.' ]{2,40})")
# an address that lapsed and is for sale says nothing about any project (kingscountywakad.com, 2026-12-25)
PARKED_WORDS = re.compile(r"(?i)\bdomain(?: name)? (?:is |may be )?for sale\b|\bbuy this domain\b|\bthis domain (?:has expired|is parked)\b|\bdomain parking\b")
REGNO_SEARCH_DAYS = 30                # Google is asked about a MahaRERA number again after this
RETRY_PAUSE = 1.5                     # seconds before a page that did not answer is asked once more
# words a line must have (one of) to be read: the facts in KEYS, and the project's own name
HINTS = re.compile(r"\b(towers?|acres?|floors?|storey|storeys|stories|g\s*\+\s*\d+|open\s*space|club\s*house|clubhouse|sq\.?\s*ft|"
                   r"square\s*feet|units|apartments|homes|residences|architect|designed\s*by|landscape|interiors?|partner)\b", re.I)

Fetch = Callable[[str], Awaitable[Optional[str]]]   # url -> page HTML, or None


def same_owner(one: str, other: str) -> bool:
    """Two addresses are the same site, or share a name: iamkohinoor.com and kohinoorpune.com. The root of what went wrong on
    2026-11-04: a dead link on a builder's site redirected to a travel site, and what came back was taken for the builder's."""
    a, b = websearch.site(one), websearch.site(other)
    if a == b or a.endswith("." + b) or b.endswith("." + a):
        return True
    own, label = (x.split(".")[-2].replace("-", "") if "." in x else x for x in (a, b))
    return own == label or any(own[i:i + 6] in label for i in range(max(len(own) - 5, 0)))


async def fetch_page(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[str]:
    """The page's HTML (at most MAX_BYTES), or None when it is not an HTML page that answered 200, or the address sent us to
    another site: what is there is not what the link promised. A failed connection or a busy
    server is tried once more: mahindralifespaces.com answered one read and failed the next within minutes (2026-11-03), and a
    project round reads its builder's page only once."""
    for attempt in (1, 2):
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, transport=transport,
                                         headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-IN,en"}) as c:
                async with c.stream("GET", url) as r:
                    if r.status_code in (429, 502, 503, 504) and attempt == 1:
                        await asyncio.sleep(RETRY_PAUSE)
                        continue
                    if r.status_code != 200 or "html" not in (r.headers.get("content-type") or ""):
                        return None
                    if not same_owner(url, str(r.url)):
                        log.info("webfacts: %s went to another site, %s", url, r.url)
                        return None
                    body = b""
                    async for chunk in r.aiter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            break
                    return body.decode(r.charset_encoding or "utf-8", errors="replace")
        except Exception as e:
            log.info("webfacts: %s not read (%s)", url, type(e).__name__)
            if attempt == 1:
                await asyncio.sleep(RETRY_PAUSE)
    return None


_robots: Dict[str, Tuple[float, Optional[RobotFileParser]]] = {}   # site -> (when read, its rules; None: every page allowed)
_last_read: Dict[str, float] = {}
_site_locks: Dict[str, asyncio.Lock] = {}


async def robots_allow(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> bool:
    """The site's robots.txt lets AvasetuBot read `url`, under RFC 9309: no file or any other 4xx answer allows every page; a
    server error or no answer at all allows none, until the file is read again (ROBOTS_TTL_S). The newsroom's reader honours
    robots.txt; the project pages' reader did not until 2026-11-05 (docs/plan/search-recovery.md R8)."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    key = f"{parts.scheme}://{parts.netloc}"
    hit = _robots.get(key)
    if hit is None or time.monotonic() - hit[0] > ROBOTS_TTL_S:
        rules: Optional[RobotFileParser] = RobotFileParser()
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, transport=transport,
                                         headers={"User-Agent": UA}) as c:
                r = await c.get(key + "/robots.txt")
            if 400 <= r.status_code < 500:
                rules = None
            elif r.status_code != 200:
                raise httpx.HTTPStatusError("robots.txt", request=r.request, response=r)
            else:
                rules.parse(r.text.splitlines())
        except Exception as e:
            log.info("webfacts: robots.txt of %s not read (%s): no page of it is read", key, type(e).__name__)
            rules = RobotFileParser()
            rules.parse(["User-agent: *", "Disallow: /"])
        hit = (time.monotonic(), rules)
        _robots[key] = hit
    return hit[1] is None or hit[1].can_fetch(BOT, url)


async def read_page(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[str]:
    """fetch_page, politely: only what the site's robots.txt allows, and SITE_GAP_S between two reads of one site, also across
    the areas the batch runs at once. The readers' default; fetch_page stays the plain read under it."""
    if not await robots_allow(url, transport):
        log.info("webfacts: robots.txt does not allow %s", url)
        return None
    site = websearch.site(url)
    async with _site_locks.setdefault(site, asyncio.Lock()):
        wait = _last_read.get(site, -SITE_GAP_S) + SITE_GAP_S - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            raw = await fetch_page(url, transport)
            if raw and len(page_text(raw)) < SCRIPT_PAGE_CHARS:
                raw = await with_script(url, raw, transport)
            return raw
        finally:
            _last_read[site] = time.monotonic()


# A site that draws itself by script sends a page with almost no words: abodes.thestrand.in, The Strand's own site, gave 63
# characters while its script held the homes, sizes, price, amenities, MahaRERA number, pictures and brochure (2026-12-01).
# Gemini's own URL reader could not open it either. What the script shows is added to the page as plain HTML (lines, <img>,
# <a>), so every reader (facts, highlights, prices, pictures) reads it with the same checks as any page.
SCRIPT_PAGE_CHARS = 400               # a page with fewer visible characters than this is taken to draw itself by script
MAX_SCRIPTS = 2
MAX_SCRIPT_BYTES = 5_000_000
SCRIPT_TEXT_CHARS = 60_000
SCRIPT_PICTURES = 40
JS_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|`(?:[^`\\]|\\.)*`')
JS_CODE = re.compile(r"[{}<>]|;\S|=>|===|!==|&&|\|\||\$\{|\bfunction\s*\(|\btypeof\s|\bvar\(|://")
CSS_WORDS = {"flex", "grid", "block", "inline", "hidden", "relative", "absolute", "fixed", "sticky", "rounded", "border", "shadow",
             "italic", "uppercase", "lowercase", "capitalize", "underline", "truncate", "container", "transition", "transform",
             "group", "peer", "outline", "ring", "antialiased", "visible", "invisible", "static", "contents", "isolate"}
SCRIPT_FILE = re.compile(r"\.(?:jpe?g|png|webp|avif|pdf)$", re.I)
SCRIPT_PICTURE_SKIP = re.compile(r"logo|icon|favicon|qr|whatsapp|map\b|^map|play|award|arrow|sprite|placeholder|avatar|blog", re.I)
ONE_WORD = re.compile(r"[A-Z][A-Za-z.&']+|P[RMPC]?\d{11,13}|₹?\s?[\d.,]+\s?(?i:cr|l|lakh|lakhs|crore|sq\.?\s?ft|km|m|acres?|%|ft)?\.?\*?")


def script_words(js: str) -> Tuple[List[str], List[str]]:
    """(lines, files) of a site's script: the string literals that read as words, in order, and the picture and PDF files it
    names. Code, CSS class lists and single lowercase words are left out."""
    lines: List[str] = []
    files: List[str] = []
    for m in JS_STRING.finditer(js or ""):
        s = m.group(0)[1:-1].replace("\\/", "/").replace("\\n", " ").replace('\\"', '"').replace("\\'", "'")
        s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), s).strip()
        if len(s) < 300 and SCRIPT_FILE.search(s.split("?")[0]) and (" " not in s or s.startswith(("/", "./", "assets/"))):
            files.append(s)
            continue
        if len(s) < 2 or not re.search(r"[A-Za-z0-9]", s) or JS_CODE.search(s):
            continue
        words = s.split()
        if len(words) == 1:
            if ONE_WORD.fullmatch(s):
                lines.append(s)
            continue
        if sum(1 for w in words if "-" in w or ":" in w or "[" in w or w.lower() in CSS_WORDS) > len(words) / 2:
            continue
        lines.append(" ".join(words))
    lines = articles_last(list(dict.fromkeys(lines)))
    out, size = [], 0
    for ln in lines:
        size += len(ln) + 1
        if size > SCRIPT_TEXT_CHARS:
            break
        out.append(ln)
    return out, list(dict.fromkeys(files))


ARTICLE_LINE = 150                    # a paragraph this long or longer ...
ARTICLE_GAP = 2                       # ... with at most this many short lines (headings) between two of them ...
ARTICLE_RUN = 4                       # ... this many or more is an article (the site's blog), not the project's own page


def articles_last(lines: List[str]) -> List[str]:
    """`lines` with the site's articles moved to the end: a script holds every page of the site, and The Strand's six blog posts
    (4 to 40 paragraphs each, headings between) came before its home page (at most 2 in a row) and filled what the readers send to
    the model, leaving out the homes and the amenities."""
    longs = [i for i, ln in enumerate(lines) if len(ln) >= ARTICLE_LINE]
    article = set()
    run: List[int] = []
    for i in longs + [None]:
        if run and (i is None or i - run[-1] - 1 > ARTICLE_GAP):
            if len(run) >= ARTICLE_RUN:
                article.update(range(run[0], run[-1] + 1))
            run = []
        if i is not None:
            run.append(i)
    return [ln for i, ln in enumerate(lines) if i not in article] + [ln for i, ln in enumerate(lines) if i in article]


def _file_words(path: str) -> str:
    """A file's name as words, without the build's hash: "/assets/TheStrandAbodes-LivingROom-DQdslH2s.webp" -> "TheStrandAbodes
    LivingROom"."""
    stem = path.split("?")[0].rsplit("/", 1)[-1].rsplit(".", 1)[0]
    stem = re.sub(r"-[A-Za-z0-9_-]{8}$", "", stem)   # Vite's hash can hold a dash: "1d-R4-GSPBz"
    return " ".join(w for w in re.split(r"[-_\s]+", stem) if w)


def script_html(lines: List[str], files: List[str]) -> str:
    """The script's words and files as HTML a reader takes like any page: named pictures first (a render called "Pool" or
    "Lobby" before a gallery's "1a"), maps, logos and icons left out, PDFs as links."""
    pics = [f for f in files if not f.lower().split("?")[0].endswith(".pdf") and not SCRIPT_PICTURE_SKIP.search(_file_words(f))]
    pics.sort(key=lambda f: 0 if re.search(r"[A-Za-z]{4}", _file_words(f)) else 1)
    pdfs = [f for f in files if f.lower().split("?")[0].endswith(".pdf")]
    parts = ['<div data-from="script">']
    parts += [f"<p>{html.escape(ln)}</p>" for ln in lines]
    parts += [f'<img src="{html.escape(f)}" alt="{html.escape(_file_words(f))}">' for f in pics[:SCRIPT_PICTURES]]
    parts += [f'<a href="{html.escape(f)}" title="{html.escape(_file_words(f))}">{html.escape(_file_words(f))}</a>' for f in pdfs]
    parts.append("</div>")
    return "\n".join(parts)


def own_scripts(url: str, raw: str) -> List[str]:
    """The page's script files on its own site (a CDN of another name is not read)."""
    out: List[str] = []
    for m in re.finditer(r"""<script\b[^>]*\bsrc\s*=\s*["']([^"']+)["']""", raw or "", re.I):
        u = urljoin(url, html.unescape(m.group(1)))
        if u.startswith("http") and same_owner(url, u) and u not in out:
            out.append(u)
    return out[:MAX_SCRIPTS]


async def fetch_script(url: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> Optional[str]:
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, transport=transport, headers={"User-Agent": UA}) as c:
            async with c.stream("GET", url) as r:
                if r.status_code != 200 or not same_owner(url, str(r.url)):
                    return None
                body = b""
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_SCRIPT_BYTES:
                        return None
                return body.decode(r.charset_encoding or "utf-8", errors="replace")
    except Exception as e:
        log.info("webfacts: script %s not read (%s)", url, type(e).__name__)
        return None


async def with_script(url: str, raw: str, transport: Optional[httpx.AsyncBaseTransport] = None) -> str:
    """`raw` with what its own scripts show added before </body>; `raw` unchanged when they show nothing. Called under the
    site's lock, so each script read keeps SITE_GAP_S from the last read of the site."""
    lines: List[str] = []
    files: List[str] = []
    for src in own_scripts(url, raw):
        if not await robots_allow(src, transport):
            continue
        await asyncio.sleep(SITE_GAP_S)
        js = await fetch_script(src, transport)
        if js:
            got, named = script_words(js)
            lines += got
            files += named
    if not lines and not files:
        return raw
    added = script_html(list(dict.fromkeys(lines)), list(dict.fromkeys(files)))
    log.info("webfacts: %s draws itself by script: %d lines and %d files read from it", url, len(lines), len(files))
    at = raw.lower().rfind("</body>")
    return raw[:at] + added + raw[at:] if at >= 0 else raw + added


def memo(fetch: Fetch) -> Fetch:
    """`fetch` that reads each address once (one enrichment round reads the same pages for web facts and the profile)."""
    got: Dict[str, Optional[str]] = {}

    async def once(url: str) -> Optional[str]:
        if url not in got:
            got[url] = await fetch(url)
        return got[url]
    return once


def page_text(raw: str, cells: bool = False) -> str:
    """Visible text, one block per line. `cells`: a table row's cells stay on one line, joined with " | ", for the price
    reading (areastats.prices): the builder of Namrata Vasudha prints "1BHK" and "33.88 Lakh*" in two cells of one row
    (2026-12-18), and one cell to a line left the price with no size, so the builder's own price was never read."""
    s = re.sub(r"(?is)<(script|style|noscript|svg|template)\b.*?</\1>", " ", raw or "")
    if cells:
        s = re.sub(r"(?i)</(td|th)>", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article|td|th)>", "\n", s)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    lines = (re.sub(r"[ \t\r\f\v ]+", " ", ln).strip() for ln in s.split("\n"))
    if cells:
        lines = (re.sub(r"\s*\|\s*$", "", re.sub(r"^\s*\|\s*", "", re.sub(r"(?:\s*\|\s*)+", " | ", ln))) for ln in lines)
    return "\n".join(ln for ln in lines if ln)


SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"'(])")      # "Inc. of Taxes" is not a sentence's end
CARD = re.compile(r"^(.{3,60}?),\s*pune\s*$", re.I)                 # "Godrej Elaris Mundhwa, Pune": a project card's heading
PLACE_WORDS = {w for a in AREAS for x in (a.name.lower(), *a.aliases) for w in re.findall(r"[a-z]+", x)} | {
    "road", "phase", "east", "west", "north", "south", "near", "new", "pune"}
CARD_WORDS = 3                        # words a card heading keeps once place words are taken out


def _has_digit(s: str) -> bool:
    return re.search(r"\d", s) is not None


def other_card(line: str, name: str) -> bool:
    """The line heads another project's card: "<project> <place>, Pune", not naming this project, with CARD_WORDS or more words
    besides the place ("Mundhwa, Pune" and "Upper Kharadi Road, Pune" are only places)."""
    m = CARD.match(line.strip())
    if not m or websearch.mentions(name, line):
        return False
    return len([w for w in re.findall(r"[a-z]+", m.group(1).lower()) if w not in PLACE_WORDS]) >= CARD_WORDS


def fact_lines(text: str, name: str = "", regno: str = "") -> Iterator[str]:
    """The page's lines as the readers take them, in page order. Checked on a marketer's page of Godrej Ivara (2026-11-05):
    - a block over LONG_LINE is cut into its sentences, not dropped: a 3,005-character paragraph held "span 14 acres and rise in
      11 towers";
    - a short label is joined to the short value under it ("Land Area" then "14 Acres", the cells of a table row, the boxes of a
      fact strip), so the model sees what the number is;
    - another project's card is left out: after a line printing a MahaRERA number that is not `regno`, or a card heading
      (`other_card`), lines are skipped until one names the project or prints its number. A comparison table and a carousel
      ("Godrej Elaris Mundhwa, Pune ... 12 Acres Land Area, 1,030 Units") otherwise reached the model, and a misreading there
      passes the quote checks.
    Every line is the page's own words with only spaces between them, so a quote from it is still on the page (`on_page`)."""
    parts: List[str] = []
    for ln in (text or "").split("\n"):
        parts += [x for x in SENTENCE_END.split(ln) if x] if len(ln) > LONG_LINE else [ln]
    own = (regno or "").upper()
    skipping, i = False, 0
    while i < len(parts):
        ln = parts[i]
        nxt = parts[i + 1] if i + 1 < len(parts) else ""
        if len(ln) <= LABEL_CHARS and not _has_digit(ln) and nxt and len(nxt) <= LABEL_CHARS and _has_digit(nxt):
            ln, i = f"{ln} {nxt}", i + 1
        i += 1
        found = set(REGNO.findall(ln.upper())) if own else set()
        ours = (own and own in found) or websearch.mentions(name, ln)
        if (found and not ours) or other_card(ln, name):
            skipping = True
            continue
        if skipping and not ours:
            continue
        skipping = False
        yield ln


def relevant(text: str, name: str, limit: int = PAGE_CHARS, regno: str = "") -> str:
    """The lines that can hold a fact in KEYS (or name the project), in page order, up to `limit` characters (`fact_lines`)."""
    first = (name or "").split()[:1]
    out, size = [], 0
    for ln in fact_lines(text, name, regno):
        if len(ln) < 8 or len(ln) > LONG_LINE:
            continue
        if HINTS.search(ln) or (first and first[0].lower() in ln.lower() and re.search(r"\d", ln)):
            if size + len(ln) > limit:
                break
            out.append(ln)
            size += len(ln) + 1
    return "\n".join(out)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[‘’“”]", "'", s or "")).strip().lower()


def on_page(quote: str, text: str) -> bool:
    q = _norm(quote)
    return len(q) >= 12 and q in _norm(text)


def number(v: Any) -> Optional[float]:
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", str(v or ""))
    return float(m.group(0).replace(",", "")) if m else None


def value_in_quote(kind: str, value: Any, quote: str) -> bool:
    """A number must be written in its sentence ("24" for G+24, "30,000" for 30000); text must share a word of 4+ letters."""
    if kind == "text":
        words = {w for w in re.findall(r"[a-z]{4,}", _norm(str(value)))}
        return bool(words) and any(w in _norm(quote) for w in words)
    n = number(value)
    if n is None:
        return False
    found = {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", quote)}
    return n in found


def official(link: str, builder_word) -> bool:
    """The builder's own site: its domain name is the builder's word, alone or with a company suffix (lodhagroup.com).
    `builder_word` may be several words (builder_words: the MahaRERA promoter's and the brand's)."""
    # the domain's own name, not a sub-domain: godrej.puneupcomingprojects.com is a marketer's site (2026-10-20)
    if listing_portal(websearch.site(link)):
        return False
    parts = websearch.site(link).split(".")
    label = parts[-3] if len(parts) >= 3 and parts[-2] in ("co", "com", "net", "org") else parts[-2] if len(parts) >= 2 else ""
    label = label.replace("-", "")   # kolte-patil.com
    for word in ([builder_word] if isinstance(builder_word, str) else builder_word or ()):
        w = re.sub(r"[^a-z0-9]", "", (word or "").lower())
        if len(w) >= 3 and any(label == w + s for s in OFFICIAL_SUFFIXES):
            return True
    return False


def project_page(url: str, name: str) -> bool:
    """The builder's page for this project, not its home page or a list: the address's path names the project."""
    path = re.sub(r"[^a-z0-9]", "", urlsplit(url).path.lower())
    words = project_words(name)
    return bool(words) and all(w in path for w in words[:2])


def builder_word(promoter: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", promoter or "")
    return words[0].lower() if words else ""


def whole_name(company: str) -> str:
    """A company's name run together without its company words: "M/S Kate Mozze Associates" -> "katemozze"."""
    words = [w for w in re.findall(r"[a-z0-9]+", re.sub(r"(?i)^\s*m\s*/?\s*s\b\.?", "", company or "").lower()) if w not in COMPANY_WORDS]
    return "".join(words) if len(words) >= 2 else ""


# words a Google result title puts before a project's name that are never a builder's brand
NOT_A_BRAND = COMPANY_WORDS | set(
    "a about acre acres apartment apartments at bhk brochure buy by commercial cr crore details east floor flat flats for from home "
    "homes in info is launch launched lakh luxury maharera move near new north of office offices on ongoing onwards plan plans plot "
    "plots possession premium price prices project projects pune ready rent resale residential review reviews rera sale shops south "
    "sq ft status the to upcoming villa villas west what where with".split())
TITLE_BRAND_MIN = 2                   # result titles that must print a brand before it counts


def title_brands(results: List[dict], names: List[str]) -> tuple:
    """The brand property sites print beside the project's name, run together: "Suma Shilp Vraja Vilas Tower" and "Vraja Vilas
    Tower by Suma Shilp Ltd" give "sumashilp". MahaRERA files many projects under a company formed for one project (Vraja Vilas
    Tower: Supra Home Private Limited), so the promoter's name never reached sumashilp.com, the builder's site with its floor plans
    (2026-12-04). A brand counts when TITLE_BRAND_MIN titles print it; a site taken as the builder's only by it is checked on
    its page (`confirm_own_site`)."""
    firsts = {project_words(n)[0] for n in names if project_words(n)}
    seen: Dict[str, set] = {}
    for i, r in enumerate(results):
        toks = re.findall(r"[a-z0-9]+", str(r.get("title") or "").lower())
        found = set()
        for at, t in enumerate(toks):
            if t not in firsts:
                continue
            for k in (1, 2):
                before = toks[max(0, at - k):at]
                if len(before) == k and not any(b in NOT_A_BRAND or b.isdigit() for b in before):
                    found.add("".join(before))
        by = re.search(r"\bby\s+((?:[a-z0-9]+\s*){1,3})", " ".join(toks))
        if by:
            words = [b for b in by.group(1).split() if b not in NOT_A_BRAND and not b.isdigit()]
            found.update("".join(words[:k]) for k in range(1, len(words) + 1))
        for b in found:
            if len(b) >= 4 and b not in PORTAL_NAMES:
                seen.setdefault(b, set()).add(i)
    return tuple(b for b, where in seen.items() if len(where) >= TITLE_BRAND_MIN)


def project_words(name: str) -> List[str]:
    """The words of a project's name an address or a title must carry (`project_page`)."""
    skip = {"the", "by", "and", "of", "at", "in", "pune", "phase", "project", "tower", "wing", "building"}
    return [w for w in re.findall(r"[a-z0-9]+", (name or "").lower()) if w not in skip and not w.isdigit() and len(w) >= 3]


def builder_words(doc: dict, results: Optional[List[dict]] = None) -> tuple:
    """What the builder's own domain may be called: the first word and the whole name of the promoter and, when the project is
    sold under a brand (areastats.brands), of the brand, with the brand's sites checked by hand. MahaRERA often files a project
    under a company formed for it (Godrej Ivara: Manjari Housing Projects LLP), whose word is not the builder's site, and a first
    word alone never reached koltepatil.com or katemozzeassociates.com. With the project's Google results, also the brand their
    titles print (`title_brands`)."""
    b, promoter = brands.of(doc), doc.get("promoter") or ""
    found = [builder_word(promoter), whole_name(promoter), identity_brand(doc) or ""]
    if b:
        found += [builder_word(b.name), whole_name(b.name), *brands.SITES.get(b.slug, ())]
    if results:
        found += title_brands(results, project_names(doc))
    return tuple(dict.fromkeys(w for w in found if w))


def identity_page(doc: dict) -> Optional[str]:
    """The builder's page areastats.identity confirmed for the project (it prints the MahaRERA number), read first and as the
    builder's own whatever the promoter company is called. The record's stored identity is read, not the module (which sits
    above this one)."""
    ident = doc.get("identity") or {}
    page = ident.get("builder_page")
    return page if ident.get("state") == "confirmed" and isinstance(page, str) and page.startswith("http") else None


def identity_brand(doc: dict) -> Optional[str]:
    ident = doc.get("identity") or {}
    return ident.get("brand") if ident.get("state") in ("confirmed", "probable") else None


def project_names(doc: dict) -> List[str]:
    """The names a builder's page may give the project: MahaRERA's as buyers write it and the whole project's."""
    return [n for n in dict.fromkeys([pages.names(doc)[0], pages.family_name(doc)]) if n]


def prints_regno(doc: dict, text: str) -> bool:
    """The page prints this registration's MahaRERA number, the surest sign it is about this project whatever name it uses
    ("Gera's Island of Joy" for "Gera Island of Joy Project", "Lodha Giardino" for "Kharadi Pune"). A page printing more than
    MAX_REGNOS numbers is a list of projects, which proves nothing about any one of them."""
    regno = str(doc.get("regno") or doc.get("_id") or "").upper()
    found = set(REGNO.findall((text or "").upper()))
    return bool(regno) and regno in found and len(found) <= MAX_REGNOS


def marketer_page(text: str) -> bool:
    """The page says it is a marketer's, even on a domain carrying the builder's name (vilasjavdekar.com, 2026-11-03)."""
    return MARKETER_WORDS.search(text or "") is not None


def marketed_by_other(doc: dict, text: str, url: str = "") -> bool:
    """"Marketed by Beyondwalls" on a page: a marketer's, unless the name is the builder's own or the builder "developed and
    marketed" it (Rajveer Garima, 57 Elevate, 2026-12-25). False when we do not know the builder."""
    words = builder_words(doc)
    label = websearch.site(url).split(".")[0] if url else ""
    for m in MARKETED_BY.finditer(text or ""):
        before = text[max(0, m.start() - 25):m.start()].lower()
        parts = re.findall(r"[a-z0-9]+", m.group(1).lower())
        if not words or not parts or re.search(r"develop|design|built|promot", before):
            continue
        own_site = len(parts[0]) >= 4 and parts[0] in label   # "Marketed by Godrej Properties" on godrejproperties.com
        if not own_site and not any(w in "".join(parts) for w in words):
            return True
    return False


def parked_page(text: str) -> bool:
    """The address is for sale or parked, whatever name it carries."""
    return PARKED_WORDS.search(text or "") is not None


def other_numbers(text: str, own: set) -> List[str]:
    """The MahaRERA numbers a page prints when none of them is this page's: another project's, or another phase's, page."""
    found = set(REGNO.findall((text or "").upper()))
    return sorted(found) if found and not found & {str(n).upper() for n in own} else []


AGENT_NO = re.compile(r"\bA\d{11,12}\b")   # a MahaRERA agent's registration (A51700000043): an agent's page must print it
OWN_NAME_CHARS = 6


def confirm_own_site(doc: dict, src: dict, text: str) -> dict:
    """`src` marked as the builder's own (official) when its page proves it: a project's own site under the project's name
    (abodes.thestrand.in for The Strand, by SSPL Landmarks LLP), which `official` cannot know from the address. Its address
    carries the project's name, the page prints this project's MahaRERA number, and it prints no agent's registration and does
    not call itself a marketer's: an agent must print their number on an advert, a builder does not. Changed in place, as the
    readers' sources and the pictures step share one list. A site taken as the builder's only by the brand result titles print
    (`by_title`) stays so only when its page does not show an agent's registration or call itself a marketer's."""
    if src.pop("by_title", False) and (marketer_page(text) or AGENT_NO.search(text or "")):
        src["official"] = False
        return src
    if src.get("official") or not doc or not websearch.marketer(src["url"]) or src["site"].endswith(SKIP_SITES):
        return src
    host = re.sub(r"[^a-z0-9]", "", urlsplit(src["url"]).netloc.lower())
    marketed, aliases = pages.names(doc)
    keys = (re.sub(r"[^a-z0-9]", "", n.lower()) for n in [marketed, *aliases, pages.family_name(doc)])
    named = any(len(k) >= OWN_NAME_CHARS and k in host for k in keys)
    if named and prints_regno(doc, text) and not marketer_page(text) and not AGENT_NO.search(text or ""):
        src["official"] = True
        src["own_site"] = True
    return src


def pick_sources(results: List[dict], name: str, word, limit: int = MAX_SOURCES) -> List[dict]:
    """[{url, site, official}]: the builder's own site first, then other sites whose result names the project; one per site."""
    organic = sorted((r for r in results if r.get("type", "organic") == "organic" and r.get("link")),
                     key=lambda r: 99 if r.get("position") is None else int(r["position"]))   # 0: the builder's page (`builder_page`)
    out, seen = [], set()
    for want_official in (True, False):
        for r in organic:
            s, is_official = websearch.site(r["link"]), official(r["link"], word)
            if s in seen or is_official != want_official or len(out) >= limit or s.endswith(SKIP_SITES):
                continue
            if not is_official and (not websearch.marketer(r["link"]) or not (
                    r.get("by_regno") or websearch.mentions(name, r.get("title", "") + " " + r.get("snippet", "")))):
                continue
            seen.add(s)
            out.append({"url": r["link"], "site": s, "official": is_official})
    return out


def sources_for(doc: dict, results: List[dict], name: str, limit: int = MAX_SOURCES) -> List[dict]:
    """pick_sources, after the builder pages checked by hand for this project (`builder_pages` on the register record, owner's
    top projects 2026-10-22): those are read first, count as the builder's own and as the project's page (`pinned`)."""
    pinned = [{"url": u, "site": websearch.site(u), "official": True, "pinned": True} for u in doc.get("builder_pages") or []
              if isinstance(u, str) and u.startswith("http")]
    settled = identity_page(doc)
    if settled and websearch.site(settled) not in {p["site"] for p in pinned}:
        pinned.append({"url": settled, "site": websearch.site(settled), "official": True, "pinned": True})
    seen = {p["site"] for p in pinned}
    # pages a person has already taken this project's pictures from (wiring: projectphotos.source_pages)
    for u in doc.get("learned_pages") or []:
        if isinstance(u, str) and u.startswith("http") and websearch.site(u) not in seen:
            pinned.append({"url": u, "site": websearch.site(u), "official": True, "pinned": True, "learned": True})
            seen.add(websearch.site(u))
    own = builder_words(doc)
    rest = [r for r in pick_sources(results, name, builder_words(doc, results), limit=limit) if r["site"] not in seen]
    for r in rest:
        if r["official"] and not official(r["url"], own):
            r["by_title"] = True
    return (pinned + rest)[:max(limit, len(pinned))]


SYSTEM = ("You read one web page about a housing project in Pune and pick out facts about THAT project only (not other projects "
          "on the page, not the builder company in general). For each key give the value and the exact sentence from the page "
          "it comes from, copied word for word. Leave out any key the page does not state for this project. Keys: "
          "towers (number of towers or buildings), floors (highest number of floors in a tower: 24 for G+24), land_acres "
          "(land area in acres), open_space_pct (open space as a percent), homes_total (total homes or units in the project), "
          "clubhouse_sqft (clubhouse size in sq ft), architect (the architect firm's name), partners (named design, landscape, "
          "interiors or hospitality partners, comma-separated). Do not guess, do not convert units except G+N -> N. "
          'Answer as JSON: {"facts": [{"key": "...", "value": ..., "quote": "..."}]}')


HOME_WORDS = re.compile(r"\b(?:\d(?:\.5)?\s*)?bhk\b|\bmaha\s*rera\b|\brera\b|\bcarpet\s+area\b", re.I)


def about_project(doc: dict, name: str, text: str, src: Optional[dict] = None) -> Tuple[bool, str]:
    """(ok, why not): the page is about THIS housing project. It names it, and either prints its MahaRERA number or reads as a
    home listing in Pune (BHK, RERA or carpet-area words, and Pune or the area's name). A page checked by hand (`pinned`) passes
    (the builder's page of "August Towers" stands for August Towers Ph 2). 2026-10-22: a Chakan hotel called The Monarch, a Kharadi dental clinic of a Dr Hemant and a Haridwar retreat
    called Ekaanta named "the project" and gave pictures and highlights to three Kharadi pages."""
    if parked_page(text):
        return False, "parked domain"
    if (src or {}).get("pinned") or prints_regno(doc, text):
        return True, ""
    if not websearch.mentions(name, text):
        return False, "page does not name the project"
    low = (text or "").lower()
    area = BY_KEY.get(doc.get("locality") or "")
    places = ["pune"] + ([area.name.lower()] if area else [])
    if HOME_WORDS.search(low) and any(p in low for p in places):
        return True, ""
    return False, "page is not a home listing in Pune"


def about_whole_project(doc: dict, name: str, text: str, src: Optional[dict] = None) -> Tuple[bool, str]:
    """about_project, and the page is not another project's of the same name: one that is not the builder's own must also print the
    MahaRERA number or name the builder or the place. Only the shorter whole-project name (pages.family_name) was held to this
    until 2026-12-23: ekaant.in, forest cottages in Guhagar with "Pune to Pune" site visits, then stood behind the prices of
    Ekaant, Ravet and gave it amenities."""
    ok, why = about_project(doc, name, text, src)
    if not ok or (src or {}).get("official") or (src or {}).get("pinned") or prints_regno(doc, text):
        return ok, why
    names_it = same_builder_or_place(doc, text) if name != pages.names(doc)[0] else names_builder_or_place(doc, text)
    return (True, "") if names_it else (False, OTHER_PROJECT)


OTHER_PROJECT = "page names another project of that name"
# first words of many builders' names: on their own they do not say which builder a page means
COMMON_FIRST_WORDS = {"shree", "shri", "sri", "shiv", "sai", "om", "new", "the", "m", "ms", "s", "a", "pune", "royal", "green", "city"}


def names_builder_or_place(doc: dict, text: str) -> bool:
    """The page names the builder, the place or the pincode. The builder's whole name counts however it is spaced ("Shree Balaji"
    for shreebalaji); a first word many builders share does not count alone."""
    low = (text or "").lower()
    run = re.sub(r"[^a-z0-9]+", "", low)
    for w in builder_words(doc):
        if w not in COMMON_FIRST_WORDS and (re.search(rf"\b{re.escape(w)}\b", low) or (len(w) >= OWN_NAME_CHARS and w in run)):
            return True
    places = [str(doc.get(k) or "").replace("_", " ").lower() for k in ("pune_place_name", "pune_place", "locality", "pincode")]
    return any(p and re.search(rf"\b{re.escape(p)}\b", low) for p in places)


def other_project_sites(read: List[dict]) -> set:
    """The sites this round found to be about another project of the same name."""
    return {r["site"] for r in read if r.get("why") == OTHER_PROJECT}


def without_sites(items: Optional[List[dict]], sites: set) -> List[dict]:
    """`items` (price rows, readings, highlights) without those a site in `sites` gave or stands behind."""
    return [x for x in items or [] if x.get("site") not in sites and not sites & {s.get("site") for s in x.get("sources") or []}]


# what a page read says when the model gave no answer at all (every pool failed, or none had room): one of enrich._UNANSWERED, so
# the round is tried again. It used to read "0 facts", the same as a page with nothing on it, and 251 pages outside our areas
# read on 2026-11-08 to 11-10 were kept as empty for good; one read again on 11-19 came out with all four kinds of fact.
NO_ANSWER = "no model answer"


def no_answer_note(read: List[dict]) -> str:
    """The part of a step's `checked` that marks pages the model did not answer for, so `enrich.unanswered` sees it."""
    n = sum(1 for r in read if r.get("why") == NO_ANSWER)
    return f"; {NO_ANSWER} on {n} of {len(read)} pages" if n else ""


def listed(out: Any, key: str) -> Optional[List[dict]]:
    """The objects a model's answer lists under `key`: [] when it lists none, None when the answer is some other shape, such
    as facts as one dict or sentences in a list. Read as the asked shape, those raised AttributeError and lost the whole
    step, and the kept answer did it again at the next read (2026-12-25)."""
    if not isinstance(out, dict):
        return None
    got = out.get(key)
    if not got:
        return []
    if not isinstance(got, list):
        return None
    return [x for x in got if isinstance(x, dict)] or None


async def read_source(llm, src: dict, name: str, fetch: Fetch, doc: Optional[dict] = None) -> tuple:
    """(readings, why): readings are [{key, value, quote, site, url, official}] that passed the page checks."""
    raw = await fetch(src["url"])
    if not raw:
        return [], "page not read"
    text = page_text(raw)
    confirm_own_site(doc or {}, src, text)
    ok, why = about_whole_project(doc, name, text, src) if doc else about_project({}, name, text, src)
    if not ok:
        return [], why
    part = relevant(text, name, regno=str((doc or {}).get("regno") or (doc or {}).get("_id") or ""))
    if not part:
        return [], "no lines with facts"
    try:
        out = await llm.json(SYSTEM, f"Project: {name}\nPage: {src['url']}\n\n{part}")
    except Exception as e:
        log.exception("webfacts: model call failed for %s", src["url"])
        return [], f"model call failed ({type(e).__name__})"
    rows = listed(out, "facts")
    if rows is None:
        return [], NO_ANSWER
    readings, refused = [], 0
    for f in rows:
        key, quote, value = str(f.get("key") or ""), str(f.get("quote") or ""), f.get("value")
        if key not in KEYS or value in (None, "", []):
            continue
        kind = KEYS[key][1]
        if not on_page(quote, text) or not value_in_quote(kind, value, quote):
            refused += 1
            continue
        if kind != "text":
            value = number(value)
            if value is None or value <= 0:
                continue
            if kind == "int":
                value = int(value)
        else:
            value = " ".join(str(value).split())[:160]
        readings.append({"key": key, "value": value, "quote": " ".join(quote.split())[:300], "site": src["site"],
                         "url": src["url"], "official": src["official"]})
    return readings, f"{len(readings)} facts" + (f", {refused} refused (not on the page)" if refused else "")


def copied(one: str, other: str) -> bool:
    """Two quotes are one source: one site's sentence is in the other's, COPY_CHARS or longer. Channel partners copy the builder's
    brochure word for word, so two of them agreeing is one source counted twice. Short quotes ("Total Units 2792") prove nothing
    either way and count apart."""
    a, b = (re.sub(r"[^a-z0-9]+", " ", _norm(q)).strip() for q in (one, other))
    short, long_ = sorted((a, b), key=len)
    return len(short) >= COPY_CHARS and short in long_


def sources_in(readings: List[dict]) -> int:
    """How many sites stand behind these readings, a site whose quote copies one already counted not counting again."""
    kept: List[dict] = []
    for r in readings:
        if all(r["site"] != k["site"] and not copied(r["quote"], k["quote"]) for k in kept):
            kept.append(r)
    return len(kept)


def _same(kind: str, a: Any, b: Any) -> bool:
    if kind == "text":
        return _norm(str(a)) == _norm(str(b))
    return abs(float(a) - float(b)) <= TOLERANCE * max(abs(float(a)), abs(float(b)))


def agree(readings: List[dict]) -> tuple:
    """(facts, disagree): a key is published from the builder's site, or when two different sites agree in their own words
    (`sources_in`); sites that disagree publish nothing for that key."""
    facts, disagree = [], []
    for key, (label, kind) in KEYS.items():
        rs = [r for r in readings if r["key"] == key]
        if not rs:
            continue
        own = [r for r in rs if r["official"]]
        if own:
            value = own[0]["value"]
            backing = [r for r in rs if _same(kind, r["value"], value)]
            if len({websearch.site(r["url"]) for r in own}) == 1 and all(_same(kind, r["value"], value) for r in own):
                facts.append(_fact(key, label, kind, value, True, backing))
            else:
                disagree.append({"key": key, "readings": _brief(rs)})
            continue
        if kind == "text":
            continue                                    # names only from the builder's own site
        groups: List[List[dict]] = []
        for r in rs:
            g = next((g for g in groups if _same(kind, g[0]["value"], r["value"])), None)
            g.append(r) if g is not None else groups.append([r])
        sized = sorted(groups, key=lambda g: -sources_in(g))
        best = sized[0]
        if sources_in(best) >= 2 and (len(sized) == 1 or sources_in(sized[1]) < sources_in(best)):
            facts.append(_fact(key, label, kind, best[0]["value"], False, best))
        elif len(groups) > 1:
            disagree.append({"key": key, "readings": _brief(rs)})
    return facts, disagree


def _brief(rs: List[dict]) -> List[dict]:
    return [{"site": r["site"], "url": r["url"], "value": r["value"], "quote": r["quote"]} for r in rs]


def show(key: str, value: Any) -> str:
    """How a fact reads on the page."""
    if key == "land_acres":
        return f"{value:g} acres"
    if key == "open_space_pct":
        return f"{value:g}%"
    if key == "clubhouse_sqft":
        return f"{int(value):,} sq ft"
    if key == "floors":
        return f"up to {int(value)} floors"
    return f"{value:g}" if isinstance(value, float) else str(value)


def _fact(key: str, label: str, kind: str, value: Any, is_official: bool, backing: List[dict]) -> dict:
    srcs, seen = [], set()
    for r in sorted(backing, key=lambda r: not r["official"]):
        if r["site"] not in seen:
            seen.add(r["site"])
            srcs.append({"site": r["site"], "url": r["url"], "quote": r["quote"]})
    return {"key": key, "label": label, "value": value, "text": show(key, value), "official": is_official, "sources": srcs}


def same_builder_or_place(doc: dict, text: str) -> bool:
    """A page matched on the whole project's name also names the builder or the place: "Shree Sai Hills" is a name others use."""
    low = (text or "").lower()
    place = str(doc.get("pune_place_name") or doc.get("pune_place") or "").replace("_", " ").lower()
    locality = str(doc.get("locality") or "").replace("_", " ").lower()
    return any(w and re.search(rf"\b{re.escape(w)}\b", low) for w in (*builder_words(doc), place, locality))


async def regno_results(store, doc: dict, search: Optional[websearch.Search], now: datetime) -> List[dict]:
    """Google's results for the MahaRERA number itself, kept REGNO_SEARCH_DAYS. A result showing the number is taken whatever name
    it uses (`by_regno`); the page is still read and checked before anything on it counts."""
    coll = store.db.get_collection(websearch.RESULTS)
    regno = str(doc.get("regno") or doc["_id"])
    kept = await coll.find_one({"_id": regno})
    at = (kept or {}).get("at")
    if kept and isinstance(at, datetime) and now - (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) < timedelta(days=REGNO_SEARCH_DAYS):
        results = kept.get("results") or []
    elif search is None:
        results = (kept or {}).get("results") or []
    else:
        try:
            results = (await search(f'"{regno}"'))[:websearch.KEEP_RESULTS]
        except Exception:
            log.exception("webfacts: search failed: %s", regno)
            return []
        body = {"kind": "regno", "area": doc.get("locality"), "regno": regno, "at": now, "results": results}
        if kept:
            await coll.update_one({"_id": regno}, {"$set": body})
        else:
            await coll.insert_one({"_id": regno, **body})
    low = regno.lower()
    return [{**r, "by_regno": True} for r in results
            if low in " ".join(str(r.get(k) or "") for k in ("title", "snippet", "link")).lower()]


async def results_for(store, doc: dict, name: str, search: Optional[websearch.Search], now: datetime,
                      fetch: Optional[Fetch] = None) -> List[dict]:
    """The Google results for this project: those for its MahaRERA number first, then the stored ones (newest search first)
    from searches made under the name buyers use (a search under MahaRERA's legal name, "Kharadi New Project - Tower 1", finds
    other pages); one new search when there are none. With `fetch`, the builder's page for the project goes first when the
    builder's site was found only at another of its pages (`builder_page`)."""
    found = await regno_results(store, doc, search, now) + await named_results(store, doc, name, search, now)
    found = await builder_results(store, doc, name, search, now, found) + found
    return (await builder_page(store, doc, found, now, fetch) if fetch else []) + found


HREF = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'#\s]+)""", re.I)


def _same_site(url: str, host: str) -> bool:
    h = websearch.site(url)
    return bool(host) and (h == host or h.endswith("." + host))


def project_link(raw: str, base: str, names: List[str]) -> Optional[str]:
    """The link on a builder's page to the project's own page (its address names the project, `project_page`), on the same site;
    the shortest address when several do (the project, not its gallery)."""
    host = websearch.site(base)
    links = {urljoin(base, h) for h in HREF.findall(raw or "")}
    hits = [u for u in links if u.startswith("http") and _same_site(u, host) and any(project_page(u, n) for n in names)]
    return min(hits, key=lambda u: (urlsplit(u).path.rstrip("/").count("/"), len(u))) if hits else None


async def builder_page(store, doc: dict, results: List[dict], now: datetime, fetch: Fetch) -> List[dict]:
    """[a result for the builder's page for this project], or []: when the builder's site turns up only at its home, contact or
    projects page, the project's own page is found from that page's links, then from the site's front page. 113 of the 200
    pages in search whose builder's site was read had no builder pictures, most because what was read was such a page ("page
    does not name the project": koltepatil.com, goelganga.com, javdekars.com/connect-with-us.html, 2026-12-04). Found once and
    kept REGNO_SEARCH_DAYS on the project's builder search record, so the four readers do not each fetch it."""
    names = project_names(doc)
    words = builder_words(doc, results)
    links = [r["link"] for r in results if r.get("link") and official(r["link"], words)]
    if not links or not names or any(project_page(u, n) for u in links for n in names):
        return []
    regno = doc.get("regno") or doc["_id"]
    coll, key = store.db.get_collection(websearch.RESULTS), f"builder:{regno}"
    kept = await coll.find_one({"_id": key}) or {}
    at, start = kept.get("page_at"), links[0]
    if isinstance(at, datetime) and kept.get("page_from") == start and \
            now - (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) < timedelta(days=REGNO_SEARCH_DAYS):
        url = kept.get("page")
    else:
        url = None
        front = f"{urlsplit(start).scheme or 'https'}://{urlsplit(start).netloc}/"
        for page in dict.fromkeys([start, front]):
            try:
                raw = await fetch(page)
            except Exception:
                log.exception("webfacts: builder page not read: %s", page)
                raw = None
            url = project_link(raw or "", page, names)
            if url:
                break
        body = {"page": url, "page_from": start, "page_at": now}
        if kept:
            await coll.update_one({"_id": key}, {"$set": body})
        else:
            await coll.insert_one({"_id": key, "kind": "builder", "regno": regno, "area": doc.get("locality"), "results": [], **body})
        if url:
            log.info("webfacts: builder's page for %s found at %s", regno, url)
    return [{"link": url, "title": names[0], "position": 0, "type": "organic", "builder_page": True}] if url else []


async def builder_results(store, doc: dict, name: str, search: Optional[websearch.Search], now: datetime, found: List[dict]) -> List[dict]:
    """The builder's own pages when a project's results do not reach them: Google's page one for a project is portals, and only 69
    of 277 projects read their builder's site (2026-11-04), the one source a fact needs alone. One search, kept REGNO_SEARCH_DAYS,
    and only the builder's own domain is taken from it."""
    words, company = builder_words(doc, found), doc.get("promoter") or ""
    if not company or any(official(r.get("link") or "", words) for r in found):
        return []
    coll, key = store.db.get_collection(websearch.RESULTS), f"builder:{doc.get('regno') or doc['_id']}"
    kept = await coll.find_one({"_id": key})
    at = (kept or {}).get("at")
    if kept and isinstance(at, datetime) and now - (at if at.tzinfo else at.replace(tzinfo=timezone.utc)) < timedelta(days=REGNO_SEARCH_DAYS) or search is None:
        results = (kept or {}).get("results") or []
    else:
        try:
            results = (await search(f"{name} {company} official website Pune"))[:websearch.KEEP_RESULTS]
        except Exception:
            log.exception("webfacts: builder search failed: %s", key)
            return []
        body = {"kind": "builder", "area": doc.get("locality"), "regno": doc.get("regno") or doc["_id"], "at": now, "results": results}
        if kept:
            await coll.update_one({"_id": key}, {"$set": body})
        else:
            await coll.insert_one({"_id": key, **body})
    words = builder_words(doc, found + results)
    return [r for r in results if official(r.get("link") or "", words)]


async def named_results(store, doc: dict, name: str, search: Optional[websearch.Search], now: datetime) -> List[dict]:
    coll = store.db.get_collection(websearch.RESULTS)
    regno = doc.get("regno") or doc["_id"]
    # this project's own stored searches first: the newest 500 alone left out 1,151 of 1,651 by 2026-11-19, so reading a page
    # again paid for a search Google had already answered
    docs = [d for d in await coll.find({"kind": "project", "regno": regno}).sort("at", -1).to_list(3)
            if websearch.mentions(name, d["_id"])]
    docs = docs or [d for d in await coll.find({"kind": "project"}).sort("at", -1).to_list(500)
                    if websearch.mentions(name, d["_id"]) and d.get("regno") in (regno, None)][:3]
    if docs:
        return [r for d in docs for r in d.get("results") or []]
    if search is None:
        return []
    area = BY_KEY.get(doc.get("locality") or "")
    q = " ".join(x for x in (name, doc.get("pune_place_name") or (area.name if area else ""), "Pune") if x)
    try:
        results = await search(q)
    except Exception:
        log.exception("webfacts: search failed: %s", q)
        return []
    body = {"kind": "project", "area": doc.get("locality"), "regno": regno, "at": now, "results": results[:websearch.KEEP_RESULTS]}
    if await coll.find_one({"_id": q}):
        await coll.update_one({"_id": q}, {"$set": body})
    else:
        await coll.insert_one({"_id": q, **body})
    return results


async def gather(store, doc: dict, llm, now: datetime, fetch: Optional[Fetch] = None,
                 search: Optional[websearch.Search] = None) -> tuple:
    """(step, register fields) for areastats.enrich. Nothing is stored for a tower that is not its group's primary record."""
    if doc.get("cluster_primary"):
        return {"ok": True, "at": now, "checked": "read on the group's primary record"}, {}
    if llm is None:
        return {"ok": False, "at": now, "checked": "no LLM key"}, {}
    # sites write about the project, not one registration of it (2026-11-02: 42 of 87 east Pune pages found nothing under "Ganga
    # Arcadia A Building" and the like); the search itself stays under the exact name
    exact, name = pages.names(doc)[0], pages.family_name(doc)
    results = await results_for(store, doc, exact, search if search is not None else websearch.provider(), now, fetch or read_page)
    sources = sources_for(doc, results, name, limit=MAX_TRIES)
    if not sources:
        return {"ok": False, "at": now, "checked": "no web results name the project"}, {}
    readings, read = [], []
    for src in sources:
        if sum(1 for r in read if r["why"] != "page not read") >= MAX_SOURCES:
            break
        got, why = await read_source(llm, src, name, fetch or read_page, doc)
        readings += got
        read.append({"site": src["site"], "url": src["url"], "official": src["official"], "ok": bool(got), "why": why})
    facts, disagree = agree(readings)
    web = {"at": now, "name": name, "facts": facts, "disagree": disagree, "read": read}
    checked = f"{len(facts)} facts from {sum(1 for r in read if r['ok'])} of {len(read)} sites" + \
              (f", {len(disagree)} where sites disagree" if disagree else "") + no_answer_note(read)
    return {"ok": bool(facts), "at": now, "checked": checked}, {"web_facts": web}


def lines(web: Optional[dict]) -> List[str]:
    """The published facts as labelled lines for the page-text model (areastats.enrich.facts_text)."""
    return [f"{f['label']}: {f['text']} (from {', '.join(s['site'] for s in f['sources'])})" for f in (web or {}).get("facts") or []]
