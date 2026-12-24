"""How a site visit went: the person's answer, asked once after the visit in Studio (two taps, never a form), and the buyer's own
answer to "how was it?" on WhatsApp (whatsapp/appointments.visit_feedback). Before 24 Dec 2026 the first was never asked and the second
was kept only in the chat, so nobody could tell why visits do not turn into bookings (reach.visits counts them).

`contacts.visit_results` keeps one row per visit: {result, stopping, at, by}. The lead shows the latest.
"""
from collections import Counter
from datetime import datetime
from typing import List, Optional

RESULT_WORDS = {"liked": "liked it", "thinking": "is thinking about it", "not_for_me": "not for them", "missed": "did not come"}
STOPPING_WORDS = {"price": "the price", "location": "the location", "size": "the size or layout", "possession": "the possession date",
                  "loan": "the home loan", "family": "the family has to agree", "comparing": "comparing other projects", "other": "something else"}


def note(result: str, stopping: Optional[str]) -> str:
    return f"Site visit: {RESULT_WORDS[result]}" + (f". What is stopping them: {STOPPING_WORDS[stopping]}" if stopping else "")


def latest(lead: dict) -> Optional[dict]:
    row = (lead.get("visit_results") or [None])[-1]
    return row and {k: row.get(k) for k in ("result", "stopping", "at")}


def buyer_said(convs: List[dict]) -> Optional[str]:
    """What the buyer answered our "how was it?" with on WhatsApp: liked, not_for_me, missed, or their own words."""
    return next((d["visit_feedback"] for c in convs if (d := c["doc"].get("data") or {}).get("visit_feedback")), None)


def visit_at(lead: dict) -> Optional[datetime]:
    """When the visit is: the time a person booked it for in Studio, else the one the buyer booked in the chat."""
    return lead.get("visit_at") or (lead.get("visit_request") or {}).get("start")


def main_reason(leads: List[dict]) -> Optional[str]:
    """What stops the most of these buyers after their visit."""
    found = Counter(r["stopping"] for lead in leads if (r := latest(lead)) and r.get("stopping"))
    return found.most_common(1)[0][0] if found else None
