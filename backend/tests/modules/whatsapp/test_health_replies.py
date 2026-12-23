"""The WhatsApp and Messenger rows say what happened to buyers' messages, not what the settings hold: "On and sending replies" was
read from a switch and a token."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.modules.whatsapp import health
from app.modules.whatsapp.jobs import COLLECTION
from app.platform.components import Round

from ..fakes import FakeDb

NOW = datetime(2026, 12, 23, 9, 0)
ON = SimpleNamespace(enabled=True, dry_run=False, can_send=True)


async def job(db, id, status, minutes, channel="whatsapp"):
    at = NOW - timedelta(minutes=minutes)
    await db.get_collection(COLLECTION).insert_one({"_id": id, "channel": channel, "status": status, "created_at": at, "finished_at": at})


async def test_a_buyer_waiting_past_ten_minutes_is_red():
    db = FakeDb()
    await job(db, "a", "queued", 25)
    await job(db, "b", "queued", 2)               # just in: being answered
    await job(db, "c", "queued", 40, "dm")        # Messenger's
    row = health.replies_row(ON, await health.intake(db, ("whatsapp",), NOW))
    assert row["status"] == "bad" and "1 buyer message(s)" in row["text"] and "25 min" in row["text"]
    assert health.dm_row(ON, await health.intake(db, ("dm",), NOW))["status"] == "bad"


async def test_messages_given_up_on_in_the_last_hour_are_amber_then_red():
    db = FakeDb()
    await job(db, "old", "failed", 300)
    assert health.replies_row(ON, await health.intake(db, ("whatsapp",), NOW))["status"] == "ok"
    await job(db, "1", "failed", 5)
    assert health.replies_row(ON, await health.intake(db, ("whatsapp",), NOW))["status"] == "warn"
    await job(db, "2", "failed", 6)
    await job(db, "3", "failed", 7)
    assert health.replies_row(ON, await health.intake(db, ("whatsapp",), NOW))["status"] == "bad"


async def test_the_last_reply_is_the_proof_and_a_template_is_not_one():
    db = FakeDb()
    out = db.get_collection("whatsapp_messages")
    await out.insert_one({"direction": "out", "type": "text", "status": "sent", "ts": NOW - timedelta(hours=3)})
    await out.insert_one({"direction": "out", "type": "template", "status": "sent", "ts": NOW - timedelta(hours=1)})
    await out.insert_one({"direction": "out", "type": "text", "status": "failed", "ts": NOW})
    assert health.replies_row(ON, {}, await health.last_reply(db, "whatsapp_messages"))["last_output_at"] == NOW - timedelta(hours=3)


def test_the_loop_that_answers_buyers_going_quiet_is_red_before_anyone_waits():
    now = NOW.replace(tzinfo=timezone.utc)
    quiet = health.intake_quiet_min(Round(None, now, {"inbound_messages": {"last_ok_at": now - timedelta(minutes=30)}}))
    assert quiet == 30 and health.replies_row(ON, {"quiet_min": quiet})["status"] == "bad"
    assert health.intake_quiet_min(Round(None, now, {"inbound_messages": {"last_ok_at": now - timedelta(minutes=2)}})) is None
