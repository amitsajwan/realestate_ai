"""A buyer's messages are answered together, once they have been quiet for 30 seconds (owner, 23 Dec 2026). Each test sends webhook
payloads through the intake queue and moves the clock, as the conversations worker does."""
import asyncio
import json
from datetime import timedelta

import httpx
import pytest

from app.modules.whatsapp import config, health, jobs, turns
from app.modules.whatsapp.dms import DmService
from app.modules.whatsapp.graph import WhatsAppGraph
from app.modules.whatsapp.service import WhatsAppService

from ..fakes import FakeDb
from . import test_dms
from .helpers import BUYER, NOW, PID, GraphRecorder, cfg, message, payload

pytestmark = pytest.mark.asyncio


class Desk:
    """The worker with its own clock: `write` is a buyer's message arriving, `after` lets time pass and the loop run."""

    def __init__(self, **kw):
        self.db, self.at, self.rec, self.n = FakeDb(), NOW, GraphRecorder(), 0
        self.cfg = cfg(**kw)

    def service(self, _=None):
        return WhatsAppService(self.db, self.cfg, WhatsAppGraph(self.cfg, transport=httpx.MockTransport(self.rec)), None, now=lambda: self.at)

    def dm(self, _=None):
        return DmService(self.db, test_dms.cfg(), None, None, now=lambda: self.at)

    async def run(self):
        while await jobs.run_once(self.db, whatsapp_factory=self.service, dm_factory=self.dm, now=lambda: self.at):
            pass

    async def write(self, text, **kw):
        self.n += 1
        await jobs.enqueue(self.db, "whatsapp", payload([message(text, f"wamid.{self.n}", ts=self.at, **kw)]), now=lambda: self.at)
        await self.run()

    async def after(self, seconds):
        self.at += timedelta(seconds=seconds)
        await self.run()

    def replies(self, coll="whatsapp_messages"):
        return [m["text"] for m in self.db.get_collection(coll).docs if m["direction"] == "out" and m.get("type") != "location"]

    def chat(self):
        return next(c for c in self.db.get_collection("whatsapp_conversations").docs if c["_id"] == f"{PID}:{BUYER}")

    def waiting(self):
        return self.db.get_collection(turns.COLLECTION).docs


async def test_a_message_is_answered_after_thirty_quiet_seconds_and_not_before():
    d = Desk()
    await d.write("Hi")
    await d.after(29)
    assert d.replies() == [] and len(d.waiting()) == 1
    await d.after(1)
    assert len(d.replies()) == 1 and d.waiting() == []


async def test_messages_sent_seconds_apart_get_one_answer_to_all_of_them():
    d = Desk()
    await d.write("Hi")
    await d.after(4)
    await d.write("2 bhk in Kharadi")
    await d.after(20)
    await d.write("under 80 lakh")          # the wait starts again
    await d.after(29)
    assert d.replies() == []
    await d.after(1)
    assert len(d.replies()) == 1
    data = d.chat()["data"]
    assert data["bhk"] == 2 and data["locality"] == "Kharadi" and data["budget_max"] == 8_000_000
    assert [m["text"] for m in d.chat()["messages"] if m["role"] == "user"] == ["Hi", "2 bhk in Kharadi", "under 80 lakh"]
    inbound = [m for m in d.db.get_collection("whatsapp_messages").docs if m["direction"] == "in"]
    assert [m["status"] for m in inbound] == ["answered"] * 3


async def test_somebody_who_keeps_typing_is_answered_ninety_seconds_after_they_started():
    d = Desk()
    for i in range(5):
        await d.write(f"line number {i}")
        if i < 4:
            await d.after(20)
    assert d.replies() == []            # 80 seconds in
    await d.after(10)
    assert len(d.replies()) == 1


async def test_stop_is_obeyed_at_once_and_what_was_waiting_gets_no_reply():
    d = Desk()
    await d.write("Hi")
    await d.after(5)
    await d.write("STOP")
    assert len(d.replies()) == 1 and d.chat()["opted_out"]
    await d.after(60)
    assert len(d.replies()) == 1


async def test_two_buyers_are_not_read_together():
    d = Desk()
    other = "919800000001"
    await d.write("2 bhk in Kharadi")
    await d.write("3 bhk in Wagholi", wa=other)
    await d.after(30)
    data = {c["wa_id"]: c["data"] for c in d.db.get_collection("whatsapp_conversations").docs}
    assert data[BUYER]["bhk"] == 2 and data[other]["bhk"] == 3 and len(d.replies()) == 2


async def test_a_photo_between_two_messages_is_its_own_turn_in_order():
    d = Desk()
    await d.write("2 bhk in Kharadi")
    await d.write("", mtype="image", extra={"image": {"id": "M1"}})
    await d.write("under 80 lakh")
    await d.after(30)
    assert [m["text"] for m in d.chat()["messages"] if m["role"] == "user"] == ["2 bhk in Kharadi", "[image]", "under 80 lakh"]
    assert len(d.replies()) == 3


async def test_a_worker_stopped_while_answering_leaves_the_turn_for_the_next_one(monkeypatch):
    d = Desk()
    await d.write("Hi")
    d.at += timedelta(seconds=30)

    async def stopped(*a, **k):
        raise asyncio.CancelledError
    with monkeypatch.context() as m:
        m.setattr(WhatsAppService, "handle_turn", stopped)
        with pytest.raises(asyncio.CancelledError):
            await d.run()
    assert d.waiting()[0]["status"] == "waiting"
    await d.run()
    assert len(d.replies()) == 1 and d.waiting() == []


async def test_a_turn_whose_worker_died_is_taken_again_and_given_up_on_after_three_tries():
    d = Desk()
    await d.write("Hi")
    d.at += timedelta(seconds=30)
    for _ in range(turns.MAX_ATTEMPTS):
        assert await turns.take_due(d.db, d.at)          # taken, and the worker never came back
        assert await turns.take_due(d.db, d.at) is None
        d.at += turns.STALE_AFTER + timedelta(seconds=1)
    assert await turns.take_due(d.db, d.at) is None and d.waiting()[0]["status"] == "failed"
    assert (await health.intake(d.db, ("whatsapp",), d.at))["failed"] == 1


async def test_a_message_that_comes_as_the_turn_is_taken_keeps_it_waiting():
    d = Desk()
    await d.write("Hi")
    d.at += timedelta(seconds=30)
    coll = d.db.get_collection(turns.COLLECTION)
    real = coll.find_one

    async def find_then_one_more(*a, **k):
        doc = await real(*a, **k)
        coll.find_one = real
        await turns.park(d.db, "whatsapp", doc["key"], "wamid.late", {}, d.at, 30, d.at)
        return dict(doc, due_at=NOW + timedelta(seconds=30))
    coll.find_one = find_then_one_more
    assert await turns.take_due(d.db, d.at) is None
    assert d.waiting()[0]["status"] == "waiting" and len(d.waiting()[0]["items"]) == 2


async def test_a_message_meta_sends_twice_is_put_down_once_and_never_answered_twice():
    d = Desk()
    m = message("Hi", "wamid.twice", ts=NOW)
    await jobs.enqueue(d.db, "whatsapp", payload([m]))
    await jobs.enqueue(d.db, "whatsapp", payload([m], name="Priya S"))   # the same message in another payload
    await d.run()
    assert len(d.waiting()[0]["items"]) == 1
    await d.after(30)
    await jobs.enqueue(d.db, "whatsapp", payload([m], name="P"))
    await d.after(60)
    assert len(d.replies()) == 1


async def test_health_counts_a_turn_nobody_answered_but_not_one_still_in_its_wait():
    d = Desk()
    await d.write("Hi")
    assert (await health.intake(d.db, ("whatsapp",), d.at + timedelta(seconds=40)))["waiting"] == 0
    late = await health.intake(d.db, ("whatsapp",), d.at + timedelta(minutes=12))
    assert late["waiting"] == 1 and late["oldest_min"] == 12


async def test_a_dot_in_the_middle_of_a_chat_gets_no_reply_and_eight_lines_from_a_person_do_not_block_them():
    d = Desk()
    await d.write("2 bhk in Kharadi")
    await d.after(30)
    await d.write(".")
    await d.after(30)
    assert len(d.replies()) == 1
    for i in range(9):
        await d.write(f"question {i}")
        await d.after(9)                # nine lines in 80 seconds: a quick typist, not a bot
    await d.after(60)
    assert not d.chat().get("auto_sender") and len(d.replies()) == 2


async def test_typing_is_shown_while_the_reply_is_worked_on():
    d = Desk(dry_run=False)
    await d.write("Hi")
    assert d.rec.requests == []         # not even read yet, as with a person
    await d.after(30)
    first = json.loads(d.rec.requests[0].content)
    assert first["status"] == "read" and first["typing_indicator"] == {"type": "text"}


async def test_a_messenger_chat_waits_and_joins_the_same_way():
    d = Desk()
    page = lambda text: {"object": "page", "entry": [{"id": test_dms.PAGE, "messaging": [test_dms.event(text, ts=d.at)]}]}
    await jobs.enqueue(d.db, "dm", page("2 bhk in Kharadi"))
    await d.run()
    await d.after(10)
    await jobs.enqueue(d.db, "dm", page("under 80 lakh"))
    await d.run()
    await d.after(29)
    assert d.replies("dm_messages") == []
    await d.after(1)
    assert len(d.replies("dm_messages")) == 1
    data = d.db.get_collection("dm_conversations").docs[0]["data"]
    assert data["bhk"] == 2 and data["budget_max"] == 8_000_000


async def test_the_wait_is_a_setting_and_zero_answers_at_once(monkeypatch):
    d = Desk(reply_wait_s=0)
    await d.write("Hi")
    assert len(d.replies()) == 1 and d.waiting() == []
    monkeypatch.setenv("WHATSAPP_REPLY_WAIT_S", "12")
    assert config.load().reply_wait_s == 12
    monkeypatch.setenv("WHATSAPP_REPLY_WAIT_S", "soon")
    assert config.load().reply_wait_s == 30


@pytest.mark.parametrize("pieces, one", [
    (["Hi", "price?"], "price?"),
    (["Hello sir", "."], "Hello sir"),
    (["Price", "?"], "Price?"),
    (["Location", "location"], "Location"),
    (["passion kdhi bhetnar", "Ahe"], "passion kdhi bhetnar\nAhe"),
    ([".", ".."], ".."),
])
async def test_pieces_are_joined_without_what_adds_nothing(pieces, one):
    assert turns.joined(pieces) == one
