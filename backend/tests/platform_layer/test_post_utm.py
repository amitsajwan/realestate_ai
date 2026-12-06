"""Our links in a post carry utm tags (spec, 6 Dec 2026: visits from our posts read "Unassigned" in GA4; only ?src= was on them)."""
from app.platform.meta_graph.utm import tag_text, tag_url


def test_our_links_get_utm_tags_with_the_posts_own_src_as_campaign():
    assert tag_url("https://avasetu.in/projects/ivara?src=fb_price", "facebook_page", "avasetu.in") == (
        "https://avasetu.in/projects/ivara?src=fb_price&utm_source=facebook&utm_medium=social&utm_campaign=fb_price")
    assert tag_url("https://www.avasetu.in/x", "instagram", "avasetu.in").endswith("?utm_source=instagram&utm_medium=social&utm_campaign=post")


def test_other_sites_and_tagged_links_are_left_alone_and_punctuation_stays_outside():
    assert tag_url("https://maharera.maharashtra.gov.in/x", "facebook_page", "avasetu.in") == "https://maharera.maharashtra.gov.in/x"
    assert tag_url("https://avasetu.in/x?utm_source=wa", "facebook_page", "avasetu.in") == "https://avasetu.in/x?utm_source=wa"
    text = tag_text("New in Wagholi: https://avasetu.in/news/1. Read more.", "facebook_page", "avasetu.in")
    assert text == "New in Wagholi: https://avasetu.in/news/1?utm_source=facebook&utm_medium=social&utm_campaign=post. Read more."
