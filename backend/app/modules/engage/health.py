"""Facebook, Instagram and Comments on Studio's Health, from `engage_status` (the Meta token's last check per channel)."""
from typing import Dict, List, Optional

from app.platform.components import BAD, OK, WARN, Component, Round, iso, row, runner_row
from app.platform.meta_graph.config import load as load_social

from .config import load

COMPONENTS = (
    Component("facebook", "Facebook", "services"),
    Component("instagram", "Instagram", "services"),
    Component("comments", "Comments", "buyers", needs=("facebook", "ai"), loops=("engage",)),
)


def meta_row(key: str, label: str, configured: bool, state: Optional[dict]) -> Dict:
    if not configured:
        return row(key, label, WARN, f"{label} is not connected yet", "Run deploy/gcp/meta_connect.ps1 to connect the Page")
    if not state:
        return row(key, label, WARN, "Connected, not checked yet", "It is checked when the comment assistant runs")
    if state.get("reconnect"):
        return row(key, label, BAD, f"{label} disconnected: Meta rejected our token",
                    "Run deploy/gcp/meta_connect.ps1 to reconnect (docs/META_SETUP.md)")
    if not state.get("ok"):
        return row(key, label, BAD, f"{label} check failed (Meta error {state.get('code') or '?'})",
                    "Try again later; if it stays red, run deploy/gcp/meta_connect.ps1")
    return row(key, label, OK, "Connected")


async def meta_status(db) -> Dict[str, Optional[dict]]:
    out = {}
    for ch in ("facebook", "instagram"):
        d = await db.get_collection("engage_status").find_one({"_id": ch})
        out[ch] = {"ok": bool(d.get("ok")), "reconnect": bool(d.get("reconnect")), "code": d.get("code"),
                   "checked_at": d.get("checked_at")} if d else None
    return out


async def rows(r: Round) -> List[Dict]:
    social, cfg, meta = load_social(), load(), await meta_status(r.db)
    run = {"last_run_at": max([s.get("checked_at") for s in meta.values() if s and s.get("checked_at")], default=None)}
    comments = runner_row("comments", "Comments", cfg.enabled and bool(cfg.page_id), r.controls.get("comments_paused"), run,
                          "Set ENGAGE_ENABLED=true on the server", " (practice mode: replies not posted)" if cfg.dry_run else "")
    return [meta_row("facebook", "Facebook", social.configured("facebook_page"), meta.get("facebook")),
            meta_row("instagram", "Instagram", social.configured("instagram"), meta.get("instagram")),
            {**comments, "last_run_at": iso(run["last_run_at"])}]
