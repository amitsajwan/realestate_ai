"""The assistant's own routes, mounted at /api/v1/assistant: its log for the owner (Studio > Admin > Assistant), the server
operations its restart guards are checked against, and the owner's "Request indexing" list.

Each answers the owner's login or the assistant's key through the gate (gate.py); the gate sets X-Assistant-Name only after its
checks, so a call without it is the owner's.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.core import brand
from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.newsroom.config import load as newsroom_config
from app.modules.seo import indexnow

from . import allowlist
from . import log as alog
from .config import load

log = logging.getLogger(__name__)

router = APIRouter()


async def owner_only(user: User = Depends(current_active_user)) -> User:
    if getattr(user, "is_superuser", False) or str(user.id) in newsroom_config().owner_ids:
        return user
    raise HTTPException(403, f"Only the {brand.NAME} owner can use this")


def caller(request: Request) -> str:
    return request.headers.get("x-assistant-name") or "owner"


def get_db():
    return get_database()


@router.get("/whoami")
async def whoami(request: Request, user: User = Depends(owner_only)) -> dict:
    """Which device's key this is and what it may do: the MCP server's first call, to check its key."""
    name = caller(request)
    scope = next((k.scope for k in load().keys.values() if k.name == name), "owner")
    return {"name": name, "scope": scope, **powers(scope)}


NEVER = ("publish anything (posts, reels, news)",
         "send a WhatsApp message nobody previewed: message_preview first, show the owner, message_send only on their yes "
         "(40 a day, 3 to one person); nothing by e-mail, DM or social",
         "delete anything",
         "change settings, controls, the spotlight or money", "deploy or roll back", "touch login",
         "see buyers' phone numbers or names", "use Google's Indexing API")


def powers(scope: str) -> dict:
    """What this scope may do, read from the allowlist itself so it cannot drift from what the gate lets through."""
    reads = sorted({r.action for r in allowlist.RULES if r.tier == "read"})
    acts = sorted({r.action for r in allowlist.RULES if r.tier == "act"}) if scope in ("act", "owner") else []
    return {"may_read": reads, "may_change": acts, "never": list(NEVER),
            "on_the_server_through_gcloud": "server_load and crawler_load read; restart_service only with act scope and "
                                            "inside the guards (one a service an hour, three a day, never during a deploy)"
            if acts else "server_load and crawler_load read only"}


@router.get("/actions")
async def actions(limit: int = 100, acts_only: bool = False, action: Optional[str] = None, user: User = Depends(owner_only),
                  db=Depends(get_db)) -> dict:
    """The log, newest first, and today's summary."""
    now = datetime.now(timezone.utc)
    return {"summary": await alog.summary(db, now), "items": await alog.recent(db, limit, acts_only, action),
            "keys": sorted({f"{k.name}:{k.scope}" for k in load().keys.values()})}


class OpBody(BaseModel):
    op: str
    phase: str
    service: str
    reason: Optional[str] = None
    before: Optional[str] = None
    after: Optional[str] = None


@router.get("/ops")
async def ops(hours: int = 24, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=max(1, min(hours, 24 * 14)))
    from app.modules.projectphotos.service import history as project_photo_history
    return {"items": await alog.ops_since(db, since), "photo_changes": await project_photo_history(db, since),
            "per_service_per_hour": alog.RESTARTS_PER_HOUR, "per_day": alog.RESTARTS_PER_DAY}


@router.post("/ops")
async def record_op(body: OpBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    """A restart's `check` (refused with 409 outside the guards) and its `done` or `failed` with the load before and after."""
    try:
        return await alog.record_op(db, caller(request), body.model_dump(), datetime.now(timezone.utc))
    except alog.OpRefused as e:
        raise HTTPException(409, str(e))


class AskBody(BaseModel):
    url: str
    reason: str = ""


@router.get("/ask-index")
async def ask_list(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    return {"items": await alog.asks(db), "per_day": alog.ASK_PER_DAY}


@router.post("/ask-index")
async def ask_index(body: AskBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    """A page that is ready and out of Google's index: IndexNow now (Bing and the engines that read it), and the page on the
    owner's list to click "Request indexing" for in Search Console. Never Google's Indexing API (plan section 1)."""
    site = indexnow.site()
    url = body.url.strip()
    if url.startswith("/"):
        url = site + url
    if not url.startswith(site + "/") and url != site:
        raise HTTPException(422, f"Only pages of {site}")
    out = await alog.add_ask(db, caller(request), url, body.reason, datetime.now(timezone.utc))
    try:
        out["indexnow"] = await indexnow.send([url])
    except Exception as e:   # the list entry stands; IndexNow is a bonus
        log.warning("assistant: IndexNow send failed for %s: %s", url, e)
        out["indexnow"] = "failed"
    return out
