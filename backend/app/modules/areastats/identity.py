"""Who a project is on the web: the name buyers use, the builder's brand and the builder's own page, settled from the pages that
print its MahaRERA number, before any page is read for facts (docs/plan/project-identity-pipeline.md, owner 2026-12-11: "create
a pipeline that works and is manageable, from identification to gathering").

Lodha Sylvan (PR1260002502408) is filed with MahaRERA as "Hinjewadi Phase 3 - Tower 15" by Bellissimo Infratech, Lodha's company
for the project. All nine pages Google gave for the number titled it "Lodha Sylvan ... by Lodha", and Lodha's own page printed the
number; we still searched "Hinjewadi Phase 3", read the area's overview page, refused Lodha's page as "not the builder's" and
pinned the middle of Hinjawadi. No step decided who the project is: the name voter (seo.marketname) takes a name only when all
its words are already ours, which a placeholder name never allows, and the builder's site was guessed from the promoter's word.

This module decides it once, from evidence, and says how sure it is:
  confirmed  a page on the brand's own domain prints the number (the builder's page)
  probable   MIN_SITES or more sites printing the number agree on a name and no other name comes close
  conflict   two names each have CONFLICT_SITES sites, or a real registered name shares no word with the voted one
  unknown    too few pages print the number (a new launch): checked again when the search is
Code only, no model; read-only on the searches `webfacts.regno_results` already keeps (`web_search_results`, kind "regno").

Shadow for now (P1): `read` gives the answer and `--report` measures it over production; nothing on the site uses it yet.
"""
import json
import logging
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from app.core import pune_places
from app.modules.newsroom.store import Store

from . import brands, websearch
from .pages import names
from .text import listing_portal
from .webfacts import MAX_REGNOS, REGNO, official, page_text, regno_results

log = logging.getLogger(__name__)

RULES = 2                    # bumped when the rules change: a record settled under older rules is due again
MIN_SITES = 3                # sites printing the number that must agree on a name
CONFLICT_SITES = 2           # a second name with this many sites makes the vote a conflict
MIN_BRAND_SITES = 2
MAX_NAME_WORDS = 5

_SEGMENT = re.compile(r"\s*[|–—:,(]\s*|\s+-\s+|\s+(?:in|at|near|vs|by)\s+", re.I)
_WORD = re.compile(r"[A-Za-z0-9']+")
_BY = re.compile(r"\bby\s+([A-Za-z][A-Za-z0-9&'.]*(?:\s+[A-Za-z][A-Za-z0-9&'.]*){0,2})", re.I)
TAIL = {"phase", "ph", "part", "tower", "towers", "wing", "wings", "block", "building", "bldg", "stage", "sector", "plot",
        "i", "ii", "iii", "iv", "v", "vi", "a", "b", "c", "d", "e", "f"}
# words a title adds that are never a project's name
STOP = {"price", "prices", "rate", "rates", "cost", "rera", "maharera", "possession", "date", "status", "review", "reviews",
        "floor", "plan", "plans", "brochure", "location", "map", "address", "photos", "images", "launch", "launched", "new",
        "project", "projects", "flat", "flats", "apartment", "apartments", "for", "sale", "the", "and", "of", "bhk", "lakh",
        "lakhs", "crore", "cr", "details", "number", "builder", "builders", "developer", "developers", "carpet", "area", "sq",
        "ft", "sqft", "amenities", "construction", "update", "updates", "ready", "move", "resale", "rent", "buy", "book",
        "booking", "residential", "commercial", "luxury", "premium", "homes", "home", "property", "properties", "real",
        "estate", "upcoming", "ongoing", "overview", "faq", "faqs", "gallery", "specifications", "specification", "info", "information", "registration", "registered", "certificate",
        "group", "ltd", "limited", "pvt", "private", "llp", "realty", "official", "website", "site", "page", "list", "top",
        "best", "near", "east", "west", "north", "south", "maharashtra", "india", "pune", "pcmc", "pmc"}
PLACE_WORDS = frozenset(w for p in pune_places.PLACES for al in (p.name, *p.aliases) for w in re.findall(r"[a-z0-9]+", al.lower()))


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def own_words(text: str) -> Tuple[str, ...]:
    """The words of a name that can be a project's own: no place, tower or phase word, number, single letter or title filler."""
    return tuple(w for w in _words(text) if w not in PLACE_WORDS and w not in TAIL and w not in STOP and not w.isdigit()
                 and len(w) > 1)


def placeholder(doc: dict) -> bool:
    """MahaRERA's name says only where and which part ("Hinjewadi Phase 3 - Tower 15", "Kharadi New Project - Tower 1"): it
    names nothing a buyer could search, so any name the pages agree on may replace it."""
    return not own_words(str(doc.get("name") or ""))


def prints_regno(doc: dict, r: dict) -> bool:
    regno = str(doc.get("regno") or doc.get("_id") or "").upper()
    text = " ".join(str(r.get(k) or "") for k in ("title", "snippet", "link")).upper()
    found = set(REGNO.findall(text))
    return bool(regno) and (regno in found or regno in text) and len(found) <= MAX_REGNOS


def candidates(doc: dict, results: Iterable[dict]) -> List[dict]:
    """The first result per site that prints the number: the evidence. Never our own site, MahaRERA's, a directory or a list of
    many numbers."""
    seen, out = set(), []
    for r in results or []:
        link = r.get("link") or ""
        if r.get("type") in websearch.PHRASE_TYPES or r.get("ad") or not link or not websearch.marketer(link):
            continue
        s = websearch.site(link)
        if s in seen or not prints_regno(doc, r):
            continue
        seen.add(s)
        out.append(r)
    return out


def _designator(w: Optional[str]) -> bool:
    """What follows a tower or phase word when it names a part: a number, a single letter or a Roman numeral ("Tower 15")."""
    return w is not None and (w.isdigit() or len(w) == 1 or w.lower() in ("i", "ii", "iii", "iv", "v", "vi"))


def _plain(low: str, own: frozenset) -> bool:
    return low not in PLACE_WORDS and not low.isdigit() and len(low) > 1 and low not in TAIL and (low not in STOP or low in own)


def _inside(rest: List[str], own: frozenset) -> bool:
    """Whether a place word is followed by the rest of the title's location, so it is the middle of a name and not the place
    itself: a second place word right after it ("Shanti Anand Wagholi") or plain name words and then a place word ("Neco Park
    Central Hadapsar"). A single place word ending the head, or followed by "Pune" or a tower word, is the location."""
    low = [x.lower() for x in rest]
    if not low:
        return False
    if low[0] in PLACE_WORDS and low[0] not in STOP:
        return True
    j = 0
    while j < len(low) and _plain(low[j], own):
        j += 1
    return 0 < j < len(low) and low[j] in PLACE_WORDS and low[j] not in STOP


def title_name(title: str, own: frozenset = frozenset()) -> List[str]:
    """The project's name at the head of a title, as written: "Lodha Sylvan Hinjewadi Phase 3, Pune | 2 & 3 BHK" -> Lodha Sylvan.
    The head ends at a separator or " in/at/near/vs/by "; the name is the run of its own words, ended by the first place,
    filler word or number after it (those before it are skipped). A tower or phase word ends it only when it names a part
    ("Tower 15"; "August Towers" keeps it), and a word of our own registered name (`own`, no place or number) never ends it
    ("Well Home Riverside", "The Collection")."""
    head = _SEGMENT.split(re.sub(r"[®™©]", "", title or ""), maxsplit=1)[0]
    words = _WORD.findall(head)
    out: List[str] = []
    for i, w in enumerate(words):
        low = w.lower()
        part = low in TAIL and (_designator(words[i + 1] if i + 1 < len(words) else None) or len(low) == 1 or low in
                                ("i", "ii", "iii", "iv", "v", "vi"))
        if out and low in PLACE_WORDS and low not in STOP and _inside(words[i + 1:], own):
            out.append(w)   # "Shanti Anand Wagholi": Anand is a place word too, but the name goes on past it
            continue
        ends = low in PLACE_WORDS or low.isdigit() or len(low) < 2 or part or (low in STOP and low not in own)
        if ends:
            if out:
                break
            continue
        out.append(w)
    return out[:MAX_NAME_WORDS]


def key(words: List[str]) -> Tuple[str, ...]:
    return tuple(w.lower() for w in words)


def _within(short: Tuple[str, ...], long: Tuple[str, ...]) -> bool:
    return all(w in long for w in short)


def name_vote(doc: dict, cands: List[dict]) -> dict:
    """{name, sites, named, second, conflict}: the name the sites printing the number agree on (one vote a site).
    A site agrees with a name when its own is that name or inside it ("Sylvan" agrees with "Lodha Sylvan"). The name is the
    one most sites agree with, taken only from names at least two sites wrote exactly, so one page's title ("Neoworld FAQs")
    cannot win by collecting everyone's shorter votes; the longer name wins a tie."""
    own = frozenset(w for w in _words(str(doc.get("name") or "")) if w not in PLACE_WORDS and not w.isdigit() and len(w) > 1)
    names: List[Tuple[str, ...]] = []
    shown: Dict[Tuple[str, ...], List[str]] = {}
    for r in cands:
        words = title_name(r.get("title") or "", own)
        if words:
            k = key(words)
            names.append(k)
            shown.setdefault(k, words)
    exact = Counter(names)
    pool = [k for k, n in exact.items() if n >= 2] or list(exact)
    agree = {k: sum(1 for n in names if _within(n, k)) for k in pool}
    ranked = sorted(agree.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    best, n = ranked[0] if ranked else ((), 0)
    rivals = [(k, m) for k, m in ranked[1:] if not _within(k, best) and not _within(best, k)]
    second = rivals[0][1] if rivals else 0
    named = len(names)
    conflict = n >= CONFLICT_SITES and second >= CONFLICT_SITES
    won = n >= MIN_SITES and not conflict and n * 2 > named
    return {"name": " ".join(_case(w) for w in shown[best]) if won else None, "sites": n, "named": named, "second": second,
            "conflict": conflict, "rival": " ".join(shown[rivals[0][0]]) if conflict else None}


def _case(w: str) -> str:
    return w if (w.isupper() and len(w) <= 4) or not w.isupper() and w[:1].isupper() else w.capitalize()


def _naming(results: Optional[Iterable[dict]], name: Optional[str]) -> List[dict]:
    """Results whose title names the voted name, printing the number or not (the brand's own site often does not)."""
    return [r for r in results or [] if name and r.get("link") and not r.get("ad") and r.get("type") not in websearch.PHRASE_TYPES
            and websearch.mentions(name, r.get("title") or "")]


def brand_vote(doc: dict, cands: List[dict], name: Optional[str], results: Optional[Iterable[dict]] = None) -> Optional[str]:
    """The builder group's word: a known brand of the record (brands.py), else what the evidence says it is by: "by Lodha" in a
    title or snippet, or the first word of the voted name when a site's domain is that word with a company ending
    (lodhagroup.com). MIN_BRAND_SITES sites must say it."""
    known = brands.of(doc)
    if known:
        return _words(known.name)[0]
    votes: Counter = Counter()
    for r in cands:
        said = set()
        for m in _BY.finditer(f"{r.get('title') or ''} {r.get('snippet') or ''}"):
            w = next((x for x in _words(m.group(1)) if x not in STOP and x not in PLACE_WORDS and len(x) > 2), None)
            if w:
                said.add(w)
        votes.update(said)
    first = _words(name)[0] if name else None
    if first and first not in PLACE_WORDS and any(official(r.get("link") or "", [first]) for r in [*cands, *_naming(results, name)]):
        votes[first] += MIN_BRAND_SITES
    if not votes:
        return None
    w, n = votes.most_common(1)[0]
    return w if n >= MIN_BRAND_SITES else None


def builder_page(doc: dict, cands: List[dict], brand: Optional[str], results: Optional[Iterable[dict]] = None,
                 name: Optional[str] = None) -> Optional[str]:
    """A page on the brand's own domain (or the promoter's) that prints the number, from the evidence. A project company's
    number is rarely on the group's page (Lodha Sylvan: Bellissimo Infratech), so failing that, a result on the voted brand's
    own domain whose title names the voted name counts too, when it prints no other MahaRERA number."""
    words = [w for w in [brand, *_words(doc.get("promoter") or "")[:1]] if w]
    page = next((r["link"] for r in cands if words and official(r.get("link") or "", words)), None)
    if page or not (brand and name):
        return page
    regno = str(doc.get("regno") or doc.get("_id") or "").upper()
    for r in results or []:
        link = r.get("link") or ""
        if r.get("type") in websearch.PHRASE_TYPES or r.get("ad") or not link or not official(link, [brand]):
            continue
        if not websearch.mentions(name, r.get("title") or ""):
            continue
        text = " ".join(str(r.get(k) or "") for k in ("title", "snippet", "link")).upper()
        if set(REGNO.findall(text)) <= {regno}:
            return link
    return None


def read(doc: dict, results: List[dict], now: Optional[datetime] = None) -> dict:
    """The identity the results for the record's number give (see the module's states)."""
    cands = candidates(doc, results)
    vote = name_vote(doc, cands)
    brand = brand_vote(doc, cands, vote["name"], results)
    page = builder_page(doc, cands, brand, results, vote["name"])
    name = vote["name"]
    ours = own_words(str(doc.get("name") or "")) or own_words(names(doc)[0])
    if vote["conflict"]:
        state = "conflict"
    elif name and not placeholder(doc) and not set(own_words(name)) & set(ours):
        state = "conflict"   # a real registered name and a voted one with no word in common: two projects, or a wrong vote
    elif page and name:
        state = "confirmed"
    elif name:
        state = "probable"
    else:
        state = "unknown"
    out = {"state": state, "name": name, "brand": brand, "builder_page": page, "placeholder": placeholder(doc),
           "sites": len(cands), "name_sites": vote["sites"], "rival": vote["rival"], "rules": RULES,
           "evidence": [{"site": websearch.site(r["link"]), "url": r["link"], "title": (r.get("title") or "")[:120]} for r in cands]}
    if now is not None:
        out["at"] = now
    return out


# ---- the analyst: a model reads all the evidence together, code checks every claim ------------------------------------------

ANALYST = """You identify one housing project in Pune for a property site, from web pages that print its MahaRERA registration
number. MahaRERA files projects under legal names ("Hinjewadi Phase 3 - Tower 15") and often under a company formed for one
project, so the name buyers use and the builder group can differ from the registration. Your job: say who this project is on the
market, using ONLY the numbered evidence given. Do not use outside knowledge, do not guess.

Answer as JSON:
{
  "marketed_name": {"value": "...", "evidence": ["E1", "E3"], "quotes": ["exact words copied from those items"]},
  "brand": {"value": "the builder group buyers know, e.g. Lodha", "evidence": [...], "quotes": [...]},
  "builder_page": {"value": "the URL of the builder group's own page for this project, only if it is one of the items",
                   "evidence": ["E7"]},
  "same_project": [{"regno": "another MahaRERA number of the same marketed project", "evidence": [...], "quotes": [...]}],
  "layout": {"value": "a larger township or master layout the project is part of, if the evidence names one",
             "evidence": [...], "quotes": [...]},
  "doubts": "one sentence when the items disagree or seem to describe another project; empty otherwise"
}
Rules:
- Every value must be backed by quotes copied word for word from the items you cite. A value you cannot quote: leave it out.
- marketed_name: the project's own name as the items title it, without the place, BHK, price or "Phase/Tower N" words.
  It needs two different sites, or the builder's own page.
- builder_page: only a page of the builder group itself (its own domain), never a portal, broker or marketing partner.
- same_project: only numbers the items say belong to this same marketed project, not other projects of the builder.
- If the items describe more than one project, say so in doubts and give only what most items agree on."""


def evidence_block(doc: dict, cands: List[dict], pages: Optional[Dict[str, str]] = None) -> Tuple[str, Dict[str, dict]]:
    """The model's input and the items by their labels: the registration as MahaRERA files it, then each page printing the
    number (title, snippet and, for the pages fetched, their text)."""
    items: Dict[str, dict] = {}
    lines = [f"MahaRERA registration {doc.get('regno') or doc['_id']}: \"{doc.get('name') or ''}\" by {doc.get('promoter') or 'unknown'}, "
             f"{doc.get('pune_place_name') or doc.get('locality') or ''} {doc.get('pincode') or ''}".strip(), ""]
    for i, r in enumerate(cands, 1):
        label = f"E{i}"
        body = " ".join(((pages or {}).get(r["link"]) or "").split())[:PAGE_CHARS]
        text = f"{r.get('title') or ''}\n{r.get('snippet') or ''}" + (f"\n{body}" if body else "")
        items[label] = {"url": r["link"], "site": websearch.site(r["link"]), "text": text}
        lines += [f"[{label}] {r['link']}", text, ""]
    return "\n".join(lines), items


PAGE_CHARS = 2500


def _norm(s: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", (s or "").lower()))


def _quoted(claim: dict, items: Dict[str, dict]) -> List[str]:
    """The sites whose items carry every quote of the claim (an item a quote is not in does not count)."""
    quotes = [_norm(q) for q in claim.get("quotes") or [] if _norm(q)]
    cited = [items[e] for e in claim.get("evidence") or [] if e in items]
    if not quotes or not cited:
        return []
    return list(dict.fromkeys(it["site"] for it in cited if any(q in _norm(it["text"]) for q in quotes)))


def checked(doc: dict, out: dict, items: Dict[str, dict]) -> dict:
    """The analyst's answer with every claim its evidence does not carry taken out, and why."""
    if not isinstance(out, dict):
        return {"refused": ["no answer"]}
    got, refused = {}, []
    m = out.get("marketed_name") or {}
    name = " ".join(str(m.get("value") or "").split())
    sites = _quoted(m, items) if name else []
    builder = out.get("builder_page") or {}
    page = str(builder.get("value") or "")
    page_item = next((it for e, it in items.items() if it["url"] == page and e in (builder.get("evidence") or [])), None)
    b = out.get("brand") or {}
    brand = " ".join(str(b.get("value") or "").split())
    if brand and _quoted(b, items) and all(w in _norm(" ".join(b.get("quotes") or [])) for w in _norm(brand).split()):
        got["brand"] = brand
    elif brand:
        refused.append(f"brand {brand!r}: not in its quotes")
    if page_item and got.get("brand") and official(page, _words(got["brand"])[:1]):
        got["builder_page"] = page
    elif page:
        refused.append(f"builder page {page}: not an item on the brand's own domain")
    if name and own_words(name) and all(w in _norm(" ".join(m.get("quotes") or [])) for w in own_words(name)) and \
            (len(sites) >= 2 or (got.get("builder_page") and websearch.site(got["builder_page"]) in sites)):
        got["name"] = name
    elif name:
        refused.append(f"name {name!r}: needs its words quoted from two sites or the builder's page")
    same = []
    for x in out.get("same_project") or []:
        regno = str((x or {}).get("regno") or "").upper().strip()
        if REGNO.fullmatch(regno) and regno != str(doc.get("regno") or doc["_id"]).upper() and _quoted(x, items) and \
                any(regno in str(q).upper() for q in x.get("quotes") or []):
            same.append(regno)
        elif regno:
            refused.append(f"same project {regno}: not quoted")
    if same:
        got["same_project"] = same
    lay = out.get("layout") or {}
    if lay.get("value") and _quoted(lay, items):
        got["layout"] = " ".join(str(lay["value"]).split())
    if str(out.get("doubts") or "").strip():
        got["doubts"] = str(out["doubts"]).strip()[:300]
    got["refused"] = refused
    return got


async def settle(doc: dict, results: List[dict], llm=None, pages: Optional[Dict[str, str]] = None,
                 now: Optional[datetime] = None) -> dict:
    """Identity from the code vote (`read`) and, with a model, the analyst's checked answer. They agree: the state stands
    (confirmed with the builder's page); they name different projects: conflict, for the owner; the model failed or found
    nothing: the vote alone, as before."""
    vote = read(doc, results, now)
    if llm is None or not vote["sites"]:
        return vote
    cands = candidates(doc, results)
    text, items = evidence_block(doc, cands, pages)
    try:
        ans = checked(doc, await llm.json(ANALYST, text), items)
    except Exception as e:
        log.exception("identity: analyst failed for %s", doc.get("regno"))
        return {**vote, "analyst": {"failed": type(e).__name__}}
    out = {**vote, "analyst": ans}
    name = ans.get("name")
    if name and vote["name"] and set(own_words(name)) != set(own_words(vote["name"])):
        return {**out, "state": "conflict", "rival": name}
    if name and not vote["name"]:
        out["name"] = name
        if out["state"] == "unknown":
            out["state"] = "probable"
    for k in ("brand", "builder_page"):
        if ans.get(k) and not out.get(k):
            out[k] = ans[k] if k == "builder_page" else _words(ans[k])[0]
    if out.get("name") and out.get("builder_page") and out["state"] == "probable":
        out["state"] = "confirmed"
    if ans.get("doubts") and out["state"] == "confirmed" and not vote["builder_page"]:
        out["state"] = "probable"   # a doubt the evidence raises keeps a model-only confirmation for the owner's look
    out["same_project"] = ans.get("same_project") or []
    out["layout"] = ans.get("layout")
    return out


SETTLED = ("confirmed", "probable")


def webfacts_portal(link: str) -> bool:
    return listing_portal(websearch.site(link))
BUILDER_PAGES = 2
# Whether a settled name becomes the page's market name. Off (2026-12-11): the first report over production gave names like
# "Sparkle Neoworld FAQs", "Collection", "Well" (Well Home Riverside) and "Bramhacorp August" (August Towers); the identity is
# stored and its builder's page read, the name waits until the vote's names hold up in the report.
NAMES = False            # candidate pages fetched for the analyst: the builder's first
# The narrow gate for names that may go on pages before NAMES does: only a name that every check agrees on (`strong`).
NAMES_STRONG = False
STRONG_SITES = 5
STRONG_SHARE = 0.8


def strong(got: dict) -> bool:
    """A name the evidence leaves little doubt about: settled, five or more sites and four in five of all that print the number
    saying it, the builder's word is one of its words, the analyst named the same project and raised no doubt."""
    name, ans = got.get("name"), got.get("analyst") or {}
    if got.get("state") not in SETTLED or not name or not ans.get("name") or ans.get("doubts"):
        return False
    sites = got.get("sites") or 0
    return (got.get("name_sites") or 0) >= STRONG_SITES and got["name_sites"] >= STRONG_SHARE * sites and \
        bool(got.get("brand")) and str(got["brand"]).lower() in _words(name) and \
        set(own_words(ans["name"])) == set(own_words(name))


async def gather(store, doc: dict, llm, now: datetime, fetch=None, search=None) -> tuple:
    """(step, register fields) for areastats.enrich, before the pages are read: the identity, and the name buyers use as the
    record's `market_name` when it is settled and the owner has set none. On the group's primary record only (as web facts)."""
    if doc.get("cluster_primary"):
        return {"ok": True, "at": now, "checked": "settled on the group's primary record"}, {}
    results = await regno_results(store, doc, search if search is not None else websearch.provider(), now)
    cands = candidates(doc, results)
    pages_text: Dict[str, str] = {}
    if fetch is not None:
        vote = read(doc, results)
        firsts = [vote["builder_page"]] if vote["builder_page"] else []
        firsts += [r["link"] for r in cands if r["link"] not in firsts and not webfacts_portal(r["link"])]
        for url in firsts[:BUILDER_PAGES]:
            try:
                raw = await fetch(url)
            except Exception:
                log.exception("identity: page not read: %s", url)
                raw = None
            if raw:
                pages_text[url] = page_text(raw)
    got = await settle(doc, results, llm, pages_text, now)
    got["strong"] = strong(got)
    fields: dict = {"identity": got}
    named = (NAMES and got["state"] in SETTLED) or (NAMES_STRONG and got["strong"])
    if named and got["name"] and not doc.get("marketed_name_override") and got["name"] != doc.get("market_name"):
        fields["market_name"] = got["name"]
    checked = f"{got['state']}" + (f": {got['name']}" if got["name"] else "") + f" ({got['name_sites']} of {got['sites']} sites" + \
              (f", builder's page {websearch.site(got['builder_page'])}" if got.get("builder_page") else "") + ")"
    return {"ok": got["state"] in SETTLED, "at": now, "checked": checked}, fields


def _differs(doc: dict, name: Optional[str]) -> bool:
    return bool(name) and set(own_words(name)) != set(own_words(names(doc)[0]))


async def report(db) -> dict:
    """What identity would settle over every project page with a search for its number, against what the site does today."""
    store = Store(db)
    kept = {d["_id"]: d.get("results") or [] for d in
            await db.get_collection(websearch.RESULTS).find({"kind": "regno"}, {"results": 1}).to_list(None)}
    states: Counter = Counter()
    renamed, refused, examples, strong_n = 0, 0, [], 0
    for doc in await store.all_projects():
        if not doc.get("page_slug") or doc.get("cluster_primary"):
            continue
        regno = str(doc.get("regno") or doc["_id"])
        if regno not in kept:
            continue
        got = read(doc, kept[regno])
        states[got["state"]] += 1
        # the report reads the code vote alone, so the analyst's two conditions are taken as met here
        strong_n += strong({**got, "analyst": {"name": got["name"]}})
        if got["state"] in ("confirmed", "probable") and _differs(doc, got["name"]):
            renamed += 1
            if len(examples) < 40:
                examples.append(f"{regno}  {names(doc)[0]!r} -> {got['name']!r}  [{got['state']}, {got['name_sites']}/{got['sites']} sites"
                                f"{', builder ' + websearch.site(got['builder_page']) if got['builder_page'] else ''}]")
        read_sites = {r.get("site"): r.get("official") for r in ((doc.get("web_facts") or {}).get("read") or [])}
        if got["builder_page"] and read_sites.get(websearch.site(got["builder_page"])) is False:
            refused += 1
    return {"pages": sum(states.values()), "states": dict(states), "renamed": renamed, "builder_refused": refused,
            "strong": strong_n, "examples": examples}


ANSWERS_FILE = Path(__file__).parent / "data" / "identity_answers.json"
ANSWERS = "identity_answers"   # the owner's checked answers, written from Studio (_id = regno); read only here


def score(records: Iterable[dict], answers: Dict[str, dict]) -> dict:
    """How the names we would give compare with an answer key. `records` are {regno, name, strong}; `answers` is by regno. A
    name is right when it has the same own words as the right one. Precision counts only the names given (right of right and
    wrong); a record with no name is no-answer. Counted overall and for the strong class."""
    out = {k: {"right": 0, "wrong": 0, "no_answer": 0} for k in ("all", "strong")}
    wrong: List[dict] = []
    for rec in records:
        ans = answers.get(str(rec.get("regno")))
        if not ans:
            continue
        name = rec.get("name")
        if not name:
            verdict = "no_answer"
        elif set(own_words(name)) == set(own_words(ans.get("right_name") or "")):
            verdict = "right"
        else:
            verdict = "wrong"
            wrong.append({"regno": rec["regno"], "name": name, "right_name": ans.get("right_name"), "strong": bool(rec.get("strong"))})
        for k in ("all", "strong") if rec.get("strong") else ("all",):
            out[k][verdict] += 1
    for c in out.values():
        given = c["right"] + c["wrong"]
        c["precision"] = round(c["right"] / given, 3) if given else None
    return {**out, "wrong": wrong}


def load_answers(rows: Iterable[dict] = ()) -> Dict[str, dict]:
    """The file's answers, then the rows from Mongo over them (the owner's check from Studio wins; a row the owner undid is
    left out, so the file's answer for it stands)."""
    answers = {str(a["regno"]): a for a in json.loads(ANSWERS_FILE.read_text(encoding="utf-8"))}
    for row in rows:
        if row.get("undone"):
            continue
        answers[str(row.get("regno") or row["_id"])] = row
    return answers


async def score_report(db) -> dict:
    """`score` over every project page with a search for its number: the identity the round stored, else the code vote."""
    rows = await db.get_collection(ANSWERS).find({}).to_list(None)
    answers = load_answers(rows)
    store = Store(db)
    kept = {d["_id"]: d.get("results") or [] for d in
            await db.get_collection(websearch.RESULTS).find({"kind": "regno"}, {"results": 1}).to_list(None)}
    records = []
    for doc in await store.all_projects():
        regno = str(doc.get("regno") or doc["_id"])
        if regno not in answers:
            continue
        got = doc.get("identity") or (read(doc, kept[regno]) if regno in kept else {})
        usable = got.get("state") in SETTLED
        records.append({"regno": regno, "name": got.get("name") if usable else None, "strong": bool(got.get("strong"))})
    return score(records, answers)


if __name__ == "__main__":   # python -m app.modules.areastats.identity --report
    import asyncio
    import os

    from motor.motor_asyncio import AsyncIOMotorClient

    async def _run() -> None:
        import sys
        client = AsyncIOMotorClient(os.environ.get("MONGODB_URL") or os.environ.get("MONGO_URL", "mongodb://localhost:27017"))
        db = client[os.environ.get("DATABASE_NAME") or os.environ.get("DB_NAME", "propertyai")]
        try:
            if "--score" in sys.argv:
                res = await score_report(db)
                for k in ("all", "strong"):
                    c = res[k]
                    print(f"{k}: right {c['right']}, wrong {c['wrong']}, no answer {c['no_answer']}, precision {c['precision']}")
                print("\n".join(f"wrong {w['regno']}: {w['name']!r}, should be {w['right_name']!r}{' (strong)' if w['strong'] else ''}"
                                for w in res["wrong"]))
                return
            out = await report(db)
        finally:
            client.close()
        print(f"{out['pages']} project pages with a search for their MahaRERA number")
        print("states:", out["states"])
        print(f"a different name buyers use: {out['renamed']}; builder's page among the evidence but refused by the readers: "
              f"{out['builder_refused']}; "
              f"strong (would go on pages with NAMES_STRONG): {out['strong']}")
        print("\n".join(out["examples"]))

    asyncio.run(_run())
