"""Lead score v1: rule based, explainable. Points per event type, decayed by recency at read time."""
from datetime import datetime, timedelta

from . import prospect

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


def score(base: int, last_activity: datetime, now: datetime, timeline: str = None) -> int:
    return min(TOP, round((base + TIMELINE_POINTS.get(timeline or "", 0)) * recency_factor(last_activity, now)))


def of(lead: dict, now: datetime) -> int:
    """A stored lead's score now."""
    return score(lead.get("score_base", 0), lead["last_activity_at"], now, (lead.get("requirement") or {}).get("timeline"))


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
