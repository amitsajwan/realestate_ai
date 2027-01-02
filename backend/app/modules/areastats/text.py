"""The words a project, a builder and a tower are called by: the only place these rules live.

MahaRERA spells a project with its legal suffix, its tower label and a roman numeral. Anything that groups registrations,
builds a slug or writes a name starts here — two copies of these rules decide differently about which towers are one project
(docs/plan/seo-review.md D7: `clusters.py` re-implemented what `pages.py` owned).
"""
import re
import unicodedata
from functools import lru_cache
from typing import Optional

WORDS = re.compile(r"[a-z0-9]+")

# Legal-entity words that are not part of what a project is called by
LEGAL = re.compile(r"\b(m s|private|pvt|limited|ltd|llp|the|and|co|company|corporation|corp)\b")

# Labels that introduce a tower / wing / phase identifier — stripped together
# with the identifier that follows (number, roman numeral, or single letter).
# IMPORTANT: require at least one whitespace OR a dash between the label word and the identifier;
# this prevents "towers" in a project name from being consumed as "tower" + "s" identifier.
# The separator may mix spaces and dashes ("WING – N", "PHASE -5"), and one label may name several ("WING- G & H").
# A letter and a number name one tower too ("WING C1 & C2", "TOWER T-3"): unread, "The Unicorn Building C Wing C1 & C2" kept
# "wing c1 c2" in its base name and never met its sibling towers (docs/plan/rival-housiey-ravet.md L3, 2026-11-06).
# A number may also be glued to the label ("R2 Tower4", "PHASE2"): unread, VTP Beaumonde Nation's towers 4 and 5 (one promoter,
# one pincode) stayed on separate pages (2026-11-23). Only a number: a glued letter would read "Grand Wings" as wing "s".
# MahaRERA also files towers as "Part 2", "PART2", "Ph2" and "Bldg-A", and "- T4" at the end: unread, Pristine Allure Parts 1-3
# (Kharadi) and Raheja Vistas with its towers T4 and T6 & T7 (Baner) were a card each in the area's lists (2026-12-18).
_ID = r"(?:[a-z]-?[0-9]+[a-z]?|[0-9]+[a-z]?|[ivxlcdm]+|[a-z])"
TOWER_LABEL = re.compile(
    r"\b(towers?|wings?|buildings?|bldgs?|phases?|ph|parts?)(?:[\s\-–]+" + _ID + r"|[0-9]+[a-z]?)(?:\s*[&,/]\s*" + _ID + r")*\b",
    re.IGNORECASE,
)
# A note in brackets is not part of the name: "(MHADA)", "(Commercial)"
BRACKETS = re.compile(r"\([^)]*\)")
# Reverse-order label: single-letter identifier BEFORE the label word, e.g. "H Building", "A Wing"
REVERSE_LABEL = re.compile(
    r"\b([a-z])\s+(towers|tower|wings|wing|buildings|building)\b",
    re.IGNORECASE,
)
# A tower named by its number after a dash, at the end: "Raheja Vistas - T4", "Raheja Vistas - T6 & T7"
TAIL_TOWER = re.compile(r"\s+[-–]\s*t-?[0-9]+[a-z]?(?:\s*[&,/]\s*t-?[0-9]+[a-z]?)*\s*$", re.IGNORECASE)
# A lone identifier at the end of the name: "Phase I", "Block C", "– II"
TAIL_ROMAN = re.compile(r"\s+[-–]?\s*([ivxlcdm]+)\s*$", re.IGNORECASE)
TAIL_LETTER = re.compile(r"\s+[-–]?\s*([a-z])\s*$", re.IGNORECASE)
# Separators left over after stripping tokens
NOISE = re.compile(r"[\s\-–&,]+$")


# property listing portals: they list every builder's projects and are never a builder's own site, even where their result titles
# print their name beside a project's as a brand would ("Housiey Yashodha East Rise"; Housiey's logo was shown as Yashodha's builder's,
# 2026-12-06). The same portals as sellers.PORTALS, with propertypistol.com, here where pages and webfacts can both read it.
LISTING_PORTALS = ("99acres.com", "housing.com", "magicbricks.com", "nobroker.in", "squareyards.com", "makaan.com", "proptiger.com",
                   "ghar.tv", "commonfloor.com", "nestaway.com", "quikr.com", "beyondwalls.com", "bookmywing.com", "housiey.com",
                   "propertypistol.com")
PORTAL_NAMES = frozenset(re.sub(r"[^a-z0-9]", "", p.rsplit(".", 1)[0]) for p in LISTING_PORTALS)


def listing_portal(site: Optional[str]) -> bool:
    """The site ("housiey.com", "www.housiey.com", "pune.housiey.com") is a listing portal's."""
    s = (site or "").lower().removeprefix("www.")
    return any(s == p or s.endswith("." + p) for p in LISTING_PORTALS)


def ascii_text(text: Optional[str]) -> str:
    """Lower-case, accents and non-ASCII letters dropped: the alphabet the rules below match on."""
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def words(text: Optional[str]) -> list:
    """The name's words, in the order a searcher types them."""
    return WORDS.findall(ascii_text(text))


def promoter_key(name: Optional[str]) -> str:
    """'M/s. Rohan Builders Pvt. Ltd.' and 'ROHAN BUILDERS PRIVATE LIMITED' -> 'rohan builders'."""
    return _promoter_key(name if isinstance(name, str) else str(name or ""))


@lru_cache(maxsize=65536)
def _promoter_key(name: str) -> str:
    # remembered: project pages ask it for every record (~13k) on each view
    text = " ".join(WORDS.findall(ascii_text(name)))
    return " ".join(LEGAL.sub(" ", text).split())


def builder_id(name: Optional[str]) -> str:
    """One builder however MahaRERA spaced its name: 'SHANTIMOHANDEVELOPERS LLP' and 'Shanti Mohan Developers LLP' ->
    'shantimohandevelopers'. For telling whether two registrations have the same promoter, never for showing or linking one
    (promoter_key keeps the words). Unread, Goel Ganga Asmi's two registrations in Wakad stayed two cards and two pages, the
    second filed with the promoter's name run together (2026-12-18)."""
    return re.sub(r"[^a-z0-9]", "", promoter_key(name))


def firm_id(name: Optional[str]) -> str:
    """builder_id with "India" left out, so "Vishal Chugera Properties India Pvt Ltd" reads as "Vishal Chugera Properties Pvt
    Ltd". Too loose to merge on by itself: only for what the owner is asked about and what the owner may join."""
    return builder_id(re.sub(r"\bindia\b", " ", promoter_key(name)))


def builder_slug(promoter: Optional[str]) -> str:
    """The builder page's slug (/builders/<slug>, pages.hubs): "M/s. Rohan Builders Pvt. Ltd." -> "rohan-builders"."""
    return "-".join(words(promoter_key(promoter)))[:80].strip("-")


def base_name(name: str) -> str:
    """Strip tower / wing / building / phase labels and their identifiers, then trailing roman / letter tokens.

    "Lodha Camelot Tower 1"         → "lodha camelot"
    "Venkatesh Vanaya Phase 1"      → "venkatesh vanaya"
    "Majestique Marbella II"        → "majestique marbella"
    "Manhattan H Building"          → "manhattan"        (label comes BEFORE the identifier)
    "Majestique Towers East Phase 1"→ "majestique towers east"   (mid-name 'towers' is preserved)
    """
    # long dashes are separators: dropping them as non-ASCII would glue "C–PHASE" into "cphase"
    s = BRACKETS.sub(" ", ascii_text(re.sub(r"[‐-―−]", "-", name or "")))
    s = TOWER_LABEL.sub(" ", s)
    s = REVERSE_LABEL.sub(" ", s)
    s = TAIL_TOWER.sub("", s)
    s = TAIL_ROMAN.sub("", s)
    s = TAIL_LETTER.sub("", s)
    s = NOISE.sub("", s).strip()
    s = re.sub(r"\s{2,}", " ", s)
    return s


def squash(base: str) -> str:
    """A base name with its spaces gone, so a spelling with or without a space is one project: "palm nest" = "palmnest"."""
    return re.sub(r"[^a-z0-9]", "", base or "")


# words that only label a tower or phase: never the end of a project's name
LABEL_WORDS = {"tower", "towers", "wing", "wings", "building", "buildings", "bldg", "phase", "phases", "block", "plot", "sector"}
ROMAN = re.compile(r"^[ivxlcdm]+$", re.I)


def _cased(tokens: list) -> list:
    """Capitals as people write them when MahaRERA filed in capitals: "ROHAN ABHILASHA" -> "Rohan Abhilasha"; acronyms
    (no vowel: "VTP", "VNSVL") and roman numerals stay."""
    if not tokens or not all(t.isupper() or t.isdigit() for t in tokens):
        return tokens
    return [t if t.isdigit() or ROMAN.match(t) and len(t) <= 4 or not re.search(r"[AEIOUY]", t) else t.capitalize() for t in tokens]


def cased(tokens: list) -> list:
    """`_cased` for other modules: a name's words as people write them when it was filed or printed in capitals."""
    return _cased(tokens)


def _tokens(name: str) -> list:
    return re.findall(r"[A-Za-z0-9]+", unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode())


def group_name(names: list) -> str:
    """The name one project's registrations share, as people write it: the words all of them start with, without a trailing
    tower or phase label. ["ROHAN ABHILASHA BUILDING A", "Rohan Abhilasha Building C"] -> "Rohan Abhilasha";
    ["Hinjewadi Phase 3 - Tower 15", "Hinjewadi Phase 3-Tower 1"] -> "Hinjewadi Phase 3". When they share no first word
    ("PALM NEST PHASE I", "PALMNEST PHASE III") it is the first name without its tower label. The spelling comes from a name
    in mixed case when there is one (MahaRERA often files in capitals)."""
    names = [n for n in names if n]
    lists = [words(n) for n in names]
    if not lists:
        return ""
    k = 0
    while all(len(w) > k and w[k] == lists[0][k] for w in lists):
        k += 1
    while k and lists[0][k - 1] in LABEL_WORDS:
        k -= 1
    if not k:   # spelt apart: the first name's own base ("palm nest"), in its own spelling
        base = base_name(names[0]).split()
        return " ".join(_cased(_tokens(names[0])[:len(base)])) if base else ""
    source = next((n for n in names if not n.isupper() and words(n)[:k] == lists[0][:k]), names[0])
    return " ".join(_cased(_tokens(source)[:k]))


# a run of home sizes: "2, 3 and 4 BHK", "2/3 BHK", "3-BHK", "2 and 3 bedroom"; every number in the run is a size on offer
_SIZE_RUN = re.compile(r"\d(?:\.5)?(?:\s*(?:,|/|&|\+|\band\b|\bor\b|\bto\b|-)\s*\d(?:\.5)?)*\s*-?\s*(?:bhk|bedrooms?\b)", re.I)


def home_sizes(text: str) -> frozenset:
    """The home sizes a sentence names, as "2", "2.5", "3": empty when it names none. Numbers in words ("two") are not read."""
    return frozenset(n for run in _SIZE_RUN.findall(text or "") for n in re.findall(r"\d(?:\.5)?", run))


# picture words a builder's site leaves in alt text that describe nothing: a slider, a scanner graphic, a file's name
_ALT_JUNK = re.compile(r"(?i)^(image|img|photo|picture|pic|banner|slide|slider|desktop|mobile|thumb|thumbnail|gallery|logo|icon|scanner|"
                       r"qr|placeholder|default|untitled|hero|bg|background)[\s_-]*\d*$")
_ALT_FILE = re.compile(r"(?i)\.(jpe?g|png|webp|gif|svg|avif)$|^(img|dsc|pxl|wa)[_-]?\d")


def readable_alt(alt: Optional[str]) -> str:
    """The alt text a builder's site gave a picture if it says something to a person, else "" (the page then names the project).
    Live pages showed "DCYc3jWm", "slide_6.jpg", "DesktopSlider2" and "scanner" as pictures' descriptions (2026-12-12): a code,
    a file name and the site's own widget names. A word in capitals and lower case without a space (a project's name, "Kanchanpuram")
    is kept; a token that mixes cases or digits inside it, or a picture word with a number, is not."""
    a = re.sub(r"(?i),? from the builder's website$", "", " ".join((alt or "").split()))   # our own old caption; the credit names the site
    if len(a) < 4 or _ALT_FILE.search(a) or _ALT_JUNK.match(a):
        return ""
    if " " not in a and not re.fullmatch(r"[A-Z]?[a-z]+", a) and not re.fullmatch(r"[A-Z]+", a):
        return ""   # one token like "DCYc3jWm", "DesktopSlider2", "site_img-04": no person wrote it
    for word in re.split(r"[\s_-]+", a):
        if _ALT_JUNK.match(word) is None:
            return a
    return ""   # only picture words ("Banner Slider")
