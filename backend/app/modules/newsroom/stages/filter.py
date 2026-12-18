"""Stage 1, Understand: decide in code (no LLM) whether a raw item is worth working on."""
import re
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from typing import Dict, List, Optional

from app.core import pune_places
from app.core.areas import AREAS

from ..policy import (AREA_KEYWORDS, AREA_PINCODES, BANNED, CITYWIDE_HINT, CITYWIDE_PILLARS, CORRIDOR_KEYWORDS, MAX_AGE_DAYS,
                      NATIONAL_MONEY, PILLAR_KEYWORDS, PILLAR_PRIORITY, PUNE_HINT)
from .. import places
from ..tracker_topics import topic_of
from ..types import RawItem, Relevance
from . import topics


def _phrase(p: str, plural: bool = False) -> "re.Pattern[str]":
    body = r"\s+".join(re.escape(w) for w in p.lower().split())
    return re.compile(r"(?<![a-z0-9])" + body + (r"(?:e?s)?" if plural else "") + r"(?![a-z0-9])")  # launch(es), bus(es)


_AREA_RE: Dict[str, List["re.Pattern[str]"]] = {a: [_phrase(k) for k in ks] for a, ks in AREA_KEYWORDS.items()}
_AREA_NAME_RE: Dict[str, List["re.Pattern[str]"]] = {
    a: [_phrase(k) for k in ks if k not in topics.LANDMARKS] for a, ks in AREA_KEYWORDS.items()}
# every area we cover, by the names people write (app.core.areas); the project register reads these
_CORE_NAME_RE: Dict[str, List["re.Pattern[str]"]] = {a.key: [_phrase(al) for al in a.aliases] for a in AREAS}
_OTHER_RE = [_phrase(k) for k in topics.OTHER_LOCALITIES]
_CORRIDOR_RE = [_phrase(k) for k in CORRIDOR_KEYWORDS]
_HINT_RE = [_phrase(k) for k in PUNE_HINT]
_CITY_RE = [_phrase(k) for k in CITYWIDE_HINT]
_MONEY_RE = [_phrase(k) for k in NATIONAL_MONEY]
# every place in Pune district a buyer names (app.core.pune_places), whole names only: the site covers all of Pune since 2026-10-04,
# and from 2026-11-12 to 2026-11-19 177 of 231 items were dropped as "no target area" while the newsroom still read only east Pune
_PLACE_RE = [_phrase(n) for p in pune_places.PLACES for n in (p.name.lower(),) + p.aliases if len(n) >= 5]
_PILLAR_RE: Dict[str, List["re.Pattern[str]"]] = {
    p: [_phrase(k, True) for k in list(ks) + topics.EXTRA_PILLAR_KEYWORDS.get(p, [])] for p, ks in PILLAR_KEYWORDS.items()}
_PIN = re.compile(r"(?<!\d)(\d{6})(?!\d)")
# national money news must be India's: home-loan rate stories from Australian, New Zealand and US banks reached the queue (2026-10-17)
_INDIA = re.compile(r"\b(india|indian|rbi|reserve bank of india|sbi|pnb|hdfc|icici|bank of baroda|canara|axis bank|kotak|lic housing|"
                    r"rupees?|rs\.?|inr|lakh|crore|maharashtra|mumbai|delhi|bengaluru)\b|₹", re.I)
_EDU_RE = [_phrase(k, True) for k in topics.EDUCATION_KEYWORDS]

_HOROSCOPE = re.compile(r"\b(horoscope|zodiac|rashifal|astrology|lucky number)\b", re.I)
_CRIME = re.compile(
    r"\b(murder(ed)?|stabb?(ed|ing)|arrest(ed)?|theft|robbery|robbed|kidnap\w*|rape[ds]?|assault(ed)?|"
    r"molest\w*|killed|suicide|fir registered|accused|held for|cheating case|extortion|drunk driving|"
    r"fraud(ster)?s?|nabbed?|apprehend\w*|duped|swindl\w*|cheated|busted|smuggl\w*|detained|cisf)\b", re.I)
_CLASSIFIED = re.compile(
    r"^\s*(for (sale|rent)|wanted|required|urgent sale|resale)\b|\b(owner|direct from owner)\b.*\b(call|whatsapp)\b|"
    r"(\+?91[\s-]?)?\b[6-9]\d{9}\b|\bcall\s*(now|us|@)|\bwhatsapp\s*(now|us|@)", re.I)
_PROMO = re.compile(
    r"\b(bookings?\s+(are\s+)?(now\s+)?open|pre[- ]?launch|book\s+now|site visit)\b", re.I)
_STOP = {"the", "a", "an", "of", "in", "on", "to", "for", "and", "at", "by", "is", "as", "with", "from", "says", "after", "new"}


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _hits(patterns, text: str) -> int:
    return sum(1 for p in patterns if p.search(text))


def _pin_areas(text: str) -> List[str]:
    return [AREA_PINCODES[p] for p in _PIN.findall(text) if p in AREA_PINCODES]


def named_areas(text: str) -> List[str]:
    """Keys of the areas (app.core.areas) named in `text`, in AREAS order, as whole words: "Wagholikar Heritage" is not
    Wagholi. "Upper Kharadi" names Kharadi too; callers that care pick the finer one."""
    low = (text or "").lower()
    return [a for a, pats in _CORE_NAME_RE.items() if any(p.search(low) for p in pats)]


def other_locality_named(text: str) -> bool:
    """True when `text` names a Pune locality we do not cover (topics.OTHER_LOCALITIES)."""
    low = (text or "").lower()
    return any(p.search(low) for p in _OTHER_RE)


def pune_named(text: str) -> bool:
    """True when `text` names Pune, Pimpri-Chinchwad, PMC/PMRDA or one of Pune's places as whole words (the topic finder keeps
    only these: a Bengaluru flyover is not a Pune subject)."""
    low = (text or "").lower()
    return _hits(_HINT_RE, low) > 0 or _hits(_PLACE_RE, low) > 0 or bool(named_areas(low))


def _news_named(text: str) -> List[str]:
    """Areas in the news scope (policy.AREA_KEYWORDS, landmarks do not count) named in `text`."""
    low = (text or "").lower()
    return [a for a, pats in _AREA_NAME_RE.items() if any(p.search(low) for p in pats)]


def _no(reason: str) -> Relevance:
    return Relevance(keep=False, reason=reason)


def _best(scores: Dict[str, int]) -> str:
    """The pillar with the most evidence; a tie goes to the one that matters more to a buyer (policy.PILLAR_PRIORITY)."""
    rank = {p: i for i, p in enumerate(PILLAR_PRIORITY)}
    return min(scores, key=lambda p: (-scores[p], rank.get(p, len(rank))))


def _lead_pillar(head: str) -> Optional[str]:
    """The pillar the headline and first sentence are about, or None."""
    scores = {p: _hits(pats, head) for p, pats in _PILLAR_RE.items()}
    scores = {p: s for p, s in scores.items() if s}
    return _best(scores) if scores else None


def assess(item: RawItem, now: datetime) -> Relevance:
    when = item.published_at or item.fetched_at
    if _aware(now) - _aware(when) > timedelta(days=MAX_AGE_DAYS):
        return _no(f"stale: older than {MAX_AGE_DAYS} days")
    if (item.source or "").strip().lower() == "maharera":
        # a MahaRERA record goes into the project register when it is collected (pipeline._collect), never out as news: one
        # project "listed or updated" is not a story a buyer needs (owner, 2026-10-17)
        return _no("project register record, not news")
    title, body = item.title or "", item.text or ""
    full = f"{title}\n{body}".lower()

    first = re.split(r"(?<=[.!?])\s+|\n+", body.strip(), maxsplit=1)[0].lower() if body.strip() else ""
    head = f"{title}\n{first}".lower()

    # the area must be the subject (title or first sentence), not a passing mention further down
    areas = [a for a, pats in _AREA_RE.items() if any(p.search(head) for p in pats)]
    if areas and _hits(_OTHER_RE, head):  # a landmark alone does not make another locality's story ours
        areas = [a for a in areas if any(p.search(head) for p in _AREA_NAME_RE[a])]
    # pincodes are exact, so they count anywhere; a new-project item (MahaRERA gives "Haveli" in its headline) may name the
    # area only further down, so for those the whole text counts too, by name (a landmark alone is not enough), unless the
    # headline names another locality: "launches project in Hinjewadi ... 20 minutes from Kharadi" is Hinjewadi's story
    supply = (item.source.lower() == "maharera" or _hits(_PILLAR_RE["new_supply"], full) > 0) and not _hits(_OTHER_RE, head)
    body_areas = _pin_areas(full) + (_news_named(full) if supply else [])
    by_body = [a for a in dict.fromkeys(body_areas) if a not in areas]
    areas += by_body
    corridor = any(p.search(full) for p in _CORRIDOR_RE) and any(p.search(full) for p in _HINT_RE)
    # a headline about one of our trackers (Purandar airport, Metro Line 3, Ring Road, HCMTR, home-loan rates, ...) is ours
    # wherever it happens: those are the city-wide stories we follow on /news/track. Google News items are often a headline
    # alone, so "Purandar Airport land acquisition: final 40 hectares" never carried the Pune hint a corridor needs, and from
    # 2026-10-21 to 2026-11-15 every one of 1,149 collected items was dropped (952 for "no target area or corridor"). The rest
    # of the gates below still apply: crime, one-day notices, denied topics, the score, then the model's importance check.
    tracked = topic_of(title) if not areas and not corridor else None
    if tracked:
        areas = [a for a in tracked[1] if a in AREA_KEYWORDS]
    citywide = False
    # a story whose headline or first sentence names Pune or one of its places is a Pune buyer's story, whatever its pillar
    pune_head = not areas and not corridor and not tracked and (_hits(_HINT_RE, head) > 0 or _hits(_PLACE_RE, head) > 0)
    if pune_head:
        citywide = _lead_pillar(head) is not None or _hits(_PILLAR_RE["infrastructure"], full) > 0
    if not areas and not corridor and not tracked and not citywide:
        # rules, money and market news applies to every buyer in Pune: it needs no area, only a Pune or Maharashtra mention (or, for
        # national money news like the repo rate, the topic itself), and the headline must be about it, not mention it in passing
        lead = _lead_pillar(head)
        citywide = lead in CITYWIDE_PILLARS and (any(p.search(full) for p in _CITY_RE)
                                                 or (any(p.search(head) for p in _MONEY_RE) and bool(_INDIA.search(full))))
        if not citywide:
            mentioned = any(p.search(full) for pats in _AREA_RE.values() for p in pats)
            return _no("off-topic: area only mentioned in passing" if mentioned else "off-topic: no target area or corridor")

    if _HOROSCOPE.search(full):
        return _no("non-news: horoscope")
    if _CLASSIFIED.search(title) or _CLASSIFIED.search(body[:400]):
        return _no("non-news: classified ad or contact details")
    crime_words = {m.group(0).lower() for m in _CRIME.finditer(full)}
    if _CRIME.search(title) or len(crime_words) >= 2:
        return _no("non-news: crime or accident that only mentions the area")
    banned = {m.group(0).lower() for m in BANNED.finditer(full)}
    if banned and (_PROMO.search(full) or len(banned) >= 2):
        return _no("non-news: promotional hype")

    label = topics.denied_topic(title, first)
    if label:
        return _no(f"non-buyer topic: {label}")
    if topics.short_lived(title, first):
        return _no("stale by nature: short-lived event or one-day traffic notice")

    scores = {}
    for pillar, pats in _PILLAR_RE.items():
        s = 2 * _hits(pats, title.lower()) + _hits(pats, body.lower())
        if s:
            scores[pillar] = s
    if not scores:
        return _no("no buyer relevance: no pillar keyword evidence")
    pillar = _best(scores)
    if citywide and not pune_head and pillar not in CITYWIDE_PILLARS:
        pillar = _lead_pillar(head)  # let in for its rules or market news: that is what it is about
    if by_body and supply and "new_supply" in scores and len(by_body) == len(areas):
        pillar = "new_supply"  # the area was found only because it is a new-project item
    # buyer-relevance score: pillar evidence, plus the area being in the headline
    # a tracker's headline is about its topic by its own rules, as an area named in the headline is about the area
    in_title = (bool(tracked) or _hits(_PLACE_RE, title.lower()) > 0
                or any(p.search(title.lower()) for pats in _AREA_RE.values() for p in pats)
                or any(p.search(title.lower()) for p in _CORRIDOR_RE))
    score = scores[pillar] + (2 if in_title else 1 if areas else 0)  # area in the first sentence counts for less than in the headline
    if score < topics.MIN_SCORE:
        return _no(f"no buyer relevance: score {score} below {topics.MIN_SCORE}")
    where = (f"tracker: {tracked[0]}" if tracked else ("areas: " + ", ".join(areas)) if areas
             else "corridor topic with Pune hint" if corridor else "Pune story" if pune_head else "city-wide buyer news")
    why = where + f"; score {score}"
    if not areas and not corridor:
        # the Pune place the story is about, wherever in Pune (places.py): a Talegaon or Chakan story was kept with no place
        # until 2026-12-18, and the site then put Kharadi beside it. Tagging only: the gates above decided the story is ours
        areas = places.named_in(title) or places.named_in(head)
    return Relevance(keep=True, pillar=pillar, areas=areas, reason=why)


def _norm_title(t: str) -> List[str]:
    # drop a trailing " - Publisher" / " | Publisher"
    t = re.split(r"\s+[-|–—]\s+(?=[^-|–—]*$)", t.strip(), maxsplit=1)[0]
    return [w for w in re.sub(r"[^a-z0-9 ]+", " ", t.lower()).split() if w not in _STOP]


def same_story(a_title: str, b_title: str) -> bool:
    a, b = _norm_title(a_title), _norm_title(b_title)
    if not a or not b:
        return False
    sa, sb = set(a), set(b)
    jaccard = len(sa & sb) / len(sa | sb)
    ratio = SequenceMatcher(None, " ".join(a), " ".join(b)).ratio()
    overlap = len(sa & sb) / min(len(sa), len(sb))
    return jaccard >= 0.6 or ratio >= 0.85 or (len(sa & sb) >= 5 and overlap >= 0.75)
