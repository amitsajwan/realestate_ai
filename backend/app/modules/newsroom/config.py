"""Newsroom settings from the environment, read at call time. Safe defaults: off, slow, capped."""
import os
from dataclasses import dataclass
from typing import Tuple

from . import policy

TRUE = ("1", "true", "yes", "on")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _int(name: str, default: int) -> int:
    try:
        return int(_env(name) or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class NewsroomConfig:
    enabled: bool = False
    interval_s: int = 10800
    daily_cap: int = policy.DAILY_CAP
    sources: Tuple[str, ...] = ("publishers", "google_news", "maharera")
    owner_ids: Tuple[str, ...] = ()  # user ids allowed to review and approve; empty = superusers only
    read_articles: bool = False  # fetch the article page when a source gives only a headline and a line
    research: bool = True  # before writing: read the full report, other publishers' reports of the story, and our area guide
    tracker_auto: bool = True  # NEWSROOM_TRACKER_AUTO, on unless set false: a tracker's checked suggested status goes live by itself (trackers.apply_due; owner, 2026-11-28)
    data_stories: bool = True  # NEWSROOM_DATA_STORIES, on unless set false: stories from our own records (desk.py: launches, filed dates moved, the weekly numbers)
    data_daily_cap: int = 3  # NEWSROOM_DATA_DAILY_CAP: launch and date-moved stories written in any 24 hours (the weekly numbers come on top)
    analysis: bool = True  # NEWSROOM_ANALYSIS, on unless set false: a report about a place or a tracked road carries our own check (our_check.py)
    auto_approve: bool = False  # NEWSROOM_AUTO_APPROVE, on unless set false: a full report and the weekly digest that pass every check are published without the owner's review (owner, 2026-10-17 and 2026-11-15)


def load() -> NewsroomConfig:
    names = tuple(s.strip() for s in _env("NEWSROOM_SOURCES", "publishers,google_news,maharera").split(",") if s.strip())
    return NewsroomConfig(
        enabled=_env("NEWSROOM_ENABLED").lower() in TRUE,
        interval_s=max(60, _int("NEWSROOM_INTERVAL_SECONDS", 10800)),
        daily_cap=max(0, _int("NEWSROOM_DAILY_CAP", policy.DAILY_CAP)),
        sources=names,
        owner_ids=tuple(s.strip() for s in _env("NEWSROOM_OWNER_IDS").split(",") if s.strip()),
        read_articles=_env("NEWSROOM_READ_ARTICLES").lower() in TRUE,
        research=_env("NEWSROOM_RESEARCH", "true").lower() in TRUE,
        auto_approve=_env("NEWSROOM_AUTO_APPROVE", "true").lower() in TRUE,
        tracker_auto=_env("NEWSROOM_TRACKER_AUTO", "true").lower() in TRUE,
        data_stories=_env("NEWSROOM_DATA_STORIES", "true").lower() in TRUE,
        data_daily_cap=max(0, _int("NEWSROOM_DATA_DAILY_CAP", 3)),
        analysis=_env("NEWSROOM_ANALYSIS", "true").lower() in TRUE,
    )
