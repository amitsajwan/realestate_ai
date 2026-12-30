"""A buyer registers their interest in the project a 1:1 chat is about (tracking/eoi.py; owner, 30 Dec 2026).

The ask is read by rules (chat/interest.py), ahead of the AI writer, so it works the same with the writer on or off. It is kept
on the lead once the lead is stored (service._lead, dms._lead: `data["interest_in"]`), and only for a page that takes it: a
chat about no project, or about one that takes none, is answered as usual."""
from typing import Optional

from . import adapters, project_asks

OFFER = {   # under the project card (sales.open_card)
    "en": "To register your interest (free, not a booking), reply INTEREST.",
    "hi": "इंटरेस्ट दर्ज करने के लिए (मुफ़्त, बुकिंग नहीं) INTEREST लिखें।",
    "hinglish": "Interest register karne ke liye (free, booking nahi) INTEREST likhein.",
    "mr": "इंटरेस्ट नोंदवण्यासाठी (मोफत, बुकिंग नाही) INTEREST लिहा.",
    "mr_latn": "Interest nondvnyasathi (free, booking nahi) INTEREST liha.",
}


async def turn(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """The reply when this message registers interest; None when it is something else."""
    if not adapters.asks_interest(text):
        return None
    slug = project_asks.slug_of(conv)
    brief = await adapters.project_page_brief(svc.db, slug) if slug else None
    if not brief or not brief.get("takes_interest"):
        return None
    data = conv["data"]
    data["interest_in"], data["interest_name"] = brief["slug"], brief["name"]
    if svc.channel == "whatsapp":   # a follow-up on the lead: the consultant we promise
        conv.setdefault("tasks", []).append({"kind": "handoff", "text": f"Expressed interest in {brief['name']}"[:200]})
    return adapters.interest_noted(brief["name"], lang)
