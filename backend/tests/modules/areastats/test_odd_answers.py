"""A model that answers in another shape must not lose the whole web or highlights step, and a step that broke is read again
the next day (2026-12-25: both failed with AttributeError on many projects, which still showed as done)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.areastats import budget, enrich, health, profile, webfacts

from ..fakes import FakeDb
from .test_budget import models, reader

NOW = datetime(2026, 12, 25, 6, 0, tzinfo=timezone.utc)
PAGE = "<p>Sky Heights, Pune. 2 BHK and 3 BHK homes, RERA carpet area. 4 towers of 22 floors.</p>"
SRC = {"url": "https://example.com/sky-heights", "site": "example.com", "official": True, "pinned": True}
ODD = [{"facts": {"towers": 4}, "highlights": {"amenities": "Pool"}}, {"facts": ["4 towers"], "highlights": ["Pool"]},
       {"facts": "4 towers", "highlights": "Pool"}]


class Says:
    def __init__(self, out):
        self.out = out

    async def json(self, system, user, temperature=0):
        return self.out


async def page(url):
    return PAGE


@pytest.mark.parametrize("out", ODD)
async def test_an_answer_of_another_shape_reads_as_no_answer_instead_of_raising(out):
    doc = {"name": "Sky Heights"}
    assert await webfacts.read_source(Says(out), dict(SRC), "Sky Heights", page, doc) == ([], webfacts.NO_ANSWER)
    text = webfacts.page_text(PAGE)
    assert await profile.read_highlights(Says(out), dict(SRC), "Sky Heights", text) == ([], webfacts.NO_ANSWER)


def test_a_stray_line_among_the_facts_is_left_out_and_an_empty_answer_is_still_an_answer():
    assert webfacts.listed({"facts": ["4 towers", {"key": "towers"}]}, "facts") == [{"key": "towers"}]
    assert webfacts.listed({"facts": []}, "facts") == [] and webfacts.listed({}, "facts") == []
    assert webfacts.listed(None, "facts") is None


async def test_a_kept_answer_of_another_shape_is_not_given_again():
    db, (free, gemini, lite) = FakeDb(), models()
    await db.get_collection(budget.ANSWERS).insert_one({"_id": budget.question_key("s", "u"), "answer": {"facts": ["4 towers"]}})
    ask = enrich._ask(await reader(db, free, gemini, lite, now=NOW), budget.PLAIN, "web")
    assert await ask.json("s", "u") == {"by": free.name}   # asked afresh: the fake's answer has no facts, which is a fine shape


def test_a_step_that_broke_is_read_again_the_next_day():
    broke = {"enrichment": {"steps": {"web": {"ok": False, "checked": "failed (AttributeError)"}}}}
    none_found = {"enrichment": {"steps": {"web": {"ok": False, "checked": "0 facts from 0 of 2 sites"}}}}
    assert enrich.unanswered(broke) and not enrich.unanswered(none_found)
    assert not enrich.crashed({"ok": True, "at": NOW - timedelta(days=1), "checked": "3 facts"})


def test_health_warns_when_the_website_reading_breaks_often():
    r = health.reading_row(True, {"reads": 80, "with_sites": 40, "no_answer": 0, "broke": 34})
    assert r["status"] == health.WARN and "34 of 80" in r["text"]
    assert health.reading_row(True, {"reads": 80, "with_sites": 40, "no_answer": 0, "broke": 1})["status"] == health.OK
