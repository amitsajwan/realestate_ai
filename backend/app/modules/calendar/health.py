"""Posting's row on Studio's Health."""
from typing import Dict, List

from app.platform.components import Round, iso, run_status, runner_row
from app.platform.meta_graph.config import load as load_social

from .config import load


async def rows(r: Round) -> List[Dict]:
    run = await run_status(r.db, "calendar_status")
    posting = runner_row("posting", "Posting", load().enabled, r.controls.get("posting_paused"), run,
                         "Set CALENDAR_ENABLED=true on the server",
                         " (practice mode: nothing is sent)" if load_social().dry_run else "")
    return [{**posting, "last_run_at": iso(run.get("last_run_at"))}]
