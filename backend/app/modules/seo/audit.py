"""Weekly check of the live site the way a search engine reads it (.github/workflows/seo-audit.yml).

    python -m app.modules.seo.audit https://avasetu.in [--max-pages 300]

Reads robots.txt and the sitemap, then up to --max-pages pages from the sitemap (all of them when there are fewer, else every
one-of-a-kind page (`/`, /agents, /news ...) and an even spread of the rest that moves on each week), and reports:
  errors   (exit 1): a sitemap page that is not a plain 200 (a 5xx or unreadable page is read once more after RETRY_S, so a
           restart during the run is a warning, not a failure), is blocked by robots.txt, says noindex, names another page as
           canonical, has no <title>, or has structured data (JSON-LD) that does not parse; robots.txt without the sitemap;
           a page that links one of our old addresses (/projects/..., /projects/area/...) that answers a redirect; a label with
           nothing after it ("WhatsApp: 🌐 Website: ...": `empty_labels`);
           more than STRAINED_MAX of the pages read slow (over SLOW_S) or answering 5xx at the first read
  warnings (exit 0): a long or duplicate title, a missing or odd-length description, not exactly one <h1>, images without alt,
           each page read slow; words a person would not write (`page_words`): alt text that is a code or a file name
           ("DCYc3jWm", "slide_6.jpg"), and a sentence with a word left out ("105 projects for in wagholi", 2026-12-12)
Then AI_SAMPLE of those pages are read again as the AI search fetchers (AI_AGENTS: ChatGPT's search crawler and live reader,
Perplexity, Bing for ChatGPT and Copilot): an error when robots.txt blocks one, or a page that answered us 200 does not answer
it 200 with the same <title> and its <h1> in the HTML (a bot shield, a different page, or text that only appears after JS).
Then the facts across pages (docs/plan/page-facts.md): pages tag the figures they state (`data-fact`, `data-value`,
`data-asof`; frontend lib/site/facts.ts). Every place page in the sitemap, up to FACTS_PLACES, is read with its size lists,
and one fact said with two values on the same day by two pages is an error: the Wagholi page said 44 projects with 2 BHK flats
and linked to a 2 BHK list of 42 (2026-12-12).
The report is printed as Markdown and, on GitHub, added to the job summary. Reads only; standard library and httpx only.
"""
import argparse
import asyncio
import html as _html
import json
import os
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

import httpx

# "-Google" puts us in frontend/next.config.js htmlLimitedBots, so we are served the page as Google is. Under another name a slow
# render streams the title into <body>, which this reports as "no <title>" for a page Google reads whole (2026-11-02: three
# failed runs in a row, 13 of 320 pages on a cold read, 0 of 320 as Googlebot).
AGENT = "AvasetuSeoAudit-Google/1.0 (+https://github.com/amitsajwan/realestate_ai)"
# (robots.txt group, user agent sent): each carries "AvasetuSeoAudit" so our own AI visit log (seo/aivisits.py) leaves it out
AI_AGENTS = (
    ("oai-searchbot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; OAI-SearchBot/1.0; AvasetuSeoAudit/1.0"),
    ("chatgpt-user", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; AvasetuSeoAudit/1.0"),
    ("perplexitybot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; PerplexityBot/1.0; AvasetuSeoAudit/1.0"),
    ("bingbot", "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; bingbot/2.0; AvasetuSeoAudit/1.0"),
)
AI_SAMPLE = 12
TITLE_MAX = 70
DESC_MIN, DESC_MAX = 50, 170
CONCURRENCY = 4
RETRY_S = 30.0       # a page that answered 5xx (or nothing) is read again after this
# A crawler reads several pages at once, as we do (CONCURRENCY). A server that keeps up answers each in a few seconds; one that
# stalls makes Google slow its crawl and leave pages unread. 2026-11-17: 4 at a time, 39 of 954 sitemap pages took 8-42 s or
# answered 500, in bursts that held even cached pages (a render took the VM's CPU); each was fine read alone, and the retry
# below had turned every one of them into a warning. A few slow pages are a warning each; more than this share is an error.
SLOW_S = 8.0
STRAINED_MAX = 0.02
_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
FACTS_PLACES = 40     # place pages read for the facts check, with their size lists (about 4 reads each)
PLACE_PATH = re.compile(r"^/pune/[a-z0-9-]+$")
SIZE_PATH = re.compile(r"^/pune/[a-z0-9-]+/\d-bhk$")
_TAG = re.compile(r"<[a-zA-Z][^>]*\bdata-fact=\"[^\"]+\"[^>]*>")
_ATTR = re.compile(r'\b(data-fact|data-value|data-asof)="([^"]*)"')


class _Page(HTMLParser):
    """The parts of a page search engines read first."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.titles: List[str] = []
        self.description: Optional[str] = None
        self.robots = ""
        self.canonical: Optional[str] = None
        self.h1 = 0
        self.h1_text: List[str] = []
        self._h1: Optional[List[str]] = None
        self.img_no_alt = 0
        self.ld: List[str] = []
        self._in: Optional[str] = None
        self._buf: List[str] = []
        self._head = True

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "title" and self._head:
            self._in, self._buf = "title", []
        elif tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in, self._buf = "ld", []
        elif tag == "meta":
            name = a.get("name", "").lower()
            if name == "description":
                self.description = a.get("content", "")
            elif name in ("robots", "googlebot"):
                self.robots += " " + a.get("content", "").lower()
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = a.get("href") or None
        elif tag == "h1":
            self.h1 += 1
            self._h1 = []
        elif tag == "img" and "alt" not in a:
            self.img_no_alt += 1
        elif tag == "body":
            self._head = False   # an <svg><title> in the body is not the page title

    def handle_endtag(self, tag):
        if tag == "h1" and self._h1 is not None:
            if "".join(self._h1).strip():
                self.h1_text.append("".join(self._h1).strip())
            self._h1 = None
        if self._in == "title" and tag == "title":
            self.titles.append("".join(self._buf).strip())
            self._in = None
        elif self._in == "ld" and tag == "script":
            self.ld.append("".join(self._buf))
            self._in = None

    def handle_data(self, data):
        if self._h1 is not None:
            self._h1.append(data)
        if self._in:
            self._buf.append(data)


@dataclass
class Report:
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    checked: int = 0
    listed: int = 0
    ai_checked: int = 0
    strained: int = 0    # pages read slow or answering 5xx (or nothing) at the first read


def _same(a: str, b: str) -> bool:
    pa, pb = urlparse(a), urlparse(b)
    return (pa.scheme, pa.netloc.lower(), pa.path.rstrip("/") or "/", pa.query) == (pb.scheme, pb.netloc.lower(), pb.path.rstrip("/") or "/", pb.query)


class Robots:
    """robots.txt read the way Googlebot reads it: the `Googlebot` group, else `*`; the longest matching rule wins and Allow
    wins a tie (Python's RobotFileParser takes the first match instead, so `Allow: /` before `Disallow: /studio` hid the block)."""

    def __init__(self, text: str, agent: str = "googlebot"):
        groups: Dict[str, List[Tuple[bool, str]]] = {}
        agents: List[str] = []
        in_rules = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, val = (x.strip() for x in line.split(":", 1))
            key = key.lower()
            if key == "user-agent":
                if in_rules:
                    agents, in_rules = [], False
                agents.append(val.lower())
                for a in agents:
                    groups.setdefault(a, [])
            elif key in ("allow", "disallow"):
                in_rules = True
                if val:
                    for a in agents:
                        groups[a].append((key == "allow", val))
        self.rules = groups.get(agent.lower(), groups.get("*", []))

    def can_fetch(self, agent: str, url: str) -> bool:
        path = urlparse(url).path or "/"
        best: Optional[Tuple[int, bool]] = None
        for allow, prefix in self.rules:
            pat = re.escape(prefix.rstrip("$")).replace(r"\*", ".*") + ("$" if prefix.endswith("$") else "")
            if re.match(pat, path):
                cand = (len(prefix), allow)
                if best is None or cand > best:   # longer wins; same length: allow (True) wins
                    best = cand
        return True if best is None else best[1]


_IMG_ALT = re.compile(r'<img\b[^>]*\balt="([^"]+)"', re.I)
_ALT_CODE = re.compile(r"(?i)\.(jpe?g|png|webp|gif|svg|avif)$|^(img|dsc|pxl)[_-]?\d")
# a word left out between two little words, as a template leaves it ("for in", "of ,", "by ."): a person never writes that
_GAP = re.compile(r"\b(for|of|by|with|from|to) (in|of|for|by|with|from|to)\b|\b(for|of|by|with|from) [,.·](?=\s)", re.I)


def _visible(html: str) -> str:
    body = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", html, flags=re.S | re.I)
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", body)))


_ICON = r"[\U0001F300-\U0001FAFF\u2600-\u27BF]"
_LABEL = r"(?:WhatsApp|Call|Phone|Email|Website)"
_EMPTY_LABEL = re.compile(rf"\b{_LABEL}\s?:\s*(?:{_ICON}|{_LABEL}\s?:)")


def empty_labels(path: str, html: str) -> List[str]:
    """An error when a contact label has nothing after it: the next thing is another label or its icon. /agents read
    "WhatsApp: 🌐 Website: house-deal.com" until 2026-12-23, the number having been taken out and its label left."""
    text = _visible(html)
    m = _EMPTY_LABEL.search(text)
    return [f"`{path}` has a label with nothing after it: \"…{text[max(0, m.start() - 20):m.end() + 25].strip()}…\""] if m else []


_HREF = re.compile(r"<a\b[^>]*?\bhref=\"([^\"#?]+)", re.I)
_OLD_ADDRESS = re.compile(r"^/projects/(?!(?:upcoming|from-space|details-coming)(?:/|$))[a-z0-9-]+(?:/[a-z0-9-]+)*/?$")
OLD_LINKS_MAX = 60    # old addresses asked for each run


def old_links(site: str, html: str) -> List[str]:
    """The links on a page to addresses from before 2026-12-04 (/projects/<slug>, /projects/area/<place>). Most forward to
    /pune/...; a project with no Pune place still lives there, so the audit asks each before it calls it a fault."""
    out = []
    for href in _HREF.findall(html):
        path = _html.unescape(href)
        path = path[len(site):] if path.startswith(site + "/") else path
        if _OLD_ADDRESS.match(path) and path not in out:
            out.append(path)
    return out


def page_words(path: str, html: str) -> List[str]:
    """Warnings for words a person would not write: alt text that is a code, a file name or a widget's name, and a sentence
    with a word left out. Reported once per kind per page, with the first example."""
    out = []
    bad = [a for a in _IMG_ALT.findall(html)
           if _ALT_CODE.search(a) or (" " not in a.strip() and re.search(r"[a-z][A-Z]|[A-Za-z]\d|\d[A-Za-z]|_", a))]
    if bad:
        out.append(f"`{path}` has {len(bad)} picture(s) whose alt text is a code or a file name, e.g. \"{bad[0][:40]}\"")
    gap = _GAP.search(_visible(html))
    if gap:
        t = _visible(html)
        out.append(f"`{path}` has words left out: \"…{t[max(0, gap.start() - 30):gap.end() + 20].strip()}…\"")
    return out


def check_page(url: str, status: int, headers: Dict[str, str], html: str, robots: Optional[Robots]) -> Tuple[List[str], List[str], Optional[str]]:
    """(errors, warnings, title) for one sitemap page."""
    errs: List[str] = []
    warns: List[str] = []
    path = urlparse(url).path or "/"
    if robots is not None and not robots.can_fetch("Googlebot", url):
        errs.append(f"`{path}` is in the sitemap but robots.txt blocks it")
    if status != 200:
        errs.append(f"`{path}` answers {status} (sitemap pages must answer 200 without a redirect)")
        return errs, warns, None
    p = _Page()
    p.feed(html)
    if "noindex" in p.robots or "noindex" in (headers.get("x-robots-tag") or "").lower():
        errs.append(f"`{path}` is in the sitemap but says noindex")
    if p.canonical and not _same(p.canonical, url):
        errs.append(f"`{path}` is in the sitemap but names `{p.canonical}` as canonical")
    elif not p.canonical:
        warns.append(f"`{path}` has no canonical link")
    title = p.titles[0] if p.titles else ""
    if not title:
        errs.append(f"`{path}` has no <title>")
    elif len(title) > TITLE_MAX:
        warns.append(f"`{path}` title is {len(title)} characters (Google shows about {TITLE_MAX})")
    for i, block in enumerate(p.ld):
        try:
            json.loads(block)
        except ValueError:
            errs.append(f"`{path}` structured data block {i + 1} is not valid JSON")
    d = (p.description or "").strip()
    if not d:
        warns.append(f"`{path}` has no meta description")
    elif not DESC_MIN <= len(d) <= DESC_MAX:
        warns.append(f"`{path}` description is {len(d)} characters (aim for {DESC_MIN} to {DESC_MAX})")
    if p.h1 != 1:
        warns.append(f"`{path}` has {p.h1} <h1> headings (one is clearest)")
    if p.img_no_alt:
        warns.append(f"`{path}` has {p.img_no_alt} image(s) without alt text")
    errs += empty_labels(path, html)
    warns += page_words(path, html)
    return errs, warns, title or None


def parse_sitemap(xml: str) -> List[str]:
    return [(u.findtext(f"{_NS}loc") or "").strip() for u in ET.fromstring(xml).iter(f"{_NS}url") if (u.findtext(f"{_NS}loc") or "").strip()]


def spread(urls: List[str], most: int) -> List[str]:
    """All of them, or `most` evenly spaced so every kind of page in the sitemap is sampled."""
    if len(urls) <= most:
        return urls
    step = len(urls) / most
    return [urls[int(i * step)] for i in range(most)]


def pick(urls: List[str], most: int, turn: int = 0) -> List[str]:
    """The pages one run reads: every page one level deep (`/`, /agents, /news: each is a template of its own) and an even spread
    of the rest, started one page further on each `turn` (the week's number). An even spread of a long sitemap alone read the
    same pages every week and never the others."""
    if len(urls) <= most:
        return urls
    first = [u for u in urls if urlparse(u).path.strip("/").count("/") == 0][:most]
    kept = set(first)
    rest = [u for u in urls if u not in kept]
    room = most - len(first)
    if room <= 0 or not rest:
        return first
    step = max(1, len(rest) // room)
    shift = turn % step
    return first + spread(rest[shift:] + rest[:shift], room)


async def audit(site: str, max_pages: int = 300, transport: Optional[httpx.AsyncBaseTransport] = None, turn: int = 0) -> Report:
    site = site.rstrip("/")
    rep = Report()
    async with httpx.AsyncClient(timeout=30, transport=transport, headers={"User-Agent": AGENT}) as c:
        robots: Optional[Robots] = None
        robots_text = ""
        r = await c.get(site + "/robots.txt")
        if r.status_code == 200:
            robots, robots_text = Robots(r.text), r.text
            if "sitemap:" not in r.text.lower():
                rep.errors.append("robots.txt does not name the sitemap")
        else:
            rep.errors.append(f"robots.txt answers {r.status_code}")
        sm = await c.get(site + "/sitemap.xml")
        if sm.status_code != 200:
            rep.errors.append(f"sitemap.xml answers {sm.status_code}")
            return rep
        urls = parse_sitemap(sm.text)
        root = ET.fromstring(sm.text)
        if root.tag == f"{_NS}sitemapindex":   # one sitemap per Pune place (frontend/app/sitemap.xml): read each of them
            urls = []
            for loc in [(s.findtext(f"{_NS}loc") or "").strip() for s in root.iter(f"{_NS}sitemap")]:
                child = await c.get(loc) if loc else None
                if child is None or child.status_code != 200:
                    rep.errors.append(f"`{loc}` (in sitemap.xml) answers {child.status_code if child is not None else 'nothing'}")
                    continue
                urls.extend(parse_sitemap(child.text))
        rep.listed = len(urls)
        if not urls:
            rep.errors.append("sitemap.xml lists no pages")
            return rep
        gate = asyncio.Semaphore(CONCURRENCY)
        titles: Counter = Counter()

        async def read(u: str):
            async with gate:   # timed inside the gate: our own queue is not the server's
                start = time.monotonic()
                try:
                    res = await c.get(u)
                    return res, None, time.monotonic() - start
                except httpx.HTTPError as e:
                    return None, type(e).__name__, time.monotonic() - start

        async def one(u: str):
            res, err, took = await read(u)
            first = None
            if res is None or res.status_code >= 500 or took > SLOW_S:
                rep.strained += 1
            if took > SLOW_S and res is not None and res.status_code < 500:
                slow.append(f"`{urlparse(u).path or '/'}` took {took:.1f} s")
            if res is None or res.status_code >= 500:   # a restart or a slow backend: Google retries too, so read once more
                first = err or str(res.status_code)
                await asyncio.sleep(RETRY_S)
                res, err, _ = await read(u)
            if res is None:
                return [f"`{urlparse(u).path or '/'}` could not be read ({err}, twice)"], [], None
            errs, warns, title = check_page(u, res.status_code, dict(res.headers), res.text, robots)
            if first is not None and res.status_code < 500:
                warns.append(f"`{urlparse(u).path or '/'}` answered {first}, then {res.status_code} {RETRY_S:.0f} s later")
            if res.status_code == 200 and title:
                read_ok[u] = res.text
            return errs, warns, title

        read_ok: Dict[str, str] = {}
        slow: List[str] = []
        for errs, warns, title in await asyncio.gather(*(one(u) for u in pick(urls, max_pages, turn))):
            rep.errors += errs
            rep.warnings += warns
            rep.checked += 1
            if title:
                titles[title] += 1
        rep.warnings += [f'{n} pages share the title "{t}"' for t, n in titles.items() if n > 1]
        rep.warnings += slow
        if rep.checked and rep.strained / rep.checked > STRAINED_MAX:
            rep.errors.append(f"{rep.strained} of {rep.checked} pages were slow (over {SLOW_S:.0f} s) or answered 5xx at the first "
                              f"read, {CONCURRENCY} at a time: the server does not keep up with a crawler, and Google slows its "
                              f"crawl for a site that stalls (more than {STRAINED_MAX:.0%} is an error)")

        # links to our old addresses: each that forwards costs the reader and the crawler a second request
        linked: Dict[str, List[str]] = {}
        for u, html in read_ok.items():
            for old in old_links(site, html):
                linked.setdefault(old, []).append(urlparse(u).path or "/")
        asked = sorted(linked, key=lambda p: -len(linked[p]))[:OLD_LINKS_MAX]
        for old, (res, _, _) in zip(asked, await asyncio.gather(*(read(site + p) for p in asked))):
            if res is not None and 300 <= res.status_code < 400:
                on = linked[old]
                rep.errors.append(f"`{on[0]}`" + (f" and {len(on) - 1} more pages link" if len(on) > 1 else " links")
                                  + f" the old address `{old}`, which redirects to `{res.headers.get('location', '')}`")

        # the AI search fetchers: same robots.txt answer, same page, its text in the HTML
        sample = spread(list(read_ok), AI_SAMPLE)
        for group, ua in AI_AGENTS:
            bot_robots = Robots(robots_text, group) if robots_text else None
            for u in sample:
                path = urlparse(u).path or "/"
                if bot_robots is not None and not bot_robots.can_fetch(group, u):
                    rep.errors.append(f"`{path}`: robots.txt blocks {group}")
                    continue
                async with gate:
                    try:
                        res = await c.get(u, headers={"User-Agent": ua})
                    except httpx.HTTPError as e:
                        rep.errors.append(f"`{path}` could not be read as {group} ({type(e).__name__})")
                        continue
                rep.ai_checked += 1
                rep.errors += ai_mismatch(path, group, read_ok[u], res.status_code, res.text)

        # the facts across pages: a place page and the size lists it links to state the same counts and prices
        want = fact_pages(urls)
        more = [u for u in want if u not in read_ok]
        for u, (res, err, _) in zip(more, await asyncio.gather(*(read(u) for u in more))):
            if res is not None and res.status_code == 200:
                read_ok[u] = res.text
        rep.errors += fact_mismatches({urlparse(u).path: read_ok[u] for u in want if u in read_ok})
    return rep


def facts_in(html: str) -> List[Tuple[str, str, str]]:
    """(fact, value, as of) for every figure the page tags."""
    out = []
    for tag in _TAG.findall(html):
        a = dict(_ATTR.findall(tag))
        if a.get("data-fact"):
            out.append((a["data-fact"], a.get("data-value", ""), a.get("data-asof", "")))
    return out


def fact_mismatches(pages: Dict[str, str]) -> List[str]:
    """One error per fact that two pages state with two values on the same day: {path: html} in, read as of that day."""
    seen: Dict[Tuple[str, str], Dict[str, List[str]]] = {}
    for path, html in pages.items():
        for fact, value, as_of in facts_in(html):
            seen.setdefault((fact, as_of), {}).setdefault(value, [])
            if path not in seen[(fact, as_of)][value]:
                seen[(fact, as_of)][value].append(path)
    out = []
    for (fact, as_of), values in sorted(seen.items()):
        if len(values) > 1:
            said = "; ".join(f"{v} on {', '.join(f'`{p}`' for p in ps)}" for v, ps in sorted(values.items()))
            out.append(f"`{fact}` ({as_of}) has {len(values)} values: {said}")
    return out


def fact_pages(urls: List[str], most: int = FACTS_PLACES) -> List[str]:
    """The place pages of the sitemap (up to `most`, in sitemap order) and each one's size lists."""
    places = [u for u in urls if PLACE_PATH.match(urlparse(u).path)][:most]
    keep = {urlparse(u).path for u in places}
    sizes = [u for u in urls if SIZE_PATH.match(urlparse(u).path) and urlparse(u).path.rsplit("/", 1)[0] in keep]
    return places + sizes


def ai_mismatch(path: str, group: str, ours: str, status: int, theirs: str) -> List[str]:
    """What an AI fetcher sees differently from us on one page: [] when it gets the same page."""
    if status != 200:
        return [f"`{path}` answers {status} to {group} (200 to us)"]
    a, b = _Page(), _Page()
    a.feed(ours)
    b.feed(theirs)
    if (a.titles[:1] or [""])[0] != (b.titles[:1] or [""])[0]:
        return [f"`{path}` shows {group} another page (title \"{(b.titles[:1] or [''])[0][:60]}\")"]
    if a.h1_text and not b.h1_text:
        return [f"`{path}` has no <h1> text in the HTML {group} gets"]
    return []


def markdown(site: str, rep: Report) -> str:
    ai = f" (and {rep.ai_checked} reads as AI search fetchers)" if rep.ai_checked else ""
    lines = [f"## SEO audit of {site}", "", f"Checked {rep.checked} of {rep.listed} sitemap pages{ai}: "
             f"**{len(rep.errors)} errors**, {len(rep.warnings)} warnings.", ""]
    for head, items in (("Errors", rep.errors), ("Warnings", rep.warnings)):
        if items:
            lines += [f"### {head}", ""] + [f"- {x}" for x in items[:200]]
            if len(items) > 200:
                lines.append(f"- … and {len(items) - 200} more")
            lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site")
    ap.add_argument("--max-pages", type=int, default=300)
    args = ap.parse_args(argv)
    rep = asyncio.run(audit(args.site, args.max_pages, turn=int(time.time() // (7 * 86400))))
    text = markdown(args.site.rstrip("/"), rep)
    print(text)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(text + "\n")
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
