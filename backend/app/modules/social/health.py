"""The YouTube row on Studio's Health: what the publish ledger says of the last week's uploads."""
import logging
from datetime import timedelta, timezone
from typing import Dict, List, Optional

from app.platform import youtube_upload
from app.platform.components import BAD, OK, WARN, Component, Round, iso, row

from .distribution import youtube_summary

log = logging.getLogger(__name__)

COMPONENTS = (
    Component("youtube", "YouTube", "services"),
)

YOUTUBE_SIGN_IN_FIX = ("Run backend/scripts/youtube_token.py on a PC, signed in to the channel's Google account, and put the new "
                       "YOUTUBE_REFRESH_TOKEN in the VM's deploy/gcp/.env; the OAuth app must be 'In production' (Google Auth "
                       "Platform > Audience), or Google cancels the sign-in after 7 days")


def youtube_row(on: bool, ready: bool, privacy: str, s: Optional[Dict]) -> Dict:
    """Reels and news videos on our YouTube channel, the last 7 days. Red when uploads fail and none goes out, so the watch tells
    the owner the same day: from 22 Nov to 22 Dec 2026 all 149 failed on a cancelled sign-in with no row to show it."""
    label = "YouTube"
    if not on:
        return row("youtube", label, WARN, "Off: reels and news videos do not go to YouTube", "Set YOUTUBE_UPLOAD=on")
    if not ready:
        return row("youtube", label, BAD, "On, but a YouTube key is missing", YOUTUBE_SIGN_IN_FIX)
    if s is None:
        return row("youtube", label, WARN, "Could not read the uploads")
    sent, failed, err = s.get("sent", 0), s.get("failed", 0), str(s.get("last_error") or "")[:140]
    fix = YOUTUBE_SIGN_IN_FIX if "invalid_grant" in err or "token" in err else "See the media and newsroom worker logs"
    if failed and not sent:
        return row("youtube", label, BAD, f"{failed} uploads failed in 7 days and none went out: {err}", fix)
    if failed:
        return row("youtube", label, WARN, f"{sent} uploaded, {failed} failed in 7 days: {err}", fix)
    if privacy != "public":
        return row("youtube", label, WARN, f"Uploads go out {privacy}: nobody can find them", "Set YOUTUBE_PRIVACY=public")
    return {**row("youtube", label, OK, f"{sent} uploaded in 7 days"), "last_run_at": iso(s.get("last_sent_at"))}


async def rows(r: Round) -> List[Dict]:
    cfg = youtube_upload.load()
    try:
        s = await youtube_summary(r.db, r.now.astimezone(timezone.utc).replace(tzinfo=None) - timedelta(days=7)) if cfg.ready else None
    except Exception:
        log.exception("health: YouTube row not read")
        s = None
    return [{**youtube_row(cfg.on, cfg.ready, cfg.privacy, s), "last_output_at": (s or {}).get("last_sent_at")}]
