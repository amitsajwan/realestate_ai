"""What counts as a lead, the same in every report (5 Dec 2026 review: one week read 19 leads on the Health screen, 3 WhatsApp
leads in "by source" and 18 new on the lead board).

A contact is a lead when
  - it has a number or says what home it wants (a comment or hello with nothing more is a conversation: requirement.is_conversation_only),
  - it is not one of us trying the forms ("test" in the name; a lead a person passed to an agent was looked at, so it stays), and
  - its number is not ours or an agent's (Studio sign-ins, agent pages and office numbers, our WhatsApp line, the owner's mobile), and
  - it came in, not from an agent's import of the buyers they already had (tracking.importing: an import of 300 old clients is not
    300 new leads in any report).
Reports differ only in whose leads they count (every agent, one agent, the owner's board), never in what a lead is, and a lead's
channel is where it came from: `channel_of` reads the WhatsApp leads, which carry `source` "whatsapp" and no `channel`.
"""
import re
from datetime import datetime
from typing import Iterable, List, Optional, Set

from app.core import brand

from .contact import wa_digits
from .requirement import is_conversation_only

# our own numbers that may sit on no account (the owner's personal mobile, our WhatsApp line); agents' come from their pages
OUR_NUMBERS = ("+919767971656", "+919834256406")
TEST = re.compile(r"\btest", re.I)


def is_lead(c: dict, known: Iterable[str] = ()) -> bool:
    """The one definition (module doc). `known`: our and agents' numbers as 12-digit 91... strings (known_numbers)."""
    return (isinstance(c.get("created_at"), datetime) and not c.get("imported_at") and not is_conversation_only(c)
            and (bool(c.get("passed_by")) or not TEST.search(c.get("name") or "")) and wa_digits(c.get("phone")) not in set(known))


def channel_of(c: dict) -> str:
    """website form, website chat, WhatsApp, a comment or DM: where the lead reached us."""
    if c.get("channel"):
        return str(c["channel"])
    if c.get("source") == "whatsapp" or (c.get("whatsapp") or {}).get("wa_id") and not c.get("first_touch"):
        return "whatsapp"
    if any(str(a).startswith("chat-") for a in c.get("anon_ids") or []):
        return "chat"
    return "form"


async def known_numbers(db) -> Set[str]:
    """Every number that is ours or an agent's (owner, 2026-10-31: "remove leads which have any phone numbers we know")."""
    found: List[Optional[str]] = [u.get("phone") for u in await db.get_collection("users").find(
        {"phone": {"$nin": [None, ""]}}, {"phone": 1}).to_list(5000)]
    for p in await db.get_collection("agent_public_profiles").find({}, {"phone": 1, "branding_data": 1}).to_list(5000):
        b = p.get("branding_data") or {}
        found += [p.get("phone"), b.get("office_phone"), b.get("whatsapp"), b.get("whatsapp_number"), b.get("phone")]
    found += [brand.posts_whatsapp_number(), *OUR_NUMBERS]
    return {d for d in (wa_digits(n) for n in found) if d}


async def leads(db, query: dict, known: Optional[Set[str]] = None, limit: int = 5000) -> List[dict]:
    """The contacts matching `query` that are leads."""
    known = await known_numbers(db) if known is None else known
    return [c for c in await db.get_collection("contacts").find(query).to_list(limit) if is_lead(c, known)]
