"""The server's own Health rows (AI, disk, memory, robots.txt, the background loops), each with plain-English fix text. Every other
row lives with the module it is about, in its `health.py`; admin/watch.py gathers them all (docs/plan/system-health.md).

Never returns tokens or phone numbers. The names re-exported below are where the moved rows used to be.
"""
import time
from datetime import datetime
from typing import Awaitable, Callable, Dict, List, Optional

from app.modules.areastats.health import (desk_row, from_above_row, impressions_row, pictures_row, reading_row,  # noqa: F401
                                          search_row)
from app.modules.communities.health import articles_row
from app.modules.newsroom.health import trackers_row  # noqa: F401
from app.modules.seo.health import freshness_row, index_rows, page_check_row  # noqa: F401
from app.modules.social.health import youtube_row  # noqa: F401
from app.platform import heartbeats
from app.platform.components import BAD, OK, WARN, ago, iso, loop_row, row  # noqa: F401

AI_TTL_S = 600  # the AI ping is cached for 10 minutes
_ai_cache: Dict = {}


async def default_ai_ping() -> Dict:
    """One tiny call to the configured provider (default_llm)."""
    from app.platform.llm import default_llm
    llm = default_llm()
    if llm is None:
        return {"ok": False, "configured": False}
    try:
        out = await llm.text("You are a health check. Answer with the single word OK.", "Say OK", 15)
    except Exception:
        out = None
    return {"ok": bool(out), "configured": True}


async def ai_status(ping: Callable[[], Awaitable[Dict]] = default_ai_ping, clock: Callable[[], float] = time.time,
                    ttl: float = AI_TTL_S) -> Dict:
    now = clock()
    if _ai_cache.get("at") is not None and now - _ai_cache["at"] < ttl:
        return _ai_cache["value"]
    try:
        value = await ping()
    except Exception:
        value = {"ok": False, "configured": True}
    value = {**value, "checked_at": iso(datetime.utcnow())}
    _ai_cache.update(at=now, value=value)
    return value


def ai_row(ai: Dict) -> Dict:
    if not ai.get("configured", True):
        return (row("ai", "AI", BAD, "No AI provider is set up", "Run deploy/gcp/ai_connect.ps1 to add an AI key"))
    elif ai.get("ok"):
        return (row("ai", "AI", OK, "Answering"))
    else:
        return (row("ai", "AI", BAD, "Not answering right now", "Check the key and the daily limit (deploy/gcp/ai_connect.ps1); checked again in 10 minutes"))


def seo_rows(*, articles_on: bool = False, articles: Optional[dict] = None, **marks) -> List[Dict]:
    """The rows the seo and communities modules split between them (seo.health.index_rows, communities.health.articles_row)."""
    return index_rows(**marks) + [articles_row(articles_on, articles)]


LOOP_GRACE_S = 30 * 60   # a loop is late only past twice its interval AND this: a reading round runs up to 15 minutes, a deploy
                         # restarts every container, and an alarm that cries wolf is one nobody reads


def loops_row(beats: Dict[str, dict], intervals: Dict[str, Optional[float]], now: datetime) -> Dict:
    """Every background loop the worker runs (`app.worker.expected_intervals`, passed in: no module imports the worker): BAD when
    one has stopped or has failed every round for an hour. A stopped loop fails quietly, so this is the row that says so."""
    stopped, failing = [], []
    for name, interval in sorted(intervals.items()):
        if interval is None:
            continue
        beat, age = beats.get(name), heartbeats.age_s(beats.get(name), now)
        if age is None or age > max(2 * interval, LOOP_GRACE_S):
            stopped.append(f"{name} ({ago(age)})" if age is not None else f"{name} (never ran)")
            continue
        err_at, ok_at = heartbeats._aware((beat or {}).get("last_error_at")), heartbeats._aware((beat or {}).get("last_ok_at"))
        if err_at and (not ok_at or (err_at > ok_at and (now - ok_at).total_seconds() > LOOP_GRACE_S * 2)):
            failing.append(f"{name}: {str(beat.get('last_error') or '')[:60]}")
    on = sum(1 for v in intervals.values() if v is not None)
    if stopped or failing:
        text = "; ".join(filter(None, [("Stopped: " + ", ".join(stopped)) if stopped else "",
                                       ("Failing: " + "; ".join(failing)) if failing else ""]))
        return row("loops", "Background loops", BAD, text,
                    "On the VM: sudo docker ps (is the container up?), then sudo docker logs <container> --since 2h")
    return row("loops", "Background loops", OK, f"All {on} running")


DISK_WARN_PCT = 80   # the server's disk: told on the owner's phones from here (ALARM_WARN), with room left to act
DISK_BAD_PCT = 90


def disk_row(used: Optional[int], total: Optional[int]) -> Dict:
    """The server's disk, as every container sees it (Docker's layers sit on the VM's root disk). The site's kept pages filled it
    to 92% in the 12 hours after the 2026-12-04 deploy; the VM's own health check said so only into a log nobody reads."""
    if not used or not total:
        return row("disk", "Server disk", WARN, "Could not read the disk")
    pct = round(100 * used / total)
    text = f"{pct}% full ({(total - used) / 2**30:.1f} GB free of {total / 2**30:.0f} GB)"
    fix = ("On the VM: sudo docker ps -s (a container's own size), sudo docker system df; "
           "the site's kept pages are capped by FRONTEND_PAGE_CACHE_MB")
    if pct >= DISK_BAD_PCT:
        return row("disk", "Server disk", BAD, text, fix)
    if pct >= DISK_WARN_PCT:
        return row("disk", "Server disk", WARN, text, fix)
    return row("disk", "Server disk", OK, text)


SWAP_WARN_BYTES = 2**30


def robots_blocks_site(text: str) -> bool:
    """Whether robots.txt keeps Googlebot off the whole site: 'Disallow: /' in the Googlebot group, or in * when there is none."""
    groups: Dict[str, List[str]] = {}
    agents: List[str] = []
    rules_seen = False
    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        field, value = (x.strip() for x in line.split(":", 1))
        field = field.lower()
        if field == "user-agent":
            if rules_seen:
                agents, rules_seen = [], False
            agents.append(value.lower())
            for a in agents:
                groups.setdefault(a, [])
        elif field in ("disallow", "allow"):
            rules_seen = True
            for a in agents:
                groups.setdefault(a, []).append(f"{field}:{value}")
    rules = groups.get("googlebot", groups.get("*", []))
    return "disallow:/" in rules and "allow:/" not in rules


def robots_row(status: Optional[int], text: str, watchdog: Optional[Dict] = None) -> Dict:
    """robots.txt loads and lets Googlebot in (fetched by the watch; the outside watchdog's last answer shown with it)."""
    outside = ""
    if watchdog and watchdog.get("at"):
        outside = f"; outside check {'OK' if watchdog.get('ok') else 'FAILED'} {watchdog.get('ago') or ''}".rstrip()
    fix = "Open https://avasetu.in/robots.txt; frontend/app/robots.ts writes it (docs/plan/seo-system.md)"
    if status != 200:
        return row("robots", "robots.txt", BAD, f"Did not load ({status or 'no answer'}){outside}", fix)
    if robots_blocks_site(text):
        return row("robots", "robots.txt", BAD, f"Blocks the whole site for Googlebot{outside}", fix)
    return row("robots", "robots.txt", OK, f"Loads and lets Google in{outside}")


def memory_row(swap_used: Optional[int], oom_kills_day: int) -> Dict:
    """Server memory: warn with over 1 GB of swap in use, bad after an out-of-memory kill in the last 24 hours (15 a day on 4 Dec)."""
    fix = "Studio assistant server_load, or on the VM: free -h; sudo dmesg | grep -i oom (docs/operator/OPERATOR_GUIDE.md)"
    swap = f"swap {swap_used / 2**30:.1f} GB in use" if swap_used is not None else "swap not readable"
    if oom_kills_day:
        return row("memory", "Server memory", BAD, f"{oom_kills_day} out-of-memory kill(s) in 24 hours; {swap}", fix)
    if swap_used is not None and swap_used > SWAP_WARN_BYTES:
        return row("memory", "Server memory", WARN, swap, fix)
    return row("memory", "Server memory", OK, swap)
