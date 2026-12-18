"""Google News RSS search feeds for each tracker, every zone of Pune and city-wide buyer news. Nothing is resolved over the network:
the item url is the news.google.com article link as given in the feed."""
import logging
from datetime import datetime, timezone
from typing import Iterable, List, Optional
from urllib.parse import quote_plus

from app.core import pune_places
from app.modules.newsroom import policy, tracker_topics
from app.modules.newsroom.sources._util import canonical_url, item_id, now_utc, parse_rfc822, strip_html
from app.modules.newsroom.sources.rss import ET, _text
from app.modules.newsroom.types import Fetcher, RawItem

BASE = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
# what buyers follow city-wide: the money they pay, the rulings that protect them, and published market figures
BUYER_QUERIES = ["Pune property prices", "Pune housing sales", "Pune real estate report", "MahaRERA Pune order",
                 "MahaRERA refund Pune", "Pune ready reckoner rate", "Maharashtra stamp duty", "home loan rates",
                 "Pune redevelopment society"]

# Every zone of Pune (docs/plan/newsroom-pune-wide.md, step 3). Until 2026-12-18 a round searched east Pune by name (Kharadi, Wagholi,
# EON IT Park, Nagar Road, Kharadi traffic, ...) and found the rest of Pune only through trackers and city-wide searches, so the
# newsroom wrote about the east. Now each zone's busiest places are searched every round and every other place by turns.
ZONE_HUBS = ["kharadi", "wagholi", "hadapsar", "kondhwa",         # East Pune
             "hinjawadi", "wakad", "baner",                       # West Pune
             "pimpri", "moshi",                                   # Pimpri-Chinchwad
             "talegaon", "chakan",                                # North Pune and Chakan
             "sinhagad_road", "kothrud",                          # South Pune
             "shivajinagar",                                      # Central Pune
             "baramati"]                                          # Pune district
# A round no longer than it was (83 searches on 2026-12-18): Google slows a long round and the last searches come back empty
# (Purandar's, 71st to 73rd of 83, brought no report from 2026-11-18 to 12-04). The places by turns fill what the trackers, the hubs
# and the buyer searches leave; with today's 46 tracker searches that is 13 a round, so each place is searched about every 18 hours.
MAX_ROUND = 83
ROUND_SECONDS = 3 * 3600   # the newsroom's round (NEWSROOM_INTERVAL_SECONDS); the turn moves on once a round
# the words news uses for a place where they differ from its name; "" for a name too common to search alone
_TERMS = {
    "hinjawadi": "Hinjewadi", "pimpri": "Pimpri Chinchwad", "paud": "Mulshi", "kirkatwadi": "Khadakwasla", "shivane": "NDA Road",
    "lonavala": "Lonavala", "rajgurunagar": "Rajgurunagar", "nibm": "NIBM Road", "peth_areas": "Swargate",
    "camp": "", "deccan": "", "sus": "", "airport_road": "",
}

log = logging.getLogger(__name__)


def search_term(place: "pune_places.Place") -> str:
    """The Google News search for a place: its name as news writes it, with Pune ('"Hinjewadi" Pune'), so a Shirur in Beed or
    an Aundh in Satara does not fill the round; "" for a place whose name is too common to search alone (Camp, Deccan, Sus)."""
    name = _TERMS.get(place.key, place.name)
    return f'"{name}" Pune' if name else ""


def _rotation() -> List["pune_places.Place"]:
    """The places that are not hubs, one zone after another (an east place, a central one, a south one, ...), so each round's
    turn spans the zones rather than walking through the east first."""
    by_zone: dict = {}
    for p in pune_places.PLACES:
        if p.key not in ZONE_HUBS and search_term(p):
            by_zone.setdefault(p.zone, []).append(p)
    lists, out = list(by_zone.values()), []
    for i in range(max(len(x) for x in lists)):
        out.extend(x[i] for x in lists if i < len(x))
    return out


def build_queries(now: Optional[datetime] = None) -> List[str]:
    """Every tracker's own searches first (tracker_topics.queries), then each zone's hubs, the city-wide buyer searches and this
    round's turn of the other places, de-duplicated, order kept, at most MAX_ROUND. Trackers lead because searches late in a long
    round come back empty when Google slows us down."""
    now = now or datetime.now(timezone.utc)
    terms: List[str] = list(tracker_topics.queries())
    terms.extend(search_term(pune_places.BY_KEY[k]) for k in ZONE_HUBS)
    terms.extend(BUYER_QUERIES)
    out = _unique(terms)
    turn, room = _rotation(), max(0, MAX_ROUND - len(out))
    if turn and room:
        start = (int(now.timestamp()) // ROUND_SECONDS * room) % len(turn)
        out = _unique(out + [search_term(p) for p in (turn + turn)[start: start + min(room, len(turn))]])
    return out


def _unique(terms: List[str]) -> List[str]:
    seen, out = set(), []
    for t in terms:
        key = t.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(t.strip())
    return out


def feed_url(query: str) -> str:
    """A plain phrase is searched whole ("Pune ring road"); a query that quotes its own words is sent as written ('"Baner" Pune')."""
    q = query if '"' in query else f'"{query}"' if " " in query else query
    return BASE.format(q=quote_plus(f"{q} when:{policy.MAX_AGE_DAYS}d"))


def parse_google_feed(xml_text: str, fetched_at=None) -> List[RawItem]:
    fetched_at = fetched_at or now_utc()
    try:
        root = ET.fromstring((xml_text or "").lstrip("﻿").strip())
    except (ET.ParseError, ValueError):
        return []
    out: List[RawItem] = []
    for entry in root.iter("item"):
        try:
            link = _text(entry.find("link"))
            raw_title = strip_html(_text(entry.find("title")))
            src_el = entry.find("source")
            publisher = _text(src_el)
            if not raw_title or not link.startswith(("http://", "https://")):
                continue
            # Google appends " - Publisher" to every headline
            title = raw_title
            if publisher and title.endswith(" - " + publisher):
                title = title[: -len(publisher) - 3].rstrip()
            desc = strip_html(_text(entry.find("description")))
            if publisher and desc.endswith(publisher):
                desc = desc[: -len(publisher)].rstrip()
            text = desc if desc and desc != title and desc != raw_title else title
            out.append(RawItem(
                id=item_id(link), source=publisher or "Google News",
                url=canonical_url(link), title=title, text=text,
                published_at=parse_rfc822(_text(entry.find("pubDate"))), fetched_at=fetched_at))
        except Exception:
            continue
    return out


class GoogleNewsSource:
    name = "google_news"

    def __init__(self, queries: Iterable[str] = None):
        self.queries = list(queries) if queries is not None else build_queries()

    async def fetch(self, get: Fetcher) -> List[RawItem]:
        seen, out, failed = set(), [], []
        for q in self.queries:
            try:
                body = await get(feed_url(q))
            except Exception:
                failed.append(q)
                continue
            for it in parse_google_feed(body or ""):
                if it.id not in seen:
                    seen.add(it.id)
                    out.append(it)
        if failed:   # said, not swallowed: a search that keeps failing starves the tracker that relies on it
            log.warning("google_news: %d of %d searches failed this round (first: %s)", len(failed), len(self.queries), failed[0])
        return out
