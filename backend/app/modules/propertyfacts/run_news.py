"""Who hears what about an agent's marketing (owner, 2026-11-07: "how will the agent know the post is ready").

    ready   a run finished: its posts go to the approval calendar by themselves (nothing publishes: calendar.store's PUBLISHABLE
            is still the gate), the owner is told there is something to approve, the agent that it waits for approval
    posted  a post went out: the agent gets one Studio alert and one WhatsApp with the links, once every channel of that post
            has finished, not one message per channel
    results two days later, once per listing, the numbers and the question: boost, keep or remove (owner, 2026-11-07: "you guide"). Asked
            then and not at posting, since nobody can judge a post with no numbers. A tap (`answered`) is confirmed to the agent
            and becomes the owner's Studio task: nothing here spends money or takes a post down, the owner approves a boost's
            budget first, and the tap opens WhatsApp's 24 hours so a person can answer in the Inbox

The owner's id and the WhatsApp sender come from app.wiring: this module knows neither. Nothing here can fail a run or a post.
The ledger `agent_post_news` (written only here) keeps one message per post. Every message lands in the agent's Inbox thread.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional

from app.modules.interest.store import Store as InterestStore
from app.modules.notifications.service import notify

log = logging.getLogger(__name__)

TEMPLATE = "agent_post_live_v1"   # UTILITY on our WABA: the body below must match Meta's copy
BODY = ("Namaste {} ji, your post for {} is live on Avasetu's pages.\n\n"
        "Instagram: {}\nFacebook: {}\n\n"
        "Avasetu team")
RESULTS_TEMPLATE = "agent_post_results_v1"   # with quick-reply buttons Boost, Keep, Remove
RESULTS_BODY = ("Namaste {} ji, your posts for {} after 2 days: {}.\n\n"
                "Would you like to boost them, keep them as they are, or remove them? Tap below, or reply here.\n\n"
                "Avasetu team")
RESULTS_AFTER = timedelta(hours=48)
ASK_AGAIN = timedelta(days=7)      # one question a listing a week: a remade campaign does not ask twice
TOO_OLD = timedelta(days=14)       # a post older than this was never going to be asked about
VIEW_KEYS = ("views", "plays", "reach", "fb_reels_total_plays", "blue_reels_play_count", "post_impressions_unique")
LEDGER = "agent_post_news"
FINISHED = ("published", "failed", "skipped", "removed")
NOT_POSTED = "not posted there"

_owner: Callable[[], str] = lambda: ""
_tell: Optional[Callable[..., Awaitable[Any]]] = None


def configure(owner: Callable[[], str], tell: Optional[Callable[..., Awaitable[Any]]] = None) -> None:
    """`tell(db, wa_id, name, template, params, text, about)` sends a template and keeps it in the agent's Inbox thread."""
    global _owner, _tell
    _owner, _tell = owner, tell


def _naive(d: Any) -> Any:
    return d.astimezone(timezone.utc).replace(tzinfo=None) if isinstance(d, datetime) and d.tzinfo else d


def mobile(phone: Any) -> str:
    """An Indian mobile as WhatsApp wants it, or ""."""
    d = re.sub(r"\D", "", str(phone or ""))
    d = "91" + d if len(d) == 10 else d
    return d if len(d) == 12 and d.startswith("91") and d[2] in "6789" else ""


async def ready(db: Any, agent_id: str, listing: dict, posts: int, reels: int, now: Optional[datetime] = None) -> None:
    """The alerts for a finished run, whose posts are already in the calendar."""
    what = " and ".join(x for x in (f"{posts} post{'s' if posts != 1 else ''}" if posts else "",
                                    f"{reels} reel{'s' if reels != 1 else ''}" if reels else "") if x)
    name = listing.get("project_name") or listing.get("title") or "your listing"
    owner = _owner()
    if owner and owner != agent_id:
        await notify(db, owner, "agent_posts_ready", f"{what} ready to approve: {name}.", {"screen": "/studio/content"}, now)
    await notify(db, agent_id, "posts_waiting_approval", f"Your {what} for {name} are ready. They go out once the Avasetu team approves them.",
                 {"screen": f"/studio/listings/{listing['_id']}"}, now)


async def posted(store: Any, doc: dict) -> bool:
    """Called for each calendar row that went out. -> True when the agent was told. Only an agent's campaign rows count, and
    only when every channel of that post has finished, so a post gives one message with both links."""
    agent_id, slug = doc.get("agent_id"), doc.get("slug")
    if not doc.get("campaign_run") or not agent_id or agent_id == _owner():
        return False
    rows = [r for r in await store.all() if r.get("slug") == slug and r.get("agent_id") == agent_id]
    if not rows or any(r.get("status") not in FINISHED for r in rows):
        return False
    links: Dict[str, str] = {r["channel"]: r.get("permalink") or "" for r in rows if r.get("status") == "published"}
    if not links:
        return False
    db = store.db
    ledger = db.get_collection(LEDGER)
    key = f"{agent_id}:{slug}"
    if await ledger.find_one({"_id": key}):
        return False
    await ledger.insert_one({"_id": key, "agent_id": agent_id, "slug": slug, "channels": sorted(links), "listing_id": doc.get("listing_id"),
                             "at": _naive(doc.get("published_at")) or datetime.utcnow(), "asked_at": None})
    listing = await db.get_collection("listings").find_one({"_id": doc.get("listing_id")}) or {}
    name = listing.get("project_name") or listing.get("title") or "your listing"
    await notify(db, agent_id, "post_live", f"Your post for {name} is live.", {"screen": f"/studio/listings/{doc.get('listing_id')}"})
    prof = await db.get_collection("agent_public_profiles").find_one({"agent_id": agent_id}) or {}
    phone = mobile(prof.get("phone"))
    if phone and _tell:
        params = [_first(prof), name, links.get("instagram") or NOT_POSTED, links.get("facebook_page") or NOT_POSTED]
        await _tell(db, phone, prof.get("agent_name") or "", TEMPLATE, params, BODY.format(*params), name)
    return True


def _first(prof: dict) -> str:
    return str(prof.get("agent_name") or "").split(" ")[0] or "there"


ASKING = ("interested", "question")   # engage's intents of a comment that asks about the home


async def numbers(store: Any, agent_id: str, listing_id: str) -> str:
    """What the listing's posts have done so far, in words: '1,240 views, 3 enquiries'. Views are the latest snapshot of each row
    (insights.collector). Enquiries are every way a post's reader asks: a comment asking about it (Comment INFO, a question), a
    lead on the listing since the first post (the Facebook caption's ?src= link to the listing page, our WhatsApp number), and
    the "I am interested" presses on its links. Until 5 Dec 2026 only the presses counted, on links the captions do not carry,
    so every report said 0 enquiries beside 222 to 644 views."""
    db, links = store.db, InterestStore(store.db)
    views = enquiries = 0
    rows = [r for r in await store.all() if r.get("listing_id") == listing_id and r.get("agent_id") == agent_id and r.get("status") == "published"]
    for r in rows:
        snaps = await db.get_collection("content_metrics").find({"post_id": r["_id"]}).sort("at", -1).limit(1).to_list(1)
        mets = (snaps[0].get("metrics") if snaps else None) or {}
        views += int(max([v for k, v in mets.items() if k in VIEW_KEYS and isinstance(v, (int, float))] or [0]))
        link = await links.find_link("post", r.get("slug"), "instagram" if r.get("channel") == "instagram" else "facebook")
        enquiries += await links.count(link["code"], "interest") if link else 0
    if rows:
        enquiries += await db.get_collection("engage_comments").count_documents(
            {"calendar_id": {"$in": [r["_id"] for r in rows]}, "intent": {"$in": list(ASKING)}})
        first = min((_naive(r["published_at"]) for r in rows if isinstance(r.get("published_at"), datetime)), default=None)
        if first:
            enquiries += await db.get_collection("contacts").count_documents({"first_listing_id": listing_id, "created_at": {"$gte": first}})
    said = f"{enquiries} enquir{'y' if enquiries == 1 else 'ies'}"
    return f"{views:,} views, {said}" if views else f"views are not in yet, {said}"


async def ask(store: Any, agent_id: str, listing_id: str) -> bool:
    """Send the results and the question for one listing. -> False when there is no one to ask."""
    db = store.db
    prof = await db.get_collection("agent_public_profiles").find_one({"agent_id": agent_id}) or {}
    phone = mobile(prof.get("phone"))
    if not phone or not _tell:
        return False
    listing = await db.get_collection("listings").find_one({"_id": listing_id}) or {}
    name = listing.get("project_name") or listing.get("title") or "your listing"
    params = [_first(prof), name, await numbers(store, agent_id, listing_id)]
    await _tell(db, phone, prof.get("agent_name") or "", RESULTS_TEMPLATE, params, RESULTS_BODY.format(*params), name)
    return True


async def results_due(store: Any, now: Optional[datetime] = None) -> int:
    """The calendar's cycle: ask about each listing whose posts have had two days. -> how many were asked."""
    now = _naive(now or datetime.utcnow())
    ledger = store.db.get_collection(LEDGER)
    asked = 0
    for news in await ledger.find({"asked_at": None}).to_list(200):
        at = news.get("at")
        if not isinstance(at, datetime) or now - at < RESULTS_AFTER:
            continue
        same = await ledger.find({"listing_id": news.get("listing_id"), "agent_id": news.get("agent_id")}).to_list(50)
        recent = any(isinstance(d.get("asked_at"), datetime) and now - d["asked_at"] < ASK_AGAIN for d in same)
        if not recent and now - at < TOO_OLD and await ask(store, news["agent_id"], news.get("listing_id")):
            asked += 1
        await ledger.update_one({"_id": news["_id"]}, {"$set": {"asked_at": now}})
    return asked


CHOICES = {"boost": "boost", "keep": "keep", "remove": "remove"}
ANSWER_KINDS = {"boost": "post_boost_request", "keep": "post_keep", "remove": "post_remove_request"}
ANSWER_REPLY = {
    "boost": "Thank you, {first} ji. We have your request to boost the posts for {name}. The Avasetu team will confirm the budget "
             "with you here before anything is spent.",
    "keep": "Thank you, {first} ji. Your posts for {name} stay as they are.",
    "remove": "Thank you, {first} ji. The Avasetu team will take down the posts for {name} and tell you here once they are down.",
}


async def answered(db: Any, asked: dict, choice: str, wa_id: str, now: Optional[datetime] = None) -> Optional[str]:
    """An agent tapped Boost, Keep or Remove on the results question (2 Dec 2026: a tap on "Boost (Lodha Camelot)" got "our team
    will reply soon" and a link to add a property). The answer goes on the ledger rows of that listing and to the owner as a
    Studio task: Boost waits for the owner, who approves a budget before anything is spent (nothing here spends or publishes),
    Remove asks the owner to take the posts down, Keep is noted. -> the confirmation for the agent; None when the tap is not on
    this question (another template's button)."""
    key = CHOICES.get((choice or "").strip().lower())
    if asked.get("template") != RESULTS_TEMPLATE or not key:
        return None
    now = _naive(now or datetime.utcnow())
    prof = next((p for p in await db.get_collection("agent_public_profiles").find({}).to_list(500) if mobile(p.get("phone")) == wa_id), None)
    if not prof:
        return None
    agent_id, name = prof.get("agent_id"), asked.get("about") or "your listing"
    ledger = db.get_collection(LEDGER)
    rows = [r for r in await ledger.find({"agent_id": agent_id}).to_list(200) if isinstance(r.get("at"), datetime)]
    listing_ids = {r.get("listing_id") for r in rows}
    named = [l["_id"] for l in await db.get_collection("listings").find({"_id": {"$in": list(listing_ids)}}).to_list(200)
             if name in (l.get("project_name"), l.get("title"))]
    listing_id = named[0] if named else (max(rows, key=lambda r: r["at"]).get("listing_id") if rows else None)
    request = {"answer": key, "answered_at": now, "status": "waiting_owner" if key in ("boost", "remove") else "noted"}
    for r in rows:
        if r.get("listing_id") == listing_id:
            await ledger.update_one({"_id": r["_id"]}, {"$set": {"request": request}})
    owner = _owner()
    who = prof.get("agent_name") or "An agent"
    say = {"boost": f"{who} asked to boost the posts for {name}. Approve a budget in Studio before anything is spent, then tell them.",
           "keep": f"{who} wants to keep the posts for {name} as they are.",
           "remove": f"{who} asked to take down the posts for {name}. Remove them in Studio > Content and tell them on WhatsApp."}[key]
    screen = f"/studio/listings/{listing_id}" if listing_id and key == "boost" else "/studio/content"
    if owner:
        await notify(db, owner, ANSWER_KINDS[key], say, {"screen": screen, "listing_id": listing_id, "agent_id": agent_id}, now)
    return ANSWER_REPLY[key].format(first=_first(prof), name=name)


async def ask_by_hand(store: Any, wa_id: str) -> bool:
    """The owner's button on an agent's Inbox thread: the same question about the agent's latest post, whenever they choose."""
    db = store.db
    ledger = db.get_collection(LEDGER)
    for prof in await db.get_collection("agent_public_profiles").find({}).to_list(500):
        if mobile(prof.get("phone")) == wa_id:
            rows = await ledger.find({"agent_id": prof.get("agent_id")}).to_list(200)
            rows = sorted((r for r in rows if isinstance(r.get("at"), datetime)), key=lambda r: r["at"])
            return await ask(store, prof["agent_id"], rows[-1].get("listing_id")) if rows else False
    return False
