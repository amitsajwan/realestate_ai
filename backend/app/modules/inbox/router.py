"""Inbox API, mounted at /conversations (/inbox is the leads API) (signed-in agent, scoped to his own chats)
  GET  /conversations                 every conversation: WhatsApp, Messenger/Instagram DMs, website chat; newest first
  GET  /conversations/{id}            one conversation in full
  GET  /conversations/{id}/photo/{key}  a photo the buyer sent on WhatsApp, read from Meta; not while their number is hidden
  POST /conversations/{id}/reply      a person's reply: WhatsApp inside the 24-hour window (the bot then stays quiet in that chat for
                                       12 h), or a website chat (the visitor's page shows it, chat/team.py); keeps who sent it
  POST /conversations/{id}/suggest    two or three replies for the person to pick and change, or the box's reply reworked by a
                                       one-tap change or their rough note (suggest.py); sends nothing
  GET  /conversations/lead/{lead_id}            a lead's chats (WhatsApp, Messenger/Instagram, website), full threads, newest first
  POST /conversations/lead/{lead_id}/whatsapp   message a lead from our WhatsApp number: the thread id, after the approved follow-up
                                                 template when the 24-hour window is closed (once per 24 h)
  GET  /conversations/numbers                   (approve_numbers) hidden numbers waiting for a decision: asked for by the holder, or
                                                 the buyer asked for a call or a visit (numberdesk.py, tracking/numbers.py)
  GET  /conversations/lead/{lead_id}/number     (approve_numbers) one lead's number: hidden from whom, the request, who saw it
  POST /conversations/lead/{lead_id}/number/ask       (the holder) ask for the hidden number: {note}
  POST /conversations/lead/{lead_id}/number/approve   (approve_numbers) show it to the holder: {note}
  POST /conversations/lead/{lead_id}/number/decline   (approve_numbers) keep it hidden: {note}
  POST /conversations/lead/{lead_id}/number/hide      (approve_numbers) hide it again from the holder: {note}
  POST /conversations/{id}/done       a comment thread was handled on Facebook/Instagram: it no longer needs you
  GET  /conversations/agents          (owner) the agents a buyer can be passed to
  GET  /conversations/waiting         buyers waiting for a person, longest first (waiting.py; the owner: everyone's)
  POST /conversations/{id}/pass       (owner) pass a buyer to an agent: lead + chats move to him, he gets the handover card in Studio
                                       and on WhatsApp (agent template), the owner a wa.me link with the same card
  GET  /conversations/lead/{lead_id}/handover   (owner) the card the agent would get, and the rule that would pick an agent
  POST /conversations/lead/{lead_id}/pass       (owner) pass a lead (from the lead page); `always` also adds a rule for its area/project
  GET  /conversations/passed          (owner) the last 14 days' passes, with the card and the WhatsApp status
  GET  /conversations/routes          (owner) the rules that pass leads by themselves (lead_routes)
  POST /conversations/routes          (owner) add or change one: {agent_id, kind: area|project, label}
  DELETE /conversations/routes/{id}   (owner) remove one

Lead board, mounted at /lead-board (board.py): the owner's open leads without name or number, for signed-in agents
  GET    /lead-board                  the cards (verified agents only; others get `locked`); the owner also gets every ask; ?as_agent=true: as any other
                                       agent sees it (the owner and a holder can check what agents read)
  POST   /lead-board/{ref}/ask        (verified agent) ask for a lead, free: {note}; asking again changes it. Offers are off: an
                                       old client's offer_kind / offer_value are ignored
  DELETE /lead-board/{ref}/ask        (agent) take the ask back
  POST   /lead-board/{ref}/give       (owner) give the lead to an agent who asked: {agent_id}; an ordinary pass
  POST   /lead-board/{ref}/decline    (owner) say no to one agent's ask: {agent_id}; the lead stays on the board, the agent is told
  POST   /lead-board/{ref}/remove     (owner) take a lead off the board (a test, or one the owner keeps)
  POST   /lead-board/{ref}/done       (owner) what the buyer waited for is done: off Act now until they ask again (promises.py): {note}
  POST   /lead-board/{ref}/remove-call (owner) take out a call logged by mistake: {at, note}; a lead it made Contacted goes back
  GET    /lead-board/agents           (owner) the agents to send the board to from the owner's own WhatsApp
  GET    /lead-board/partners         (owner) area partner invitations (partners.py): the agents asked, the areas with their buyers,
                                       and what would go out now
  POST   /lead-board/partners         (owner) add agents: {rows}, one "Name, mobile, area; area" a line
  POST   /lead-board/partners/{id}/status  (owner) {status: partner | do_not_contact | new}
"""
from datetime import datetime, timezone
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.core.auth_backend import current_active_user
from app.core.database import get_database
from app.models.user import User
from app.modules.concierge import config as concierge_config
from app.modules.concierge.router import owner_only   # admin only (partner invites); lead routes use lead_manager
from app.modules.notifications.service import notify
from app.modules.onboarding import roles
from app.modules.onboarding.seats import Seat, current_seat, whole_desk
from app.modules.tracking.numbers import NumberError
from app.platform import llm as llm_gateway
from app.modules.whatsapp.router import build_service

from . import coverage as coveragemod
from . import summary, waiting
from .board import PREVIEW, LeadBoard
from .desk import Desk
from .numberdesk import NumberDesk
from .partners import Partners
from .followups import _owner as followups_owner
from .service import InboxError, InboxService

router = APIRouter()
board_router = APIRouter()


class ReplyIn(BaseModel):
    text: str = Field(..., min_length=1, max_length=1000)


class PassIn(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)
    # also pass future leads like this one by themselves: about the same area, or the same project page
    always: Optional[Literal["area", "project"]] = None


class AskIn(BaseModel):
    # offers are off (board.py): fields an older Studio still sends are dropped, never stored
    note: Optional[str] = Field(None, max_length=200)


class DoneIn(BaseModel):
    note: str = Field("", max_length=300)   # what was done: required (board.done refuses an empty one)


class RemoveCallIn(BaseModel):
    at: datetime                             # the call's time, as the board's history gives it
    note: str = Field("", max_length=300)    # why it is wrong: required


class GiveIn(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)


class RouteIn(BaseModel):
    agent_id: str = Field(..., min_length=1, max_length=64)
    kind: Literal["area", "project"]
    label: str = Field(..., min_length=1, max_length=120)


# Whose leads a request is about, and which of them, is the chair's (onboarding/seats.py). A route that an agent's sales person may use
# passes `only`; every other one depends on whole_desk or lead_manager, which refuse that chair whatever role the person has elsewhere.

async def lead_manager(seat: Seat = Depends(whole_desk)) -> Seat:
    if seat.can("assign_leads"):
        return seat
    raise HTTPException(403, "Only the owner and presales manage and assign leads")


async def owner_seat(user: User = Depends(owner_only), seat: Seat = Depends(whole_desk)) -> User:
    """The owner, at their own desk."""
    return user


def _is_owner(seat: Seat) -> bool:
    """Admin or presales at the house's desk: every lead of the house, and passing them on."""
    return seat.only is None and seat.can("assign_leads")


def get_inbox() -> InboxService:
    db = get_database()
    return InboxService(db, build_service(db=db))


def get_inbox_ai() -> InboxService:
    """The Inbox with the text model, for suggested replies only."""
    db = get_database()
    return InboxService(db, build_service(db=db), llm=llm_gateway.default_llm())


def get_board() -> LeadBoard:
    return LeadBoard(get_database(), get_inbox(), concierge_config.owner_ids())


async def _run(coro):
    try:
        return await coro
    except (InboxError, NumberError) as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


def _allowed(seat: Seat, permission: str, what: str) -> None:
    """A role without the permission (onboarding.roles) can't do this, whatever the screen showed."""
    if not seat.can(permission):
        raise HTTPException(403, f"Your role in Studio can't {what}. Ask the owner.")


class NumberNote(BaseModel):
    note: str = Field("", max_length=300)


def get_numbers() -> NumberDesk:
    return NumberDesk(get_database(), notify=notify)


@router.get("")
async def threads(seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    return {"items": await svc.threads(seat.account, only=seat.only)}


@router.get("/agents")
async def agents(seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return {"items": await svc.agents(seat.account)}


@router.get("/waiting")
async def waiting_list(seat: Seat = Depends(current_seat)) -> dict:
    """Buyers waiting for a person, longest first (inbox/waiting.py): the owner sees everyone's, an agent their own."""
    return {"items": await waiting.open_waits(get_database(), None if _is_owner(seat) else seat.account, only=seat.only,
                                              house=roles.house_accounts() if seat.house_only else None)}


@router.get("/passed")
async def passed(seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return {"items": await svc.passed(seat.account, watched=not seat.house_only)}


@router.get("/routes")
async def routes(seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return {"items": await svc.routes(seat.account)}


@router.post("/routes")
async def add_route(body: RouteIn, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.add_route(seat.account, body.agent_id, body.kind, body.label))


@router.delete("/routes/{rid}")
async def remove_route(rid: str, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await svc.remove_route(seat.account, rid)


async def _own_desk(user: User = Depends(current_active_user), seat: Seat = Depends(whole_desk)) -> User:
    """Approving numbers is the person's own role (roles.approve_numbers), never the one they have in an agent's team."""
    return user


@router.get("/numbers")
async def numbers_waiting(user: User = Depends(_own_desk), nd: NumberDesk = Depends(get_numbers)) -> dict:
    return await _run(nd.waiting(user))


@router.get("/lead/{lead_id}/number")
async def number_detail(lead_id: str, user: User = Depends(_own_desk), nd: NumberDesk = Depends(get_numbers)) -> dict:
    return await _run(nd.detail(user, lead_id))


@router.post("/lead/{lead_id}/number/ask")
async def number_ask(lead_id: str, body: Optional[NumberNote] = None, user: User = Depends(current_active_user),
                     seat: Seat = Depends(current_seat), nd: NumberDesk = Depends(get_numbers)) -> dict:
    note = (body or NumberNote()).note
    return await _run(nd.ask_agent(seat.account, seat.only, lead_id, note) if seat.only else nd.ask(user, lead_id, note))


@router.post("/lead/{lead_id}/number/{action}")
async def number_decide(lead_id: str, action: Literal["approve", "decline", "hide"], body: Optional[NumberNote] = None,
                        user: User = Depends(_own_desk), nd: NumberDesk = Depends(get_numbers)) -> dict:
    return await _run(nd.decide(user, lead_id, action, (body or NumberNote()).note))


@router.get("/{tid}")
async def thread(tid: str, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    doc = await _run(svc.thread(seat.account, tid, only=seat.only))
    return {**doc, "can_pass": _is_owner(seat) and doc["role"] != "agent" and doc["passed"] != "out" and not tid.startswith("cm-")}


@router.get("/{tid}/photo/{key}")
async def photo(tid: str, key: str, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> Response:
    body, kind = await _run(svc.photo(seat.account, tid, key, only=seat.only))
    return Response(body, media_type=kind, headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.post("/{tid}/done")
async def done(tid: str, seat: Seat = Depends(whole_desk), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.done(seat.account, tid))


@router.post("/{tid}/pass")
async def pass_to(tid: str, body: PassIn, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.pass_to(seat.account, tid, body.agent_id, always=body.always))


@router.get("/lead/{lead_id}/handover")
async def handover(lead_id: str, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.handover_for(seat.account, lead_id))


@router.post("/lead/{lead_id}/pass")
async def pass_lead(lead_id: str, body: PassIn, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.pass_lead(seat.account, lead_id, body.agent_id, always=body.always))


@router.post("/{tid}/ask-post")
async def ask_post(tid: str, seat: Seat = Depends(lead_manager), svc: InboxService = Depends(get_inbox)) -> dict:
    return await _run(svc.ask_about_post(seat.account, tid))


@router.post("/{tid}/reply")
async def reply(tid: str, body: ReplyIn, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    _allowed(seat, "whatsapp_reply", "write to buyers")
    return await _run(svc.reply(seat.account, tid, body.text, "person", by_id=seat.person, only=seat.only))


class SuggestIn(BaseModel):
    """Empty for fresh suggestions; or the reply in the box with a one-tap change (`steer`) or the person's rough note."""
    draft: str = Field("", max_length=1000)
    steer: Optional[Literal["shorter", "formal", "price", "visit", "call_time"]] = None
    note: str = Field("", max_length=300)


@router.post("/{tid}/suggest")
async def suggest(tid: str, body: Optional[SuggestIn] = None, seat: Seat = Depends(current_seat),
                  svc: InboxService = Depends(get_inbox_ai)) -> dict:
    b = body or SuggestIn()
    llm_gateway.TASK.set("inbox_suggest")
    return await _run(svc.suggest(seat.account, tid, b.draft, b.steer, b.note, only=seat.only))


class SuggestForLeadIn(SuggestIn):
    language: Optional[Literal["en", "hi", "mr"]] = None   # none picked: the language the message is in


@router.post("/lead/{lead_id}/suggest")
async def suggest_for_lead(lead_id: str, body: SuggestForLeadIn, seat: Seat = Depends(current_seat),
                           svc: InboxService = Depends(get_inbox_ai)) -> dict:
    """Help with the lead's Draft follow-up: other messages, a one-tap change, or the person's note written up. Sends nothing."""
    llm_gateway.TASK.set("inbox_suggest")
    return await _run(svc.suggest_for_lead(seat.account, lead_id, body.draft, body.steer, body.note, body.language, only=seat.only))


@router.get("/lead/{lead_id}")
async def for_lead(lead_id: str, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    return {"items": await _run(svc.for_lead(seat.account, lead_id, only=seat.only))}


@router.get("/lead/{lead_id}/whatsapp")
async def opening(lead_id: str, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    """The message the POST below would send, to read first. Sends nothing."""
    _allowed(seat, "whatsapp_templates", "send our WhatsApp templates")
    return await _run(svc.opening(seat.account, lead_id, only=seat.only))


@router.post("/lead/{lead_id}/whatsapp")
async def start(lead_id: str, seat: Seat = Depends(current_seat), svc: InboxService = Depends(get_inbox)) -> dict:
    _allowed(seat, "whatsapp_templates", "send our WhatsApp templates")
    return await _run(svc.start(seat.account, lead_id, "person", by_id=seat.person, only=seat.only))


@board_router.get("")
async def board(as_agent: bool = False, seat: Seat = Depends(whole_desk), b: LeadBoard = Depends(get_board)) -> dict:
    return await b.cards(PREVIEW if as_agent else seat.account)


@board_router.get("/agents")
async def board_agents(seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return {"items": await _run(b.agents(seat.account))}


class PartnerRowsIn(BaseModel):
    rows: str = Field(..., min_length=1, max_length=20000)


class PartnerStatusIn(BaseModel):
    status: Literal["new", "partner", "do_not_contact"]


def get_partners() -> Partners:
    owners = concierge_config.owner_ids()
    owner = followups_owner() or (sorted(owners)[0] if owners else "")
    inbox = get_inbox()
    return Partners(get_database(), inbox, LeadBoard(get_database(), inbox, owners or (owner,)), owner)


@board_router.get("/partners")
async def partners_overview(user: User = Depends(owner_seat), p: Partners = Depends(get_partners)) -> dict:
    return await p.overview()


@board_router.post("/partners")
async def partners_add(body: PartnerRowsIn, user: User = Depends(owner_seat), p: Partners = Depends(get_partners)) -> dict:
    return await p.add(body.rows, str(user.id))


@board_router.post("/partners/{pid}/status")
async def partners_status(pid: str, body: PartnerStatusIn, user: User = Depends(owner_seat), p: Partners = Depends(get_partners)) -> dict:
    try:
        doc = await p.set_status(pid, body.status, str(user.id))
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return Partners._view(doc)


@board_router.post("/{ref}/ask")
async def ask(ref: str, body: AskIn, seat: Seat = Depends(whole_desk), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.ask(seat.account, ref, body.note))


@board_router.delete("/{ref}/ask")
async def withdraw(ref: str, seat: Seat = Depends(whole_desk), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.withdraw(seat.account, ref))


@board_router.post("/{ref}/give")
async def give(ref: str, body: GiveIn, seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.give(seat.account, ref, body.agent_id))


@board_router.post("/{ref}/decline")
async def decline(ref: str, body: GiveIn, seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.decline(seat.account, ref, body.agent_id))


@board_router.post("/{ref}/remove")
async def remove(ref: str, seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.remove(seat.account, ref))


@board_router.post("/{ref}/done")
async def mark_done(ref: str, body: Optional[DoneIn] = None, seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.done(seat.account, ref, (body or DoneIn()).note))


@board_router.post("/{ref}/remove-call")
async def remove_call(ref: str, body: RemoveCallIn, seat: Seat = Depends(lead_manager), b: LeadBoard = Depends(get_board)) -> dict:
    return await _run(b.remove_call(seat.account, ref, body.at, body.note))


# ---- the lead desk, mounted at /lead-desk (desk.py: the response clock and what agents do with it) --------------------------------
#   GET  /lead-desk/queue                 Act now: the viewer's leads with a clock running, least time left first, and follow-ups due
#   GET  /lead-desk/overview              (owner) overdue strip, per-agent response times (?days=7)
#   GET  /lead-desk/brief                 (owner) the morning summary's words and numbers
#   POST /lead-desk/{lead_id}/claim       "I'm on it"
#   POST /lead-desk/{lead_id}/outcome     how the call went: {outcome, note, visit_at}
#   POST /lead-desk/{lead_id}/pass        an agent hands a lead back: {note}
#   POST /lead-desk/{lead_id}/send-materials   floor plans and brochure into the buyer's open WhatsApp chat
#   POST /lead-desk/{lead_id}/done        what the buyer waited for is done: {note} (the holder or the owner)
#   POST /lead-desk/{lead_id}/take-over   (owner) the lead comes back to the owner
#   POST /lead-desk/reassign              (owner) {lead_ids, to}: to an agent, or "" for the owner
#   GET  /lead-desk/availability, PUT /lead-desk/availability {available}
desk_router = APIRouter()


class OutcomeBody(BaseModel):
    outcome: Literal["spoke_interested", "spoke_not_interested", "no_answer", "wrong_number", "visit_booked"]
    note: str = Field("", max_length=300)
    visit_at: Optional[datetime] = None


class NoteBody(BaseModel):
    note: str = Field("", max_length=300)


class ReassignBody(BaseModel):
    lead_ids: List[str] = Field(..., min_length=1, max_length=100)
    to: str = Field("", max_length=64)


class AvailableBody(BaseModel):
    available: bool


def get_desk() -> Desk:
    owners = concierge_config.owner_ids()
    return Desk(get_database(), get_inbox(), followups_owner() or (sorted(owners)[0] if owners else ""), owners)


async def seat_desk(seat: Seat = Depends(current_seat), d: Desk = Depends(get_desk)) -> Desk:
    d.house_only = seat.house_only
    return d


def _naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt and dt.tzinfo else dt


@desk_router.get("/queue")
async def desk_queue(seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await d.queue(seat.account, only=seat.only)


@desk_router.get("/overview")
async def desk_overview(days: int = 7, seat: Seat = Depends(lead_manager), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.overview(seat.account, max(1, min(days, 90))))


@desk_router.get("/brief")
async def desk_brief(seat: Seat = Depends(lead_manager), d: Desk = Depends(seat_desk)) -> dict:
    return await d.brief()


@desk_router.get("/availability")
async def desk_availability(seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return {"available": await d.available(seat.person)}


@desk_router.put("/availability")
async def desk_set_availability(body: AvailableBody, seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await d.set_available(seat.person, body.available)


@desk_router.post("/reassign")
async def desk_reassign(body: ReassignBody, seat: Seat = Depends(lead_manager), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.reassign(seat.account, body.lead_ids, body.to, by=seat.person))


@desk_router.post("/{lead_id}/claim")
async def desk_claim(lead_id: str, seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.claim(seat.account, lead_id, only=seat.only))


@desk_router.post("/{lead_id}/outcome")
async def desk_outcome(lead_id: str, body: OutcomeBody, seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.outcome(seat.account, lead_id, body.outcome, body.note, _naive_utc(body.visit_at), person=seat.person, only=seat.only))


@desk_router.post("/{lead_id}/pass")
async def desk_pass(lead_id: str, body: Optional[NoteBody] = None, seat: Seat = Depends(whole_desk),
                    d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.hand_back(seat.account, lead_id, (body or NoteBody()).note))


@desk_router.post("/{lead_id}/send-materials")
async def desk_send_materials(lead_id: str, seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.send_materials(seat.account, lead_id, only=seat.only))


@desk_router.post("/{lead_id}/done")
async def desk_request_done(lead_id: str, body: NoteBody, seat: Seat = Depends(current_seat), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.request_done(seat.account, lead_id, body.note, person=seat.person, only=seat.only))


@desk_router.post("/{lead_id}/take-over")
async def desk_take_over(lead_id: str, seat: Seat = Depends(lead_manager), d: Desk = Depends(seat_desk)) -> dict:
    return await _run(d.take_over(seat.account, lead_id))


# ---- team summary (presales and admin) ------------------------------------------------------------------------------------------
#   GET /lead-desk/summary?group_by=agent|area|zone&days=7|30|90&areas=id,id   the house's leads by whose turn it is, per agent, area or zone
#   GET /lead-desk/summary/leads?group_by&key&bucket&days&areas                the leads behind one cell, longest waiting first
def _ids(text: str) -> List[str]:
    return [t for t in (x.strip() for x in (text or "").split(",")) if t][:40]


def _owners() -> List[str]:
    return list(concierge_config.owner_ids())


@desk_router.get("/summary")
async def desk_summary(group_by: str = "agent", days: int = 30, areas: str = "", seat: Seat = Depends(lead_manager)) -> dict:
    return await summary.team_summary(get_database(), get_inbox(), _owners(), datetime.utcnow(), group_by, days, _ids(areas))


@desk_router.get("/summary/leads")
async def desk_summary_leads(key: str = "", group_by: str = "agent", bucket: str = "", days: int = 30, areas: str = "",
                             seat: Seat = Depends(lead_manager)) -> dict:
    return await summary.team_leads(get_database(), get_inbox(), _owners(), seat.account, datetime.utcnow(), group_by, key, bucket, days, _ids(areas))


# ---- coverage: which agents get the leads of which place (coverage.py); the admin changes it, presales read it -----------------
#   GET    /coverage                      zones, areas, rules, buyers per place, unsorted places, who is next
#   POST   /coverage/zones                {name}                       PATCH /coverage/zones/{id} {name}      DELETE retires a zone you added
#   POST   /coverage/areas                {name, zone_id, places[]}    PATCH /coverage/areas/{id} {name?, zone_id?, places?}
#   POST   /coverage/areas/{id}/merge     {into}                       DELETE /coverage/areas/{id}  retire an area with no places
#   PUT    /coverage/rules/{level}/{id}   {mode, agents[]}             level is area or zone
coverage_router = APIRouter()


class ZoneIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=coveragemod.MAX_NAME)


class AreaIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=coveragemod.MAX_NAME)
    zone_id: str = Field(..., min_length=1, max_length=60)
    places: List[str] = Field(default_factory=list, max_length=coveragemod.MAX_PLACES)


class AreaPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=coveragemod.MAX_NAME)
    zone_id: Optional[str] = Field(None, max_length=60)
    places: Optional[List[str]] = Field(None, max_length=coveragemod.MAX_PLACES)


class MergeIn(BaseModel):
    into: str = Field(..., min_length=1, max_length=60)


class RuleIn(BaseModel):
    mode: Literal["inherit", "partner", "turns", "presales"]
    agents: List[str] = Field(default_factory=list, max_length=coveragemod.MAX_AGENTS)


def get_coverage() -> coveragemod.Coverage:
    return coveragemod.Coverage(get_database())


async def _cover(coro):
    try:
        return await coro
    except coveragemod.CoverageError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))


@coverage_router.get("")
async def coverage_view(seat: Seat = Depends(lead_manager)) -> dict:
    return await summary.coverage_overview(get_database(), get_inbox(), _owners(), seat.account, datetime.utcnow(), seat.person)


@coverage_router.post("/zones")
async def coverage_zone_add(body: ZoneIn, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.create_zone(body.name, str(user.id)))


@coverage_router.patch("/zones/{zid}")
async def coverage_zone_rename(zid: str, body: ZoneIn, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.rename_zone(zid, body.name, str(user.id)))


@coverage_router.delete("/zones/{zid}")
async def coverage_zone_retire(zid: str, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.retire_zone(zid, str(user.id)))


@coverage_router.post("/areas")
async def coverage_area_add(body: AreaIn, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.create_area(body.name, body.zone_id, body.places, str(user.id)))


@coverage_router.patch("/areas/{aid}")
async def coverage_area_change(aid: str, body: AreaPatch, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.update_area(aid, str(user.id), body.name, body.zone_id, body.places))


@coverage_router.post("/areas/{aid}/merge")
async def coverage_area_merge(aid: str, body: MergeIn, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.merge_areas(aid, body.into, str(user.id)))


@coverage_router.delete("/areas/{aid}")
async def coverage_area_retire(aid: str, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage)) -> dict:
    return await _cover(c.retire_area(aid, str(user.id)))


@coverage_router.put("/rules/{level}/{rid}")
async def coverage_rule(level: str, rid: str, body: RuleIn, user: User = Depends(owner_seat), c: coveragemod.Coverage = Depends(get_coverage),
                        inbox: InboxService = Depends(get_inbox)) -> dict:
    can_take = await inbox.takers(str(user.id)) if body.mode in coveragemod.AGENT_MODES else None
    return await _cover(c.set_rule(level, rid, body.mode, body.agents, str(user.id), allowed=can_take))
