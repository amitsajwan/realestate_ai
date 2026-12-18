"""A project card leads with the picture its project page leads with.

The page's pictures come in this order (the site's RegisterProjectPage): the owner's chosen photos (projectphotos, Studio's photo
tools), then the photos of the listing of the agent who sells it (propertyfacts.with_sheet), then the builder's (the stored
profile). A card read only the last: Kohinoor Riverdale's page opened on House Deal's seven pictures while its card in Kharadi's
"Top 5 you can still buy" drew the street map, as if it had none (owner, 2026-12-18: "Still don't have card image"). The map, the
logo and the skyline stay what a card draws when the page has no picture at all (areamap.card_pictures).
"""
import logging
from typing import Callable, Dict, Iterable, List, Optional

from app.modules.listings import projectlive
from app.modules.projectphotos.service import hidden_urls, main_photos, taken_urls

log = logging.getLogger(__name__)

CARD_PHOTOS = 5   # pictures a card steps through: enough to see the project, few enough to stay a card (areamap reads it)

# the site's own agent site (the site's NEXT_PUBLIC_DEFAULT_AGENT_SLUG): a project page shows no listing photos of it, so a card
# does not either
HOUSE_AGENT = "avasetu"


def _shown_agent(profile: dict) -> bool:
    """An agent site the project page names as the seller (propertyfacts.with_sheet: public, not the demo or a preview), other
    than the house's own."""
    b = profile.get("branding_data") or {}
    return bool(profile.get("is_public")) and not (b.get("demo") or b.get("preview")) and profile.get("slug") != HOUSE_AGENT


async def lead_pictures(db, regnos: Iterable[str]) -> Dict[str, List[dict]]:
    """{regno: the pictures its project page shows before the builder's, in the page's order}, for many projects in a few reads:
    the owner's chosen photos, then the selling agent's listing photos. A project with neither is left out."""
    wanted = list(dict.fromkeys(str(r) for r in regnos if r))
    if not wanted:
        return {}
    manual = await main_photos(db, wanted)
    taken = await taken_urls(db, wanted)
    live = await projectlive.live_for_projects(db, wanted)
    best = {r: projectlive.best(xs) for r, xs in live.items()}
    agents = sorted({str(x["agent_id"]) for x in best.values() if x and x.get("agent_id")})
    shown = set()
    if agents:
        profiles = await db.get_collection("agent_public_profiles").find({"agent_id": {"$in": agents}, "is_public": True}) \
            .to_list(len(agents) * 2)
        shown = {str(p.get("agent_id")) for p in profiles if _shown_agent(p)}
    out: Dict[str, List[dict]] = {}
    for r in wanted:
        pics = list(manual.get(r, []))
        listing = best.get(r)
        if listing and str(listing.get("agent_id")) in shown:
            # a listing photo the owner's photo tool holds is already among `manual` when shown, and left out when hidden
            pics += [{"url": u, "alt": "", "source": "agent"} for u in projectlive.photo_paths(listing) if u not in taken.get(r, ())]
        if pics:
            out[r] = pics
    return out


def led_by(lead: List[dict], photos: Optional[List[dict]]) -> List[dict]:
    """A card's pictures: the page's lead pictures, then the builder's it already had, each once, CARD_PHOTOS at most."""
    out: List[dict] = []
    for p in [*lead, *(photos or [])]:
        if p.get("url") and p.get("source") != "ai" and all(p["url"] != q["url"] for q in out):
            out.append(p)
    return out[:CARD_PHOTOS]


async def lead_cards(db, rows: List[dict], regno_of: Callable[[dict], Optional[str]] = lambda r: r.get("regno")) -> None:
    """Puts each card's page's lead pictures first in its `photos` (and its `photo`, the one-picture field, when it has one), in
    place, and takes out the builder's pictures the owner hid in the photo tool, as the page does (pages._unhidden). A card whose
    page leads with the builder's pictures, and that the owner did not touch, is left as it was."""
    regnos = [str(regno_of(r) or "") for r in rows]
    lead = await lead_pictures(db, regnos)
    hidden = await hidden_urls(db, regnos)
    for row, regno in zip(rows, regnos):
        got, gone = lead.get(regno), hidden.get(regno)
        if not got and not gone:
            continue
        kept = [p for p in row.get("photos") or [] if p.get("url") not in (gone or ())]
        row["photos"] = led_by(got or [], kept)
        if "photo" in row:
            row["photo"] = row["photos"][0] if row["photos"] else None
