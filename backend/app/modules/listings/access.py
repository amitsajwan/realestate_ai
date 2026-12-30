"""Whose listings a route works (docs/plan/studio-roles.md). A person's own account, the house's for presales and sales
(`roles.listings_account`), and, for someone with `all_listings`, any account's (owner, 30 Dec 2026: "Pre-sales can update and add
any listings"). Deleting and marketing never use this: they stay on `roles.listings_account` and the signed-in person's own id.
"""
from typing import List, Optional

from fastapi import HTTPException

from app.core import brand
from app.modules.onboarding import roles

NO_SUCH_AGENT = "We could not find this agent."


async def account_for(listings, user, listing_id: str) -> str:
    """For a route on one listing: the person's account or, with all_listings, whoever holds the listing. `listings`: the
    collection."""
    if roles.can(user, "all_listings"):
        doc = await listings.find_one({"_id": listing_id})
        if doc:
            return str(doc.get("agent_id") or "")
    return roles.listings_account(user)


async def accounts(db, user) -> List[dict]:
    """[{agent_id, name, listings}] whose listings can be chosen: the house first, then by name every agent with a page or a
    listing. The fictional demo agent is left out."""
    house = roles.listings_account(user)
    counts: dict = {}
    for d in await db.get_collection("listings").find({}).to_list(20000):
        key = str(d.get("agent_id") or "")
        counts[key] = counts.get(key, 0) + 1
    names, shown, demo = {}, set(), set()
    for p in await db.get_collection("agent_public_profiles").find({}).to_list(2000):
        key = str(p.get("agent_id") or "")
        branding = p.get("branding_data") or {}
        if branding.get("demo"):
            demo.add(key)
        names[key] = (branding.get("business_name") or p.get("agent_name") or p.get("slug") or "").strip()
        if p.get("is_public"):
            shown.add(key)
    rest = sorted((shown | set(counts)) - demo - {house, ""}, key=lambda k: (names.get(k, "").lower(), k))
    return [{"agent_id": k, "name": names.get(k) or (brand.NAME if k == house else "An agent without a page"),
             "listings": counts.get(k, 0)} for k in [house, *rest]]


async def chosen_account(db, user, agent: Optional[str]) -> str:
    """For a route that is not on one listing (list, add): the account named, for someone who may work any, else their own."""
    own = roles.listings_account(user)
    if not agent or agent == own:
        return own
    if not roles.can(user, "all_listings"):
        raise HTTPException(status_code=403, detail="Your role can't work another agent's listings.")
    if agent not in {a["agent_id"] for a in await accounts(db, user)}:
        raise HTTPException(status_code=404, detail=NO_SUCH_AGENT)
    return agent
