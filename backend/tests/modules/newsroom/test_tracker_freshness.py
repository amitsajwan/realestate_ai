"""Trackers that keep moving (2026-12-04): Line 3's "open" lines waited a month for the owner although the line was already at
'Open'; Purandar's searches came last in a long round and brought nothing for 16 days; the ring road rule missed a Hinjewadi
report; and the title date stood still while checks found the status still held."""
import logging
from datetime import datetime, timedelta, timezone

from app.modules.newsroom import trackers
from app.modules.newsroom.sources.google_news import GoogleNewsSource, build_queries
from app.modules.newsroom.store import Store
from app.modules.newsroom import tracker_topics

from ..fakes import FakeDb
from .test_trackers import NOW, FakeLlm, report, with_new_hospital_report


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


# A status can go wrong with no new report: MHADA's draw "is set for December 1" stood on the home page on 23 December 2026.
DEC_23 = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
DRAW = "Applications are closed; the draw for the 4,462 homes is set for December 1."


def _mhada(status=DRAW, day=datetime(2026, 11, 26, tzinfo=timezone.utc), **state):
    return {"updates": [{"date": day, "stage": 1, "status": status, "sources": ["x"], "at": day, "by": trackers.AUTO_BY}], "checked_at": day, **state}


def _before_the_draw() -> dict:
    """The tracker's file as it stood before the draw: these tests are about a status nobody has brought up to date."""
    defn = trackers.get("mhada-pune-lottery")
    return {**defn, "history": [h for h in defn["history"] if h["date"] < "2026-12-01"]}


def test_a_status_whose_day_went_by_says_it_is_not_confirmed_wherever_it_is_read():
    mhada = _before_the_draw()
    before = trackers.view(mhada, _mhada(), [], now=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc))
    assert before["status"] == DRAW and before["date_passed"] is None   # the day itself has not gone by
    after = trackers.view(mhada, _mhada(), [], now=DEC_23)
    assert after["date_passed"] == "2026-12-01"
    assert after["status"] == DRAW[:-1] + ". 1 December 2026 has passed and we have not confirmed what happened."
    assert after["faq"][0]["a"] == after["status"]   # one status, not a second date typed into the file


def test_only_a_newer_status_or_the_owners_check_clears_a_day_gone_by():
    mhada = _before_the_draw()
    assert trackers.date_passed(mhada, _mhada(suggestion={"ok": True, "changed": False, "at": DEC_23}), DEC_23)   # a model's "no change" does not
    assert trackers.date_passed(mhada, _mhada(checked_at=DEC_23), DEC_23) is None
    held = _mhada("The draw was held on 15 December.", datetime(2026, 12, 16, tzinfo=timezone.utc))
    assert trackers.date_passed(mhada, held, DEC_23) is None


def test_the_days_a_status_waits_for_are_read_from_sentences_that_look_ahead():
    days = lambda text, day="2026-11-21": [d.isoformat() for d in trackers.expected_days(text, day)]
    assert days("The draw is due after 10 December.") == ["2026-12-10"]
    assert days("Due to be finished in December 2026.") == ["2026-12-31"]
    assert days("Tunnelling is to begin in January.") == ["2027-01-31"]
    assert days("Construction set to begin on April 1, 2027") == ["2027-04-01"]
    assert days("A committee approved it on 25 November.") == []          # what happened, not what is awaited
    assert days("Expected since 3 November 2026.") == []                  # already gone by when the line was written
    assert days("The plan may change; bids will follow. Rs 475 crore.") == []


def test_the_next_date_is_not_shown_once_it_is_behind_us():
    bridge = trackers.get("vishrantwadi-flyover")
    assert trackers.view(bridge, None, [], now=DEC_23)["next"]["date"] == "2027-01"
    late = trackers.view(bridge, None, [], now=datetime(2027, 2, 2, tzinfo=timezone.utc))
    assert late["next"] is None and late["date_passed"] == "2027-01-31"


async def test_studio_edits_the_line_as_it_was_written():
    mhada = trackers.get("mhada-pune-lottery")
    v = trackers.studio_view(mhada, _mhada(), [])
    assert "has passed" not in v["status"]


async def test_a_failed_answer_is_asked_again_after_three_days_and_a_good_one_is_not():
    store = Store(FakeDb())
    await with_new_hospital_report(store)

    class Down(FakeLlm):
        calls = 0

        async def json(self, system, user):
            Down.calls += 1
            return None

    class Up(FakeLlm):
        asked = []

        async def json(self, system, user):
            Up.asked.append(user)
            return {"changed": False, "reason": "Nothing new."}

    await trackers.suggest_due(store, Down(None), NOW)
    first = Down.calls
    assert first >= 1
    await trackers.suggest_due(store, Down(None), NOW + timedelta(days=1))
    assert Down.calls == first
    await trackers.suggest_due(store, Up(None), NOW + timedelta(days=4))
    assert len(Up.asked) == 1
    await trackers.suggest_due(store, Up(None), NOW + timedelta(days=8))
    assert len(Up.asked) == 1


def test_the_lottery_tracker_says_the_draw_was_held():
    v = trackers.view(trackers.get("mhada-pune-lottery"), None, [], now=DEC_23)
    assert v["date_passed"] is None and "The draw has been held" in v["status"]
