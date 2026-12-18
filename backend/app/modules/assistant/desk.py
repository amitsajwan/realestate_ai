"""The lead desk for the Studio assistant (spec of 6 Dec 2026, "Studio tools for Claude"): what is overdue, how fast each agent
answers, WhatsApp's state, the morning summary, and three acts the owner says yes to in the chat first: move a lead, add a note,
tick off an indexing request. Leads are named by the board's ref, never by name or number (as reads.py).

  GET  /assistant/leads-overdue        leads past their time, most overdue first: ref, heat, minutes, holder
  GET  /assistant/agent-stats?days=7   per agent: median minutes to first contact, % within the limit, reassigned
  GET  /assistant/whatsapp             balance as last typed in, paid messages since, failures in 24 hours
  GET  /assistant/daily-brief          the owner's morning summary
  POST /assistant/leads/{ref}/assign   {to: agent id, or "" for the owner}: a normal pass (the agent gets the usual card) or a take-back
  POST /assistant/leads/{ref}/note     {text}: a handover note on the lead, signed by this device's name
  POST /assistant/index-ask-done       {url}: the owner sent "Request indexing" in Search Console
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from app.models.user import User
from app.modules.inbox import clockloop
from app.modules.inbox.board import ref_of
from app.modules.inbox.service import InboxError
from app.modules.tracking.due import add_note
from app.modules.whatsapp import health as wa_health

from . import log as alog
from .reads import get_db
from .router import caller, owner_only

router = APIRouter()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _lead_by_ref(db, ref: str) -> dict:
    """The open lead with this ref (the board's hash of its id), from the leads the clock looks at, then any lead."""
    contacts = db.get_collection("contacts")
    for lead in await contacts.find({}, {"_id": 1}).to_list(20000):
        if ref_of(lead["_id"]) == ref:
            # the scan reads ids only, so the lead itself (its phone, name, stage) is read again whole
            return await contacts.find_one({"_id": lead["_id"]}) or lead
    raise HTTPException(404, "No lead with that ref")


@router.get("/leads-overdue")
async def leads_overdue(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    d = clockloop.desk_for(db, _now())
    late = await d.overdue()
    names = await d._names([r["agent_id"] for r in late])
    return {"mode": d.cfg.mode, "count": len(late),
            "items": [{"ref": ref_of(r["lead_id"]), "heat": r["heat"], "minutes_overdue": r["minutes"], "waited": r["waited"],
                       "backlog": r["backlog"], "with": names.get(r["agent_id"], "an agent")} for r in late]}


@router.get("/agent-stats")
async def agent_stats(days: int = 7, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    d = clockloop.desk_for(db, _now())
    view = await d.overview(d.owner, max(1, min(days, 90)))
    return {"days": view["days"], "mode": view["mode"], "agents": view["agents"], "overdue": view["overdue_count"],
            "untouched": view["untouched"]}


@router.get("/whatsapp")
async def whatsapp_status(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    s = await wa_health.status(db, _now())
    return {**s, "rows": [wa_health.funds_row(s), wa_health.delivery_row(s, 0)]}


@router.get("/daily-brief")
async def daily_brief(user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    return await clockloop.desk_for(db, _now()).brief()


class AssignBody(BaseModel):
    to: str = Field("", max_length=64)


class NoteBody(BaseModel):
    text: str = Field(..., min_length=2, max_length=300)


class AskDoneBody(BaseModel):
    url: str = Field(..., min_length=8, max_length=500)


@router.post("/leads/{ref}/assign")
async def lead_assign(ref: str, body: AssignBody, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    lead = await _lead_by_ref(db, ref)
    d = clockloop.desk_for(db, _now())
    try:
        out = await d.reassign(d.owner, [lead["_id"]], body.to)
    except InboxError as e:
        raise HTTPException(e.status_code, str(e))
    if out["failed"]:
        raise HTTPException(409, out["failed"][0]["why"])
    return {"ref": ref, "moved": True, "to": body.to or "owner"}


@router.post("/leads/{ref}/note")
async def lead_note(ref: str, body: NoteBody, request: Request, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    lead = await _lead_by_ref(db, ref)
    ok = await add_note(db, lead["_id"], body.text, f"assistant:{caller(request)}", _now())
    return {"ref": ref, "noted": ok}


@router.post("/index-ask-done")
async def index_ask_done(body: AskDoneBody, user: User = Depends(owner_only), db=Depends(get_db)) -> dict:
    return await alog.ask_done(db, body.url.strip(), _now())
