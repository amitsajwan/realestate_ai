"""Lead score v1: rule based, explainable. Points per event type, decayed at read time by how long ago the BUYER last did something.

Only the buyer's own acts keep a lead fresh (buyer_at below). `last_activity_at` moves with our notes, edits and calls too: on 29 Dec
2026 a "Not received call" note put a buyer quiet since October back at full points, and 55 of 152 open leads read hotter than they were."""
import re
from datetime import datetime, timedelta
from typing import List

from . import contact, prospect

POINTS = {
    "page_view": 0,
    "listing_view": 1,
    "share": 3,
    "call_click": 10,
    "whatsapp_click": 10,
    "inquiry": 25,
    "site_visit_booked": 30,
    "chat_open": 0,  # a chat is scored by what it leads to (an enquiry), not by opening it
    "satellite_open": 0,   # looking at the map is interest, not intent: counted in the visit, not the score
    "streetview_open": 0,
    "site_visit_tap": 0,   # the project page's "Site visit" jump to the form: the booking it leads to scores, not the tap
}
LISTING_VIEW_CAP = 5  # views of one listing stop adding after this many
REPEAT_VIEW_BONUS = 2  # extra for coming back to the same listing
# How soon they want to buy, added at read time (2026-10-23: a "buying now" lead scored 25 = warm, below a 3-6 month one that
# had sent the form twice)
TIMELINE_POINTS = {"now": 20, "1_3_months": 10, "3_6_months": 5, "exploring": 0}
HOT_AT = 35  # e.g. an enquiry plus a WhatsApp click or a couple of return visits
WARM_AT = 15
MISSED_CALLS = 2       # this many calls in a row nobody picked up, since the buyer last did anything...
MISSED_FACTOR = 0.5    # ...and the points halve, until they contact us or answer
SAME_CALL = timedelta(minutes=30)   # a missed call logged and also noted is one call
# agents who work from notes write the call there ("Not received call", "Talk done") and log nothing
_MISSED_NOTE = re.compile(r"\b(?:not? (?:received?|answer(?:ed|ing)?|response)|(?:not|n't|didnt|dont) (?:pick\w*|receiv\w*|answer\w*)|ringing|switched off|"
                          r"not (?:reachable|connected)|unreachable|busy|call forwarding|nrc)\b", re.I)
_SPOKE_NOTE = re.compile(r"^\W*(?:done: )?(?:talk(?:ed)? (?:done|with|to)|call done|spoke|spoken|talked)\b", re.I)
TOP = 100   # six enquiries in two days made one buyer 265 (2026-12-29): past this, more of the same says nothing more


def event_points(event_type: str, prior_views_of_listing: int = 0) -> int:
    if event_type == "listing_view":
        if prior_views_of_listing >= LISTING_VIEW_CAP:
            return 0
        return POINTS["listing_view"] + (REPEAT_VIEW_BONUS if prior_views_of_listing > 0 else 0)
    return POINTS.get(event_type, 0)


def recency_factor(last_activity: datetime, now: datetime) -> float:
    age = now - last_activity
    if age <= timedelta(days=3):
        return 1.0
    if age <= timedelta(days=14):
        return 0.7
    return 0.4


def _calls(lead: dict, answered: bool) -> List[datetime]:
    """When calls to them were picked up, or were not: logged, or written in a person's note."""
    want, words = ("answered", _SPOKE_NOTE) if answered else ("no_answer", _MISSED_NOTE)
    times = [k.get("ts") for k in lead.get("calls") or [] if k.get("outcome") == want]
    times += [n.get("ts") for n in lead.get("notes") or [] if words.search(n.get("text") or "") and contact.worked_note(n)]
    return sorted(t for t in times if isinstance(t, datetime))


def buyer_at(lead: dict) -> datetime:
    """When the buyer last did something: came in, wrote, visited, asked for a visit, or picked up our call. The stored `buyer_at` is
    set by what leaves no date of its own (a page visit, a repeat enquiry, a comment)."""
    own = [lead.get("created_at"), lead.get("buyer_at"), lead.get("checkin_answered_at"), (lead.get("visit_request") or {}).get("asked_at"),
           (lead.get("whatsapp") or {}).get("last_inbound_at"), (lead.get("dm") or {}).get("last_inbound_at"), *_calls(lead, answered=True)]
    return max((t for t in own if isinstance(t, datetime)), default=lead.get("last_activity_at"))


def missed_calls(lead: dict) -> int:
    """Calls in a row nobody picked up since the buyer last did something."""
    since, n, last = buyer_at(lead), 0, None
    for t in _calls(lead, answered=False):
        if (since is None or t > since) and (last is None or t - last > SAME_CALL):
            n, last = n + 1, t
    return n


def score(base: int, last_activity: datetime, now: datetime, timeline: str = None) -> int:
    return min(TOP, round((base + TIMELINE_POINTS.get(timeline or "", 0)) * recency_factor(last_activity, now)))


def of(lead: dict, now: datetime) -> int:
    """A stored lead's score now."""
    value = score(lead.get("score_base", 0), buyer_at(lead) or now, now, (lead.get("requirement") or {}).get("timeline"))
    return round(value * MISSED_FACTOR) if missed_calls(lead) >= MISSED_CALLS else value


def heat(lead: dict, now: datetime) -> str:
    """A stored lead's temperature as Studio shows it: its score's, but a small budget (prospect.is_light) is never hot."""
    temp = temperature(of(lead, now))
    return "warm" if temp == "hot" and prospect.is_light(lead) else temp


def temperature(value: int) -> str:
    if value >= HOT_AT:
        return "hot"
    if value >= WARM_AT:
        return "warm"
    return "cold"
