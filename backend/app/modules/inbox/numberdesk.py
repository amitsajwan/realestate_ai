"""Asking for and approving a buyer's hidden number in Studio (tracking.numbers holds the rules and the record; this file is the
team's side of it: who may do what, the names on the list, and the alert to the people who decide). docs/plan/studio-numbers.md.

  waiting   what waits for someone with approve_numbers: numbers asked for, and buyers who asked for a call or a visit
  detail    one lead's number: hidden or not, the request, and (approvers) the record of who asked, approved and was shown it
  ask       the person holding the lead asks for the number, with a note; everyone who approves hears of it. An agent's sales person
            asks their agent, who alone hears of it and shows it (PUT /inbox/leads/{id}/number/team, tracking.numbers.show_to_team)
  decide    approve (show it), decline (keep it hidden, with a reason) or hide (again); the holder hears of it

Permissions come from onboarding.roles (`approve_numbers`), never from a role's name, so a new role that may approve is one row
there. An approver decides only about leads the team gave out (`passed_by` is the house or the owner).
"""
import logging
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, Optional

from app.modules.onboarding import roles, seats
from app.modules.tracking import numbers

log = logging.getLogger(__name__)

Notify = Callable[..., Awaitable[Any]]
ASKED_KIND, DECIDED_KIND = "number_asked", "number_decided"
_DECIDE = {"approve": numbers.approve, "decline": numbers.decline, "hide": numbers.hide}


class NumberDesk:
    def __init__(self, db, notify: Optional[Notify] = None, now: Callable[[], datetime] = datetime.utcnow):
        self.db, self._notify, self.now = db, notify, now

    def _ref(self, lead_id: str) -> dict:
        return {"kind": "lead", "lead_id": lead_id, "path": f"/studio/leads/{lead_id}"}

    async def _tell(self, to: str, kind: str, text: str, lead_id: str) -> None:
        if not self._notify or not to:
            return
        try:
            await self._notify(self.db, to, kind, text, self._ref(lead_id), self.now())
        except Exception:   # the decision is saved; a lost alert must not undo it
            log.exception("number alert to %s failed", to)

    async def _team_lead(self, user: Any, lead_id: str) -> dict:
        if not roles.can(user, "approve_numbers"):
            raise numbers.NumberError("Only the team members who approve numbers can do this", 403)
        lead = await self.db.get_collection("contacts").find_one({"_id": lead_id})
        if not lead or lead.get("passed_by") not in {roles.desk_id(user), *roles.house_accounts()}:
            raise numbers.NumberError("Lead not found", 404)
        return lead

    async def waiting(self, user: Any) -> Dict[str, Any]:
        if not roles.can(user, "approve_numbers"):
            raise numbers.NumberError("Only the team members who approve numbers can see this list", 403)
        rows = await numbers.waiting(self.db, [roles.desk_id(user), *roles.house_accounts()])
        names = await roles.names(self.db, {r["for"] for r in rows} | {r["asked_by"] for r in rows if r.get("asked_by")})
        return {"items": [{**r, "for_name": names.get(r["for"], "An agent"),
                           "asked_by_name": names.get(r["asked_by"]) if r.get("asked_by") else None} for r in rows]}

    async def detail(self, user: Any, lead_id: str) -> Dict[str, Any]:
        """For an approver: the lead's number state and its record, with names. (The holder reads the same state on the lead page.)"""
        lead = await self._team_lead(user, lead_id)
        state = await numbers.state(self.db, lead, roles.desk_id(user))
        rows = await numbers.history(self.db, lead_id)
        req = state.get("request") or {}
        ids = {x for r in rows for x in (r.get("who"), r.get("for")) if x} | {
            x for x in (state.get("hidden_from"), lead.get("agent_id"), req.get("asked_by"), req.get("decided_by")) if x}
        names = await roles.names(self.db, ids)
        return {**state, "holder": lead.get("agent_id"), "holder_name": names.get(lead.get("agent_id") or "", "An agent"),
                "names": names, "history": rows}

    async def ask_agent(self, account: str, person: str, lead_id: str, note: str = "") -> Dict[str, Any]:
        """An agent's sales person asks the agent; the house does not hear of it."""
        out = await numbers.ask(self.db, lead_id, person, self.now(), note, viewer=account, only=person)
        lead = await self.db.get_collection("contacts").find_one({"_id": lead_id}) or {}
        who = (await seats.member_names(self.db, [(account, person)])).get((account, person), "Your sales person")
        await self._tell(account, ASKED_KIND, self._asked(who, lead, note), lead_id)
        return out

    @staticmethod
    def _asked(who: str, lead: dict, note: str) -> str:
        buyer = lead["name"].split()[0] if (lead.get("name") or "").strip() else "a buyer"
        return f"{who} asked for {buyer}'s number" + (f": {numbers.redact(' '.join(note.split()))[:140]}" if note.strip() else ".")

    async def ask(self, user: Any, lead_id: str, note: str = "") -> Dict[str, Any]:
        """The holder asks. Their desk is their own account (an agent or sales person)."""
        me = roles.desk_id(user)
        out = await numbers.ask(self.db, lead_id, str(getattr(user, "id", "") or me), self.now(), note, viewer=me)
        lead = await self.db.get_collection("contacts").find_one({"_id": lead_id}) or {}
        who = (await roles.names(self.db, [me])).get(me, "An agent")
        text = self._asked(who, lead, note)
        for to in await roles.with_permission(self.db, "approve_numbers"):
            if to != me:
                await self._tell(to, ASKED_KIND, text, lead_id)
        return out

    async def decide(self, user: Any, lead_id: str, action: str, note: str = "") -> Dict[str, Any]:
        if action not in _DECIDE:
            raise numbers.NumberError("Unknown action", 422)
        lead = await self._team_lead(user, lead_id)
        out = await _DECIDE[action](self.db, lead_id, str(getattr(user, "id", "") or roles.desk_id(user)), self.now(), note)
        buyer = (lead.get("name") or "").split()[0] if lead.get("name") else "the buyer"
        why = f" {' '.join(note.split())[:140]}" if note.strip() else ""
        text = {"approve": f"You can now see {buyer}'s number on the lead.{why}",
                "decline": f"The team kept {buyer}'s number hidden for now.{why} Keep messaging them from Studio.",
                "hide": f"{buyer}'s number is hidden from you again.{why} Keep messaging them from Studio."}[action]
        await self._tell(out.get("for") or "", DECIDED_KIND, text, lead_id)
        return out
