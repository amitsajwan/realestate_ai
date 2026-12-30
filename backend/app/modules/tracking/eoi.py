"""Expression of interest: a buyer says they want a home in one registered project (owner, 30 Dec 2026: "Expression of interest"
on the site and in the bot). It is free and not a booking: no money is taken or asked.

It is kept on the lead as `eoi`, one entry a project, [{slug, name, regno, bhk, via, at}]; `via` is "site", "chat" (the website
chat), "whatsapp" or "dm". Only a project MahaRERA has registered, with no warning on the registration and not long finished,
takes one (areastats.pages.interest_project): RERA bars collecting interest in an unregistered project.
"""
from datetime import datetime
from typing import List, Optional

MAX_PROJECTS = 12


def entry(project: dict, via: str, bhk: Optional[float], now: datetime) -> dict:
    return {"slug": project["slug"], "name": project["name"], "regno": project.get("regno"), "bhk": bhk, "via": via, "at": now}


async def record(db, contact: dict, project: dict, via: str, bhk: Optional[float], now: datetime) -> bool:
    """Keep their interest on the lead. True when it is new for this project; a repeat keeps the first date and takes a size
    they had not said."""
    had: List[dict] = list(contact.get("eoi") or [])
    old = next((e for e in had if e.get("slug") == project["slug"]), None)
    if old:
        if bhk is None or old.get("bhk") == bhk:
            return False
        rows = [{**e, "bhk": bhk} if e is old else e for e in had]
    else:
        rows = (had + [entry(project, via, bhk, now)])[-MAX_PROJECTS:]
    await db.get_collection("contacts").update_one({"_id": contact["_id"]}, {"$set": {"eoi": rows, "last_activity_at": now, "buyer_at": now}})
    return old is None


def combine(keep: List[dict], other: List[dict]) -> List[dict]:
    """Two leads made one (merging.py): every project either asked about, the earlier date kept."""
    rows: dict = {}
    for e in sorted([*(keep or []), *(other or [])], key=lambda x: x.get("at") or datetime.max):
        first = rows.get(e.get("slug"))
        rows[e.get("slug")] = e if first is None else {**first, "bhk": e.get("bhk") or first.get("bhk")}
    return list(rows.values())[-MAX_PROJECTS:]


def public(contact: dict) -> List[dict]:
    """What Studio shows, newest first."""
    return [{k: e.get(k) for k in ("slug", "name", "bhk", "via", "at")} for e in reversed(contact.get("eoi") or [])]


def alert_text(contact: dict, project: dict, bhk: Optional[float]) -> str:
    size = f" ({bhk:g} BHK)" if bhk else ""
    return f"{contact.get('name') or 'A buyer'} expressed interest in {project['name']}{size}."
