"""The only file that touches Mongo for the newsroom. Collections: newsroom_items, newsroom_status, projects (the project register),
newsroom_trackers (the owner's status updates per tracker) and newsroom_tracker_reports (reports attached to a tracker, trackers.py).
Uses only find/find_one/insert_one/update_one/count_documents with $set/$push/$in/$gte so the in-memory test fakes work too."""
import asyncio
import time
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

from .codec import to_doc
from .types import STATUSES, RawItem

ITEMS = "newsroom_items"
STATUS = "newsroom_status"
PLACED = ("position", "sources")  # register records placed by something better than their pincode
PROJECTS = "projects"  # one document per MahaRERA registration number in our areas (_id = the number)
TRACKERS = "newsroom_trackers"  # _id = tracker slug: {updates: [...], checked_at, suggestion, definition (a Studio-added tracker)}
TRACKER_REPORTS = "newsroom_tracker_reports"  # _id = "<slug>|<item id>": one report attached to one tracker
DONE = ("scheduled", "published")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


SHARED_SECONDS = 60
# A load that was slow to read (SHARED_SLOW_READ seconds) is kept this many times as long as it took, up to SHARED_BUSY_MAX. On 2026-12-29 the register was being
# written to while a new release started: the records and everything worked out over them were let go every minute, which was less
# than the queue of pages needed to use them once, and the API answered nobody for 25 minutes. A quick read (2 s) still holds 60 s.
SHARED_SLOW_READ = 4
SHARED_TIMES_READ = 15
SHARED_BUSY_MAX = 5 * 60
SHARED_MAX_SECONDS = 15 * 60   # an unchanged load is still read again after this: some answers over it depend on the day
# id(db) -> (good until, records, db, the collection's write count before the read, read at)
_SHARED: Dict[int, tuple] = {}
_SHARED_LOCKS: Dict[int, asyncio.Lock] = {}
# Called before a new shared load, so what a reader worked out over the old one (areastats.pages per_load) is let go first.
_ON_RELOAD: List[Callable[[], None]] = []


def configure(on_reload: Optional[Callable[[], None]] = None) -> None:
    """`on_reload`: drop whatever is kept from the previous shared load (app/wiring.py passes the page figures' reset)."""
    if on_reload is not None and on_reload not in _ON_RELOAD:
        _ON_RELOAD.append(on_reload)


class Store:
    def __init__(self, db, clock: Callable[[], datetime] = _utcnow):
        self.db = db
        self.items = db.get_collection(ITEMS)
        self.status = db.get_collection(STATUS)
        self.projects = db.get_collection(PROJECTS)
        self.trackers = db.get_collection(TRACKERS)
        self.tracker_rows = db.get_collection(TRACKER_REPORTS)
        self.clock = clock

    async def add_new(self, items: List[RawItem]) -> int:
        """Insert items whose id is not stored yet; returns how many were new."""
        added = 0
        for it in items:
            if await self.items.find_one({"_id": it.id}):
                continue
            now = self.clock()
            try:
                await self.items.insert_one({"_id": it.id, "status": "new", "raw": to_doc(it), "created_at": now, "updated_at": now,
                                             "history": [{"at": now, "status": "new", "note": ""}]})
            except Exception as e:  # a concurrent insert of the same id (DuplicateKeyError): treat as already present
                if "duplicate" not in f"{type(e).__name__} {e}".lower():
                    raise
                continue
            added += 1
        return added

    async def get(self, id: str) -> Optional[dict]:
        return await self.items.find_one({"_id": id})

    async def next_batch(self, status: str, limit: int) -> List[dict]:
        return await self.items.find({"status": status}).sort("created_at", 1).limit(limit).to_list(limit)

    async def move(self, id: str, status: str, note: str = "", **fields) -> None:
        now = self.clock()
        await self.items.update_one({"_id": id}, {"$set": {**fields, "status": status, "updated_at": now},
                                                  "$push": {"history": {"at": now, "status": status, "note": note}}})

    async def update(self, id: str, **fields) -> None:
        """Set fields on an item without changing its status or history (card paths, publish bookkeeping)."""
        await self.items.update_one({"_id": id}, {"$set": {**fields, "updated_at": self.clock()}})

    async def update_raw(self, id: str, text: str, url: Optional[str] = None) -> None:
        """Replace the stored raw text, and the url when the reader found the publisher's own behind a Google News link; status and
        history are untouched."""
        doc = await self.items.find_one({"_id": id})
        if doc is None:
            return
        await self.items.update_one({"_id": id}, {"$set": {"raw": {**doc["raw"], "text": text, **({"url": url} if url else {})}, "updated_at": self.clock()}})

    async def queue(self, limit: int = 50) -> List[dict]:
        return await self.items.find({"status": "pending_review"}).sort("updated_at", -1).limit(limit).to_list(limit)

    async def by_status(self, statuses: List[str], limit: int = 50) -> List[dict]:
        """Items in any of `statuses`, most recently changed first (the owner's Scheduled, Published and Rejected lists)."""
        return await self.items.find({"status": {"$in": list(statuses)}}).sort("updated_at", -1).limit(limit).to_list(limit)

    async def insert_item(self, doc: dict) -> bool:
        """Insert a ready-made item (the weekly digest); False when that id already exists."""
        if await self.items.find_one({"_id": doc["_id"]}):
            return False
        try:
            await self.items.insert_one(doc)
        except Exception as e:
            if "duplicate" not in f"{type(e).__name__} {e}".lower():
                raise
            return False
        return True

    async def recent_done(self, since: datetime, limit: int = 200) -> List[dict]:
        """Items approved, scheduled or published, newest first (the digest keeps those from the last week; the window is applied by the caller)."""
        return await self.items.find({"status": {"$in": ["approved", *DONE]}, "updated_at": {"$gte": since}}).sort("updated_at", -1).limit(limit).to_list(limit)

    async def public(self, limit: int = 20) -> List[dict]:
        """Items shown on the public news page: approved, scheduled or published, newest first."""
        return await self.items.find({"status": {"$in": ["approved", *DONE]}}).sort("updated_at", -1).limit(limit).to_list(limit)

    async def public_without_wide(self, limit: int = 20) -> List[dict]:
        """Public items with social cards but no wide card for the site yet (drawn before 2026-11-15), newest first. An item
        whose wide card was tried holds `card.web` ("" when it could not be drawn) and is not listed again."""
        q = {"status": {"$in": ["approved", *DONE]}, "card.fb": {"$exists": True}, "card.web": {"$exists": False}}
        return await self.items.find(q).sort("updated_at", -1).limit(limit).to_list(limit)

    async def set_card(self, id: str, card: dict) -> None:
        """Replace the card paths without moving `updated_at`: the public list is newest first by it, and an old story given its
        wide card must not come back to the top of /news."""
        await self.items.update_one({"_id": id}, {"$set": {"card": card}})

    async def counts(self) -> Dict[str, int]:
        return {s: await self.items.count_documents({"status": s}) for s in STATUSES}

    async def kept_since(self, since: datetime, limit: int = 3000) -> List[dict]:
        """Items collected at or after `since` that the filter kept (any status past it), with what places.keys reads, for the
        newsroom status's count by zone."""
        fields = {"status": 1, "relevance": 1, "draft.title": 1, "draft.format": 1, "digest.kind": 1, "facts": 1, "raw.title": 1}
        q = {"created_at": {"$gte": since}, "status": {"$nin": ["new", "dropped"]}}
        return await self.items.find(q, fields).to_list(limit)

    async def posted_docs_since(self, since: datetime, limit: int = 500) -> List[dict]:
        """Items scheduled or published at or after `since`, with what places them (the fair zone order of the next post)."""
        return await self.items.find({"status": {"$in": list(DONE)}, "published_at": {"$gte": since}},
                                     {"relevance": 1, "draft.title": 1, "draft.format": 1, "digest.kind": 1, "facts": 1,
                                      "raw.title": 1}).to_list(limit)

    async def published_since(self, since: datetime) -> int:
        """Items scheduled or published at or after `since` (for the daily cap)."""
        return await self.items.count_documents({"status": {"$in": list(DONE)}, "published_at": {"$gte": since}})

    async def live_titles(self, exclude_id: str, limit: int = 300) -> list:
        """Titles of items already accepted and still in play (not new, dropped, rejected or failed), for spotting the same story from
        another publisher. Items still waiting for the filter do not count: otherwise the first report of a batch is dropped for a
        later one, and the story is kept from whichever report came last, often a Google News item whose page cannot be read.
        Now the first report collected wins (publisher feeds are collected before Google News) and research finds the others."""
        docs = await self.items.find({"status": {"$nin": ["new", "dropped", "rejected", "failed"]}}).to_list(limit)
        return [(d.get("raw") or {}).get("title", "") for d in docs if d["_id"] != exclude_id]

    async def recent_raw(self, exclude_id: str, since: datetime, limit: int = 400) -> List[RawItem]:
        """Items collected since `since` (any status, so the reports the filter set aside as the same story are included), as RawItems,
        for the research stage to find other publishers' reports of a story."""
        docs = await self.items.find({"created_at": {"$gte": since}}).to_list(limit)
        out = []
        for d in docs:
            raw = d.get("raw")
            if d["_id"] == exclude_id or not isinstance(raw, dict) or not raw.get("title"):
                continue
            try:
                out.append(RawItem(**raw))
            except TypeError:  # a hand-made item (digest, roundup) is not a report
                continue
        return out

    async def desk_items(self, limit: int = 2000) -> List[dict]:
        """Every story the desk wrote from our records (desk.py), for what they already told."""
        return await self.items.find({"kind": "data"}, {"desk": 1}).to_list(limit)

    async def desk_written_since(self, stories, since: datetime) -> int:
        """Desk stories of these kinds written at or after `since` (its daily cap)."""
        return await self.items.count_documents({"kind": "data", "desk.story": {"$in": list(stories)}, "created_at": {"$gte": since}})

    async def add_correction(self, id: str, correction: dict) -> None:
        """Append a correction ({date, text, at}) to a story; its `updated_at` moves, as the page now says something new."""
        now = self.clock()
        await self.items.update_one({"_id": id}, {"$push": {"corrections": correction}, "$set": {"updated_at": now, "corrected_at": now}})

    async def corrected(self, limit: int = 50) -> List[dict]:
        """Stories with a correction, the latest corrected first (the site's corrections log)."""
        return await self.items.find({"corrected_at": {"$exists": True}}).sort("corrected_at", -1).limit(limit).to_list(limit)

    async def set_run(self, **fields) -> None:
        """Runner bookkeeping (last_run_at, last_error, ...); a single document."""
        await self.set_mark("runner", **fields)

    async def get_run(self) -> dict:
        return await self.get_mark("runner")

    async def set_mark(self, name: str, **fields) -> None:
        """Set fields on one bookkeeping document in newsroom_status (the runner's, the area sweep's place)."""
        key = {"_id": name}
        if await self.status.find_one(key):
            await self.status.update_one(key, {"$set": fields})
            return
        try:
            await self.status.insert_one({**key, **fields})
        except Exception:  # lost a race with another writer
            await self.status.update_one(key, {"$set": fields})

    async def get_mark(self, name: str) -> dict:
        return await self.status.find_one({"_id": name}) or {}

    # --- project register -----------------------------------------------------------------------------------------------

    async def record_projects(self, records: List[dict]) -> Dict[str, int]:
        """Insert or refresh register records (from register.records) by registration number: never two documents for one
        project. `first_seen` is set once; everything else is what MahaRERA said when we last read it."""
        out = {"new": 0, "updated": 0}
        for r in records:
            key = {"_id": r["regno"]}
            have = await self.projects.find_one(key)
            if have is None:
                try:
                    await self.projects.insert_one({**key, **r, "first_seen": r["checked_at"], "news": []})
                    out["new"] += 1
                    continue
                except Exception as e:  # inserted meanwhile by another run: refresh it instead
                    if "duplicate" not in f"{type(e).__name__} {e}".lower():
                        raise
            if (have or {}).get("locality_from") in PLACED and r.get("locality_from") != "checked by hand":
                # placed by where it is (areastats.placement) or by what the sources say (areastats.placecheck): the pincode does
                # not move it back; a hand placement still wins
                r = {k: v for k, v in r.items() if k not in ("locality", "locality_from", "pune_place", "pune_place_name")}
            await self.projects.update_one(key, {"$set": r})
            out["updated"] += 1
        return out

    async def project(self, regno: str) -> Optional[dict]:
        return await self.projects.find_one({"_id": regno})

    async def projects_in(self, areas: List[str], limit: int = 500) -> List[dict]:
        # a story's areas are Pune places (places.py): an area of ours matches by locality, any other place by pune_place
        return await self.projects.find({"$or": [{"locality": {"$in": list(areas)}}, {"pune_place": {"$in": list(areas)}}]}).to_list(limit)

    async def projects_at(self, place: str, limit: int = 1000) -> List[dict]:
        """The records of one Pune place (`pune_place`), for places outside our areas."""
        return await self.projects.find({"pune_place": place}).to_list(limit)

    async def all_projects(self, limit: int = 20000) -> List[dict]:
        """Every register record (a few thousand at most: our areas only), for the area stats and the relabel pass."""
        return await self.projects.find({}).to_list(limit)

    async def known_regnos(self, limit: int = 20000) -> set:
        """Every registration number in the register, read as numbers only: callers that only ask "do we have it?" used to read
        all ~13k whole records (~280 MB in Python) for it, one more copy in the newsroom worker's memory each time."""
        return {d.get("regno") or d["_id"] for d in await self.projects.find({}, {"regno": 1}).to_list(limit)}

    async def shared_projects(self) -> List[dict]:
        """Every register record for the public pages, READ-ONLY: one load shared by all requests for SHARED_SECONDS. A load is
        ~13k records (~1.8 s of CPU on the VM); a burst of page views loading it once each starved the API (2026-10-20).
        When those seconds are up it is read again only if something was written to the register since (`_register_writes`): with
        crawlers on the site all day, every process read and indexed the same unchanged records once a minute (2026-12-23).
        Workers that change records keep using `all_projects`."""
        key = id(self.db)
        hit = _SHARED.get(key)
        if hit and hit[2] is self.db and hit[0] > time.monotonic():   # the db is held: its id cannot be reused
            return hit[1]
        lock = _SHARED_LOCKS.setdefault(key, asyncio.Lock())
        async with lock:   # one load for everyone waiting
            hit = _SHARED.get(key)
            if hit and hit[2] is self.db and hit[0] > time.monotonic():
                return hit[1]
            writes = await self._register_writes()   # before the read: a write during it counts as after
            now = time.monotonic()
            if hit and hit[2] is self.db and writes is not None and hit[3] == writes and now - hit[4] < SHARED_MAX_SECONDS:
                _SHARED[key] = (now + SHARED_SECONDS, *hit[1:])
                return hit[1]
            # Let the old load go before reading the new one: held through the read, two copies (~280 MB each) were alive at
            # once, and the conversations role, whose chat tools read this list, passed its memory limit (2026-12-05).
            hit = None
            _SHARED.pop(key, None)
            for release in _ON_RELOAD:
                release()
            docs = await self.all_projects()
            read_at = time.monotonic()
            took = read_at - now
            hold = SHARED_SECONDS if took < SHARED_SLOW_READ else min(SHARED_BUSY_MAX, SHARED_TIMES_READ * took)
            _SHARED[key] = (read_at + hold, docs, self.db, writes, read_at)
            return docs

    async def _register_writes(self) -> Optional[int]:
        """How many writes MongoDB has counted on the register, by any process ($collStats latencyStats: under 1 ms, it reads no
        record). None when it cannot say, which the caller takes as "changed"."""
        try:
            rows = await self.projects.aggregate([{"$collStats": {"latencyStats": {}}}]).to_list(1)
            return int(rows[0]["latencyStats"]["writes"]["ops"])
        except Exception:
            return None

    async def set_project(self, regno: str, **fields) -> None:
        """Set fields on one register record (details from MahaRERA's project API, a corrected locality)."""
        await self.projects.update_one({"_id": regno}, {"$set": fields})

    async def set_projects(self, regnos: List[str], **fields) -> None:
        """Set the same fields on several register records (a builder's logo on all of its projects, areastats.logos)."""
        if regnos:
            await self.projects.update_many({"_id": {"$in": list(regnos)}}, {"$set": fields})

    async def add_date_move(self, regno: str, move: dict) -> None:
        """Append one change of the filed completion date ({from, to, seen_at}) to the record's `completion_history`."""
        await self.projects.update_one({"_id": regno}, {"$push": {"completion_history": move}})

    async def projects_named_by(self, item_id: str, limit: int = 5) -> List[dict]:
        """The register records a news item was linked to (`link_news`): their numbers and page slugs, those with a page only."""
        docs = await self.projects.find({"news.item_id": item_id}, {"_id": 1, "page_slug": 1}).to_list(limit * 4)
        return [d for d in docs if d.get("page_slug")][:limit]

    async def link_news(self, regno: str, link: dict) -> bool:
        """Add a news item to a project's `news` once; False when it was already linked or the project is unknown."""
        doc = await self.projects.find_one({"_id": regno})
        if doc is None or any(n.get("item_id") == link["item_id"] for n in doc.get("news") or []):
            return False
        await self.projects.update_one({"_id": regno}, {"$push": {"news": link}})
        return True

    # --- trackers -------------------------------------------------------------------------------------------------------

    async def tracker_states(self) -> List[dict]:
        return await self.trackers.find({}).to_list(200)

    async def tracker_state(self, slug: str) -> Optional[dict]:
        return await self.trackers.find_one({"_id": slug})

    async def _tracker_set(self, slug: str, update: dict) -> None:
        key = {"_id": slug}
        if await self.trackers.find_one(key) is None:
            try:
                await self.trackers.insert_one({**key, "updates": []})
            except Exception as e:  # created meanwhile by another request
                if "duplicate" not in f"{type(e).__name__} {e}".lower():
                    raise
        await self.trackers.update_one(key, update)

    async def add_tracker_update(self, slug: str, update: dict) -> None:
        """The owner's new status line (trackers.check_update); it also counts as checked."""
        await self._tracker_set(slug, {"$push": {"updates": update}, "$set": {"checked_at": update["at"]}})

    async def set_tracker_checked(self, slug: str, at: datetime) -> None:
        """The owner read the new reports and the status still holds."""
        await self._tracker_set(slug, {"$set": {"checked_at": at}})

    async def set_tracker_suggestion(self, slug: str, suggestion: dict) -> None:
        """The model's suggested status for the reports in `for_ids` (trackers.suggest_due); `ok` is False when it failed the checks."""
        await self._tracker_set(slug, {"$set": {"suggestion": suggestion}})

    async def add_tracker_definition(self, slug: str, definition: dict, at: datetime) -> bool:
        """Save a tracker the owner added in Studio (topic_finder.add); False when that slug already has one."""
        have = await self.trackers.find_one({"_id": slug})
        if have is not None and have.get("definition"):
            return False
        await self._tracker_set(slug, {"$set": {"definition": definition, "defined_at": at, "checked_at": at}})
        return True

    async def add_tracker_report(self, row: dict) -> bool:
        """Attach one report to one tracker once; False when it was already attached."""
        if await self.tracker_rows.find_one({"_id": row["_id"]}):
            return False
        try:
            await self.tracker_rows.insert_one(row)
        except Exception as e:
            if "duplicate" not in f"{type(e).__name__} {e}".lower():
                raise
            return False
        return True

    async def tracker_reports(self, slug: str, limit: int = 300) -> List[dict]:
        """A tracker's reports, newest first."""
        return await self.tracker_rows.find({"slug": slug}).sort("date", -1).limit(limit).to_list(limit)

    async def hide_tracker_report(self, slug: str, item_id: str, hidden: bool) -> bool:
        res = await self.tracker_rows.update_one({"_id": f"{slug}|{item_id}"}, {"$set": {"hidden": hidden}})
        return bool(getattr(res, "matched_count", getattr(res, "modified_count", 1)))
