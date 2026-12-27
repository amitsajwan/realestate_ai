"""Leads that read Contacted although nobody contacted them go back to New, once (owner, 27 Dec 2026: "what is new, what is contacted").

Until that day the automatic WhatsApp follow-up moved a New lead to Contacted by itself, so of 34 leads read on the board as Contacted, 23
had never had a call or a message from a person. It no longer does (inbox/service.py start); this puts the ones from before right.

Left as they are, because a person did or may have done something the record does not show:
  - any lead an agent or a sales person has, or had: they may have called from their own phone
  - a lead a person called, wrote to, noted something on, or moved to Contacted by hand

The lead board's Mark done ("Ringing", "Talk done") kept its words only in `lead_board_done`, so on that day's first run two buyers the desk
had rung went back to New. `marks_as_notes` puts those words on the lead, where every reader looks, and `give_back` returns such leads.

Each runs at every start of the API like stages.split_lost: a moved lead no longer matches, so running it again changes nothing.
"""
import logging
from datetime import datetime, timedelta

from . import contact

log = logging.getLogger(__name__)

WITH_SOMEONE = ("passed_by", "passed_back", "assigned_to", "kept_by_agent")   # has it now, or had it and gave it back
AUTO_FOLLOW_UP = timedelta(days=2)     # the follow-up date the automatic move used to set
SAME = timedelta(seconds=2)
WHY = "only automatic messages went out, nobody had contacted them"
MARKS = "lead_board_done"    # read only: written by inbox/board.py mark_done


async def _wrote_before(db, leads: list) -> set:
    """Numbers a person has written to at any time. A chat keeps only its last 20 messages; whatsapp_messages keeps them all."""
    numbers = [n for n in (contact.wa_digits(lead.get("phone")) for lead in leads) if n]
    sent = await db.get_collection("whatsapp_messages").find(
        {"wa_id": {"$in": numbers}, "direction": "out"}, {"wa_id": 1, "sent_by": 1, "status": 1}).to_list(None)
    return {m["wa_id"] for m in sent if m.get("sent_by") and m["sent_by"] not in contact.AUTOMATIC and m.get("status") != "failed"}


def mark_note(lead: dict, words: str) -> str:
    """The note a lead board Mark done leaves on the lead. The words are the owner's: a lead given to somebody says only that it was marked."""
    return "Marked done on the lead board" if lead.get("passed_by") or lead.get("assigned_to") else f"Done: {words}"


async def marks_as_notes(db) -> int:
    """Every Mark done whose words are not on its lead yet becomes a note there, at the time it was made. -> how many."""
    contacts, added = db.get_collection("contacts"), 0
    marks = [m for m in await db.get_collection(MARKS).find({}).to_list(None) if m.get("note") and m.get("by") and isinstance(m.get("at"), datetime)]
    leads = {c["_id"]: c for c in await contacts.find({"_id": {"$in": [m["_id"] for m in marks]}}, {"notes": 1, "passed_by": 1, "assigned_to": 1}).to_list(None)}
    for m in marks:
        lead = leads.get(m["_id"])
        if not lead or any(n.get("by") == m["by"] and isinstance(n.get("ts"), datetime) and abs(n["ts"] - m["at"]) <= SAME
                           for n in lead.get("notes") or []):
            continue
        await contacts.update_one({"_id": m["_id"]}, {"$push": {"notes": {"text": mark_note(lead, m["note"]), "ts": m["at"], "by": m["by"]}}})
        added += 1
    return added


async def give_back(db, now: datetime) -> int:
    """Leads `back_to_new` moved although somebody's note says they had worked them are Contacted again. -> how many."""
    contacts, given = db.get_collection("contacts"), 0
    for lead in await contacts.find({"stage": "new", "stage_changes.why": WHY}).to_list(None):
        moves = lead.get("stage_changes") or []
        ours = moves[-1]
        if ours.get("why") != WHY or not any(contact.worked_note(n) and isinstance(n.get("ts"), datetime) and n["ts"] < ours["at"] for n in lead.get("notes") or []):
            continue
        at = next((m["at"] for m in reversed(moves[:-1]) if m.get("to") == "contacted"), ours["at"])
        res = await contacts.update_one({"_id": lead["_id"], "stage": "new"}, {
            "$set": {"stage": "contacted", "contacted_at": at, "follow_up_due_at": lead.get("follow_up_due_at") or at + AUTO_FOLLOW_UP},
            "$push": {"stage_changes": {"from": "new", "to": "contacted", "at": now, "by": "system", "why": "somebody had called them: see the note"}}})
        given += res.modified_count
    return given


async def set_right(db, now: datetime) -> None:
    """All of it, in order: what people did is on the lead before anything moves."""
    noted, given = await marks_as_notes(db), await give_back(db, now)
    if noted or given:
        log.info("%d Mark done notes put on their leads, %d leads given back to Contacted", noted, given)
    await back_to_new(db, now)


async def back_to_new(db, now: datetime) -> int:
    """-> how many moved."""
    contacts = db.get_collection("contacts")
    leads = [c for c in await contacts.find({"stage": "contacted"}).to_list(None)
             if not any(c.get(k) for k in WITH_SOMEONE) and not c.get("calls") and not c.get("visit_results")
             and not any(n.get("by") not in contact.NOT_A_PERSON for n in c.get("notes") or [])]
    moved = 0
    written = await _wrote_before(db, leads) if leads else set()
    for start in range(0, len(leads), 200):
        some = leads[start:start + 200]
        convs = await contact.conversations_by_lead(db, some)
        for lead in some:
            if contact.wa_digits(lead.get("phone")) in written or contact.by_person(lead, convs[lead["_id"]]):
                continue
            unset = {"contacted_at": "", "column": ""}
            at, due = lead.get("contacted_at"), lead.get("follow_up_due_at")
            if at and due and abs(due - at - AUTO_FOLLOW_UP) <= SAME:   # the date the move set; one somebody picked stays
                unset["follow_up_due_at"] = ""
            res = await contacts.update_one({"_id": lead["_id"], "stage": "contacted"}, {
                "$set": {"stage": "new"}, "$unset": unset,
                "$push": {"stage_changes": {"from": "contacted", "to": "new", "at": now, "by": "auto",
                                            "why": WHY}}})
            moved += res.modified_count
    if moved:
        log.info("%d leads back to New: only automatic messages had gone to them", moved)
    return moved
