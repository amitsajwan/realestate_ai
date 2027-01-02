"""Whether a buyer seems to live outside India, for the "Abroad" tag on their lead (owner, 2026-12-29: "how to know if visitor was
nri") and the NRI tab on Leads (owner, 2027-01-01: "Add one filter for nri"). It says where and why, and which time zones to think
of before calling; it never changes how hot a lead is.

Three signs, the surest first:
  their number   a country code other than +91, on the main number or another kept on the lead
  what was said  the buyer wrote that they are an NRI or live abroad, or a person's note on the lead says so
  their reading  at least half of what they read on the site was read abroad, and it was READ_S seconds or more, or on two days.
                 A country on its own says nothing: of 1,445 visitors from abroad that day about 50 had read anything, the rest being
                 machines. Robots, our own browsers, and networks that hide where a person is (HIDING) are left out.
The first two are `sure` (the NRI tab lists those); reading is a guess and keeps its "Maybe abroad" tag only.
An NRI with an Indian number who is in India now and never said so shows none: only asking them tells. Pure, but for
`events_by_lead`'s one read."""
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional

from . import botoff
from . import contact as contactmod

READ_S = 120
MAX_EVENTS = 20000
HIDING = re.compile(r"cloudflare|zscaler|fastly|akamai|google|amazon|microsoft|vpn|hosting|datacamp|m247", re.I)
_US = [("New York", "America/New_York"), ("California", "America/Los_Angeles")]
# country -> (name, dialling code, [(place, time zone)]): where most of Pune's buyers abroad live. Another country shows its code only
PLACES = {
    "AE": ("UAE", "971", [("Dubai", "Asia/Dubai")]), "SA": ("Saudi Arabia", "966", [("Riyadh", "Asia/Riyadh")]),
    "QA": ("Qatar", "974", [("Doha", "Asia/Qatar")]), "KW": ("Kuwait", "965", [("Kuwait", "Asia/Kuwait")]),
    "OM": ("Oman", "968", [("Muscat", "Asia/Muscat")]), "BH": ("Bahrain", "973", [("Bahrain", "Asia/Bahrain")]),
    "US": ("USA", "1", _US), "CA": ("Canada", "1", [("Toronto", "America/Toronto"), ("Vancouver", "America/Vancouver")]),
    "GB": ("UK", "44", [("London", "Europe/London")]), "IE": ("Ireland", "353", [("Dublin", "Europe/Dublin")]),
    "DE": ("Germany", "49", [("Berlin", "Europe/Berlin")]), "NL": ("Netherlands", "31", [("Amsterdam", "Europe/Amsterdam")]),
    "FR": ("France", "33", [("Paris", "Europe/Paris")]), "CH": ("Switzerland", "41", [("Zurich", "Europe/Zurich")]),
    "SE": ("Sweden", "46", [("Stockholm", "Europe/Stockholm")]), "SG": ("Singapore", "65", [("Singapore", "Asia/Singapore")]),
    "MY": ("Malaysia", "60", [("Kuala Lumpur", "Asia/Kuala_Lumpur")]), "HK": ("Hong Kong", "852", [("Hong Kong", "Asia/Hong_Kong")]),
    "JP": ("Japan", "81", [("Tokyo", "Asia/Tokyo")]), "AU": ("Australia", "61", [("Sydney", "Australia/Sydney"), ("Perth", "Australia/Perth")]),
    "NZ": ("New Zealand", "64", [("Auckland", "Pacific/Auckland")]), "ZA": ("South Africa", "27", [("Johannesburg", "Africa/Johannesburg")]),
}


def _tag(name: str, zones: list, why: str, sure: bool) -> dict:
    return {"country": name, "zones": [{"place": p, "tz": z} for p, z in zones], "why": why, "sure": sure}


def by_number(phone: Optional[str]) -> Optional[dict]:
    d = str(phone or "")
    if not d.startswith("+") or d.startswith("+91"):
        return None
    if d.startswith("+1"):
        return _tag("USA or Canada", _US, "+1 number", True)
    code, hit = max(((c, (n, z)) for n, c, z in PLACES.values() if d.startswith("+" + c)), key=lambda x: len(x[0]), default=(None, None))
    return _tag(hit[0], hit[1], f"+{code} number", True) if hit else _tag("Abroad", [], "Number from outside India", True)


# a place abroad as people write it -> its country in PLACES; None: abroad, country not said. "US" only in capitals: "interested
# in us" is not a country
_NAMED = {"dubai": "AE", "abu dhabi": "AE", "sharjah": "AE", "uae": "AE", "saudi": "SA", "riyadh": "SA", "qatar": "QA", "doha": "QA",
          "kuwait": "KW", "oman": "OM", "muscat": "OM", "bahrain": "BH", "usa": "US", "united states": "US", "america": "US", "us": "US",
          "uk": "GB", "london": "GB", "england": "GB", "canada": "CA", "ireland": "IE", "germany": "DE", "netherlands": "NL",
          "france": "FR", "switzerland": "CH", "sweden": "SE", "singapore": "SG", "malaysia": "MY", "hong kong": "HK", "japan": "JP",
          "australia": "AU", "new zealand": "NZ", "south africa": "ZA", "gulf": None, "europe": None}
_PLACE = r"(?:the\s+)?(?P<place>(?-i:US)|" + "|".join(k for k in _NAMED if k != "us") + r")\b"
_LIVES = r"living|staying|settled|based|residing|working|currently"
# the buyer about themselves, and a team note about them ("lives in Dubai")
_BUYER = re.compile(rf"\bNRI\b|\b(?:i\s*am|i'm|we\s+are|we're|i\s+live|we\s+live|i\s+stay|we\s+stay|i\s+work|we\s+work|{_LIVES})"
                    rf"(?:\s+(?:currently|now))?\s+(?:(?:in|at)\s+{_PLACE}|abroad\b|(?:out|outside)(?:\s+of)?\s+india\b)", re.I)
_NOTE = re.compile(rf"\bNRI\b|\babroad\b|\b(?:out|outside)(?:\s+of)?\s+india\b|\b(?:lives|stays|works|is|{_LIVES})\s+(?:in|at)\s+{_PLACE}", re.I)
_NOT = re.compile(r"\b(?:not|non|no longer)[\s-]*(?:an?\s+)?$", re.I)


def _said(text: Optional[str], pattern: re.Pattern, why: str) -> Optional[dict]:
    for m in pattern.finditer(text or ""):
        if _NOT.search(text[:m.start()]):
            continue
        place = m.groupdict().get("place")
        name, _, zones = PLACES.get(_NAMED.get((place or "").lower()) or "", ("Abroad", "", []))
        return _tag(name, zones, why, True)
    return None


def by_words(lead: dict, convs: Iterable[dict] = ()) -> Optional[dict]:
    """A person's note on the lead, else the buyer's own words (their enquiry and chat messages). Our messages and the bot's
    never count."""
    for n in lead.get("notes") or []:
        if botoff.person_note(n) and (tag := _said(n.get("text"), _NOTE, "A team note says so")):
            return tag
    words = [lead.get("message"), lead.get("last_message")]
    words += [m.get("text") for c in convs for m in c["doc"].get("messages") or [] if m.get("role") in contactmod.THEM]
    for text in words:
        if tag := _said(text, _BUYER, "They wrote that they are abroad"):
            return tag
    return None


def told(lead: dict, convs: Iterable[dict] = ()) -> Optional[dict]:
    """The sure signs: a number from outside India, else what the buyer or the team said."""
    for number in [lead.get("phone"), *(lead.get("other_phones") or [])]:
        if tag := by_number(number):
            return tag
    return by_words(lead, convs)


def by_reading(events: Iterable[dict]) -> Optional[dict]:
    read, days = defaultdict(int), defaultdict(set)
    for e in events:
        if e.get("robot") or e.get("staff") or not e.get("area") or HIDING.search(e.get("network") or ""):
            continue
        m = re.search(r", ([A-Z]{2})$", e["area"])
        cc = m.group(1) if m else "IN"
        read[cc] += int(e.get("read_s") or 0)
        days[cc].add(e["ts"].date())
    away = [c for c in days if c != "IN"]
    if not away:
        return None
    cc = max(away, key=lambda c: (read[c], len(days[c])))
    if (read[cc] < READ_S and len(days[cc]) < 2) or read[cc] < read["IN"] or len(days[cc]) < len(days["IN"]):
        return None
    name, _, zones = PLACES.get(cc, (cc, "", []))
    how = f"Read {read[cc] // 60} min on the site from there" if read[cc] >= READ_S else f"On the site from there on {len(days[cc])} days"
    return _tag(name, zones, how, False)


def of(phone: Optional[str], events: Iterable[dict] = ()) -> Optional[dict]:
    """{country, zones: [{place, tz}], why, sure}, or None for a buyer who looks to be in India."""
    return by_number(phone) or by_reading(events)


async def events_by_lead(db, ids: List[str]) -> Dict[str, List[dict]]:
    """The leads' visits by a person, with where each came from, in one read (newest first, as seen.last_views)."""
    out: Dict[str, List[dict]] = defaultdict(list)
    if ids:
        flt = {"contact_id": {"$in": list(ids)}, "robot": {"$ne": True}, "staff": {"$ne": True}}
        rows = await db.get_collection("events").find(flt, {"contact_id": 1, "area": 1, "network": 1, "read_s": 1, "ts": 1}) \
            .sort("ts", -1).limit(MAX_EVENTS).to_list(MAX_EVENTS)
        for e in rows:
            out[e["contact_id"]].append(e)
    return out
