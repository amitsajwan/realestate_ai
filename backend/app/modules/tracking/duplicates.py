"""The leads that share a phone number, for the owner to merge (owner, 1 Jan 2027: "Duplicate leads that are from same number needs
to be same. Merge older if there"). New ones are not made (samenumber.py); these are the ones from before. Nothing here merges by
itself: the owner reads the list on Studio's Duplicates screen and presses Merge (TrackingService.merge_duplicates), and a merge can
be undone (TrackingService.unmerge).

A group is the leads of the house (its logins' and those they passed on) joined by any number they are found by.
"""
from typing import Dict, List, Set

from . import merging, samenumber

FIELDS = {"agent_id": 1, "passed_by": 1, "assigned_to": 1, "name": 1, "phone": 1, "other_phones": 1, "stage": 1, "created_at": 1,
          "source": 1, "notes": 1, "calls": 1}
MAX_MERGED = 50


async def groups(db, agent_id: str) -> List[List[dict]]:
    """Each set of leads sharing a number, the one that stays first; the sets with the newest lead first."""
    leads = await db.get_collection("contacts").find({"$or": samenumber.scope(agent_id)}, FIELDS).to_list(None)
    root: Dict[str, str] = {x["_id"]: x["_id"] for x in leads}

    def top(i: str) -> str:
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    seen: Dict[str, str] = {}
    for lead in leads:
        for number in samenumber.numbers_of(lead):
            if number in seen:
                root[top(lead["_id"])] = top(seen[number])
            else:
                seen[number] = lead["_id"]
    found: Dict[str, List[dict]] = {}
    for lead in leads:
        found.setdefault(top(lead["_id"]), []).append(lead)
    shared = [sorted(g, key=samenumber.order) for g in found.values() if len(g) > 1]
    return sorted(shared, key=lambda g: max(str(x.get("created_at") or "") for x in g), reverse=True)


def view(group: List[dict], house: Set[str], names: Dict[str, str]) -> dict:
    """One group as the screen shows it. `two_people`: two different people are working these, so the owner should look before
    merging: the one not kept loses the buyer."""
    def holder(lead: dict) -> str:
        return lead.get("assigned_to") or (lead["agent_id"] if lead["agent_id"] not in house else "")
    rows = [{"id": x["_id"], "name": x.get("name"), "phone": x.get("phone"), "stage": x.get("stage") or "new",
             "holder": names.get(x["agent_id"]) or ("an agent" if x["agent_id"] not in house else None),
             "created_at": x.get("created_at"), "source": x.get("source"), "notes": len(x.get("notes") or []),
             "calls": len(x.get("calls") or [])} for x in group]
    return {"keep_id": group[0]["_id"], "leads": rows, "two_people": len({holder(x) for x in group} - {""}) > 1}


async def merged(db, house: Set[str]) -> List[dict]:
    """The latest merges that can be undone: {removed_id, into, name, phone, at}."""
    rows = await db.get_collection(merging.MERGES).find({"agent_id": {"$in": list(house)}}).sort("at", -1).limit(MAX_MERGED).to_list(MAX_MERGED)
    passed = await db.get_collection(merging.MERGES).find({"before.other.passed_by": {"$in": list(house)}}).sort("at", -1).limit(MAX_MERGED).to_list(MAX_MERGED)
    every = {d["_id"]: d for d in [*rows, *passed] if d.get("before")}
    return [{"removed_id": d["_id"], "into": d["into"], "name": d.get("name"), "phone": d.get("phone"), "at": d["at"]}
            for d in sorted(every.values(), key=lambda d: d["at"], reverse=True)[:MAX_MERGED]]
