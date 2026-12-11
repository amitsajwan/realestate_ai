"""Many projects enriched at once on Cloud Run, pages refreshed as each one finishes (owner 2026-12-11: "lets use google run for
faster turnaround"; docs/plan/project-identity-pipeline.md, "How it runs").

The VM loop (areastats.enrich.loop) takes one project every few minutes: about 7 hot projects per 25 minutes. Each project's round
is independent of the others, so the same round (`enrich.enrich_one`) runs for several projects side by side in the Cloud Run
Job "enricher" (the backend image, `python -m app.worker --enrich-drain`), the way reels are drawn by the renderer:

  queue     `enrich_batch` {_id: regno, state: queued|claimed|done|failed, priority, by, at, claimed_at, tries, note}; filled by
            `add` (hot projects first, then projects buyers asked about, then the rest by the caller's priority).
  drain     the job's whole life: `parallel` workers each claim the next project (highest priority, oldest first; a claim
            older than CLAIM_STALE is a cut job's and is taken again), run its round under the round's time limit, mark it done
            or failed, and take the next; the job exits once nothing is claimable for IDLE_CHECKS rounds.
  dispatch  the "enrich_dispatch" loop on the VM (worker role `dispatch`): when the queue has work and no execution runs, it
            starts the job.
The model spend is the same Mongo-metered budget as the VM loop's (areastats.budget), so the daily caps hold whatever runs.
A round's writes mark the page changed and the page rebuild loop (seo.rebuild) remakes it within minutes.
Off: ENRICH_BATCH=off; the queue is left alone and the VM loop works as before.
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable, Iterable, Optional

import httpx
from motor.motor_asyncio import AsyncIOMotorClient

from app.core.config import settings
from app.core.database import get_database
from app.modules.newsroom.store import Store
from app.platform import cloudrun
from app.platform.heartbeats import heartbeat

from . import budget, enrich, hot

log = logging.getLogger(__name__)

QUEUE = "enrich_batch"
CLAIM_STALE = timedelta(minutes=30)
MAX_TRIES = 3
IDLE_CHECKS, IDLE_WAIT_S = 3, 20.0
DISPATCH_EVERY_S = 30.0
MAX_RUN = timedelta(hours=7)         # the job's own limit is 6 hours
HOT, ASKED, REST = 30, 20, 10        # priorities: hot projects, projects a buyer asked about, the rest

Round = Callable[[str], Awaitable[dict]]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _naive(d: datetime) -> datetime:
    return d.replace(tzinfo=None) if d.tzinfo else d


async def add(db, regnos: Iterable[str], now: datetime, priority: int = REST, by: str = "batch") -> int:
    """Queue projects; one already waiting keeps its place unless this asks with a higher priority. -> how many were queued."""
    coll, n = db.get_collection(QUEUE), 0
    for regno in dict.fromkeys(r for r in regnos if r):
        kept = await coll.find_one({"_id": regno})
        if kept and kept.get("state") in ("queued", "claimed") and int(kept.get("priority") or 0) >= priority:
            continue
        body = {"state": "queued", "priority": priority, "by": by, "at": _naive(now), "tries": 0, "note": None}
        if kept:
            await coll.update_one({"_id": regno}, {"$set": body})
        else:
            await coll.insert_one({"_id": regno, **body})
        n += 1
    return n


async def fill_hot(db, now: datetime, limit: int = 200) -> int:
    """Queue the hottest projects worth a model (enrich.worth_model), hottest first. -> how many were queued."""
    docs = await Store(db).all_projects()
    docs = [d for d in docs if int(d.get("hot_score") or 0) >= hot.HOT_MIN and d.get("page_slug") and enrich.worth_model(d)]
    docs.sort(key=lambda d: -int(d.get("hot_score") or 0))
    return await add(db, [d.get("regno") or d["_id"] for d in docs[:limit]], now, HOT, "hot")


async def waiting(db, now: Optional[datetime] = None) -> int:
    """Projects a worker could take now."""
    stale = _naive(now or _now()) - CLAIM_STALE
    return await db.get_collection(QUEUE).count_documents(
        {"$or": [{"state": "queued"}, {"state": "claimed", "claimed_at": {"$lt": stale}, "tries": {"$lt": MAX_TRIES}}]})


async def claim(db, now: datetime) -> Optional[str]:
    """The next project, taken by this worker alone (one atomic update)."""
    stale = _naive(now) - CLAIM_STALE
    got = await db.get_collection(QUEUE).find_one_and_update(
        {"$or": [{"state": "queued"}, {"state": "claimed", "claimed_at": {"$lt": stale}, "tries": {"$lt": MAX_TRIES}}]},
        {"$set": {"state": "claimed", "claimed_at": _naive(now)}, "$inc": {"tries": 1}},
        sort=[("priority", -1), ("at", 1)])
    return got["_id"] if got else None


async def finish(db, regno: str, now: datetime, ok: bool, note: str = "") -> None:
    await db.get_collection(QUEUE).update_one({"_id": regno}, {"$set": {"state": "done" if ok else "failed",
                                                                         "done_at": _naive(now), "note": note[:300]}})


async def enrich_round(db, regno: str) -> dict:
    """One project's round, as the VM loop runs it for an urgent project: every step, the model within today's budget."""
    now, store = _now(), Store(db)
    doc = await store.projects.find_one({"_id": regno}) or await store.projects.find_one({"regno": regno})
    if doc is None:
        return {"ok": False, "note": "no such record"}
    llm = await budget.reader(db, now)
    try:
        out = await asyncio.wait_for(enrich.enrich_one(store, doc, llm, now, urgent=True), enrich.ROUND_SECONDS)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        out = await enrich.failed_round(store, doc, now, e)
        return {"ok": False, "note": f"{type(e).__name__}: {e}"[:300], **{k: v for k, v in (out or {}).items() if k == "score"}}
    return {"ok": True, "note": str((out or {}).get("score") or "")}


async def drain(db, parallel: int, run: Optional[Round] = None) -> int:
    """The job's whole life. -> projects done."""
    run = run or (lambda regno: enrich_round(db, regno))
    done = 0

    async def worker(n: int) -> None:
        nonlocal done
        idle = 0
        while idle < IDLE_CHECKS:
            regno = await claim(db, _now())
            if regno is None:
                idle += 1
                await asyncio.sleep(IDLE_WAIT_S)
                continue
            idle = 0
            try:
                out = await run(regno)
            except Exception as e:
                log.exception("batch: %s failed", regno)
                out = {"ok": False, "note": f"{type(e).__name__}: {e}"}
            await finish(db, regno, _now(), bool(out.get("ok")), str(out.get("note") or ""))
            done += 1
            log.info("batch: worker %d finished %s (%s)", n, regno, out.get("note"))

    await asyncio.gather(*(worker(i) for i in range(max(1, parallel))))
    log.info("batch: queue empty after %d project(s); exiting", done)
    return done


async def dispatch_once(db, client: httpx.AsyncClient, cfg: enrich.Config) -> Optional[str]:
    """Start the job when projects wait and none runs. -> the execution started, or None."""
    if not cfg.batch_on or not await waiting(db):
        return None
    tok = await cloudrun.token(client)
    if await cloudrun.running(client, tok, cfg.batch_job, _now(), MAX_RUN):
        return None
    name = await cloudrun.start(client, tok, cfg.batch_job)
    log.info("batch: started %s for %d waiting project(s)", name, await waiting(db))
    return name


async def dispatch_loop(get_db: Optional[Callable[[], object]] = None) -> None:
    """The VM's `enrich_dispatch` loop (worker role `dispatch`)."""
    get_db = get_db or get_database
    async with httpx.AsyncClient() as client:
        while True:
            try:
                async with heartbeat("enrich_dispatch", get_db):
                    await dispatch_once(get_db(), client, enrich.load())
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("batch: dispatch failed")
            await asyncio.sleep(DISPATCH_EVERY_S)


async def _main(argv) -> None:
    """`python -m app.modules.areastats.batch --hot [N]` or `--regno PR... PR...`: queue projects; the VM's dispatch loop starts the
    job within a minute."""
    client = AsyncIOMotorClient(settings.mongodb_url)
    db, now = client[settings.database_name], _now()
    if argv and argv[0] == "--hot":
        n = await fill_hot(db, now, int(argv[1]) if len(argv) > 1 else 200)
    elif argv and argv[0] == "--regno":
        n = await add(db, argv[1:], now, HOT, "hand")
    else:
        print("usage: --hot [N] | --regno PR... ")
        return
    print(f"queued {n}; waiting {await waiting(db, now)}")


if __name__ == "__main__":
    import sys
    asyncio.run(_main(sys.argv[1:]))
