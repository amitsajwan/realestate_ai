"""Posts about a guide link the page that carries it (app/core/brand.topic_page)."""
from app.core import brand


def test_upper_kharadi_posts_link_the_place_hub_that_took_in_the_guide(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.test")
    # the guide's address redirects to the hub since 2026-12-16: a caption or chat reply must not send buyers through it
    assert brand.topic_page("upper-kharadi-names-en-20261019") == "https://avasetu.test/pune/upper-kharadi"


def test_other_guides_and_other_posts_are_unchanged(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.test")
    assert brand.topic_page("mhada-lottery-en-20261101") == "https://avasetu.test/guides/mhada-pune-lottery"
    assert brand.topic_page("kharadi-weekly-en-20261101") == ""
