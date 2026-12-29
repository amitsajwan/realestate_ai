"""Whether a buyer seems to live outside India, for the "Abroad" tag on their lead (owner, 2026-12-29: "how to know if visitor was
nri"). It says where and why, and which time zones to think of before calling; it never changes how hot a lead is.

Two signs, the surer first:
  their number   a country code other than +91
  their reading  at least half of what they read on the site was read abroad, and it was READ_S seconds or more, or on two days.
                 A country on its own says nothing: of 1,445 visitors from abroad that day about 50 had read anything, the rest being
                 machines. Robots, our own browsers, and networks that hide where a person is (HIDING) are left out.
An NRI with an Indian number who is in India now shows neither: only asking them tells. Pure, but for `read_abroad`'s one read."""
import re
from collections import defaultdict
from typing import Dict, Iterable, List, Optional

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
