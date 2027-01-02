"""Whether the bot still answers a buyer (owner, 30 Dec 2026: "the bot does only the initial conversation; after that a human
replies", and "notes are written afterwards, so bot don't need to reply").

The bot has its first conversation: the project or area, the size, the budget, and a visit or a call if they ask for one. Then it
says our consultant will reach them shortly and stays quiet. It stops sooner when anyone on the team writes to the buyer or writes a
note on their lead. Each of these counts until a person turns the bot back on (`bot_on_at` on the lead), and only what happens
after that stops it again. STOP and START are answered whatever this says: the chat handlers read them first.

Three things stop it:
  note      a person's note on the lead (not the system's records, not the bot's, not the Studio assistant's)
  reply     a person wrote to them from Studio, or from the Page inbox for a DM (on the chat: `person_at`, or `team_at` on the
            website chat; chats from before 30 Dec 2026 only kept the end of the 12 hour hold, `human_until`)
  handover  the bot had what it needs and said so (`handover_at` on the chat)

Pure but for `off_for`, which reads the lead, and `buyer_wrote`. The chat modules own their chats; tracking owns the lead.
"""
from datetime import datetime, timedelta
from typing import Iterable, List, Optional

from . import contact as contactmod
from . import stages
from .requirement import NOT_HOMES

OLD_HOLD = timedelta(hours=12)      # what `human_until` was set to, to read back when the person wrote
MAX_BOT_TURNS = 8                   # a buyer who never says their budget still reaches a person
NOTE, REPLY, HANDOVER = "note", "reply", "handover"
NOT_REPLIES = contactmod.AUTOMATIC


def person_note(note: dict) -> bool:
    """A note somebody on the team wrote about this buyer."""
    by, text = note.get("by"), (note.get("text") or "").strip()
    return bool(text) and by not in contactmod.NOT_A_PERSON and not str(by).startswith("assistant:") \
        and not text.startswith((*contactmod.HANDED_OVER, contactmod.MARKED))


def replied_at(chat: dict) -> Optional[datetime]:
    """When a person last wrote in this chat (our approved templates are not a reply: the buyer's answer to one is the bot's)."""
    times = [chat.get("person_at"), chat.get("team_at")]
    until = chat.get("human_until")
    if isinstance(until, datetime) and not isinstance(chat.get("person_at"), datetime):
        times.append(until - OLD_HOLD)
    return max((t for t in times if isinstance(t, datetime)), default=None)


def off(lead: Optional[dict], chats: Iterable[dict] = ()) -> Optional[dict]:
    """{why, at} when the bot no longer answers this buyer, else None. `lead` may be None (no lead yet); `chats` are the stored
    chat documents."""
    on = (lead or {}).get("bot_on_at") or datetime.min
    found: List[tuple] = [(n["ts"], NOTE) for n in (lead or {}).get("notes") or [] if isinstance(n.get("ts"), datetime) and person_note(n)]
    for chat in chats:
        if at := replied_at(chat):
            found.append((at, REPLY))
        if isinstance(at := chat.get("handover_at"), datetime):
            found.append((at, HANDOVER))
    after = sorted((x for x in found if x[0] > on), key=lambda x: x[0])
    return {"why": after[0][1], "at": after[0][0]} if after else None


async def off_for(db, lead_id: Optional[str], chats: Iterable[dict] = ()) -> Optional[dict]:
    lead = await db.get_collection("contacts").find_one({"_id": lead_id}) if lead_id else None
    return off(lead, chats)


async def buyer_wrote(db, lead_id: Optional[str], now: datetime) -> None:
    """A buyer the bot no longer answers wrote: the lead moves up the list, as it does when the bot keeps it, and a closed one
    opens again."""
    if lead_id:
        await db.get_collection("contacts").update_one({"_id": lead_id}, {"$set": {"last_activity_at": now}})
        await stages.reopen(db, lead_id, now)


def initial_done(data: dict, *, project: bool = False, booked: bool = False, asking: bool = False, turns: int = 0) -> bool:
    """Whether the first conversation is over. `project`: the chat is about a project page. `booked`: a visit or a call is noted.
    `asking`: the bot's reply asks them something it needs the answer to (it never asks and then goes quiet). `turns`: the buyer's
    messages so far."""
    if turns >= MAX_BOT_TURNS:
        return True
    if asking:
        return False
    place = project or data.get("locality") not in (None, "", "Other")
    size = bool(data.get("bhk")) or data.get("unit_kind") in NOT_HOMES
    budget = bool(data.get("budget_max") or data.get("budget_min"))
    return booked or bool(place and size and budget)
