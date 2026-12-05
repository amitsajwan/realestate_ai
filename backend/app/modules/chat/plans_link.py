"""The website chat's answer to "send the floor plans" on a project page whose plans we keep: a link to them on this page, once a
chat (5 Dec 2026 review: buyers were promised the plans "on WhatsApp" while the page itself held them). WhatsApp sends the plans
themselves (whatsapp/materials.py); the website chat can only point at them. Nothing changes when the page has no plans: the
chat still asks for their number and the team sends them."""
import logging
import re
from datetime import datetime
from typing import Optional

from app.core import paths
from app.modules.areastats import materials

from . import engine

log = logging.getLogger(__name__)

LINE = {
    "en": "The floor plans of {name} are on this page: {url}",
    "hi": "{name} के फ्लोर प्लान इसी पेज पर हैं: {url}",
    "hinglish": "{name} ke floor plans isi page par hain: {url}",
    "mr": "{name} चे फ्लोअर प्लॅन याच पेजवर आहेत: {url}",
    "mr_latn": "{name} che floor plans yach page var aahet: {url}",
}
ASKS = ("plans", "sheet")   # chat/agent.py ask_for: the floor plans, or the price sheet and floor plans together
PLANS = re.compile(r"floor\s*plans?|layout|\bplans?\b|नक्शा|प्लान|प्लॅन", re.I)   # the same words chat/agent.py reads as a plans ask


async def plans_line(db, data: dict, text: str, now: datetime) -> Optional[str]:
    """The line to add to the reply, or None (not asked, not a project page, no plans kept, or said already in this chat)."""
    asked = data.get("ask_for") in ASKS or bool(PLANS.search(text or ""))
    if not asked or data.get("plans_linked") or (data.get("page") or {}).get("kind") != "project":
        return None
    slug = paths.project_slug(data.get("page_path") or "")
    if not slug:
        return None
    try:
        m = await materials.for_page(db, slug, now)
    except Exception:   # a help, never a reason to drop the reply
        log.exception("chat: plans not read for %s", slug)
        return None
    if not m or not m["plans"]:
        return None
    data["plans_linked"] = True
    return LINE.get(engine._lang(data), LINE["en"]).format(name=m["name"], url=f"{m['page']}#floor-plans")
