"""A fair zone mix (docs/plan/newsroom-pune-wide.md step 7): a busy week in one zone does not push out another zone's one story.
The next post goes to the zone posted least in the last week, ties in queue order; the weekly digest takes at most PER_ZONE
stories from one zone. Nothing is a quota to fill: a zone with no story is simply not in the mix."""
from datetime import timedelta

from app.modules.newsroom import digest, places
from app.modules.newsroom.config import NewsroomConfig
from app.modules.newsroom.pipeline import run_once
from app.modules.newsroom.store import Store

from ..fakes import FakeDb
from .helpers import NOW, FakePublisher, good_stages, item

DRAFT = {"format": "post", "text": "t", "link": None, "title": None, "source_names": []}


def story(id, area=None, pillar="infrastructure", **more):
    return {"_id": id, "status": "approved", "relevance": {"keep": True, "pillar": pillar, "areas": [area] if area else []},
            "draft": dict(DRAFT, title=f"Story {id}"), **more}


def test_a_story_s_zone_is_the_zone_of_its_first_place_and_none_for_pune_as_a_whole():
    assert places.zone_of(story("a", "hinjawadi")) == "West Pune"
    assert places.zone_of(story("b", "talegaon")) == "North Pune and Chakan"
    assert places.zone_of(story("c")) is None


def test_the_zone_posted_least_this_week_goes_first_and_ties_keep_queue_order():
    queue = [story("e1", "kharadi"), story("e2", "wagholi"), story("w1", "baner"), story("p1")]
    week = [story("x1", "hadapsar"), story("x2", "kharadi"), story("x3")]     # East Pune twice, Pune as a whole once
    assert [d["_id"] for d in places.fair_order(queue, week)] == ["w1", "p1", "e1", "e2"]
    assert [d["_id"] for d in places.fair_order(queue, [])] == ["e1", "e2", "w1", "p1"]   # nothing posted: queue order


async def test_the_daily_post_goes_to_the_zone_posted_least_this_week():
    s, pub = Store(FakeDb()), FakePublisher()
    await s.add_new([item(1), item(2), item(3)])
    # last week's post was from East Pune
    await s.move("i3", "published", draft=DRAFT, relevance={"pillar": "infrastructure", "areas": ["kharadi"]},
                 published_at=NOW - timedelta(days=2), publish={"platform_id": "old", "scheduled_for": None})
    await s.move("i1", "approved", draft=DRAFT, relevance={"pillar": "infrastructure", "areas": ["wagholi"]}, publish={"scheduled_for": None})
    await s.move("i2", "approved", draft=DRAFT, relevance={"pillar": "infrastructure", "areas": ["hinjawadi"]}, publish={"scheduled_for": None})
    c = await run_once(s, [], good_stages(), pub, object(), NOW, NewsroomConfig(enabled=True, daily_cap=1))
    assert (await s.get("i2"))["status"] == "published"      # West Pune, though collected after the Wagholi story
    assert (await s.get("i1"))["status"] == "approved" and c["capped"] == 1


def test_the_weekly_digest_takes_at_most_two_stories_from_one_zone():
    at = {"published_at": NOW - timedelta(days=1), "status": "published"}
    docs = [story("e1", "kharadi", "rules_money", **at), story("e2", "wagholi", "new_supply", **at),
            story("e3", "hadapsar", "market", **at), story("w1", "baner", "infrastructure", **at),
            story("p1", None, "locality_life", **at)]
    chosen = [d["_id"] for d in digest.pick(docs, NOW)]
    assert chosen == ["e1", "e2", "w1", "p1"]        # the third East Pune story waits; Pune-wide stories have no zone limit
