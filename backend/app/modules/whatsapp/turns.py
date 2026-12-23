"""A buyer's messages, read together before they are answered (owner, 23 Dec 2026: "buyer may write more chats in secs ... wait 30
secs and then start working on it").

People write a thought in pieces: "Eastern royal ch possession kadhi" and, two seconds later, "ahe?". Each piece used to be answered
the moment it came, so half a question got a wrong answer and the other half got another. Now a message is put down (`park`) and the
reply is worked on when the buyer has been quiet for REPLY_WAIT seconds; every new message starts the wait again, but never past
MAX_WAITS times the wait since the first one, so somebody who keeps typing is still answered.

`conversation_turns` (owned here) holds one document per waiting burst: {_id "<chat>|<first message id>", key, channel, items:
[{mid, at, payload}], first_at, last_at, due_at, status waiting | working | failed, attempts}. It is in Mongo, not in memory, so a
deploy in the middle of the 30 seconds loses nothing; it is deleted once answered. Which messages are read together is decided by
`groups`; what cannot wait (STOP, a reaction) never comes here (service.at_once)."""
import re
from datetime import datetime, timedelta
from typing import Callable, List, Optional

from pymongo.errors import DuplicateKeyError

COLLECTION = "conversation_turns"
REPLY_WAIT_S = 30
MAX_WAITS = 3                             # 90 seconds from the first message, at the default wait
STALE_AFTER = timedelta(minutes=5)        # a turn being answered this long has lost its worker
MAX_ATTEMPTS = 3

NOTHING_SAID = re.compile(r"[\s.,;:!…'\"`*_~()\[\]/\\|-]+")          # "." or "..": not "?", which asks, and not an emoji
ONLY_ASKS = re.compile(r"[\s?？]+")
GREETING = re.compile(r"\W*(?:hi+|hey+|hello+|hii+|namaste|namaskar|नमस्ते|नमस्कार)(?:\s+(?:sir|madam|mam|ma'am|ji|team|there))?\W*", re.I)


def wait_seconds(raw: str) -> int:
    """A *_REPLY_WAIT_S setting: 0 (answer at once) to 300; anything unreadable is the default."""
    try:
        return max(0, min(int(raw), 300))
    except (TypeError, ValueError):
        return REPLY_WAIT_S


def says_nothing(text: str) -> bool:
    return bool(text) and bool(NOTHING_SAID.fullmatch(text))


def _same(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def joined(texts: List[str]) -> str:
    """The pieces of one thought as one message, a line each. A lone "." or "Hi", and a piece sent twice, add nothing and only
    hide the question from the rules that read short messages; a "?" sent on its own belongs to the piece before it."""
    kept: List[str] = []
    for t in (t.strip() for t in texts):
        if not t or says_nothing(t):
            continue
        if ONLY_ASKS.fullmatch(t):
            if kept:
                kept[-1] = kept[-1].rstrip(" ?") + "?"
            continue
        if _same(t) and _same(t) in {_same(k) for k in kept}:
            continue
        kept.append(t)
    asked = [t for t in kept if not GREETING.fullmatch(t)]
    return "\n".join(asked or kept[:1]) or next((t.strip() for t in reversed(texts) if t.strip()), "")


def groups(items: list, alone: Callable[[dict], bool]) -> List[list]:
    """The burst as the turns to answer, in order: neighbours are read together, a message that stands alone (a photo, the project
    page's own text, a tap on a template) is its own turn."""
    out: List[list] = []
    open_group = False
    for it in items:
        if alone(it):
            out.append([it])
            open_group = False
        elif open_group:
            out[-1].append(it)
        else:
            out.append([it])
            open_group = True
    return out


async def park(db, channel: str, key: str, mid: str, payload: dict, at: datetime, wait_s: int, now: datetime) -> None:
    """Put a message down with the ones this chat already has waiting. Safe to call again for the same message."""
    turns = db.get_collection(COLLECTION)
    item = {"mid": mid, "at": at, "payload": payload}
    wait = timedelta(seconds=wait_s)
    for _ in range(3):
        doc = await turns.find_one({"key": key, "status": "waiting"})
        if doc is None:
            try:
                await turns.insert_one({"_id": f"{key}|{mid}", "key": key, "channel": channel, "items": [item], "first_at": now,
                                        "last_at": now, "due_at": now + wait, "status": "waiting", "attempts": 0})
            except DuplicateKeyError:   # already being answered
                pass
            return
        if any(i["mid"] == mid for i in doc["items"]):
            return
        due = min(now + wait, doc["first_at"] + wait * MAX_WAITS)
        put = await turns.update_one({"_id": doc["_id"], "status": "waiting"},
                                     {"$push": {"items": item}, "$set": {"last_at": now, "due_at": due}})
        if put.modified_count:
            return   # else a worker took that turn between the two calls: this message starts the next one
    raise RuntimeError("the message could not be put with its turn")


async def take_due(db, now: datetime) -> Optional[dict]:
    """The turn that has waited longest past its time, now ours to answer; None when nobody is due."""
    turns = db.get_collection(COLLECTION)
    lost = {"status": "working", "started_at": {"$lt": now - STALE_AFTER}}
    await turns.update_many({**lost, "attempts": {"$gte": MAX_ATTEMPTS}},
                            {"$set": {"status": "failed", "finished_at": now, "error": "the worker stopped on every try"}})
    await turns.update_many(lost, {"$set": {"status": "waiting"}})
    doc = await turns.find_one({"status": "waiting", "due_at": {"$lte": now}}, sort=[("due_at", 1)])
    if doc is None:
        return None
    # `due_at` in the filter: a message that arrived since the read has moved it, and the turn waits on
    took = await turns.update_one({"_id": doc["_id"], "status": "waiting", "due_at": doc["due_at"]},
                                  {"$set": {"status": "working", "started_at": now}, "$inc": {"attempts": 1}})
    return doc if took.modified_count else None


async def answered(db, doc: dict) -> None:
    await db.get_collection(COLLECTION).delete_one({"_id": doc["_id"]})


async def put_back(db, doc: dict, now: datetime, error: str = "") -> None:
    """Not answered: tried again at the next look, given up on after MAX_ATTEMPTS (Studio's Health counts those)."""
    tries = int(doc.get("attempts") or 0) + 1
    change = {"status": "failed", "finished_at": now} if tries >= MAX_ATTEMPTS else {"status": "waiting"}
    await db.get_collection(COLLECTION).update_one({"_id": doc["_id"], "status": "working"}, {"$set": {**change, "error": error[:300]}})
