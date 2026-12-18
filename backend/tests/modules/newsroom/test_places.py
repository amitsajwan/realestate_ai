"""A story's place is any place in Pune (newsroom/places.py), decided on each read so stories stored before are placed too.

The case: "Colosseum: 959 homes in Talegaon registered with MahaRERA" (2026-12) had no area, since only our eight areas were kept, and
the site then asked "Looking in Kharadi?" under it."""
from app.modules.newsroom import captions, original, places, public
from app.modules.newsroom import presentation as pr

TALEGAON_LAUNCH = {   # as stored before 2026-12-18: a story from our own records, its area list empty
    "_id": "desk_launch_P52100012345", "status": "published", "kind": "data",
    "relevance": {"keep": True, "pillar": "new_supply", "areas": [], "reason": "our records: launch"},
    "facts": {"facts": [{"text": "Project: Colosseum."}, {"text": "Place: Talegaon, Pune."}, {"text": "Homes: 959."}]},
    "draft": {"format": "article", "title": "Colosseum: 959 homes in Talegaon registered with MahaRERA",
              "text": "Colosseum in Talegaon, Pune has been registered with MahaRERA.\n\nSource: MahaRERA."},
    "raw": {"source": "MahaRERA", "title": "MahaRERA register"},
}


def test_an_old_story_from_our_records_is_placed_by_its_place_line_not_left_for_kharadi():
    assert places.keys(TALEGAON_LAUNCH) == ["talegaon"]
    assert public.view(TALEGAON_LAUNCH)["areas"] == [
        {"key": "talegaon", "slug": "talegaon", "name": "Talegaon", "zone": "North Pune and Chakan"}]


def test_a_story_with_no_stored_place_is_placed_by_the_places_its_headline_names():
    doc = {"relevance": {"areas": []}, "draft": {"title": "Water line for Chakan and Upper Kharadi approved"}}
    assert places.keys(doc) == ["chakan", "upper_kharadi"]   # Upper Kharadi, not also Kharadi inside it
    assert places.keys({"draft": {"title": "Pune Ring Road funds approved"}}) == []   # about Pune, no place


def test_stored_areas_win_and_every_pune_place_is_kept_not_only_our_first_three():
    doc = {"relevance": {"areas": ["hinjawadi", "talegaon", "not_a_place"]}, "draft": {"title": "Kharadi road"}}
    assert places.keys(doc) == ["hinjawadi", "talegaon"]
    assert pr.area_names(doc) == ["Hinjawadi", "Talegaon"]


def test_the_weekly_digest_is_about_pune_but_a_maharera_roundup_keeps_its_places():
    old_digest = {"draft": {"format": "digest"}, "relevance": {"pillar": "digest", "areas": ["kharadi", "wagholi"]}}
    assert places.keys(old_digest) == []
    roundup = {"draft": {"format": "digest"}, "digest": {"kind": "maharera"}, "relevance": {"pillar": "new_supply", "areas": ["lohegaon"]}}
    assert places.keys(roundup) == ["lohegaon"]


def test_hashtags_name_the_storys_own_place():
    assert places.hashtag("upper_kharadi") == "#UpperKharadi" and places.hashtag("talegaon") == "#Talegaon"
    tags = pr.hashtags(TALEGAON_LAUNCH)
    assert "#Talegaon" in tags and "#Kharadi" not in tags and "#Wagholi" not in tags


def test_a_digest_caption_no_longer_tags_kharadi_and_wagholi():
    doc = {"draft": {"format": "digest", "text": "3 updates from Pune this week."}, "digest": {"link": "/news/digest-2026-w51"}}
    for text in captions.build(doc).values():
        assert "#Kharadi" not in text and "#Wagholi" not in text


def test_a_new_story_from_our_records_stores_its_pune_place():
    assert original.area_keys({"pune_place": "talegaon"}) == ["talegaon"]
    assert original.area_keys({"pune_place": "kharadi", "locality": "kharadi"}) == ["kharadi"]
    assert original.area_keys({}) == []


def test_the_week_by_zone_counts_kept_and_public_stories_and_names_every_zone_even_at_zero():
    docs = [
        {"status": "published", "relevance": {"areas": ["kharadi"]}},
        {"status": "pending_review", "relevance": {"areas": ["hinjawadi", "wakad"]}},   # one story, one zone, counted once
        {"status": "approved", "draft": {"title": "Talegaon MIDC water line approved"}},
        {"status": "rejected", "draft": {"title": "Pune ring road funds approved"}},    # about Pune as a whole
    ]
    week = places.by_zone(docs)
    assert week["zones"]["East Pune"] == {"kept": 1, "public": 1}
    assert week["zones"]["West Pune"] == {"kept": 1, "public": 0}
    assert week["zones"]["North Pune and Chakan"] == {"kept": 1, "public": 1}
    assert week["zones"]["South Pune"] == {"kept": 0, "public": 0}
    assert week["no_place"] == {"kept": 1, "public": 0}


def test_the_week_by_zone_adds_each_story_s_link_clicks_to_its_zone_when_given():
    docs = [
        {"_id": "a", "status": "published", "relevance": {"areas": ["kharadi"]}},
        {"_id": "b", "status": "published", "relevance": {"areas": ["wagholi"]}},
        {"_id": "c", "status": "published", "relevance": {"areas": ["baner"]}},
        {"_id": "d", "status": "published", "draft": {"title": "Pune ring road funds approved"}},
    ]
    week = places.by_zone(docs, clicks={"a": 4, "b": 1, "d": 2})
    assert week["zones"]["East Pune"] == {"kept": 2, "public": 2, "clicks": 5}
    assert week["zones"]["West Pune"] == {"kept": 1, "public": 1, "clicks": 0}
    assert week["zones"]["South Pune"]["clicks"] == 0 and week["no_place"]["clicks"] == 2
