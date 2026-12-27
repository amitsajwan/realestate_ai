"""The stages a lead goes through: the one list of them, and the rules about which are open and which are closed.

  open     new             no person has called or written to them, even if the bot answered (owner, 27 Dec 2026)
           contacted       a person called, picked up or not, or wrote
           site_visit, negotiating
  closed   won             the deal happened
           lost            we worked on it (a site visit, price talk) and it fell through: says how our sales work goes
           not_interested  we reached them and they said no before any of that: says how good the leads and their sources are

The team counts the last two apart (owner, 24 Dec 2026: "lost and not interested are different"). Before that day "Not interested" was
saved as lost with that reason; `split_lost` moves those leads over.
"""
import logging
from typing import Optional

log = logging.getLogger(__name__)

OPEN = ("new", "contacted", "site_visit", "negotiating")
CLOSED = ("won", "lost", "not_interested")
ALL = (*OPEN, *CLOSED)
WORKED = ("site_visit", "negotiating")     # past this a "no" is a deal we lost
STILL_OPEN = {"$nin": list(CLOSED)}        # the Mongo condition on `stage`; a lead without a stage is new


def is_closed(lead: dict) -> bool:
    return lead.get("stage") in CLOSED


def worked(lead: dict) -> bool:
    """Whether we ever got as far as a site visit or price talk with this buyer, whatever the stage is now."""
    been = {lead.get("stage")}
    for move in lead.get("stage_changes") or []:
        been |= {move.get("from"), move.get("to")}
    return bool(been & {*WORKED, "won"})


def said_no(lead: dict) -> str:
    """The stage for a buyer who says no: a deal lost once we had worked on it, else not interested."""
    return "lost" if worked(lead) else "not_interested"


def settle(stage: Optional[str], reason: Optional[str], lead: dict) -> Optional[str]:
    """The stage to store for the one a person sent. A Studio opened before 24 Dec 2026 still sends "lost, not interested"."""
    return said_no(lead) if stage == "lost" and reason == "not_interested" else stage


async def split_lost(db) -> int:
    """Leads saved as lost because the buyer was not interested become not_interested, unless we had worked on them. Runs at every
    start of the API: a moved lead no longer matches, so running it again changes nothing. -> how many moved."""
    contacts = db.get_collection("contacts")
    moved = 0
    for lead in await contacts.find({"stage": "lost", "outcome.lost_reason": "not_interested"},
                                    {"stage": 1, "stage_changes": 1}).to_list(None):
        if said_no(lead) == "lost":
            continue
        res = await contacts.update_one({"_id": lead["_id"], "stage": "lost"}, {"$set": {
            "stage": "not_interested", "outcome.result": "not_interested", "outcome.lost_reason": None}})
        moved += res.modified_count
    if moved:
        log.info("%d leads moved from lost to not interested", moved)
    return moved
