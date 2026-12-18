"""The AI call log (ARCHITECTURE §8): the gateway's call events (platform/llm.py, one per HTTP attempt) written to `llm_calls`.

What a row says: task (llm.TASK, None when the caller set none), kind (json / text / step), provider host, model, elapsed ms,
outcome (llm.OUTCOMES: ok, timeout, quota, http_error, bad_output, no_answer), HTTP status, the error's type, prompt and output
tokens when the provider reported them, and `call` / `chain` / `attempt`, which group the attempts of one call and of one
round-robin chain. Never the prompt or the answer: they can hold buyers' words. Rows expire after KEEP_DAYS (core/indexes.py).

Fire-and-forget and bounded: each event becomes one insert task on the running loop; with MAX_PENDING inserts still in flight
(Mongo slow or gone) new events are dropped and counted, so the log can never block, slow or fail the call it describes.
"""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Callable

from . import llm

log = logging.getLogger(__name__)

COLLECTION = "llm_calls"
KEEP_DAYS = 30
MAX_PENDING = 64


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Recorder:
    """The observer platform/llm.py calls. `get_db` is asked at each event (the API wires the gateway before its database is
    up); an event with no database, no running loop or a full queue is dropped."""

    def __init__(self, get_db: Callable[[], Any], clock: Callable[[], datetime] = _utcnow, max_pending: int = MAX_PENDING):
        self.get_db, self.clock, self.max_pending = get_db, clock, max_pending
        self.pending: set = set()
        self.dropped = 0

    def __call__(self, event: dict) -> None:
        if len(self.pending) >= self.max_pending:
            self._drop()
            return
        try:
            loop = asyncio.get_running_loop()
            db = self.get_db()
        except Exception:   # no loop, or the database is not up (a script, a test, startup): nothing to write to
            self.dropped += 1
            return
        if db is None:
            self.dropped += 1
            return
        task = loop.create_task(self._write(db, {**event, "at": self.clock()}))
        self.pending.add(task)
        task.add_done_callback(self.pending.discard)

    def _drop(self) -> None:
        self.dropped += 1
        if self.dropped % 100 == 1:   # said once in a while, not per call
            log.warning("llm_calls: %d events dropped so far, %d writes still waiting", self.dropped, len(self.pending))

    async def _write(self, db, doc: dict) -> None:
        try:
            await db.get_collection(COLLECTION).insert_one(doc)
        except Exception as e:
            log.info("llm_calls: row not written (%s)", type(e).__name__)


def install(get_db: Callable[[], Any]) -> Recorder:
    """Make every gateway call write its rows through a new recorder (startup, app/wiring.py); returns it."""
    recorder = Recorder(get_db)
    llm.observe(recorder)
    return recorder
