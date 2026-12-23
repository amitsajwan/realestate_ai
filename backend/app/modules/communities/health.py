"""The neighbourhood articles' row on Studio's Health (docs/plan/seo.md)."""
from typing import Dict, List, Optional

from app.platform.components import OK, WARN, Component, Round, row

from .discover import COLLECTION
from .runner import enabled

COMPONENTS = (
    Component("neighbourhoods", "Neighbourhood articles", "content", needs=("ai",), loops=("communities",)),
)


def articles_row(articles_on: bool, articles: Optional[dict]) -> Dict:
    a = articles or {}
    if not articles_on:
        return row("neighbourhoods", "Neighbourhood articles", WARN, "Off: the bot is not finding or writing neighbourhood pages",
                   "Set COMMUNITY_ARTICLES_ENABLED=true in the server settings (docs/plan/seo.md)")
    elif not a.get("found"):
        return row("neighbourhoods", "Neighbourhood articles", OK, "On, finding neighbourhoods on its first run")
    else:
        text = f"{a.get('published', 0)} published of {a['found']} neighbourhoods found"
        fix = f"Last one held back: {a['last_note']}" if a.get("last_note") else ""
        return row("neighbourhoods", "Neighbourhood articles", OK, text, fix)


async def rows(r: Round) -> List[Dict]:
    hoods = await r.db.get_collection(COLLECTION).find({}).to_list(None)
    held = sorted((d for d in hoods if not d.get("published") and d.get("write_notes")), key=lambda d: d.get("written_at"), reverse=True)
    return [articles_row(enabled(), {
        "found": len(hoods), "published": sum(1 for d in hoods if d.get("published")),
        "last_note": f"{held[0]['name']}: {held[0]['write_notes'][0]}" if held else None})]
