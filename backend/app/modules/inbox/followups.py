"""Lead follow-ups that do not wait for a person (owner, 2026-10-23: two website leads sat unanswered for 10 hours and 3 days).

Every INTERVAL_S:
  1. Auto follow-up (LEAD_AUTO_FOLLOWUP=true; off by default: each one is a paid WhatsApp template). A website form lead, or a
     website chat lead (owner, 2026-11-18: a buyer left their number in the chat on Sai Hemant's page, was told the team would
     WhatsApp the price sheet, and nothing came), of the owner's own agent (WHATSAPP_OWNER_AGENT_ID) that is still New, has consent and an Indian mobile, came in AUTO_DELAY to
     AUTO_WINDOW ago and nobody has contacted, gets the approved follow-up template, the same path as the Studio button
     (InboxService.start: once per 24 h, STOP respected, the bot answers their reply; the lead stays New until a person contacts them). Tried once per lead:
     `auto_followup_at` (+ `auto_followup_error`) is set before anything else, so a crash or a refusal never sends twice.
  2. Waiting alert (always on). A lead whose contact status (tracking/contact.py) is not_contacted or waiting_you for more than
     ALERT_AFTER gets one in-app notification (kind 'lead_waiting') to its agent; `waiting_alert_for` keeps the moment it was
     about, so the same wait is told once and a new wait (they wrote again) is told again. Leads older than ALERT_DAYS are left.
  3. Automatic pass (always on; the owner's rules are the switch). A lead of the owner's that came in PASS_DELAY to AUTO_WINDOW ago,
     is not won or lost and was never passed goes to the agent a rule in `lead_routes` names (its project page, the project's area,
     or an area they named: InboxService.route_for), through the same InboxService.pass_lead as the Studio button, so the agent gets
     the full handover card. PASS_DELAY leaves the auto follow-up its turn first (the template goes from Avasetu, then the agent
     calls). Tried once per lead (`auto_pass_at`); the owner gets one 'lead_auto_passed' alert saying who it went to and whether
     the WhatsApp to the agent went out.
  3b. Call back requests (always on; 5 Dec 2026 review). A "Call me back" of the owner's that no rule took goes to a verified
     agent who covers its area (auto_callbacks); with none, the owner is told it is his to call and the lead is due now.
  4. Agent site enquiry (always on). A form lead that came straight to an agent (their own site, not the owner's) in the last
     AGENT_WA_WINDOW and was never passed is sent to that agent on WhatsApp from our number, as the same card and approved template
     a pass uses (InboxService.tell_agent_of_lead), to their office number when the site has one (owner, 2026-10-30: House Deal's
     enquiries reach them on WhatsApp through Avasetu). Tried once per lead (`agent_wa_at`, `agent_wa_status`). The owner follows
     these like passes: `watched_by` puts the lead in their Leads > Passed (read only) and they get one 'agent_site_enquiry' alert.
  5. Week's check-in (always on; owner 2026-11-30: "a humble query, see if they are still interested"). A lead of the owner's, or one
     he passed to an agent, that came in CHECKIN_AFTER to CHECKIN_UNTIL ago, has consent and an Indian mobile and is not won or lost
     gets the approved check-in template from our number (InboxService.checkin; its buttons are answered in whatsapp/checkin.py:
     'nobody called' alerts the owner and the agent at once). Tried once per lead (`checkin_at`, `checkin_status`). Until Meta
     approves the template a send fails with NOT_APPROVED: the lead is left for later and no send is tried for NOT_APPROVED_WAIT.
  5a. Agent report (always on; owner 5 Dec 2026: 53 leads passed to House Deal and not one word back). A lead the owner passed
     REPORT_ASK_AFTER to REPORT_ASK_UNTIL ago whose agent has not reported (promises.agent_reported) gets the approved report template
     at the agent's WhatsApp (InboxService.ask_agent_report; its buttons are answered in whatsapp/agentreport.py), in the day
     (REPORT_HOURS, IST). Asked once per pass (`report_ask_at`, `report_ask_status`); a lead not reported a day after its pass is
     back on the owner's Act now either way (promises.open_request). Until Meta approves the template the sends wait as check-ins do.
  5b. Buyers waiting for a person (always on; inbox/waiting.py, 5 Dec 2026 review): a WhatsApp chat handed to a person, or with
     a message nobody answered, alerts its agent in Studio and on WhatsApp within minutes, escalates to the owner after 2 hours
     (the lead becomes due now) and is on the owner's morning list until a person writes in it.
  5c. Area partner invitations (PARTNER_OUTREACH=on; inbox/partners.py, owner 14 Dec 2026): agents in Studio > Agents >
     Partners hear about the buyers in their area from our number, with Join / Thinking / Not interested buttons.
  6. Buyer mind (BUYER_MIND=true; docs/plan/buyer-mind.md). A lead that came in, or whose buyer wrote, since the mind last
     thought about it gets a fresh Lead Brief for its agent, also when only the bot has answered them (owner, 2026-11-27: the bot
     answers every WhatsApp lead, and 4 of the first 5 got no brief because they read as in touch): `think`, passed in by app.wiring (the buyer mind sits above the
     Inbox), decides whether its brief is older than that moment. At most BRIEFS_PER_CYCLE a cycle, and none started after
     BRIEF_BUDGET, so a slow model never holds up the follow-ups and alerts above (it runs last).
Each lead is handled on its own: an error is logged and the rest go on.
"""
import asyncio
import logging
import os
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

from app.core.database import get_database
from app.modules.concierge import config as concierge_config
from app.modules.onboarding import verification
from app.modules.tracking import contact as contactmod
from app.modules.tracking import numbers
from app.modules.tracking.due import call_by, followup_due
from app.modules.tracking.stages import STILL_OPEN
from app.platform.heartbeats import heartbeat, note

from . import appointments, handover, partners, promises, waiting
from .board import LeadBoard

log = logging.getLogger(__name__)

INTERVAL_S = 300
AUTO_CHANNELS = ("form", "chat")      # leads that left a number on our website; WhatsApp and DM leads are already in a chat
AUTO_DELAY = timedelta(minutes=2)       # a person who is at the desk may call first
AUTO_WINDOW = timedelta(hours=24)       # older leads are not messaged out of the blue by the machine
ALERT_AFTER = timedelta(hours=2)
ALERT_DAYS = 14
ALERT_KIND = "lead_waiting"
PASS_DELAY = timedelta(minutes=4)
PASSED_KIND = "lead_auto_passed"
MAX_LEADS = 500
AGENT_WA_WINDOW = timedelta(hours=1)    # a lead from before this step went live is not sent late
CHECKIN_AFTER = timedelta(days=7)
CHECKIN_UNTIL = timedelta(days=30)      # an older enquiry is not asked about out of the blue
CHECKINS_PER_CYCLE = 20
NOT_APPROVED = "132001"                 # Meta: the template does not exist (yet) in that language: it is still under review
NOT_APPROVED_WAIT = timedelta(hours=1)
_not_approved_until: Optional[datetime] = None
REPORT_ASK_AFTER = timedelta(hours=4)   # time to call first
REPORT_ASK_UNTIL = timedelta(days=3)    # an older pass is not asked about out of the blue
REPORT_HOURS = (10, 20)                 # IST hours the agent is asked in
REPORTS_PER_CYCLE = 10
_report_not_approved_until: Optional[datetime] = None
BRIEFS_PER_CYCLE = 6
BRIEF_BUDGET = timedelta(minutes=2)     # no new brief is started after this much of a cycle: each one may take 90 s

Think = Callable[[object, str, str, Optional[datetime]], Awaitable[str]]   # (db, agent_id, lead_id, since) -> off|fresh|thought
_think: Optional[Think] = None


def configure(think: Optional[Think] = None) -> None:
    """app.wiring: the buyer mind's background run (BuyerMind.think_if_due)."""
    global _think
    _think = think


def auto_on() -> bool:
    return os.getenv("LEAD_AUTO_FOLLOWUP", "").strip().lower() in ("1", "true", "yes", "on")


def _owner() -> str:
    from app.modules.whatsapp.config import load
    return load().owner_agent_id or ""


async def auto_followups(db, inbox, owner: str, now: datetime) -> int:
    """Send the follow-up template to fresh, uncontacted form and chat leads of `owner`. Returns how many went out."""
    leads = await db.get_collection("contacts").find({
        "agent_id": owner, "channel": {"$in": list(AUTO_CHANNELS)}, "stage": "new", "created_at": {"$gte": now - AUTO_WINDOW},
        "auto_followup_at": {"$exists": False}}).to_list(MAX_LEADS)
    leads = [c for c in leads if c["created_at"] <= now - AUTO_DELAY and c.get("consent") and contactmod.wa_digits(c.get("phone"))]
    if not leads:
        return 0
    convs = await contactmod.conversations_by_lead(db, leads)
    sent = 0
    for c in leads:
        if contactmod.state_of(c, convs[c["_id"]])["state"] != "not_contacted":
            continue
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_followup_at": now}})
        try:
            r = await inbox.start(owner, c["_id"], "auto")
            sent += bool(r.get("sent"))
        except Exception as e:   # InboxError (no WhatsApp, STOP, sent already) or a send failure: kept on the lead, not retried
            log.warning("lead follow-up not sent for %s: %s", c["_id"], e)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_followup_error": str(e)[:200]}})
    return sent


async def auto_passes(db, inbox, owner: str, now: datetime, notify: Optional[Callable] = None) -> int:
    """Pass the owner's fresh leads that a rule names to that rule's agent. Returns how many were passed."""
    if notify is None:
        from app.modules.notifications.service import notify
    if not await db.get_collection("lead_routes").find_one({"owner_id": owner}) and not await inbox.has_coverage_rules():
        return 0
    leads = await db.get_collection("contacts").find({
        "agent_id": owner, "created_at": {"$gte": now - AUTO_WINDOW}, "stage": STILL_OPEN,
        "passed_at": {"$exists": False}, "auto_pass_at": {"$exists": False}}).to_list(MAX_LEADS)
    passed = 0
    for c in leads:
        if c["created_at"] > now - PASS_DELAY:
            continue
        try:
            rule = await inbox.route_for(owner, c, await inbox.project_of(c))
            if not rule:
                continue
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_pass_at": now}})
            r = await inbox.pass_lead(owner, c["_id"], rule["agent_id"], by="auto", rule=rule)
            await db.get_collection("lead_routes").update_one({"_id": rule["id"]}, {"$inc": {"passed": 1}})
            await inbox.rule_used(rule)
            wa = ("WhatsApp to them sent" if r["whatsapp_status"] in ("sent", "dry_run") else
                  f"WhatsApp to them not sent ({r.get('whatsapp_error') or r['whatsapp_status']}): send it from Studio > Leads > Passed")
            await notify(db, owner, PASSED_KIND, f"{c.get('name') or 'A lead'} went to {r['passed_to']} by your {rule['label']} rule. {wa}.",
                         {"lead_id": r["lead_id"], "whatsapp_url": r.get("whatsapp_url")}, now)
            passed += 1
        except Exception as e:   # InboxError (agent retired, lead gone) or a send failure: kept on the lead, not retried
            log.warning("automatic pass failed for lead %s: %s", c["_id"], e)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_pass_error": str(e)[:200]}})
    return passed


CALLBACK_KIND = "callback_unassigned"


async def auto_callbacks(db, inbox, owner: str, now: datetime, notify: Optional[Callable] = None) -> int:
    """A "Call me back" request of the owner's that no rule passed goes to a MahaRERA-verified agent who covers its area (an area
    they declared, or a fresh listing there: InboxService.agent_shortlist), through the same pass as the Studio button (5 Dec 2026
    review: 3 callbacks that week, Baner, Ravet and Wagholi, sat unassigned). When no verified agent covers it, the owner is told
    once that it is his to call, and the lead goes on the call list (tracking.due.call_by). Tried once per lead (`auto_pass_at`). Returns how many were passed."""
    if notify is None:
        from app.modules.notifications.service import notify
    leads = await db.get_collection("contacts").find({
        "agent_id": owner, "created_at": {"$gte": now - AUTO_WINDOW}, "stage": STILL_OPEN,
        "passed_at": {"$exists": False}, "auto_pass_at": {"$exists": False}}).to_list(MAX_LEADS)
    passed = 0
    for c in leads:
        if c["created_at"] > now - PASS_DELAY or handover.ask_of(c.get("message"))["want"] != "A call back":
            continue
        try:
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_pass_at": now}})
            project = await inbox.project_of(c)
            areas = inbox._areas(c, project)
            pick = None
            for a in await inbox.agent_shortlist(owner, c, project):
                prof = await db.get_collection("agent_public_profiles").find_one({"agent_id": a["agent_id"]})
                if a.get("has_whatsapp") and verification.is_verified(prof):
                    pick = a
                    break
            where = ", ".join(areas) or "an area we do not know"
            if not pick:
                await followup_due(db, c["_id"], call_by(now), f"Call back request ({where}): no verified agent covers it, call them yourself",
                                   at=now)
                await notify(db, owner, CALLBACK_KIND, f"{c.get('name') or 'A buyer'} asked for a call back ({where}). No verified agent covers "
                             f"it, so it is yours to call.", {"lead_id": c["_id"], "screen": f"/studio/leads/{c['_id']}"}, now)
                continue
            r = await inbox.pass_lead(owner, c["_id"], pick["agent_id"], by="auto_callback")
            wa = ("WhatsApp to them sent" if r["whatsapp_status"] in ("sent", "dry_run") else
                  f"WhatsApp to them not sent ({r.get('whatsapp_error') or r['whatsapp_status']}): send it from Studio > Leads > Passed")
            await notify(db, owner, PASSED_KIND, f"{c.get('name') or 'A lead'}'s call back went to {r['passed_to']}, a verified agent for "
                         f"{where} ({'; '.join(pick['reasons'])}). {wa}.", {"lead_id": r["lead_id"], "whatsapp_url": r.get("whatsapp_url")}, now)
            passed += 1
        except Exception as e:   # InboxError (agent retired, lead gone) or a send failure: kept on the lead, not retried
            log.warning("callback pass failed for lead %s: %s", c["_id"], e)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"auto_pass_error": str(e)[:200]}})
    return passed


async def checkins(db, inbox, owner: str, now: datetime) -> int:
    """The week's check-in to the owner's leads and those he passed, each once. Returns how many went out."""
    global _not_approved_until
    if _not_approved_until and now < _not_approved_until:
        return 0
    leads = await db.get_collection("contacts").find({
        "$or": [{"agent_id": owner}, {"passed_by": owner}], "stage": STILL_OPEN,
        "created_at": {"$gte": now - CHECKIN_UNTIL, "$lte": now - CHECKIN_AFTER}, "checkin_at": {"$exists": False}}).to_list(MAX_LEADS)
    leads = [c for c in leads if c.get("consent") and not (c["consent"] or {}).get("withdrawn_at")
             and not (c.get("whatsapp") or {}).get("opted_out") and not c.get("not_a_lead") and contactmod.wa_digits(c.get("phone"))]
    sent = 0
    for c in sorted(leads, key=lambda c: c["created_at"])[:CHECKINS_PER_CYCLE]:
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"checkin_at": now}})
        try:
            r = await inbox.checkin(c)
        except Exception as e:   # WhatsApp not connected, or a store error: kept on the lead, not retried
            log.warning("check-in not sent for %s: %s", c["_id"], e)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"checkin_status": "failed", "checkin_error": str(e)[:200]}})
            continue
        if r["status"] == "failed" and NOT_APPROVED in str(r.get("why")):   # still under Meta's review: this lead and the rest wait
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$unset": {"checkin_at": ""}})
            await db.get_collection("whatsapp_messages").delete_one({"_id": r["record"]})   # not a message anyone got
            _not_approved_until = now + NOT_APPROVED_WAIT
            log.info("check-ins wait: the check-in template is not approved yet")
            return sent
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"checkin_status": r["status"], "checkin_error": r.get("why")}})
        sent += r["status"] in ("sent", "dry_run")
    return sent


async def agent_reports(db, inbox, owner: str, now: datetime) -> int:
    """Ask each agent, once per pass, whether they reached the buyer the owner passed them. Returns how many asks went out."""
    global _report_not_approved_until
    if _report_not_approved_until and now < _report_not_approved_until:
        return 0
    if not REPORT_HOURS[0] <= (now + timedelta(hours=5, minutes=30)).hour < REPORT_HOURS[1]:
        return 0
    leads = await db.get_collection("contacts").find({
        "passed_by": owner, "agent_id": {"$ne": owner}, "stage": STILL_OPEN,
        "passed_at": {"$gte": now - REPORT_ASK_UNTIL, "$lte": now - REPORT_ASK_AFTER}, "report_ask_at": {"$exists": False}}).to_list(MAX_LEADS)
    leads = [c for c in leads if not promises.agent_reported(c)]
    sent = 0
    for c in sorted(leads, key=lambda c: c["passed_at"])[:REPORTS_PER_CYCLE]:
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"report_ask_at": now}})
        try:
            r = await inbox.ask_agent_report(c)
        except Exception as e:   # WhatsApp not connected, or a store error: kept on the lead, not retried
            log.warning("agent report ask not sent for %s: %s", c["_id"], e)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"report_ask_status": "failed", "report_ask_error": str(e)[:200]}})
            continue
        if r["status"] == "failed" and NOT_APPROVED in str(r.get("why")):   # still under Meta's review: this lead and the rest wait
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$unset": {"report_ask_at": ""}})
            if r.get("record"):
                await db.get_collection("whatsapp_messages").delete_one({"_id": r["record"]})   # not a message anyone got
            _report_not_approved_until = now + NOT_APPROVED_WAIT
            log.info("agent reports wait: the report template is not approved yet")
            return sent
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"report_ask_status": r["status"], "report_ask_error": r.get("why")}})
        sent += r["status"] in ("sent", "dry_run")
    return sent


SITE_KIND = "agent_site_enquiry"


async def agent_site_enquiries(db, inbox, owner: str, now: datetime, notify: Optional[Callable] = None) -> int:
    """Send each fresh form lead on an agent's own site to that agent's WhatsApp and tell the owner. Returns how many went out."""
    if notify is None:
        from app.modules.notifications.service import notify
    leads = await db.get_collection("contacts").find({
        "agent_id": {"$nin": [owner, None, ""]}, "channel": "form", "created_at": {"$gte": now - AGENT_WA_WINDOW},
        "passed_at": {"$exists": False}, "agent_wa_at": {"$exists": False}}).to_list(MAX_LEADS)
    sent = 0
    for c in leads:
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"agent_wa_at": now, "watched_by": owner}})
        r: dict = {}
        try:
            r = await inbox.tell_agent_of_lead(c)
            status, error = r["whatsapp_status"], r.get("whatsapp_error")
        except Exception as e:   # InboxError (retired account) or a send failure: kept on the lead, not retried
            status, error = "failed", str(e)[:200]
        if status != "sent":
            log.warning("agent site enquiry %s not sent to the agent: %s %s", c["_id"], status, error)
        await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {
            "agent_wa_status": status, "agent_wa_error": error, "agent_wa_text": r.get("text")}})
        sent += status == "sent"
        wa = "WhatsApp to them sent" if status in ("sent", "dry_run") else f"WhatsApp to them not sent ({error or status})"
        try:
            await notify(db, owner, SITE_KIND, f"{c.get('name') or 'A buyer'} enquired on {r.get('agent_name') or 'an agent'}'s site. {wa}.",
                         {"lead_id": c["_id"], "screen": f"/studio/leads/{c['_id']}"}, now)
        except Exception:
            log.exception("owner alert for agent site enquiry %s failed", c["_id"])
    return sent


def _alert_text(c: dict, state: str, waited: timedelta) -> str:
    hours = int(waited.total_seconds() // 3600)
    took = f"{hours // 24} days" if hours >= 48 else f"{hours} hours"
    what = (c.get("last_message") or c.get("message") or "").strip()
    about = f" ({what[:80]})" if what else ""
    if state == "waiting_you":
        return f"{c.get('name') or 'A buyer'} replied {took} ago and is waiting for an answer{about}."
    if state == "not_delivered":
        return f"WhatsApp could not reach {c.get('name') or 'a new lead'}, so nobody has reached them yet. Call them instead{about}."
    return f"{c.get('name') or 'A new lead'} came in {took} ago and nobody has contacted them yet{about}."


async def waiting_alerts(db, now: datetime, notify: Optional[Callable] = None) -> int:
    """One alert per wait for leads nobody has reached or answered in ALERT_AFTER, and at once for a lead our WhatsApp did not
    reach. Returns how many alerts."""
    if notify is None:
        from app.modules.notifications.service import notify
    leads = await db.get_collection("contacts").find({
        "stage": STILL_OPEN, "created_at": {"$gte": now - timedelta(days=ALERT_DAYS)}}).to_list(MAX_LEADS)
    if not leads:
        return 0
    convs = await contactmod.conversations_by_lead(db, leads)
    told = 0
    for c in leads:
        try:
            s = contactmod.state_of(c, convs[c["_id"]])
            # an undelivered WhatsApp is told at once: waiting longer only means nobody calls (18 Dec 2026)
            wait = timedelta(0) if s["state"] == "not_delivered" else ALERT_AFTER
            if s["state"] not in ("not_contacted", "waiting_you", "not_delivered") or not s["at"] or now - s["at"] < wait:
                continue
            if c.get("waiting_alert_for") == s["at"]:
                continue
            who, text, ref = numbers.for_worker(c, _alert_text(c, s["state"], now - s["at"]))
            await notify(db, who, ALERT_KIND, text, ref, now)
            await db.get_collection("contacts").update_one({"_id": c["_id"]}, {"$set": {"waiting_alert_for": s["at"]}})
            told += 1
        except Exception:
            log.exception("waiting alert failed for lead %s", c.get("_id"))
    return told


async def fresh_briefs(db, now: datetime, think: Optional[Think] = None, clock: Callable[[], datetime] = datetime.utcnow) -> int:
    """A new Lead Brief for each open lead that came in or heard from its buyer since its last brief, newest first. Returns
    how many were thought about."""
    think = think or _think
    if think is None:
        return 0
    leads = await db.get_collection("contacts").find({
        "stage": STILL_OPEN, "created_at": {"$gte": now - timedelta(days=ALERT_DAYS)}}).to_list(MAX_LEADS)
    if not leads:
        return 0
    convs = await contactmod.conversations_by_lead(db, leads)
    due = []
    for c in leads:
        s = contactmod.state_of(c, convs[c["_id"]])
        if s["state"] in ("not_contacted", "waiting_you") and s["at"]:
            due.append((s["at"], c))
        elif s["by"] == "bot":     # the bot answered, no person has yet: the brief follows the buyer's last message
            since = contactmod.last_heard(convs[c["_id"]]) or c.get("created_at")
            if since:
                due.append((since, c))
    due.sort(key=lambda x: x[0], reverse=True)
    start, done = clock(), 0
    for since, c in due:
        if done >= BRIEFS_PER_CYCLE or clock() - start > BRIEF_BUDGET:
            break
        try:
            r = await think(db, c["agent_id"], c["_id"], since)
        except Exception:
            log.exception("buyer mind failed for lead %s", c.get("_id"))
            continue
        if r == "off":
            return done
        done += r == "thought"
    return done


async def cycle(db, now: datetime) -> None:
    owner = _owner()
    if owner:
        from app.modules.inbox.service import InboxService
        from app.modules.whatsapp.router import build_service
        inbox = InboxService(db, build_service(db=db), now=lambda: now)
        if auto_on():
            n = await auto_followups(db, inbox, owner, now)
            if n:
                log.info("lead follow-ups: %d sent", n)
        n = await auto_passes(db, inbox, owner, now)
        if n:
            log.info("lead follow-ups: %d passed to agents by rule", n)
        n = await auto_callbacks(db, inbox, owner, now)
        if n:
            log.info("lead follow-ups: %d call back requests passed to a verified agent by area", n)
        n = await agent_site_enquiries(db, inbox, owner, now)
        if n:
            log.info("lead follow-ups: %d agent site enquiries sent to the agent on WhatsApp", n)
        n = await checkins(db, inbox, owner, now)
        if n:
            log.info("lead follow-ups: %d week check-ins sent", n)
        n = await agent_reports(db, inbox, owner, now)
        if n:
            log.info("lead follow-ups: %d agents asked whether they reached the buyer", n)
        w = await waiting.run(db, inbox, owner, now)
        if any(w.values()):
            log.info("lead follow-ups: buyers waiting for a person %s", w)
        a = await appointments.run(db, inbox, owner, now)
        if any(a.values()):
            log.info("lead follow-ups: booked calls, visits and promises %s", a)
        try:
            board = LeadBoard(db, inbox, concierge_config.owner_ids() or (owner,), now=lambda: now)
            p = await partners.Partners(db, inbox, board, owner, now=lambda: now).run()
            if p["sent"]:
                log.info("lead follow-ups: %d partner invitations and buyer messages to agents", p["sent"])
        except Exception as e:
            log.exception("lead follow-ups: partner invitations failed")
            note("partner invitations", e)
    n = await waiting_alerts(db, now)
    if n:
        log.info("lead follow-ups: %d waiting alerts", n)
    n = await fresh_briefs(db, now)
    if n:
        log.info("lead follow-ups: %d leads thought about by the buyer mind", n)


async def loop() -> None:
    while True:
        try:
            async with heartbeat("lead_followups", get_database):
                await cycle(get_database(), datetime.utcnow())
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("lead follow-ups: cycle failed")
        await asyncio.sleep(INTERVAL_S)
