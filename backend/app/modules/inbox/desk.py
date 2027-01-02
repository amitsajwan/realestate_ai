"""The lead desk: every lead's response clock run every minute, and what agents and the owner do with it (spec, 6 Dec 2026, "Studio
Lead Response System"). The rules of the clock are in clock.py; this file reads and writes.

Collections (owned here):
  lead_clocks  one per lead (_id = the lead id): the current clock {kind, heat, started_at, agent_id (holder), first_agent,
               assigned_at, deadlines {remind, owner, reassign}, taken [ladder steps since the last assignment], claimed_at/_by,
               responded_at/_by/_how, closed_at, backlog, visit {at, project, reminded_at}, steps [the timeline: assigned,
               alerted, claimed, contacted, remind, owner, reassign, passed back, outcome ...], history [earlier clocks of the
               same lead, for the week's numbers], wa_cards {person: when their last paid WhatsApp card about this lead went}}
  lead_desk    one per agent (_id = agent id): {available, updated_at, last_assigned_at}: the Available / Away switch and the
               round-robin's order.

`sync` (the lead_clock loop, every CLOCK_INTERVAL_S) opens a clock for each new lead and each "nobody called", stops it when a
person reaches out (clock.first_response), and takes the ladder's steps as they fall due:
  alerted   at once: a hot lead rings the holder's phone ("hot_lead", push with sound); new leads already ring as "new_lead" when
            they come in; hot and warm leads also go to the holder on WhatsApp from our number (LEAD_CLOCK_WHATSAPP, on)
  remind    the holder: "lead_remind" (push and Studio's sound)
  owner     the owner: "lead_overdue", push and WhatsApp
  reassign  a lead the owner passed comes back to the owner (take_back), and with LEAD_CLOCK_ROUND_ROBIN goes on to the next
            available agent covering its area; a lead the owner holds stays (LEAD_CLOCK_MOVE_OWNER_LEADS passes it on) and the
            owner is told again. A new holder gets the ladder from the start.
A clock first seen past its reassign time (the backlog on the first run) is `backlog`: on the overdue list and in the morning
summary, never a burst of alerts. In shadow mode (config.py, the default) every step is written with `shadow: true` and what it
would have done, and nothing is sent or moved.
"""
import logging
from datetime import datetime, timedelta
from statistics import median
from typing import Awaitable, Callable, Dict, Iterable, List, Optional
from urllib.parse import quote

from app.modules.areastats import leadlinks
from app.modules.notifications.service import notify as _notify
from app.modules.onboarding import roles, verification
from app.modules.tracking import contact as contactmod
from app.modules.tracking import numbers, prospect
from app.modules.tracking.due import add_note, credit_asks, for_account, lead_screen, phone_hidden, reminder_ahead, worker_of
from app.modules.tracking.schemas import OutcomeIn, StageUpdate
from app.modules.tracking.service import TrackingError, TrackingService, lead_project_slug
from app.modules.tracking.stages import STILL_OPEN, is_closed, said_no
from app.modules.whatsapp import adapters as wa_adapters
from app.modules.whatsapp import materials

from . import board as boardmod
from . import clock as ck
from . import handover, promises
from . import waiting as waiting_mod
from .config import ClockConfig, load
from .service import InboxError, InboxService, _lead_digits, _money

log = logging.getLogger(__name__)

CLOCKS = "lead_clocks"
DESK = "lead_desk"
CLOCK_INTERVAL_S = 60
LOOK_BACK = timedelta(days=14)        # a lead older than this is not clocked again (the owner's board still lists it)
WROTE_FOR = timedelta(days=14)        # Act now's "Buyer wrote" drops a message older than this (the chat and the lead keep it)
MAX_LEADS = 500
# a promise older than this is not chased on Act now (the owner's lead board still lists it)
REQUEST_DAYS = timedelta(days=90)
MAX_STEPS = 60
CARD_EVERY = timedelta(hours=24)   # one paid WhatsApp card per lead per person a day (the reassign loop of 14 Dec 2026)
MAX_HISTORY = 10
VISIT_REMIND_HOUR = 10                # IST, the day before a booked visit
OUTCOMES = {
    "spoke_interested": "Spoke, interested",
    "spoke_not_interested": "Spoke, not interested",
    "no_answer": "No answer",
    "wrong_number": "Wrong number",
    "visit_booked": "Visit booked",
}
KINDS = {"alert": "hot_lead", "remind": "lead_remind", "owner": "lead_overdue", "reassign": "lead_reassigned",
         "visit": "visit_tomorrow", "back": "lead_handed_back"}
STEP_WORDS = {"assigned": "Assigned", "alerted": "Alerted", "claimed": "Claimed", "contacted": "First contact", "remind": "Reminder",
              "owner": "Owner alerted", "reassign": "Reassigned", "passed_back": "Passed back", "outcome": "Outcome",
              "closed": "Closed", "heat": "Heat changed", "visit_reminder": "Visit reminder", "backlog": "Already overdue"}
HEAT_WORDS = {"hot": "Hot", "warm": "Warm", "cold": "Cold"}

Notify = Callable[..., Awaitable[Optional[str]]]


def _ist(at: Optional[datetime]) -> str:
    return ck.ist_text(at)


def why_here(lead: dict, clock: Optional[dict], source: str, claimed_by: Optional[str] = None) -> str:
    """One line on why the lead is on Act now (owner 2026-12-06: "it says act, but not what, who was the lead, what was going
    on"): they told us nobody called, or they enquired and nobody has called yet, or a call is due again after an outcome."""
    c = clock or {}
    if c.get("kind") == "checkin":
        return f"Told us on WhatsApp that nobody had called them ({_ist(c.get('started_at'))})"
    if c and not c.get("responded_at") and not c.get("closed_at"):
        where = _came(source)
        waiting = f"{claimed_by} claimed it but has not called" if claimed_by else "nobody has called yet"
        return f"Enquired {where}{_ist(lead.get('created_at') or c.get('started_at'))}; {waiting}"
    last = next((x for x in reversed(c.get("steps") or []) if x.get("step") == "outcome"), None)
    calls = [x for x in lead.get("calls") or [] if isinstance(x, dict)]
    said = OUTCOMES.get((last or {}).get("outcome") or (calls[-1].get("outcome") if calls else ""), "")
    due = _ist(lead.get("follow_up_due_at"))
    return "Call again" + (f" ({due})" if due else "") + (f": last call was \"{said.lower()}\"" if said else "")


def _came(source: str) -> str:
    """'from Google search, ' for the why line; a source that is an act, not a place, reads as one (owner review, 18 Dec 2026:
    "Enquired from Opened the link directly")."""
    if not source or source == "Not known":
        return ""
    if source == handover.SOURCE_LABEL["direct"]:
        return "after opening the link directly, "
    return f"from {source}, "


def buyer_words(lead: dict) -> Optional[str]:
    """What the buyer last wrote to us in their own words (the lead's `last_message` from a chat), not our form's label ("About
    7 Avenue (MahaRERA ...)") or a message WhatsApp could not show ("[unsupported]"). Nor the text a project page's WhatsApp button
    fills in with our tracking tag ("Hi, I am looking at X (page x, src chatgpt, v 3)"), or a bare "ok" (handover.own_words): an
    Act now card showed both on 18 Dec 2026."""
    text = str(lead.get("last_message") or "")
    if not text.startswith("WhatsApp:"):
        return None
    text = text.removeprefix("WhatsApp:").strip()
    return text[:200] if text and not text.startswith("[") and handover.own_words(text) else None


def _step(step: str, at: datetime, **extra) -> dict:
    return {"step": step, "at": at, **{k: v for k, v in extra.items() if v is not None}}


def ready_message(agent_name: str, buyer: Optional[str], project: Optional[str], unit: Optional[str] = None) -> str:
    """The WhatsApp an agent opens with one tap (spec: "Hi, this is {agent} from Avasetu about {project}...")."""
    hello = f"Hi {buyer.split()[0]}" if buyer and buyer.strip() and buyer.split()[0].isalpha() else "Hi"
    about = f" about {project}" if project else f" about your {'search' if unit else 'home search'}"
    who = "the Avasetu team" if agent_name in ("", "Avasetu") else f"{agent_name} from Avasetu"   # owner's leads: "Avasetu team"
    return f"{hello}, this is {who}{about}. Is now a good time for a 2-minute call?"


class Desk:
    def __init__(self, db, inbox: InboxService, owner: str, owners: Iterable[str] = (), now: Callable[[], datetime] = datetime.utcnow,
                 cfg: Optional[ClockConfig] = None, notify: Notify = _notify):
        self.db, self.inbox, self.owner, self.now = db, inbox, owner, now
        self.owners = set(owners) | ({owner} if owner else set())
        self.cfg = cfg or load()
        self.notify = notify
        self.house_only = False   # set for root presales (router.seat_desk): an agent's own buyers are not on their lists

    def c(self, name: str):
        return self.db.get_collection(name)

    def is_owner(self, user_id: str) -> bool:
        return user_id in self.owners

    def _shown(self, lead: dict) -> bool:
        """Whether this desk may see the lead at all: every one, or for root presales the house's and those it gave out."""
        return not self.house_only or bool({lead.get("agent_id"), lead.get("passed_by")} & self.owners)

    # ---- reading ------------------------------------------------------------------------------------------------------------------
    async def _open_leads(self, now: datetime) -> List[dict]:
        since = now - LOOK_BACK
        return await self.c("contacts").find({
            "stage": STILL_OPEN,
            "$or": [{"created_at": {"$gte": since}}, {"checkin_answered_at": {"$gte": since}}]}).to_list(MAX_LEADS)

    async def _names(self, ids: Iterable[str]) -> Dict[str, str]:
        ids = [i for i in set(ids) if i]
        if not ids:
            return {}
        rows = await self.c("agent_public_profiles").find({"agent_id": {"$in": ids}}).to_list(len(ids) + 5)
        out = {str(p["agent_id"]): InboxService._agent_name(p) for p in rows}
        rest = [i for i in ids if i not in out and i not in self.owners]   # presales and sales without an agent page
        out.update(await roles.names(self.db, rest) if rest else {})
        for o in self.owners:
            out.setdefault(o, "You")
        return out

    async def _away(self) -> set:
        return {d["_id"] for d in await self.c(DESK).find({"available": False}).to_list(500)}

    async def _done_at(self, ids: List[str]) -> Dict[str, datetime]:
        return {d["_id"]: d["at"] for d in await self.c(boardmod.DONE).find({"_id": {"$in": ids}}).to_list(len(ids) + 5)
                if isinstance(d.get("at"), datetime)}

    # ---- the loop -----------------------------------------------------------------------------------------------------------------
    async def sync(self) -> Dict[str, int]:
        """One pass over every open lead. -> counts of what happened."""
        out = {"opened": 0, "contacted": 0, "steps": 0, "closed": 0, "visits": 0}
        if not self.cfg.running:
            return out
        now = self.now()
        leads = await self._open_leads(now)
        ids = [l["_id"] for l in leads]
        clocks = {d["_id"]: d for d in await self.c(CLOCKS).find({"_id": {"$in": ids}}).to_list(len(ids) + 5)}
        convs = await contactmod.conversations_by_lead(self.db, leads) if leads else {}
        done = await self._done_at(ids)
        away = await self._away()
        for lead in leads:
            try:
                await self._one(lead, clocks.get(lead["_id"]), convs.get(lead["_id"], []), done.get(lead["_id"]), away, now, out)
            except Exception:
                log.exception("lead clock failed for %s", lead.get("_id"))
        # clocks of leads that closed or left the window
        for d in await self.c(CLOCKS).find({"responded_at": None, "closed_at": None, "_id": {"$nin": ids}}).to_list(MAX_LEADS):
            await self.c(CLOCKS).update_one({"_id": d["_id"]}, {"$set": {"closed_at": now}, "$push": {"steps": _step("closed", now)}})
            out["closed"] += 1
        out["visits"] = await self._visit_reminders(now)
        return out

    async def _one(self, lead: dict, clock: Optional[dict], convs: List[dict], done_at: Optional[datetime], away: set, now: datetime,
                   out: Dict[str, int]) -> None:
        asked = ck.whatsapp_asks(convs)
        if [a for a in asked if a not in (lead.get("asked_projects") or [])]:   # WhatsApp asks count in the lead's score too
            lead["score_base"] = lead.get("score_base", 0) + await credit_asks(self.db, lead["_id"], asked)
            lead["asked_projects"] = list(dict.fromkeys((lead.get("asked_projects") or []) + asked))
        start = ck.start_of(lead, now, convs)
        if start is None:
            if clock and not clock.get("responded_at") and not clock.get("closed_at"):
                await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$set": {"closed_at": now}, "$push": {"steps": _step("closed", now)}})
                out["closed"] += 1
            return
        fresh = clock is None or clock.get("started_at") is None or start["at"] > clock["started_at"]
        if fresh:
            clock = await self._open(lead, clock, start, now)
            out["opened"] += 1
        if clock.get("responded_at") or clock.get("closed_at"):
            return
        resp = ck.first_response(lead, convs, clock["started_at"], clock["heat"], done_at)
        if resp:
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {
                "$set": {"responded_at": resp["at"], "responded_by": resp.get("by"), "responded_how": resp["how"]},
                "$push": {"steps": _step("contacted", resp["at"], by=resp.get("by"), how=resp["how"])}})
            out["contacted"] += 1
            return
        if fresh and not clock.get("backlog"):   # after the check: a lead someone already called is not alerted
            await self._alert(lead, clock, now)
        # the owner (or the board) moved the lead by hand: the new holder gets the whole ladder
        if lead.get("agent_id") and lead["agent_id"] != clock.get("agent_id"):
            clock = await self._assign(lead["_id"], clock, lead["agent_id"], now, "by hand")
        # hotter than when it started (more enquiries, a call back asked in the chat): the hot ladder from the start
        heat = ck.heat_of(lead, now, convs) if clock.get("kind") == "lead" else clock["heat"]
        if ck.HEATS.index(heat) < ck.HEATS.index(clock["heat"]):
            dl = ck.deadlines(clock.get("assigned_at") or clock["started_at"], heat)
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$set": {"heat": heat, "deadlines": dl},
                                                                  "$push": {"steps": _step("heat", now, to=heat)}})
            clock.update(heat=heat, deadlines=dl)
        holder = clock.get("agent_id")
        if holder in away and holder != self.owner and clock["heat"] == "hot" and "reassign" not in (clock.get("taken") or []):
            await self._take(lead, clock, "reassign", now, why="away")
            out["steps"] += 1
            return
        due = ck.due_steps(clock, now)
        # several steps due at once (the lead turned hot late, or the clock was just switched on): only the most serious one is
        # sent, the others are written down as passed over (6 Dec 2026: Sagar turned hot after 58 minutes and the owner got the
        # reminder, the overdue alert and "still yours" in the same minute, twice on WhatsApp)
        for step in due[:-1]:
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$addToSet": {"taken": step},
                                                                  "$push": {"steps": _step(step, now, skipped=True)}})
            clock.setdefault("taken", []).append(step)
        if due:
            await self._take(lead, clock, due[-1], now)
            out["steps"] += 1

    async def _open(self, lead: dict, old: Optional[dict], start: dict, now: datetime) -> dict:
        history = list((old or {}).get("history") or [])
        if old and old.get("started_at"):
            history = (history + [{k: v for k, v in ck.cycles_of(old)[-1].items()}])[-MAX_HISTORY:]
        dl = ck.deadlines(start["at"], start["heat"])
        backlog = now >= dl["reassign"]
        holder = lead.get("agent_id")
        doc = {"_id": lead["_id"], "lead_id": lead["_id"], "kind": start["kind"], "heat": start["heat"], "started_at": start["at"],
               "agent_id": holder, "first_agent": holder, "assigned_at": start["at"], "deadlines": dl, "taken": [],
               "claimed_at": None, "claimed_by": None, "responded_at": None, "responded_by": None, "responded_how": None,
               "closed_at": None, "backlog": backlog, "history": history, "opened_at": now, "visit": (old or {}).get("visit"),
               "wa_cards": (old or {}).get("wa_cards") or {},
               "steps": [_step("assigned", start["at"], to=holder, why="nobody called" if start["kind"] == "checkin" else None)]
               + ([_step("backlog", now)] if backlog else [])}
        if old:
            await self.c(CLOCKS).replace_one({"_id": lead["_id"]}, doc)
        else:
            await self.c(CLOCKS).insert_one(doc)
        return doc

    async def _assign(self, lead_id: str, clock: dict, to: str, now: datetime, why: str) -> dict:
        dl = ck.deadlines(now, clock["heat"])
        changes = {"agent_id": to, "assigned_at": now, "deadlines": dl, "taken": [], "claimed_at": None, "claimed_by": None}
        await self.c(CLOCKS).update_one({"_id": lead_id}, {"$set": changes, "$push": {"steps": _step("assigned", now, to=to, why=why)}})
        clock.update(changes)
        return clock

    # ---- the steps ----------------------------------------------------------------------------------------------------------------
    def _ref(self, lead: dict, now: datetime) -> dict:
        ref = {"lead_id": lead["_id"], "screen": "/studio/act"}
        if not ck.in_hours(now):
            ref["silent"] = True   # quiet hours: the push shows without a sound, and the lead is first in the 9 am queue
        return ref

    async def _tell_holder(self, lead: dict, holder: str, kind: str, text: str, now: datetime) -> None:
        """An alert to whoever works the lead for the account the clock is on: its sales person when the agent gave it to one."""
        ref = self._ref(lead, now)
        if lead.get("assigned_to") and holder == lead.get("agent_id"):
            holder, text, own = numbers.for_worker(lead, text, "/studio/act")
            ref = {**ref, **own}
        await self.notify(self.db, holder, kind, text, ref, now)

    def _who(self, lead: dict) -> str:
        return (lead.get("name") or "A buyer").strip()

    def _about(self, lead: dict) -> str:
        """What they asked for, in a few words: the projects they asked about on WhatsApp, else what the form said, else their own
        last message (6 Dec 2026: the alert read "WhatsApp enquiry (not stated)" for a buyer who had named three projects)."""
        asked = [str(x) for x in lead.get("asked_projects") or []]
        if asked:
            names = [x.replace("-", " ").title() for x in asked[:3]]
            more = f" and {len(asked) - 3} more" if len(asked) > 3 else ""
            return f"price sheet{'s' if len(asked) > 1 else ''} for {', '.join(names)}{more}"
        ask = handover.ask_of(lead.get("message"))
        bits = [ask["want"].lower() if ask["want"] else None, ask["topic"]]
        said = " · ".join(b for b in bits if b)
        if not said or said.lower().startswith("whatsapp enquiry"):
            said = (lead.get("last_message") or lead.get("message") or "")[:80]
        return said

    async def _alert(self, lead: dict, clock: dict, now: datetime) -> None:
        heat = clock["heat"]
        if heat == "cold" and clock.get("kind") == "lead":
            return   # its "new lead" alert went when it came in
        text = (f"{'Nobody called' if clock['kind'] == 'checkin' else 'Hot lead'}: {self._who(lead)} ({self._about(lead)}). "
                f"Call within {ck.LADDERS[heat].remind} min.")
        await self._record(lead, "alerted", now, would=text, to=clock.get("agent_id"))
        if not self.cfg.live:
            return
        if heat == "hot":
            await self._tell_holder(lead, clock["agent_id"], KINDS["alert"], text, now)
            if clock["kind"] == "checkin" and clock["agent_id"] != self.owner and self.owner:   # the owner hears of a broken promise directly
                await self.notify(self.db, self.owner, KINDS["owner"], text, self._ref(lead, now), now)
                if self.cfg.whatsapp:
                    await self._whatsapp(self.owner, lead, text, now)
        if self.cfg.whatsapp and heat in ("hot", "warm"):
            await self._whatsapp(self._works(lead, clock["agent_id"]), lead, text, now)

    @staticmethod
    def _works(lead: dict, holder: str) -> str:
        return worker_of(lead) if holder == lead.get("agent_id") else holder

    async def _record(self, lead: dict, step: str, now: datetime, **extra) -> None:
        shadow = not self.cfg.live
        await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$push": {"steps": {"$each": [_step(step, now, shadow=shadow or None, **extra)],
                                                                                   "$slice": -MAX_STEPS}}})

    async def _take(self, lead: dict, clock: dict, step: str, now: datetime, why: Optional[str] = None) -> None:
        """Take one ladder step (or, in shadow mode, write down what it would have done)."""
        await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$addToSet": {"taken": step}})
        clock.setdefault("taken", []).append(step)
        holder = clock.get("agent_id")
        waited = ck.minutes_text(ck.working_minutes(clock.get("assigned_at") or clock["started_at"], now))
        who, about = self._who(lead), self._about(lead)
        if clock.get("backlog"):
            await self._record(lead, step, now, backlog=True)
            return
        if step == "remind":
            if phone_hidden(lead, self._works(lead, holder)):   # they can't call a number they can't see yet (tracking.numbers)
                text = f"{who} has waited {waited} ({about}). Tap Claim and message them from the lead, or ask there for their number."
            else:
                text = f"{who} has waited {waited} for a call ({about}). Tap Claim and call them now."
            await self._record(lead, step, now, to=holder, would=text)
            if self.cfg.live:
                await self._tell_holder(lead, holder, KINDS["remind"], text, now)
            return
        if step == "owner":
            names = await self._names([holder])
            text = (f"Overdue: {who} ({HEAT_WORDS[clock['heat']].lower()}, {about}) has waited {waited} and "
                    f"{'you have' if holder == self.owner else names.get(holder, 'the agent') + ' has'} not called.")
            await self._record(lead, step, now, to=self.owner, would=text)
            if self.cfg.live and self.owner:
                await self.notify(self.db, self.owner, KINDS["owner"], text, self._ref(lead, now), now)
                if self.cfg.whatsapp:
                    await self._whatsapp(self.owner, lead, text, now)
            return
        if step == "reassign":
            await self._reassign(lead, clock, now, why or "time ran out", waited)

    async def _pick_next(self, lead: dict, exclude: set) -> Optional[str]:
        """The next available verified agent covering the lead's area, the one who got a lead longest ago first (round robin)."""
        project = await self.inbox.project_of(lead)
        away = await self._away()
        picks = []
        cov = await self.inbox.coverage_pool(lead, project)
        if cov and cov["mode"] == "presales":
            return None   # Coverage says presales decide this area: a lead is never moved on by itself
        if cov:
            # Coverage names who covers it (docs/plan/studio-coverage.md): only those agents, and nobody else when none can take it
            pool = set(cov["agents"])
            candidates = [a for a in await self.inbox.agents(self.owner) if a["agent_id"] in pool]
        else:
            candidates = await self.inbox.agent_shortlist(self.owner, lead, project)
        for a in candidates:
            if a["agent_id"] in exclude or a["agent_id"] in away or not a.get("has_whatsapp"):
                continue
            prof = await self.c("agent_public_profiles").find_one({"agent_id": a["agent_id"]})
            if not verification.is_verified(prof):
                continue
            d = await self.c(DESK).find_one({"_id": a["agent_id"]}) or {}
            picks.append((d.get("last_assigned_at") or datetime.min, a["agent_id"]))
        return min(picks)[1] if picks else None

    async def _reassign(self, lead: dict, clock: dict, now: datetime, why: str, waited: str) -> None:
        holder = clock.get("agent_id")
        who, about = self._who(lead), self._about(lead)
        before = {b.get("from") for b in lead.get("passed_back") or []} | {holder}
        # an agent's own lead (from their site or listing, never passed by the owner) cannot come back: take_back refuses it. Until
        # 14 Dec 2026 the clock moved it to the owner anyway, the next pass saw the lead still with the agent and gave it back "by
        # hand", and the ladder started again: one hot lead went round every 31 minutes and the owner got ~50 paid cards a day,
        # until Meta stopped delivering them (131000). Now it stays with its agent and the owner is told once.
        own_lead = bool(holder) and holder != self.owner and lead.get("passed_by") != self.owner
        if own_lead:
            plan = None
        elif holder and holder != self.owner:
            plan = "back to you" + (" then the next agent covering the area" if self.cfg.round_robin else "")
        elif self.cfg.move_owner_leads:
            plan = "to the next agent covering the area"
        else:
            plan = None
        names = await self._names([holder])
        if not self.cfg.live:
            await self._record(lead, "reassign", now, why=why, would=f"{who} ({about}), untouched for {waited}: "
                               + (f"move from {names.get(holder, 'the agent')} {plan}" if plan
                                  else f"stays with {names.get(holder, 'the agent')} (their own lead); you are told once" if own_lead
                                  else "stays with you; you are told again"))
            return
        to = holder or self.owner   # the lead moves only once take_back has really moved it
        try:
            if own_lead:
                pass   # stays with its agent, and is not passed on to another
            elif holder and holder != self.owner:
                await self.inbox.take_back(self.owner, lead["_id"], "clock", f"Nobody called in {waited} ({why})")
                to = self.owner
                if self.cfg.round_robin:
                    nxt = await self._pick_next(lead, before)
                    if nxt:
                        await self.inbox.pass_lead(self.owner, lead["_id"], nxt, by="clock")
                        to = nxt
            elif self.cfg.move_owner_leads:
                nxt = await self._pick_next(lead, before)
                if nxt:
                    await self.inbox.pass_lead(self.owner, lead["_id"], nxt, by="clock")
                    to = nxt
        except InboxError as e:
            log.warning("lead clock: reassign of %s failed: %s", lead["_id"], e)
        if to != self.owner:
            await self.c(DESK).update_one({"_id": to}, {"$set": {"last_assigned_at": now}}, upsert=True)
        tnames = await self._names([to, holder])
        await self._record(lead, "reassign", now, why=why, frm=holder, to=to)
        if to != holder:
            await self._assign(lead["_id"], clock, to, now, f"reassigned: {why}")
        if self.owner:
            moved = (f"moved from {tnames.get(holder, 'the agent')} to {'you' if to == self.owner else tnames.get(to, 'the next agent')}"
                     if to != holder else "is still yours" if to == self.owner
                     else f"is {tnames.get(holder, 'the agent')}'s own, so it stays with them: ask them to call, or call the buyer yourself")
            text = f"Nobody called {who} ({about}) in {waited}: the lead {moved}. Call them now."
            await self.notify(self.db, self.owner, KINDS["reassign"], text, self._ref(lead, now), now)
            if self.cfg.whatsapp:
                await self._whatsapp(self.owner, lead, text, now)
            if to != self.owner and self.cfg.whatsapp:   # the new agent hears of it as a new lead
                await self._whatsapp(to, lead, f"New lead for you: {who} ({about}). Call within {ck.LADDERS[clock['heat']].remind} min.", now)

    async def _whatsapp(self, to_agent: str, lead: dict, text: str, now: datetime) -> str:
        """A WhatsApp to a person on our side: free text inside their own 24 hours with our number, else the approved pass card
        with the alert in its 'asked for' line (as inbox/waiting.py does). -> status. Never raises."""
        try:
            prof = await self.inbox.reach(to_agent)
            digits = _lead_digits(prof or {})
            wa = self.inbox.whatsapp
            if not digits or wa is None or not getattr(wa.cfg, "phone_number_id", None):
                return "no_whatsapp"
            screen = "/studio/act"
            if to_agent == lead.get("assigned_to"):
                screen = lead_screen(lead, screen)
                text = numbers.redact(text) if phone_hidden(lead, to_agent) else text
            own = await self.c("whatsapp_conversations").find_one({"_id": f"{wa.cfg.phone_number_id}:{digits}"})
            if own and wa.in_window(own, now):
                return (await wa._send(own, f"{text} Open Studio: https://avasetu.in{screen}", now))["status"]
            # the paid card goes once a day per lead per person; the Studio push went either way
            told = ((await self.c(CLOCKS).find_one({"_id": lead["_id"]}) or {}).get("wa_cards") or {}).get(to_agent)
            if isinstance(told, datetime) and now - told < CARD_EVERY:
                return "already_told"
            card = handover.card(lead, await self.inbox.project_of(lead), hide_phone=to_agent != self.owner)
            params = handover.template_params(card)
            params[3] = text[:160].replace("\n", " ")
            status = (await self.inbox._tell_agent(prof, card, now, params=params))["whatsapp_status"]
            if status in ("sent", "dry_run"):
                await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$set": {f"wa_cards.{to_agent}": now}})
            return status
        except Exception as e:
            log.warning("lead clock WhatsApp to %s failed: %s", to_agent, type(e).__name__)
            return "failed"

    async def _visit_reminders(self, now: datetime) -> int:
        """The day before a booked visit, at VISIT_REMIND_HOUR IST: the agent is reminded and, inside the buyer's 24 hours, the buyer
        gets a reminder from our number."""
        if not self.cfg.live:
            return 0
        local = now + ck.IST
        if local.hour < VISIT_REMIND_HOUR:
            return 0
        soon = await self.c(CLOCKS).find({"visit.at": {"$gt": now, "$lte": now + timedelta(hours=36)}, "visit.reminded_at": None}).to_list(100)
        n = 0
        for d in soon:
            if (d["visit"]["at"] + ck.IST).date() - local.date() > timedelta(days=1):
                continue
            lead = await self.c("contacts").find_one({"_id": d["_id"]})
            if not lead or is_closed(lead):
                continue
            await self.c(CLOCKS).update_one({"_id": d["_id"]}, {"$set": {"visit.reminded_at": now}})
            when, project = _ist(d["visit"]["at"]), d["visit"].get("project") or "the project"
            who, text, ref = numbers.for_worker(lead, f"Site visit with {self._who(lead)} at {project}, {when}. Call them today to confirm.")
            await self.notify(self.db, who, KINDS["visit"], text, ref, now)
            digits = contactmod.wa_digits(lead.get("phone"))
            wa = self.inbox.whatsapp
            if digits and wa is not None and getattr(wa.cfg, "phone_number_id", None):
                conv = await self.c("whatsapp_conversations").find_one({"_id": f"{wa.cfg.phone_number_id}:{digits}"})
                if conv and wa.in_window(conv, now) and not conv.get("opted_out"):
                    try:
                        await wa._send(conv, f"Reminder: your site visit to {project} is on {when}. Reply here if you need to change "
                                             f"the time. Avasetu team", now)
                    except Exception as e:
                        log.warning("visit reminder to the buyer failed: %s", type(e).__name__)
            n += 1
        return n

    # ---- what agents do -----------------------------------------------------------------------------------------------------------
    # `only` below: the account's sales person (onboarding/seats.py). `viewer` stays the account, whose lead it is; they reach only the
    # leads assigned to them, and have none of the owner's powers.
    async def _lead_for(self, viewer: str, lead_id: str, only: Optional[str] = None) -> dict:
        lead = await self.c("contacts").find_one(for_account(viewer, only, lead_id) if only else {"_id": lead_id})
        if not lead or not self._shown(lead) or (lead.get("agent_id") != viewer and not self.is_owner(viewer)):
            raise InboxError("Lead not found", 404)
        return lead

    async def claim(self, viewer: str, lead_id: str, only: Optional[str] = None) -> dict:
        """'I have seen it and I am on it'. The clock keeps running until the first contact. Claiming no longer shows a hidden number
        (owner, 18 Dec 2026: agents chat through Studio until admin or presales approve the number; tracking/numbers.py)."""
        lead = await self._lead_for(viewer, lead_id, only)
        now = self.now()
        if lead.get("agent_id") != viewer and not self.is_owner(viewer):
            raise InboxError("This lead is with another agent", 409)
        viewer = only or viewer
        clock = await self.c(CLOCKS).find_one({"_id": lead["_id"]})
        if clock and not (clock.get("claimed_at") and clock.get("claimed_by") == viewer):
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$set": {"claimed_at": now, "claimed_by": viewer},
                                                                  "$push": {"steps": _step("claimed", now, by=viewer)}})
        return {"ok": True, "claimed_at": now, "phone": None if phone_hidden(lead, viewer) else lead.get("phone"),
                "phone_locked": phone_hidden(lead, viewer)}

    async def outcome(self, viewer: str, lead_id: str, outcome: str, note: str = "", visit_at: Optional[datetime] = None,
                      tracking: Optional[TrackingService] = None, person: Optional[str] = None,
                      only: Optional[str] = None) -> dict:
        """'How did it go?' after a call, in one tap. Logged as the lead's call (tracking), and each sets what comes next:
        no answer -> try again in 2 working hours, the next day, on day 5, then cold; visit booked -> reminders the day before.
        `person`: who is signed in, when they work another account's leads (presales on the house's); the call is theirs."""
        if outcome not in OUTCOMES:
            raise InboxError("Pick what happened", 422)
        lead = await self._lead_for(viewer, lead_id, only)
        holder = lead["agent_id"]
        if holder != viewer:
            raise InboxError("This lead is with another agent: take it over first", 409)
        if phone_hidden(lead, only or viewer):
            raise InboxError(f"You can log a call once {'your agent' if only else 'the team'} shows you this buyer's number. Ask for it on the lead.", 409)
        now = self.now()
        words = OUTCOMES[outcome] + (f": {note.strip()}" if note and note.strip() else "")
        project = await self.inbox.project_of(lead)
        tracking = tracking or TrackingService(self.db, now=self.now)
        cold = False
        if outcome == "spoke_interested":
            u = StageUpdate(call="answered", note=words)
        elif outcome == "spoke_not_interested":
            u = StageUpdate(call="answered", stage=said_no(lead), note=words)
        elif outcome == "wrong_number":
            u = StageUpdate(stage="not_interested", outcome=OutcomeIn(lost_reason="wrong_number"), note=words)
        elif outcome == "visit_booked":
            if not visit_at or visit_at <= now:
                raise InboxError("Pick the visit's date and time", 422)
            when = _ist(visit_at)
            u = StageUpdate(call="answered", stage="site_visit", note=f"{words} ({when})", visit_at=visit_at,
                            follow_up_at=visit_at - timedelta(days=1))
        else:
            tries = [k for k in lead.get("calls") or [] if k.get("outcome") == "no_answer" and isinstance(k.get("ts"), datetime)]
            first = min((k["ts"] for k in tries), default=now)
            again = ck.retry_after(len(tries) + 1, first, now)
            cold = again is None
            picked = reminder_ahead(lead, now)   # a time the person set themselves comes before our own next try
            what = (f" (follow-up {_ist(picked)})" if picked else " (3 tries: cold, parked for 30 days)" if cold
                    else f" (try again {_ist(again)})")
            u = StageUpdate(call="no_answer", note=words + what, follow_up_at=picked or again or now + timedelta(days=30))
        try:
            await tracking.update_stage(holder, lead["_id"], u, by=person or viewer, **({"only": only} if only else {}))
        except TrackingError as e:
            raise InboxError(str(e), e.status_code)
        sets: dict = {}
        if outcome == "visit_booked":
            sets["visit"] = {"at": visit_at, "project": (project or {}).get("name"), "reminded_at": None, "booked_at": now, "by": only or viewer}
        if cold:
            sets["heat"] = "cold"
        upd: dict = {"$push": {"steps": _step("outcome", now, by=person or viewer, outcome=outcome)}}
        if sets:
            upd["$set"] = sets
        if await self.c(CLOCKS).find_one({"_id": lead["_id"]}):
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, upd)
        return {"ok": True, "outcome": outcome, "next": _ist(u.follow_up_at) if u.follow_up_at else None, "cold": cold}

    async def hand_back(self, viewer: str, lead_id: str, note: str = "") -> dict:
        """An agent who cannot take a lead taps Pass: it goes back to the owner at once (and on to the next agent with round robin),
        without waiting for the clock."""
        lead = await self._lead_for(viewer, lead_id)
        if lead["agent_id"] != viewer or viewer == self.owner:
            raise InboxError("Only the agent who has this lead can pass it back", 409)
        now = self.now()
        why = f"passed back by the agent{': ' + note.strip() if note and note.strip() else ''}"
        await self.inbox.take_back(self.owner, lead["_id"], viewer, why)
        to = self.owner
        if self.cfg.round_robin:
            nxt = await self._pick_next(lead, {viewer} | {b.get("from") for b in lead.get("passed_back") or []})
            if nxt:
                await self.inbox.pass_lead(self.owner, lead["_id"], nxt, by="passed_back")
                to = nxt
        clock = await self.c(CLOCKS).find_one({"_id": lead["_id"]})
        if clock:
            await self.c(CLOCKS).update_one({"_id": lead["_id"]}, {"$push": {"steps": _step("passed_back", now, by=viewer, to=to)}})
            if not clock.get("responded_at") and not clock.get("closed_at"):
                await self._assign(lead["_id"], clock, to, now, why)
        names = await self._names([viewer, to])
        await self.notify(self.db, self.owner, KINDS["back"], f"{names.get(viewer, 'An agent')} passed {self._who(lead)} back"
                          f"{': ' + note.strip() if note and note.strip() else ''}. "
                          f"{'It is yours now.' if to == self.owner else 'It went to ' + names.get(to, 'the next agent') + '.'}",
                          {"lead_id": lead["_id"], "screen": f"/studio/leads/{lead['_id']}"}, now)
        return {"ok": True, "to": names.get(to) if to != self.owner else "the owner"}

    async def take_over(self, owner: str, lead_id: str) -> dict:
        if not self.is_owner(owner):
            raise InboxError("Only the owner takes leads over", 403)
        out = await self.inbox.take_back(self.owner, lead_id, owner, "taken over by the owner")
        clock = await self.c(CLOCKS).find_one({"_id": lead_id})
        if clock and not clock.get("responded_at") and not clock.get("closed_at"):
            await self._assign(lead_id, clock, self.owner, self.now(), "taken over by the owner")
        return {"ok": True, **out}

    async def reassign(self, owner: str, lead_ids: List[str], to: str, by: Optional[str] = None) -> dict:
        """The owner moves leads, one or a backlog at once: to an agent (a normal pass, the card goes) or back to the owner. From one
        agent to another is the same move (owner, 25 Dec 2026: "pre-sales can move a lead from one agent to another"). `by`: who is
        signed in, for the note."""
        if not self.is_owner(owner):
            raise InboxError("Only the owner reassigns leads", 403)
        away = bool(to) and to not in self.owners
        if away:
            await self.inbox._live_agent(to)   # before anything moves: a lead must not be left with nobody because the pick was wrong
        moved, failed = [], []
        for lid in lead_ids[:100]:
            try:
                lead = await self.c("contacts").find_one({"_id": lid})
                if not lead:
                    raise InboxError("Lead not found", 404)
                holder = lead.get("agent_id")
                if holder == to:
                    raise InboxError("They have this lead already", 409)
                # any of the owner's logins may have given it out, and it comes back to the one that did
                giver = holder if holder in self.owners else lead.get("passed_by") if lead.get("passed_by") in self.owners else self.owner
                if holder != giver:
                    await self.inbox.take_back(giver, lid, owner, "reassigned by the owner")
                if away:
                    kept = (await self.inbox.pass_lead(giver, lid, to, by="owner"))["lead_id"] or lid
                    if holder != giver:
                        names = await self._names([holder, to])
                        await add_note(self.db, kept, f"Moved from {names.get(holder) or 'an agent'} to {names.get(to) or 'an agent'}",
                                       by or owner, self.now())
                clock = await self.c(CLOCKS).find_one({"_id": lid})
                if clock and not clock.get("responded_at") and not clock.get("closed_at"):
                    await self._assign(lid, clock, to if away else self.owner, self.now(), "reassigned by the owner")
                moved.append(lid)
            except InboxError as e:
                failed.append({"lead_id": lid, "why": str(e)})
        return {"moved": moved, "failed": failed}

    async def set_available(self, viewer: str, available: bool) -> dict:
        now = self.now()
        await self.c(DESK).update_one({"_id": viewer}, {"$set": {"available": bool(available), "updated_at": now}}, upsert=True)
        return {"available": bool(available), "updated_at": now}

    async def available(self, viewer: str) -> bool:
        d = await self.c(DESK).find_one({"_id": viewer}) or {}
        return d.get("available", True) is not False

    async def _materials(self, viewer: str, lead_id: str, only: Optional[str]):
        """(files, why nothing can be sent, chat, now) for this lead: the project page's floor plans, brochure and our project
        sheet, each with the caption the buyer would read."""
        lead = await self._lead_for(viewer, lead_id, only)
        now = self.now()
        wa = self.inbox.whatsapp
        digits = contactmod.wa_digits(lead.get("phone"))
        conv = await self.c("whatsapp_conversations").find_one({"_id": f"{wa.cfg.phone_number_id}:{digits}"}) \
            if wa is not None and digits and getattr(wa.cfg, "phone_number_id", None) else None
        project = await self.inbox.project_of(lead)
        m = await wa_adapters.page_materials(self.db, project["slug"], now) if project else None
        files: List[dict] = []
        if m:
            name = m.get("name") or project["name"]
            plans = m.get("plans") or []
            files += [{"kind": "floor_plan", "label": f"Floor plan {i + 1} of {len(plans)}", "url": url, "caption": f"{name}: floor plan {i + 1}"}
                      for i, url in enumerate(plans)]
            if m.get("brochure"):
                files.append({"kind": "brochure", "label": "Brochure", "url": m["brochure"], "caption": f"{name} brochure",
                              "filename": f"{project['slug']}-brochure.pdf"})
            if m.get("sheet"):
                files.append({"kind": "sheet", "label": "Avasetu project sheet", "url": m["sheet"], "caption": f"{name}: Avasetu project sheet",
                              "filename": f"{project['slug']}-sheet.pdf"})
        for f in files:
            f["sent_before"] = f["url"] in ((conv or {}).get("sent_links") or [])
        why = None
        if not project:
            why = "We do not know which project they asked about."
        elif not files:
            why = f"We have no floor plans or brochure for {project['name']} yet."
        elif wa is None or not digits or not getattr(wa.cfg, "phone_number_id", None):
            why = "Our WhatsApp cannot reach them: no number to send to, or WhatsApp is not connected."
        elif conv and conv.get("opted_out"):
            why = "They replied STOP. Do not message them on WhatsApp."
        elif not conv or not wa.in_window(conv, now):
            why = ("They have not written in the last 24 hours, so WhatsApp will not deliver files. Send our approved message; "
                   "once they reply you can send these.")
        return (project or {}).get("name"), files, why, conv, now

    async def materials_of(self, viewer: str, lead_id: str, only: Optional[str] = None) -> dict:
        """What can be sent to this buyer, to open and pick from. Sends nothing."""
        project, files, why, _, _ = await self._materials(viewer, lead_id, only)
        return {"project": project, "files": [{k: v for k, v in f.items() if k != "filename"} for f in files], "can_send": why is None,
                "why_not": why}

    async def send_materials(self, viewer: str, lead_id: str, urls: List[str], by_id: Optional[str] = None, only: Optional[str] = None) -> dict:
        """The files the person picked, after looking at them (owner, 30 Dec 2026: "we need to see ourself first"), into the buyer's
        open WhatsApp chat. Only files the project has now, with the captions shown. It is a person writing to the buyer: the chat
        keeps who sent it and the bot stays quiet from here."""
        _, files, why, conv, now = await self._materials(viewer, lead_id, only)
        picked = [f for f in files if f["url"] in set(urls or [])]
        if why:
            raise InboxError(why, 409)
        if not picked or len(picked) != len(set(urls)):
            raise InboxError("Open the files, pick what to send and try again: the list may have changed", 409)
        wa = self.inbox.whatsapp
        sent, said = [], []
        for f in picked:
            conv["sent_links"] = [x for x in conv.get("sent_links") or [] if x != f["url"]]   # picked on purpose: it goes again
            kind = "image" if f["kind"] == "floor_plan" else "document"
            status = await materials.send_media(wa, conv, kind, f["url"], now, caption=f["caption"], filename=f.get("filename", ""),
                                                extra={"sent_by": "person", "by_id": by_id})
            sent.append(status)
            if status in materials.SENT:
                said.append({"role": "agent", "sent_by": "person", "by_id": by_id, "text": f["caption"], "ts": now, "status": status})
        changes = {"replies": conv.get("replies") or [], "sent_links": conv.get("sent_links") or []}
        if said:
            changes.update(messages=((conv.get("messages") or []) + said)[-20:], person_at=now, updated_at=now)
        await self.c("whatsapp_conversations").update_one({"_id": conv["_id"]}, {"$set": changes})
        if said:
            await self.inbox._contacted("wa", conv, conv.get("agent_id") or viewer, by_id or viewer, now)
        return {"ok": bool(said), "sent": len(said), "failed": len(sent) - len(said)}

    # ---- screens ------------------------------------------------------------------------------------------------------------------
    async def _row(self, lead: dict, clock: Optional[dict], convs: List[dict], names: Dict[str, str], now: datetime, viewer: str,
                   only: Optional[str] = None) -> dict:
        project = await self.inbox.project_of(lead)
        ask = handover.ask_of(lead.get("message"))
        req = lead.get("requirement") or {}
        lo, hi = req.get("budget_min_inr"), req.get("budget_max_inr")
        budget = f"{_money(lo)} to {_money(hi)}" if lo and hi and lo != hi else (f"up to {_money(hi)}" if hi else None)
        act = {"days": 0, "enquiries": 0, "projects_seen": 0, "page_count": 0, "taps": []}
        left = ck.time_left(clock, now) if clock else None
        nxt = ck.next_deadline(clock) if clock else None
        agent_name = "Avasetu" if viewer in self.owners else names.get(viewer, "Avasetu")
        unit = boardmod.unit_of(lead, project)
        msg = ready_message(agent_name, lead.get("name"), (project or {}).get("name"), unit)
        mine = lead.get("agent_id") == viewer
        locked = phone_hidden(lead, only or viewer)   # given to them and not approved yet (tracking/numbers.py)
        # everything below that can carry the buyer's own words: a number typed in them is hidden with the lead's
        safe = numbers.redact if locked else (lambda x: x)
        digits = None if locked else contactmod.wa_digits(lead.get("phone"))
        return {
            "lead_id": lead["_id"], "name": safe(lead.get("name")) if mine or viewer in self.owners else None,
            "phone": lead.get("phone") if (mine or viewer in self.owners) and not locked else None, "phone_locked": locked,
            "project": (project or {}).get("name"), "area": (project or {}).get("area") or ", ".join(req.get("localities") or [])[:60] or None,
            "wants": safe(ask["want"] or (self._about(lead) or None)), "budget": budget, "bhk": None if unit else req.get("bhk"), "unit": unit,
            "source": handover.source_text(lead), "signals": [safe(x) if isinstance(x, str) else x for x in boardmod.signals(lead, convs, act)[:3]],
            "why": why_here(lead, clock, handover.source_text(lead), names.get((clock or {}).get("claimed_by") or "")),
            "said": safe(buyer_words(lead)) if mine or viewer in self.owners else None, "project_url": (project or {}).get("url"),
            "heat": (clock or {}).get("heat") or ck.heat_of(lead, now, convs), "kind": (clock or {}).get("kind"),
            "started_at": (clock or {}).get("started_at"), "assigned_at": (clock or {}).get("assigned_at"),
            "minutes_left": round(left) if left is not None else None, "overdue": left is not None and left < 0,
            "next_step": nxt, "claimed_at": (clock or {}).get("claimed_at"), "claimed_by": names.get((clock or {}).get("claimed_by") or ""),
            "responded_at": (clock or {}).get("responded_at"), "backlog": bool((clock or {}).get("backlog")),
            "holder": names.get(lead.get("agent_id") or "") if viewer in self.owners else None, "holder_id": lead.get("agent_id"),
            "follow_up_due_at": lead.get("follow_up_due_at"),
            "whatsapp_url": f"https://wa.me/{digits}?text={quote(msg)}" if digits and (mine or viewer in self.owners) else None,
            "tel": f"tel:+{digits}" if digits and (mine or viewer in self.owners) else None,
            "has_project": bool(project),
            "steps": [{**s, **{k: safe(s[k]) for k in ("would", "why") if s.get(k)}, "word": STEP_WORDS.get(s["step"], s["step"]), "when": _ist(s.get("at"))} for s in ((clock or {}).get("steps") or [])[-12:]],
        }

    async def queue(self, viewer: str, only: Optional[str] = None) -> dict:
        """Act now, the viewer's one list of what they owe (docs/plan/studio-crm.md step 5); the owner sees every lead's. Each lead is
        in one place only, the first that fits:
          wrote       the buyer's latest message has had no person's answer (`unanswered`), newest first, however old the lead and
                      also one that was closed, or taken off the board before they wrote; the row keeps its countdown and open request
          items       a response clock running: nobody has reached them yet, least time left first
          waiting     something they asked of us that nobody has done (promises.open_request: floor plans, a visit to book, a call
                      back, a chat waiting for a person, an agent who has not reported), promises broken first, then newest
          follow_ups  a follow-up date up to tonight, however late (before 15 Dec 2026 one older than LOOK_BACK fell off every list)
        The owner also gets `owes`: per person holding leads, how many of each are late."""
        now = self.now()
        owner = self.is_owner(viewer) and not only
        q: dict = {"responded_at": None, "closed_at": None}
        mine: dict = {} if owner else for_account(viewer, only)
        q.update({} if owner else {"agent_id": viewer})
        clocks = {d["_id"]: d for d in await self.c(CLOCKS).find(q).to_list(MAX_LEADS)}
        end_of_day = (now + ck.IST).replace(hour=23, minute=59) - ck.IST
        due = [l for l in await self.c("contacts").find({**mine, "stage": STILL_OPEN, "follow_up_due_at": {"$lte": end_of_day}})
               .sort("follow_up_due_at", 1).to_list(MAX_LEADS) if l["_id"] not in clocks and self._shown(l)]
        leads = {l["_id"]: l for l in await self.c("contacts").find({"_id": {"$in": list(clocks)}, **(mine if only else {})}).to_list(MAX_LEADS)}
        leads = {k: v for k, v in leads.items() if not is_closed(v) and self._shown(v)}
        recent = [l for l in await self.c("contacts").find({**mine, "stage": STILL_OPEN, "created_at": {"$gte": now - REQUEST_DAYS}})
                  .sort("created_at", -1).to_list(MAX_LEADS) if l["_id"] not in clocks and not l.get("not_a_lead") and self._shown(l)]
        since = now - WROTE_FOR
        active = [l for l in await contactmod.leads_in_chats(self.db, since, mine)
                  if not l.get("not_a_lead") and not (l.get("whatsapp") or {}).get("opted_out")
                  and not (l.get("dm") or {}).get("opted_out") and self._shown(l)]
        taken_off: Dict[str, datetime] = {}   # what the owner took off the board is not a buyer to serve, until they write again
        if owner and (recent or active):
            ids = [l["_id"] for l in [*recent, *active]]
            taken_off = {d["_id"]: d.get("at") or now for d in await self.c("lead_board_off").find({"_id": {"$in": ids}}).to_list(len(ids) + 5)}
            recent = [l for l in recent if l["_id"] not in taken_off]
        everyone = {l["_id"]: l for l in [*leads.values(), *due, *recent, *active]}
        convs = await contactmod.conversations_by_lead(self.db, list(everyone.values())) if everyone else {}
        done = await self._done_at([l["_id"] for l in [*recent, *active]])
        wrote = {}
        for l in active:
            msg = unanswered(l, convs.get(l["_id"], []), done.get(l["_id"]), since)
            if msg and msg["at"] > taken_off.get(l["_id"], datetime.min):
                wrote[l["_id"]] = msg
        # open requests: of the recent leads, and of an older open lead that has just written
        seen = {l["_id"] for l in recent}
        open_asks = [*recent, *(l for l in active if l["_id"] in wrote and l["_id"] not in seen and l["_id"] not in clocks
                                and not is_closed(l))]
        waits: Dict[str, List[dict]] = {}
        for w in await self.c(waiting_mod.COLLECTION).find({"lead_id": {"$in": [l["_id"] for l in open_asks]}, "resolved_at": None}).to_list(MAX_LEADS):
            waits.setdefault(w["lead_id"], []).append(w)
        asked = {}
        for l in open_asks:
            req = promises.open_request(l, convs.get(l["_id"], []), waits.get(l["_id"], []), done.get(l["_id"]), now)
            if req:
                asked[l["_id"]] = req
        due = [l for l in due if l["_id"] not in asked and l["_id"] not in wrote]
        names = await self._names([viewer] + [l.get("agent_id") for l in everyone.values()] + [c.get("claimed_by") for c in clocks.values()])
        # who is called first: high value, then the rest, then small budgets (tracking/prospect.py), inside the first calls and follow-ups
        links = await leadlinks.page_links(self.db, [lead_project_slug(l) for l in everyone.values()], now) if everyone else {}
        rank = {lid: prospect.rank(l, (links.get(lead_project_slug(l) or "") or {}).get("price")) for lid, l in everyone.items()}

        def request_on(row: dict) -> dict:
            req = asked[row["lead_id"]]
            if row["phone_locked"]:
                req = {**req, "what": numbers.redact(req["what"])}
            if req["kind"] == "report" and not owner:   # the agent's own list asks them, not about them
                req = {**req, "label": "Report back", "what": "Passed to you: tell us whether you reached the buyer"}
            noted = promises.noted_after(everyone[row["lead_id"]], req["at"]) if req["kind"] != "report" else None
            if noted:
                if row["phone_locked"]:
                    noted = {**noted, "text": numbers.redact(noted["text"])}
                req = {**req, "noted": noted}
            return {**req, "waited": promises.waited(req["at"], now), "late": now - req["at"] > promises.LATE}

        rows = [await self._row(l, clocks.get(lid), convs.get(lid, []), names, now, viewer, only)
                for lid, l in leads.items() if lid not in wrote]
        rows.sort(key=lambda r: (rank[r["lead_id"]], ck.HEATS.index(r["heat"]) if r["minutes_left"] is not None and r["minutes_left"] < 0 else 3,
                                 r["minutes_left"] if r["minutes_left"] is not None else 10 ** 6))
        messages = []
        for lid, msg in sorted(wrote.items(), key=lambda kv: kv[1]["at"], reverse=True):
            l = everyone[lid]
            row = await self._row(l, clocks.get(lid) if lid in leads else None, convs.get(lid, []), names, now, viewer, only)
            text = " ".join(msg["text"].split())[:200]
            row["wrote"] = {"at": msg["at"], "channel": msg["channel"], "text": numbers.redact(text) if row["phone_locked"] else text,
                            "waited": promises.waited(msg["at"], now), "late": now - msg["at"] > promises.LATE}
            if lid in asked:
                row["request"] = request_on(row)
            row["late"] = bool(not is_closed(l) and row["follow_up_due_at"] and row["follow_up_due_at"] < now)
            messages.append(row)
        waiting = []
        for lid in asked:
            if lid in wrote:
                continue
            row = await self._row(everyone[lid], None, convs.get(lid, []), names, now, viewer, only)
            row["request"] = request_on(row)
            waiting.append(row)
        waiting.sort(key=lambda r: r["request"]["at"], reverse=True)
        waiting.sort(key=lambda r: not r["request"]["broken"])
        follow = [await self._row(l, None, convs.get(l["_id"], []), names, now, viewer, only) for l in due]
        for r in follow:
            r["late"] = bool(r["follow_up_due_at"] and r["follow_up_due_at"] < now)
        follow.sort(key=lambda r: (rank[r["lead_id"]], r["follow_up_due_at"] or now))
        for r in [*messages, *rows, *waiting, *follow]:
            r["high_value"] = rank[r["lead_id"]] == 0
        out = {"wrote": messages, "items": rows, "waiting": waiting, "follow_ups": follow,
               "available": await self.available(only or viewer), "owner": owner,
               "mode": self.cfg.mode, "in_hours": ck.in_hours(now)}
        if owner:
            out["owes"] = owes(rows, waiting, follow, {**names, **{o: "You" for o in self.owners}}, messages)
        return out

    async def request_of(self, viewer: str, lead_id: str, only: Optional[str] = None) -> dict:
        """{request}: what this buyer still waits for, or None, for the lead's page to ask "Is this request finished?" after a team
        note. The lead's holder or the owner, as for Mark done."""
        lead = await self._lead_for(viewer, lead_id, only)
        now = self.now()
        convs = (await contactmod.conversations_by_lead(self.db, [lead])).get(lead["_id"], [])
        waits = await self.c(waiting_mod.COLLECTION).find({"lead_id": lead["_id"], "resolved_at": None}).to_list(20)
        done = await self._done_at([lead["_id"]])
        req = promises.open_request(lead, convs, waits, done.get(lead["_id"]), now)
        return {"request": {"kind": req["kind"], "label": req["label"], "at": req["at"]} if req and req["kind"] != "report" else None}

    async def request_done(self, viewer: str, lead_id: str, note: str, person: Optional[str] = None, only: Optional[str] = None) -> dict:
        """What the buyer waited for is done (sent, called, booked) and Act now's "Mark done" says how: the lead's holder or the
        owner. The mark is the board's (board.mark_done); the person's words go on the lead as its note, so the lead's page says it
        too."""
        note = " ".join((note or "").split())[:300]
        if not note:
            raise InboxError("Write a short note saying what was done", 422)
        lead = await self._lead_for(viewer, lead_id, only)
        now = self.now()
        await boardmod.mark_done(self.db, lead["_id"], person or viewer, note, now)
        await TrackingService(self.db, now=self.now).update_stage(lead["agent_id"], lead["_id"], StageUpdate(note=f"Done: {note}"),
                                                                  by=person or viewer, only=only)
        return {"ok": True, "at": now}

    async def overdue(self) -> List[dict]:
        """Every lead past its owner-alert time with nobody's contact, most overdue first: {lead_id, heat, minutes, backlog, agent_id}."""
        now = self.now()
        out = []
        clocks = await self.c(CLOCKS).find({"responded_at": None, "closed_at": None}).to_list(MAX_LEADS)
        if self.house_only:
            ours = {l["_id"] for l in await self.c("contacts").find({"_id": {"$in": [d["_id"] for d in clocks]}}).to_list(MAX_LEADS) if self._shown(l)}
            clocks = [d for d in clocks if d["_id"] in ours]
        for d in clocks:
            mins = ck.overdue_minutes(d, now)
            if mins > 0:
                out.append({"lead_id": d["_id"], "heat": d["heat"], "minutes": round(mins), "waited": ck.minutes_text(mins),
                            "backlog": bool(d.get("backlog")), "agent_id": d.get("agent_id"), "started_at": d.get("started_at")})
        return sorted(out, key=lambda r: (ck.HEATS.index(r["heat"]), -r["minutes"]))

    async def overview(self, owner: str, days: int = 7) -> dict:
        """The owner's strip and coaching numbers: overdue leads by heat, and per agent the median time to first contact, the share
        within the limit and the leads reassigned away."""
        if not self.is_owner(owner):
            raise InboxError("Only the owner sees every agent's numbers", 403)
        now = self.now()
        late = await self.overdue()
        clocks = await self.c(CLOCKS).find({"$or": [{"started_at": {"$gte": now - timedelta(days=days)}},
                                                    {"history.started_at": {"$gte": now - timedelta(days=days)}}]}).to_list(2000)
        names = await self._names([c.get("first_agent") for c in clocks] + [c.get("agent_id") for c in clocks])
        stats = ck.agent_stats(clocks, now - timedelta(days=days), now, names)
        by_heat = {h: [r for r in late if r["heat"] == h] for h in ck.HEATS}
        untouched = sum(1 for _ in await self.c(CLOCKS).find({"responded_at": None, "closed_at": None}).to_list(MAX_LEADS))
        strip = None
        if late:
            parts = [f"{len(v)} {h}" + (f" ({v[0]['waited']})" if len(v) == 1 else "") for h, v in by_heat.items() if v]
            strip = f"{len(late)} lead{'s' if len(late) != 1 else ''} overdue: " + ", ".join(parts)
        return {"strip": strip, "overdue": late[:50], "overdue_count": len(late), "untouched": untouched,
                "by_heat": {h: len(v) for h, v in by_heat.items()}, "agents": stats, "days": days, "mode": self.cfg.mode,
                "names": {r["agent_id"]: names.get(r["agent_id"]) for r in late}}

    async def brief(self, now: Optional[datetime] = None) -> dict:
        """The morning summary for the owner (spec: WhatsApp at 9:30): yesterday's leads, first contact, overdue now, visits booked,
        'nobody called' replies. -> {text, numbers}."""
        now = now or self.now()
        today = (now + ck.IST).date()
        y0 = datetime.combine(today - timedelta(days=1), datetime.min.time()) - ck.IST
        y1 = y0 + timedelta(days=1)
        clocks = await self.c(CLOCKS).find({"$or": [{"started_at": {"$gte": y0}}, {"history.started_at": {"$gte": y0}}]}).to_list(2000)
        cycles = [c for d in clocks for c in ck.cycles_of(d) if isinstance(c.get("started_at"), datetime) and y0 <= c["started_at"] < y1
                  and c.get("kind") == "lead"]
        hot = sum(1 for c in cycles if c.get("heat") == "hot")
        took = [ck.working_minutes(c["started_at"], c["responded_at"]) for c in cycles if isinstance(c.get("responded_at"), datetime)]
        within = sum(1 for c in cycles if isinstance(c.get("responded_at"), datetime)
                     and ck.working_minutes(c["started_at"], c["responded_at"]) <= ck.limit_minutes(c.get("heat") or "warm"))
        late = await self.overdue()
        first = late[0] if late else None
        first_lead = await self.c("contacts").find_one({"_id": first["lead_id"]}) if first else None
        visits = await self.c(CLOCKS).count_documents({"visit.booked_at": {"$gte": y0, "$lt": y1}})
        broken = await self.c("contacts").count_documents({"checkin_answer": "not_reached", "checkin_answered_at": {"$gte": y0, "$lt": y1}})
        med = f"median {ck.minutes_text(median(took))}" if took else "nobody contacted yet"
        over = (f"Overdue now: {len(late)} (" + ", ".join(x for x in (self._about(first_lead) if first_lead else None, first["waited"]) if x) + ")"
                if late else "Overdue now: 0")
        text = (f"Yesterday: {len(cycles)} new lead{'s' if len(cycles) != 1 else ''} ({hot} hot). First contact: {med}, "
                f"{within}/{len(cycles)} within the time limit. {over}. Visits booked: {visits}. \"Nobody called\" replies: {broken}.")
        return {"text": text, "numbers": {"new": len(cycles), "hot": hot, "contacted": len(took), "within": within, "overdue": len(late),
                                          "visits": visits, "nobody_called": broken,
                                          "median_minutes": round(median(took), 1) if took else None}}

    async def tell_owner_whatsapp(self, text: str) -> str:
        """The owner's morning summary on WhatsApp: free text inside the owner's own 24 hours with our number (no paid template
        carries it yet). -> status: sent | dry_run | outside_window | no_whatsapp | failed."""
        try:
            prof = await self.c("agent_public_profiles").find_one({"agent_id": self.owner})
            digits = _lead_digits(prof or {})
            wa = self.inbox.whatsapp
            if not digits or wa is None or not getattr(wa.cfg, "phone_number_id", None):
                return "no_whatsapp"
            own = await self.c("whatsapp_conversations").find_one({"_id": f"{wa.cfg.phone_number_id}:{digits}"})
            if not own or not wa.in_window(own, self.now()):
                return "outside_window"
            return (await wa._send(own, text, self.now()))["status"]
        except Exception as e:
            log.warning("owner WhatsApp summary failed: %s", type(e).__name__)
            return "failed"


def unanswered(lead: dict, convs: List[dict], done_at: Optional[datetime], since: datetime) -> Optional[dict]:
    """{at, text, channel} of the buyer's latest message, when nobody on our side has acted since: no message, call or note by a
    person, no status a person moved, no Mark done. The bot's own answers do not count (owner, 1 Jan 2027: "buyer sends messages
    it should be in act now")."""
    said = [(m["ts"], m.get("text") or "", c["channel"]) for c in convs for m in c["doc"].get("messages") or []
            if m.get("role") in contactmod.THEM and isinstance(m.get("ts"), datetime) and m["ts"] >= since and m.get("text") != "[reaction]"]
    if not said:
        return None
    at, text, channel = max(said, key=lambda x: x[0])
    acted = [*contactmod.tried_at(lead, convs), done_at,
             *(c.get("at") for c in lead.get("stage_changes") or [] if c.get("by") not in contactmod.NOT_A_PERSON)]
    if any(isinstance(t, datetime) and t >= at for t in acted):
        return None
    return {"at": at, "text": text, "channel": channel}


def owes(items: List[dict], waiting: List[dict], follow: List[dict], names: Dict[str, str], wrote: Iterable[dict] = ()) -> List[dict]:
    """The owner's "who owes what": per person holding leads, the first calls past their time, the buyers waiting past
    promises.LATE (something they asked for, or a message with no answer) and the follow-ups past their date. One count per lead.
    Only people who owe something, the most first."""
    per: Dict[str, dict] = {}

    def add(row: dict, key: str) -> None:
        who = row.get("holder_id") or ""
        r = per.setdefault(who, {"agent_id": who, "name": names.get(who, "An agent"), "first_calls": 0, "waiting": 0, "follow_ups": 0})
        r[key] += 1
    for r in wrote:
        if r.get("overdue"):
            add(r, "first_calls")
        elif r["wrote"]["late"] or (r.get("request") or {}).get("late"):
            add(r, "waiting")
        elif r.get("late"):
            add(r, "follow_ups")
    for r in items:
        if r["overdue"]:
            add(r, "first_calls")
    for r in waiting:
        if r["request"]["late"]:
            add(r, "waiting")
    for r in follow:
        if r.get("late"):
            add(r, "follow_ups")
    rows = [{**r, "total": r["first_calls"] + r["waiting"] + r["follow_ups"]} for r in per.values()]
    return sorted(rows, key=lambda r: (-r["total"], r["name"]))


def health_row(late: List[dict], untouched: int, mode: str) -> dict:
    """Admin > Health's 'Leads overdue' row: warn for any hot lead over 15 min, bad for a hot lead over 60 min or 10+ untouched."""
    hot = [r for r in late if r["heat"] == "hot" and not r.get("backlog")]
    worst = max((r["minutes"] for r in hot), default=0)
    if (hot and worst >= 60) or untouched >= 10:
        status = "bad"
    elif hot or late:
        status = "warn"
    else:
        status = "ok"
    text = (f"{len(late)} overdue ({len(hot)} hot, longest {ck.minutes_text(max((r['minutes'] for r in late), default=0))}); "
            f"{untouched} with nobody's contact yet" if late or untouched else "Every lead answered in time")
    if mode != "on":
        text += f" (clock in {mode} mode)"
    return {"key": "leads_overdue", "label": "Leads overdue", "status": status, "text": text,
            "fix": "Open Studio > Leads > Act now and call the oldest hot lead first" if status != "ok" else ""}
