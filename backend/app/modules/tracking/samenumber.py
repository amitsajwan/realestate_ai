"""One lead per phone number (owner, 1 Jan 2027: "Duplicate leads that are from same number needs to be same"). Every path that has
a number looks here before it makes a lead. A number is the same however it is written ("98765 43210", "+919876543210",
"09876543210") and whether the lead keeps it as its number or as a second one.

The house's search covers all its logins and what they passed on: the buyer given to an agent is still that buyer when they write
to the house again. An agent's own buyer stays separate from the house's lead of the same person: neither side may read the other's.
"""
from datetime import datetime
from typing import Iterable, List, Optional

from app.modules.onboarding import roles

from .contact import wa_digits

STAGE_RANK = {"won": 5, "negotiating": 4, "site_visit": 3, "contacted": 2, "new": 1, "lost": 0, "not_interested": 0}


def spellings(phone) -> List[str]:
    """The ways a number may be stored, the given one first."""
    raw = str(phone or "").strip()
    if not raw:
        return []
    digits = wa_digits(raw)
    if not digits:
        return [raw]
    out = [raw, f"+{digits}", digits]
    if len(digits) == 12 and digits.startswith("91"):
        local = digits[2:]
        out += [local, f"0{local}", f"+91 {local}", f"{local[:5]} {local[5:]}", f"+91 {local[:5]} {local[5:]}"]
    return list(dict.fromkeys(out))


def numbers_of(lead: dict) -> set:
    """The numbers a lead is found by, each written one way."""
    return {wa_digits(p) or str(p).strip() for p in [lead.get("phone"), *(lead.get("other_phones") or [])] if str(p or "").strip()}


def order(lead: dict) -> tuple:
    """Which of one number's leads stays, smallest first: the one being worked on (passed on or given to a sales person), then the
    furthest stage, then the oldest."""
    came = lead.get("created_at")
    return (not (lead.get("passed_by") or lead.get("assigned_to")), -STAGE_RANK.get(lead.get("stage") or "new", 1),
            came if isinstance(came, datetime) else datetime.max, str(lead.get("_id")))


def scope(agent_id: str) -> List[dict]:
    """The leads an account's search covers (as TrackingService._whose with `passed`): the house's logins' or the account's own,
    and those passed on from there."""
    ours = {"$in": roles.desk_accounts(agent_id)}
    return [{"agent_id": ours}, {"passed_by": ours}]


async def find(db, agent_id: str, phone, *, skip: Iterable[str] = ()) -> Optional[dict]:
    """The lead this number already has for the account, or None. `skip`: lead ids not to answer with."""
    ways = spellings(phone)
    if not ways or not agent_id:
        return None
    contacts = db.get_collection("contacts")
    skipped = set(skip)
    found = []
    for who in scope(agent_id):
        for field in ("phone", "other_phones"):
            found += await contacts.find({**who, field: {"$in": ways}}).to_list(50)
    found = [lead for lead in found if lead["_id"] not in skipped]
    return min(found, key=order) if found else None
