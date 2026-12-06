"""The Health rows the lead response spec added (6 Dec 2026), each one a failure that ran for days with nobody told: the WhatsApp
balance (Rs 40 to 0, login codes failing while Studio said "code sent"), Google impressions (12 to 23 Nov, ~2,000 a day to ~70),
robots.txt, and server memory (15 OOM kills a day on 4 Dec)."""
from datetime import datetime, timedelta

import pytest

from app.modules.admin import health
from app.modules.onboarding.invites import login_code_failures
from app.modules.whatsapp import health as wa

from ..fakes import FakeDb

NOW = datetime(2026, 12, 6, 6, 0)


def out(**kw):
    return {"direction": "out", "ts": NOW - timedelta(minutes=10), "status": "sent", **kw}


@pytest.mark.asyncio
async def test_a_send_refused_for_money_is_red_whatever_the_last_balance_said():
    db = FakeDb()
    await wa.record_balance(db, 84, "owner", NOW - timedelta(days=1))
    await db.get_collection("whatsapp_messages").insert_one(out(type="template", template="lead_checkin_v1"))
    s = await wa.status(db, NOW)
    assert wa.funds_row(s)["status"] == "ok" and "Rs 84 on 5 Dec, 1 paid message(s) sent since" in wa.funds_row(s)["text"]
    await db.get_collection("whatsapp_messages").insert_one(out(status="failed", error="131042 Business eligibility payment issue"))
    assert wa.funds_row(await wa.status(db, NOW))["status"] == "bad"


def test_the_balance_warns_under_50_and_is_red_under_15():
    row = lambda inr: wa.funds_row({"balance": {"inr": inr, "at": NOW}, "paid_since": 0})["status"]
    assert (row(84), row(40), row(10)) == ("ok", "warn", "bad")


@pytest.mark.asyncio
async def test_a_failed_login_code_or_agent_alert_is_red_and_three_failures_an_hour_warn():
    db = FakeDb()
    for _ in range(3):
        await db.get_collection("whatsapp_messages").insert_one(out(status="failed", error="131026 undeliverable"))
    s = await wa.status(db, NOW)
    assert wa.delivery_row(s, 0)["status"] == "warn"
    await db.get_collection("invites").insert_one({"_id": "+919800000002", "code_failed_at": NOW - timedelta(hours=1)})
    assert wa.delivery_row(s, await login_code_failures(db, NOW - timedelta(hours=24)))["status"] == "bad"
    await db.get_collection("whatsapp_messages").insert_one(out(delivery="failed", template="lead_passed_v2", error="131049"))
    assert wa.delivery_row(await wa.status(db, NOW), 0)["status"] == "bad"


def days(values):
    return [{"date": f"2026-11-{i + 1:02d}", "impressions": v, "clicks": 0} for i, v in enumerate(values)]


def test_impressions_warn_at_half_the_week_and_are_red_under_a_fifth_two_days_running():
    assert health.impressions_row(days([2000] * 9))["status"] == "ok"
    assert health.impressions_row(days([2000] * 8 + [900]))["status"] == "warn"
    assert health.impressions_row(days([2000] * 8 + [300]))["status"] == "warn"            # one day under 20% is a warning
    assert health.impressions_row(days([2000] * 9 + [300, 250]))["status"] == "bad"
    assert health.impressions_row(days([2000] * 5)) is None


def test_robots_txt_that_blocks_googlebot_or_does_not_load_is_red():
    ok = "User-agent: *\nAllow: /\nDisallow: /studio\n\nSitemap: https://avasetu.in/sitemap.xml"
    assert health.robots_row(200, ok)["status"] == "ok"
    assert health.robots_row(200, "User-agent: Googlebot\nDisallow: /\n\nUser-agent: *\nAllow: /")["status"] == "bad"
    assert health.robots_row(200, "User-agent: *\nDisallow: /")["status"] == "bad"
    assert health.robots_row(200, "User-agent: GPTBot\nDisallow: /\n\nUser-agent: *\nDisallow: /compare")["status"] == "ok"
    assert health.robots_row(502, "")["status"] == "bad"


def test_memory_warns_on_swap_and_is_red_after_an_oom_kill():
    assert health.memory_row(200 * 2**20, 0)["status"] == "ok"
    assert health.memory_row(3 * 2**30, 0)["status"] == "warn"
    assert health.memory_row(None, 2)["status"] == "bad"
