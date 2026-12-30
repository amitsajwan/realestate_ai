"""The mind reads the whole record, and a team note stays private and unchecked (owner, 30 Dec 2026)."""
import json
from datetime import timedelta

from app.modules.buyermind import chat_facts, history

from ..fakes import FakeDb
from .test_buyermind import AGENT, GOOD, LEAD, NOW, SLUG, Model, call, card, mind

THREADS = [{"channel": "whatsapp", "thread": [{"from": "them", "text": "My number is 9822000001, send plans", "at": "2026-10-22T16:00:00Z"},
                                              {"from": "you", "by_name": "Priya", "text": "Sharing them today", "at": "2026-10-22T16:30:00Z"}]}]
NOTE = "Builder may give two lakh off if he books this week"
RECORD = {"notes": [{"text": NOTE, "by": "sales-1", "ts": NOW - timedelta(minutes=10)}], "calls": [{"outcome": "no_answer", "ts": NOW - timedelta(minutes=20)}]}


def with_record(model, db=None):
    m = mind(model, db)

    async def read_lead(agent_id, lead_id):
        return {"card": card(), "project": {"slug": SLUG}, "record": history.read(THREADS, RECORD)}
    m.read_lead = read_lead
    return m


def test_the_history_has_every_side_in_order_without_phone_numbers():
    got = history.read(THREADS, RECORD)
    text = "\n".join(got["lines"])
    assert [("BUYER" in x, "CALL" in x, "TEAM NOTE" in x, "Priya" in x) for x in got["lines"]] == [
        (True, False, False, False), (False, False, False, True), (False, True, False, False), (False, False, True, False)]
    assert "9822000001" not in text and got["notes"] == [NOTE] and len(got["buyer"]) == 1


async def test_the_mind_reads_the_notes_but_a_reply_that_quotes_one_is_dropped():
    leaking = {**GOOD, "draft": "Namaste Rahul ji, builder may give two lakh off if he books. Avasetu team"}
    model = Model({"tool_calls": [call("c1", "project_facts", slug=SLUG)]}, {"content": json.dumps(leaking)})
    db = FakeDb()
    doc = await with_record(model, db).think(AGENT, LEAD)
    assert NOTE in json.dumps(model.sent[0])
    assert doc["brief"]["draft"] is None and "it quotes a team note" in doc["brief"]["problems"][-1]
    assert doc["brief"]["noted"]
    # what it says to tell them may echo the note, so a bot turned back on does not say it
    facts = await chat_facts(db, LEAD, now=NOW)
    assert not any(f.startswith("To tell them") for f in facts)


async def test_a_figure_only_a_note_holds_is_not_a_checked_fact():
    priced = {**GOOD, "draft": None, "price_idea": "from ₹59 Lakh", "flags": ["Offer at ₹59 Lakh"]}
    record = {"notes": [{"text": "Told them 59 Lakh on phone", "by": "sales-1", "ts": NOW}], "calls": []}
    model = Model({"content": json.dumps(priced)})
    m = mind(model)

    async def read_lead(agent_id, lead_id):
        return {"card": card(), "project": {"slug": SLUG}, "record": history.read([], record)}
    m.read_lead = read_lead
    b = (await m.think(AGENT, LEAD))["brief"]
    assert b["price_idea"] is None and b["flags"] == []
