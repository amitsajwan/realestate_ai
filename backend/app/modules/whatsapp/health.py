"""WhatsApp's two Health rows (Studio > Admin): the prepaid balance and failed deliveries (spec, 6 Dec 2026: the Meta prepaid balance
went from Rs 40 to Rs 0 with no warning; login codes failed and Studio still said "code sent").

Meta gives no API that reads the prepaid balance of a WhatsApp account, so the balance is the reading the owner (or the assistant)
last typed in from Meta Billing, kept in `whatsapp_balance` (owned here, one document `_id: "current"`), with the paid templates
sent since that reading counted next to it. What Meta does tell us is a send refused for money (error 131042, "business eligibility
payment issue"), on the send itself or later on the status webhook: one of those is red at once, whatever the last reading said.

Read from `whatsapp_messages` (this module's): our outgoing records, `status` failed at send time or `delivery` failed by webhook.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.modules.onboarding.invites import login_code_failures
from app.platform.components import BAD, OK, WARN, Round, row

from . import config, dm_config

BALANCE = "whatsapp_balance"
FUNDS_CODES = ("131042",)                 # Meta: payment issue (prepaid funds out, card declined)
WARN_INR, RED_INR = 50, 15
FAILED_WARN_PER_HOUR = 3
# templates that carry an alert to a person on our side: a failed one means someone was not told (the pass card, the agent's report ask)
ALERT_TEMPLATES = ("lead_passed_v1", "lead_passed_v2", "agent_site_enquiry_v1", "lead_report_v1")


def _failed(m: dict) -> bool:
    return m.get("status") == "failed" or m.get("delivery") == "failed"


def _funds(m: dict) -> bool:
    return _failed(m) and any(code in str(m.get("error") or "") for code in FUNDS_CODES)


async def record_balance(db, inr: float, by: str, now: datetime) -> dict:
    doc = {"inr": round(float(inr), 2), "at": now, "by": by}
    await db.get_collection(BALANCE).update_one({"_id": "current"}, {"$set": doc, "$push": {"readings": {"$each": [doc], "$slice": -30}}},
                                                upsert=True)
    return doc


async def status(db, now: datetime) -> dict:
    """{balance: {inr, at, by} | None, paid_since, failed_hour, failed_day, funds_failures, alert_failures, last_failure}."""
    msgs = db.get_collection("whatsapp_messages")
    day = await msgs.find({"direction": "out", "ts": {"$gte": now - timedelta(hours=24)}}).to_list(5000)
    bal = await db.get_collection(BALANCE).find_one({"_id": "current"})
    paid = 0
    if bal and isinstance(bal.get("at"), datetime):
        paid = await msgs.count_documents({"direction": "out", "type": "template", "status": "sent", "ts": {"$gte": bal["at"]}})
    failed = [m for m in day if _failed(m)]
    last = max(failed, key=lambda m: m.get("ts") or now, default=None)
    return {"balance": {k: bal.get(k) for k in ("inr", "at", "by")} if bal else None, "paid_since": paid,
            "failed_hour": sum(1 for m in failed if (m.get("ts") or now) >= now - timedelta(hours=1)),
            "failed_day": len(failed), "funds_failures": sum(1 for m in failed if _funds(m)),
            "alert_failures": sum(1 for m in failed if m.get("template") in ALERT_TEMPLATES),
            "last_failure": {"at": last.get("ts"), "error": str(last.get("error") or "")[:160], "template": last.get("template")} if last else None}


def _ist_day(at: Optional[datetime]) -> str:
    if not isinstance(at, datetime):
        return ""
    t = at + timedelta(hours=5, minutes=30)
    return f"{t.day} {t:%b}"


def funds_row(s: dict) -> dict:
    """WhatsApp balance: warn under Rs 50, red under Rs 15 or on any send refused for money in the last 24 hours."""
    bal = s.get("balance")
    fix = "Add money in Meta Business Settings > Billing (WhatsApp prepaid), then type the new balance in Admin"
    if s.get("funds_failures"):
        return {"key": "whatsapp_funds", "label": "WhatsApp balance", "status": "bad",
                "text": f"{s['funds_failures']} message(s) refused by Meta for payment in 24 hours: login codes and alerts are not going",
                "fix": fix}
    if not bal:
        return {"key": "whatsapp_funds", "label": "WhatsApp balance", "status": "warn",
                "text": "No balance reading yet: type the balance from Meta Billing in Admin", "fix": fix}
    inr = bal["inr"]
    text = f"Rs {inr:g} on {_ist_day(bal.get('at'))}, {s.get('paid_since', 0)} paid message(s) sent since"
    status = "bad" if inr < RED_INR else "warn" if inr < WARN_INR else "ok"
    return {"key": "whatsapp_funds", "label": "WhatsApp balance", "status": status, "text": text, "fix": fix if status != "ok" else ""}


def delivery_row(s: dict, login_failures: int) -> dict:
    """WhatsApp delivery: warn at 3+ failed in an hour, red for any failed login code or alert to a person on our side."""
    bits = [f"{s.get('failed_day', 0)} failed in 24 hours"]
    if login_failures:
        bits.append(f"{login_failures} login code(s) not sent")
    if s.get("alert_failures"):
        bits.append(f"{s['alert_failures']} alert(s) to agents not sent")
    last = s.get("last_failure")
    if last and last.get("error"):
        bits.append(f"last: {last['error']}")
    if login_failures or s.get("alert_failures"):
        status = "bad"
    elif s.get("failed_hour", 0) >= FAILED_WARN_PER_HOUR:
        status = "warn"
    else:
        status = "ok"
    return {"key": "whatsapp_delivery", "label": "WhatsApp delivery", "status": status, "text": "; ".join(bits),
            "fix": "Open Meta Business Manager > WhatsApp Manager: check the balance, the number's quality and template status"
            if status != "ok" else ""}


def replies_row(wa) -> Dict:
    """WhatsApp replies: the switch, practice mode and the token."""
    if not wa.enabled:
        return (row("whatsapp", "WhatsApp", WARN, "WhatsApp replies are off", "Run deploy/gcp/whatsapp_connect.ps1 when ready"))
    elif wa.dry_run:
        return (row("whatsapp", "WhatsApp", WARN, "On, in practice mode: replies are worked out but not sent",
                         "Set WHATSAPP_DRY_RUN=false on the server to send replies"))
    elif not wa.can_send:
        return (row("whatsapp", "WhatsApp", BAD, "On, but no access token", "Run deploy/gcp/whatsapp_connect.ps1"))
    else:
        return (row("whatsapp", "WhatsApp", OK, "On and sending replies"))


def dm_row(dm) -> Dict:
    """Messenger and Instagram DMs: the switch, practice mode and the token."""
    if not dm.enabled:
        return (row("messenger", "Messenger and Instagram DMs", WARN, "DM replies are off",
                         "Subscribe the Page and Instagram to the /messenger/webhook, then set MESSENGER_ENABLED=true"))
    elif dm.dry_run:
        return (row("messenger", "Messenger and Instagram DMs", WARN, "On, in practice mode: replies are worked out but not sent",
                         "Set MESSENGER_DRY_RUN=false on the server to send replies"))
    elif not dm.can_send:
        return (row("messenger", "Messenger and Instagram DMs", BAD, "On, but no Page token", "Set META_PAGE_ACCESS_TOKEN"))
    else:
        return (row("messenger", "Messenger and Instagram DMs", OK, "On and sending replies"))


async def rows(r: Round) -> List[Dict]:
    utc = r.now.astimezone(timezone.utc).replace(tzinfo=None)
    st = await status(r.db, utc)
    return [replies_row(config.load()), dm_row(dm_config.load()), funds_row(st),
            delivery_row(st, await login_code_failures(r.db, utc - timedelta(hours=24)))]
