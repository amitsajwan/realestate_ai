"""Posting's row on Studio's Health."""
from datetime import timedelta
from typing import Dict, List

from app.platform.components import Component, Round, iso, run_status, runner_row
from app.platform.meta_graph.config import load as load_social

from .config import load

COMPONENTS = (
    # a reel is drawn on Cloud Run on the VM's word (render_dispatch), or by the media role's own three loops
    Component("posting", "Posting", "content", needs=("facebook", "instagram"), loops=("calendar",), quiet_after=timedelta(days=3)),
    Component("reels", "Reels", "content", needs=("gemini",),
              loops=("render_dispatch", "calendar_reels", "listing_reels", "marketing_runs")),
)


async def rows(r: Round) -> List[Dict]:
    run = await run_status(r.db, "calendar_status")
    posting = runner_row("posting", "Posting", load().enabled, r.controls.get("posting_paused"), run,
                         "Set CALENDAR_ENABLED=true on the server",
                         " (practice mode: nothing is sent)" if load_social().dry_run else "")
    last = await r.db.get_collection("content_calendar").find_one({"status": "published"}, sort=[("published_at", -1)])
    return [{**posting, "last_run_at": iso(run.get("last_run_at")), "last_output_at": (last or {}).get("published_at")}]
