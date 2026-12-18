"""News searches cover every zone of Pune (docs/plan/newsroom-pune-wide.md, step 3). Until 2026-12-18 the round searched east Pune by
name (Kharadi, Wagholi, EON IT Park, Nagar Road, ...) and found the rest of Pune only through trackers and city-wide searches."""
from datetime import datetime, timedelta, timezone

from app.core import pune_places
from app.modules.newsroom import tracker_topics
from app.modules.newsroom.sources import google_news as g
from app.modules.newsroom.sources.google_news import build_queries, feed_url

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def _places(qs):
    """pune_places keys a round searches by place."""
    by_term = {g.search_term(p): p.key for p in pune_places.PLACES if g.search_term(p)}
    return [by_term[q] for q in qs if q in by_term]


def test_every_zone_has_a_place_searched_in_every_round():
    zones = {pune_places.BY_KEY[k].zone for k in _places(build_queries(NOW))}
    assert zones == {p.zone for p in pune_places.PLACES}


def test_the_zone_hubs_are_searched_every_round():
    for hours in (0, 3, 6, 21):
        keys = _places(build_queries(NOW + timedelta(hours=hours)))
        for hub in ("kharadi", "wagholi", "hadapsar", "hinjawadi", "wakad", "baner", "pimpri", "talegaon", "chakan",
                    "kondhwa", "sinhagad_road", "kothrud", "shivajinagar", "baramati"):
            assert hub in keys, (hours, hub)


def test_every_searchable_place_is_searched_within_two_days_by_turns():
    seen = set()
    for r in range(16):   # a round every 3 hours
        seen.update(_places(build_queries(NOW + timedelta(hours=3 * r))))
    searchable = {p.key for p in pune_places.PLACES if g.search_term(p)}
    assert searchable == seen
    assert len(searchable) >= 90   # a few names are too common to search alone (Camp, Deccan, Sus)


def test_the_places_by_turns_change_from_round_to_round():
    a, b = set(_places(build_queries(NOW))), set(_places(build_queries(NOW + timedelta(hours=3))))
    assert a != b


def test_a_round_is_no_longer_than_before():
    # Google slows a long round and the last searches come back empty (Purandar's, 71st to 73rd of 83, 2026-11-18 to 12-04)
    for hours in range(0, 48, 3):
        qs = build_queries(NOW + timedelta(hours=hours))
        assert len(qs) <= g.MAX_ROUND == 83
        assert len({q.lower() for q in qs}) == len(qs)


def test_trackers_still_lead_then_the_hubs():
    qs = build_queries(NOW)
    own = tracker_topics.queries()
    assert qs[: len(own)] == own
    hubs = [g.search_term(pune_places.BY_KEY[k]) for k in g.ZONE_HUBS]
    assert qs[len(own): len(own) + len(hubs)] == hubs


def test_city_wide_buyer_searches_stay_and_east_only_ones_go():
    qs = build_queries(NOW)
    for q in ("Pune property prices", "MahaRERA refund Pune", "Maharashtra stamp duty", "home loan rates"):
        assert q in qs
    for q in ("eon it park", "wtc pune", "Pune metro Kharadi", "Kharadi traffic", "Wagholi water supply", "kharadi bypass"):
        assert q not in qs


def test_a_place_search_asks_for_the_place_with_pune():
    assert g.search_term(pune_places.BY_KEY["hinjawadi"]) == '"Hinjewadi" Pune'
    assert g.search_term(pune_places.BY_KEY["sinhagad_road"]) == '"Sinhagad Road" Pune'
    assert g.search_term(pune_places.BY_KEY["paud"]) == '"Mulshi" Pune'
    assert g.search_term(pune_places.BY_KEY["camp"]) == ""
    url = feed_url('"Hinjewadi" Pune')
    assert "%22Hinjewadi%22+Pune" in url and "%22%22" not in url
    assert "%22Pune+ring+road%22" in feed_url("Pune ring road")   # a plain phrase is still searched whole
