"""The decision log: a loop's automatic choice and what came of it, in one place, and never at the cost of the choice."""
from datetime import datetime, timedelta, timezone

from app.platform import decisions
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


async def test_a_decision_is_written_once_with_its_inputs_options_and_version():
    db = FakeDb()
    did = await decisions.record(db, "seo_fix", "/pune/kharadi/gera-island", "title", inputs={"position": 14.2},
                                 options=["title", "faq"], version="menu:title,faq", now=NOW)
    rows = db.get_collection(decisions.DECISIONS).docs
    assert isinstance(did, str) and len(rows) == 1
    assert rows[0] == {"_id": did, "kind": "seo_fix", "subject": "/pune/kharadi/gera-island", "choice": "title",
                       "options": ["title", "faq"], "inputs": {"position": 14.2}, "version": "menu:title,faq", "at": NOW}


async def test_a_decision_without_kind_or_subject_is_not_written():
    db = FakeDb()
    assert await decisions.record(db, "", "/x", "title", now=NOW) is None
    assert await decisions.record(db, "seo_fix", "", "title", now=NOW) is None
    assert db.get_collection(decisions.DECISIONS).docs == []


async def test_outcomes_are_appended_and_read_back_oldest_first():
    db = FakeDb()
    did = await decisions.record(db, "seo_fix", "/p", "title", now=NOW)
    assert await decisions.outcome(db, did, "after28", {"position": 9.1}, now=NOW + timedelta(days=28))
    assert await decisions.outcome(db, did, "after14", {"position": 11.0}, now=NOW + timedelta(days=14))
    assert [o["metric"] for o in await decisions.outcomes_of(db, did)] == ["after14", "after28"]


async def test_an_outcome_without_a_decision_id_is_a_quiet_no():
    db = FakeDb()
    assert await decisions.outcome(db, None, "after14", 1, now=NOW) is False
    assert db.get_collection(decisions.OUTCOMES).docs == []


async def test_decisions_are_read_by_kind_and_subject_newest_first():
    db = FakeDb()
    await decisions.record(db, "seo_fix", "/a", "title", now=NOW)
    await decisions.record(db, "seo_fix", "/a", "faq", now=NOW + timedelta(days=1))
    await decisions.record(db, "seo_fix", "/b", "title", now=NOW)
    await decisions.record(db, "radar", "/a", "x", now=NOW)
    assert [d["choice"] for d in await decisions.decisions_of(db, "seo_fix", "/a")] == ["faq", "title"]
    assert len(await decisions.decisions_of(db, "seo_fix")) == 3


async def test_a_failed_write_never_reaches_the_loop():
    class Broken:
        def get_collection(self, name):
            raise RuntimeError("mongo is down")

    assert await decisions.record(Broken(), "seo_fix", "/a", "title", now=NOW) is None
    assert await decisions.outcome(Broken(), "d1", "after14", 1, now=NOW) is False
