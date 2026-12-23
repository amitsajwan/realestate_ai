"""Background loop for the newsroom, like engage/runner.py. Started by the integrator from the app lifespan; idle unless NEWSROOM_ENABLED."""
import asyncio
import logging
from datetime import datetime, timezone

from app.core.database import get_database
from app.platform.controls import is_paused
from app.platform.heartbeats import heartbeat, note

from . import adapters, desk, digest, topic_finder, trackers
from .config import load
from .pipeline import default_stages, run_once
from .store import Store

log = logging.getLogger(__name__)
MAX_PASSES = 15
WIDE_PER_CYCLE = 20  # wide cards drawn per cycle for older public items (about a second each)


def load_sources(names) -> list:
    """Instances for the configured source names (see sources.build_sources)."""
    from .sources import build_sources
    return build_sources(list(names))


async def _weekly_digest(store: Store, stages: dict, now: datetime, counts: dict, auto_approve: bool = False) -> None:
    """Sunday from 18:00 IST: build the week's digest (once per week, only with at least two stories). It has passed the check by
    then; with auto-approve on it goes out like any other checked item, else it waits for the owner."""
    if not digest.is_due(now):
        return
    try:
        built = await digest.build(store, now, stages.get("check"), stages.get("cards"))
        counts["digest"] = 1 if built else 0
        if built and auto_approve:
            await store.move(built["_id"], "approved", "auto-approved: weekly digest passed the checks")
    except Exception as e:
        log.exception("newsroom: digest failed")
        note("weekly digest", e)


async def _desk(store: Store, stages: dict, llm, now: datetime, cfg, counts: dict) -> None:
    """Stories from our own records (desk.py): the week's numbers on Monday morning, launches and filed dates moved up to
    NEWSROOM_DATA_DAILY_CAP a day. Checked like every story; auto-approved as a checked report is. Never holds the newsroom back."""
    if not getattr(cfg, "data_stories", False):
        return
    try:
        got = await desk.run(store, llm, stages["check"], now, cfg.data_daily_cap, stages.get("cards"), cfg.auto_approve)
        counts.update(got)
    except Exception as e:
        log.exception("newsroom: desk failed")
        note("data stories", e)


async def _area_records(store: Store, stages: dict, cfg, counts: dict) -> None:
    """A gentle step that keeps the project register complete for the area stats (areastats.refresh): only while MahaRERA
    is one of our sources, and never holding the newsroom back."""
    if "maharera" not in cfg.sources:
        return
    try:
        from app.modules.agentprojects.maharera import (make_fetch, make_fetch_complaints, make_fetch_extensions,
                                                         make_fetch_status)
        from app.modules.areastats import refresh
        # MahaRERA's open extensions and complaints answers too (aggregate complaint counts shown, no names or text)
        counts["areas"] = await refresh.step(store, stages["get"], make_fetch(), datetime.now(timezone.utc),
                                             fetch_status=make_fetch_status(), fetch_extensions=make_fetch_extensions(),
                                             fetch_complaints=make_fetch_complaints())
    except Exception as e:
        log.exception("newsroom: area records failed")
        note("area records", e)


async def _wide_cards(store: Store, counts: dict) -> None:
    """Stories already on the site were drawn before the wide (1200x675) picture existed: draw it for a few each cycle until
    every public item has one (adapters.wide_cards). Never holds the newsroom back."""
    try:
        counts["wide"] = await adapters.wide_cards(store, WIDE_PER_CYCLE)
    except Exception as e:
        log.exception("newsroom: wide cards step failed")
        note("wide cards", e)


async def _track(store: Store, llm, now: datetime, counts: dict, auto: bool = True) -> None:
    """Attach the newly collected reports to the trackers they are about (trackers.py), whatever the filter made of them, ask the
    model for a suggested status where new reports wait, and with NEWSROOM_TRACKER_AUTO on put the checked ones live (a line
    that says it opened, or a move to the last stage, still waits for the owner). Once a week the topic finder looks for
    subjects no tracker follows yet (topic_finder.py)."""
    try:
        counts["tracked"] = await trackers.attach_new(store, now)
        counts["suggested"] = await trackers.suggest_due(store, llm, now)
        if auto:
            counts["tracker_updates"] = await trackers.apply_due(store, now)
    except Exception as e:
        log.exception("newsroom: trackers step failed")
        note("trackers", e)
    try:
        counts["topics_found"] = await topic_finder.find_due(store, llm, now)
    except Exception as e:
        log.exception("newsroom: topic finder failed")
        note("topic finder", e)


async def cycle(store: Store, cfg, hb=None) -> dict:
    """One guarded cycle; records last_run_at / last_error. Never raises except cancellation."""
    now = datetime.now(timezone.utc)
    try:
        try:   # the Studio-added trackers, so the filter and the Google News searches know them this cycle
            await trackers.refresh(store, force=True)
        except Exception:
            log.exception("newsroom: trackers refresh failed")
        stages = default_stages()
        stages["get"] = adapters.make_fetcher()
        sources, publisher, llm = load_sources(cfg.sources), adapters.SocialPublisher(checker=stages["check"], db=store.db), adapters.default_llm()
        counts = await run_once(store, sources, stages, publisher, llm, now, cfg)
        for _ in range(MAX_PASSES - 1):  # each pass handles a small batch per stage: keep going while there is work
            if not (counts.get("filter") or counts.get("extract") or counts.get("draft") or counts.get("check")):
                break
            more = await run_once(store, [], stages, publisher, llm, datetime.now(timezone.utc), cfg)
            counts = {k: counts.get(k, 0) + more.get(k, 0) for k in set(counts) | set(more)}
        await _track(store, llm, now, counts, getattr(cfg, "tracker_auto", True))
        await _wide_cards(store, counts)
        await _weekly_digest(store, stages, now, counts, cfg.auto_approve)
        await _desk(store, stages, llm, now, cfg, counts)
        await _area_records(store, stages, cfg, counts)
        await store.set_run(last_run_at=now, last_error=None, last_counts=counts)
        return counts
    except asyncio.CancelledError:
        raise
    except Exception as e:
        log.exception("newsroom: cycle failed")
        if hb is not None:
            hb.failed(e)
        try:
            from app.platform.meta_graph.publisher import sanitize
            await store.set_run(last_run_at=now, last_error=sanitize(f"{type(e).__name__}: {e}"))
        except Exception:
            pass
        return {}


async def loop() -> None:
    log.info("newsroom: loop started")
    while True:
        cfg = load()
        try:
            async with heartbeat("newsroom", get_database, on=cfg.enabled) as hb:
                if cfg.enabled and await is_paused(get_database(), "news_paused"):
                    log.info("newsroom: paused by owner, cycle skipped")
                elif cfg.enabled:
                    counts = await cycle(Store(get_database()), cfg, hb)
                    if counts:
                        log.info("newsroom: cycle done %s", counts)
        except asyncio.CancelledError:
            raise
        except Exception:  # never let one bad cycle stop the loop
            log.exception("newsroom: loop error")
        await asyncio.sleep(cfg.interval_s)
