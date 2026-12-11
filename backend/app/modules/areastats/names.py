"""The owner's "Names" list (Studio -> SEO -> Names): project pages that still carry the name MahaRERA holds ("Hinjewadi Phase 3 -
Tower 15") while buyers' sites sell the project under another ("Lodha Sylvan").

Identity (identity.py) reads that name from the web and stores it on the record as `identity`; it never replaces a name the owner
chose. This module is the owner's side: list what differs, accept a name (it becomes `marketed_name_override`, which every page
name honours first), skip a row, or undo an accepted name. Accepting also leaves an answer row in `identity_answers` (owned here)
so a later identity round has the owner's word. Reads only; writes only the few fields named in each function."""
import re
from datetime import datetime
from typing import List, Optional

from app.core import pune_places

from .identity import own_words
from .pages import in_register, names as page_names

PROJECTS = "projects"
ANSWERS = "identity_answers"   # one answer per registration number, _id = the number (areastats writes it)
STATES = ("confirmed", "probable", "conflict")
MAX_NAME = 80
EVIDENCE = 5


def shown_name(doc: dict) -> str:
    """The name the page shows: the owner's, else the name identity already put in, else the registered name made readable."""
    return " ".join((doc.get("marketed_name_override") or doc.get("market_name") or page_names(doc)[0] or "").split())


def differs(doc: dict, name: Optional[str]) -> bool:
    """The same judgement as identity._differs: a different set of words, so case, order and punctuation do not count."""
    return bool(name) and set(own_words(name)) != set(own_words(shown_name(doc)))


def _row(doc: dict) -> dict:
    ident = doc.get("identity") or {}
    return {
        "regno": str(doc.get("regno") or doc["_id"]), "page_slug": doc.get("page_slug"), "shown": shown_name(doc),
        "proposed": ident.get("name"), "brand": ident.get("brand"), "state": ident.get("state"),
        "name_sites": ident.get("name_sites"), "sites": ident.get("sites"), "rival": ident.get("rival"),
        "evidence": [{"site": e.get("site"), "url": e.get("url"), "title": e.get("title")}
                     for e in (ident.get("evidence") or []) if e.get("url")][:EVIDENCE],
        "impressions": int(doc.get("gsc_impressions") or 0), "hot_score": int(doc.get("hot_score") or 0),
    }


async def rename_list(db, limit: int = 100) -> List[dict]:
    """Pages whose buyers' name differs from the shown one, hottest first, then most seen in Google. One row per project page:
    members of a merged cluster follow their primary."""
    docs = await db.get_collection(PROJECTS).find({"identity.state": {"$in": list(STATES)}}).to_list(None)
    keep = [d for d in docs if d.get("page_slug") and not d.get("cluster_primary") and not d.get("marketed_name_override")
            and not d.get("identity_skipped_at") and in_register(d) and differs(d, (d.get("identity") or {}).get("name"))]
    keep.sort(key=lambda d: (-int(d.get("hot_score") or 0), -int(d.get("gsc_impressions") or 0), str(d["_id"])))
    return [_row(d) for d in keep[:max(1, limit)]]


async def accepted(db, limit: int = 30) -> List[dict]:
    """Names the owner accepted here, newest first, so an accepted row can be undone."""
    docs = await db.get_collection(PROJECTS).find({"name_override_by": {"$exists": True}}).to_list(None)
    docs = [d for d in docs if d.get("marketed_name_override")]
    docs.sort(key=lambda d: str(d.get("name_override_at") or ""), reverse=True)
    return [{**_row(d), "name": d["marketed_name_override"], "at": d.get("name_override_at")} for d in docs[:limit]]


PLACES = frozenset(al.lower() for p in pune_places.PLACES for al in (p.name, *p.aliases))


def no_place(name: str) -> str:
    """The name without a place at its end ("Shedge Skylines in Mahalunge, Pune", "Unique Prestigia Lohegaon"): the page's
    title and heading add the right place, so one inside the name repeats it or names another. Only a whole Pune place name
    (pune_places) comes off, and only when two words of the name stay."""
    out = name
    m = re.search(r",?\s+(?:in|at|near)\s+([^,]+?)(?:,?\s*pune)?\s*$", out, re.I)
    if m and m.group(1).strip().lower() in PLACES:
        out = out[:m.start()]
    out = re.sub(r",?\s*pune\s*$", "", out, flags=re.I) if len(out.split()) > 2 else out
    words = out.split()
    for n in (2, 1):
        if len(words) - n >= 2 and " ".join(words[-n:]).lower() in PLACES:
            words = words[:-n]
            break
    return " ".join(words).strip(" ,-") or name


def clean(name: str) -> str:
    out = no_place(" ".join((name or "").split()))
    if not out:
        raise ValueError("The name is empty")
    if len(out) > MAX_NAME:
        raise ValueError(f"The name is longer than {MAX_NAME} characters")
    return out


async def _doc(db, regno: str) -> dict:
    doc = await db.get_collection(PROJECTS).find_one({"_id": regno})
    if not doc:
        raise KeyError(regno)
    return doc


async def accept_name(db, regno: str, name: str, by: str, now: datetime) -> dict:
    """The page takes this name (the proposed one or the owner's own wording) and the answer is kept."""
    name = clean(name)
    doc = await _doc(db, regno)
    ident = doc.get("identity") or {}
    await db.get_collection(PROJECTS).update_one({"_id": regno}, {"$set": {
        "marketed_name_override": name, "name_override_by": by, "name_override_at": now,
        "shown_changed_at": now}})   # the rebuild loop remakes the page within minutes (enrich.enrich_one sets the same)
    await db.get_collection(ANSWERS).replace_one({"_id": regno}, {
        "_id": regno, "regno": regno, "right_name": name, "brand": ident.get("brand"), "builder_page": ident.get("builder_page"),
        "checked_from": "studio", "checked_at": now, "by": by}, upsert=True)
    return {"regno": regno, "name": name}


async def skip_name(db, regno: str, by: str, now: datetime) -> dict:
    """The row leaves the list; the page keeps its name."""
    await _doc(db, regno)
    await db.get_collection(PROJECTS).update_one({"_id": regno}, {"$set": {"identity_skipped_at": now, "identity_skipped_by": by}})
    return {"regno": regno}


async def undo_name(db, regno: str, by: str, now: datetime) -> dict:
    """Takes an accepted name back: the page returns to the name it had, and the row comes back to the list."""
    await _doc(db, regno)
    await db.get_collection(PROJECTS).update_one({"_id": regno}, {
        "$unset": {"marketed_name_override": "", "name_override_by": "", "name_override_at": "", "identity_skipped_at": ""},
        "$set": {"shown_changed_at": now}})
    await db.get_collection(ANSWERS).update_one({"_id": regno}, {"$set": {"undone": True, "undone_at": now, "undone_by": by}})
    return {"regno": regno}
