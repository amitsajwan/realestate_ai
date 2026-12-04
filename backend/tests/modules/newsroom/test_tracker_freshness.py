"""Trackers that keep moving (2026-12-04): Line 3's "open" lines waited a month for the owner although the line was already at
'Open'; Purandar's searches came last in a long round and brought nothing for 16 days; the ring road rule missed a Hinjewadi
report; and the title date stood still while checks found the status still held."""
import logging
from datetime import timedelta

from app.modules.newsroom import trackers
from app.modules.newsroom.sources.google_news import GoogleNewsSource, build_queries
from app.modules.newsroom.store import Store
from app.modules.newsroom import tracker_topics

from ..fakes import FakeDb
from .test_trackers import NOW, FakeLlm, report


def test_an_open_line_goes_live_by_itself_once_the_tracker_is_already_open():
    line3 = trackers.get("pune-metro-line-3")
    assert trackers.current_stage(line3, trackers.history(line3, None)) == len(line3["stages"]) - 1
    sug = {"stage": 2, "status": "Open: passenger trains run between Hinjawadi and District Court at 19 of the 23 stations"}
    assert trackers.needs_owner(line3, None, sug) is None


def test_an_opening_claim_still_waits_for_the_owner_before_the_last_stage():
    hospital = trackers.get("lohegaon-hospital")
    assert trackers.needs_owner(hospital, None, {"stage": 1, "status": "The hospital opened its OPD on Monday."}) == "says 'opened'"
    assert trackers.needs_owner(hospital, None, {"stage": 2, "status": "Ready."}).startswith("moves it to the last stage")


def test_the_title_date_is_the_last_day_the_status_was_known_to_hold():
    ring = trackers.get("pune-ring-road")
    plain = trackers.view(ring, None, [])
    assert plain["as_of"] == plain["status_date"]
    still = {"suggestion": {"ok": True, "changed": False, "at": NOW}}
    assert trackers.view(ring, still, [])["as_of"] == NOW.strftime("%Y-%m-%d")
    refused = {"suggestion": {"ok": False, "at": NOW}}   # a failed answer proves nothing
    assert trackers.view(ring, refused, [])["as_of"] == plain["status_date"]


async def test_the_tracker_asked_longest_ago_gets_the_turn(monkeypatch):
    monkeypatch.setattr(trackers, "SUGGEST_PER_RUN", 1)
    store = Store(FakeDb())
    await report(store, "h1", "PMC to raise Rs 475 crore for HCMTR land acquisition", days_ago=0)
    await report(store, "p1", "Purandar airport land acquisition crosses 90 percent", days_ago=0)
    await trackers.attach_new(store, NOW)
    # hcmtr comes first in file order and was asked an hour ago about older reports; Purandar was never asked
    await store.trackers.update_one({"_id": "hcmtr"}, {"$set": {"suggestion": {"for_ids": ["old"], "at": NOW - timedelta(hours=1)}}},
                                    upsert=True)
    asked = []

    class Llm(FakeLlm):
        async def json(self, system, user):
            asked.append(user)
            return {"changed": False, "reason": "Nothing new."}

    await trackers.suggest_due(store, Llm(None), NOW)
    assert len(asked) == 1 and "Purandar" in asked[0]


def test_the_ring_road_rule_takes_a_report_that_names_a_town_on_the_road():
    ring = trackers.get("pune-ring-road")
    assert trackers.matches(ring, "Hinjewadi land records to be cleared for ring road")
    assert not trackers.matches(ring, "PMC panel clears Rs 475 crore overdraft for inner ring road & HCMTR land acquisition")


def test_tracker_searches_come_first_in_a_round():
    qs = build_queries()
    own = tracker_topics.queries()
    assert qs[: len(own)] == own and "Purandar airport" in qs[: len(own)]


async def test_failed_searches_are_counted_in_the_log(caplog):
    async def get(url):
        raise RuntimeError("429")
    with caplog.at_level(logging.WARNING):
        assert await GoogleNewsSource(["Purandar airport", "Pune ring road MSRDC"]).fetch(get) == []
    assert "2 of 2 searches failed" in caplog.text
