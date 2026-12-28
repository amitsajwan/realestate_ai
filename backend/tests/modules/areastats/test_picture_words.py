"""A picture's alt text says something to a person or nothing (areastats.text.readable_alt): live pages described pictures as
"DCYc3jWm", "slide_6.jpg", "DesktopSlider2" and "scanner" (2026-12-12), the builder sites' codes, file names and widget names."""
from app.modules.areastats import pages, profile
from app.modules.areastats.text import readable_alt


def test_codes_file_names_and_widget_names_say_nothing():
    for junk in ("DCYc3jWm", "slide_6.jpg", "DesktopSlider2", "scanner", "IMG_2034", "Banner Slider", "img"):
        assert readable_alt(junk) == "", junk


def test_words_a_person_wrote_are_kept():
    for kept in ("Clubhouse at Nivaan Meadows", "Living room", "Kanchanpuram", "Tower A", "2 BHK sample flat"):
        assert readable_alt(kept) == kept


def test_pages_show_no_alt_that_says_nothing_and_keep_the_rest():
    pics = [{"path": "a.webp", "alt": "DCYc3jWm", "source": "builder"}, {"path": "b.webp", "alt": "Living room", "source": "builder"}]
    assert [p["alt"] for p in pages.shown_pictures(pics)] == ["", "Living room"]
    assert pics[0]["alt"] == "DCYc3jWm"   # the record keeps what the site said


def test_a_caption_names_the_project_when_the_sites_alt_says_nothing():
    assert profile._caption({"url": "https://b.in/x/DesktopSlider2.jpg", "alt": "DesktopSlider2"}, "photo", "Nivaan Meadows") \
        == "Nivaan Meadows"
    # captions stored before that lose the tail when shown
    assert pages.shown_pictures([{"path": "a.webp", "alt": "Nivaan Meadows, from the builder's website", "source": "builder"}])[0]["alt"] == "Nivaan Meadows"


def test_a_caption_never_copies_an_alt_that_names_the_builders_other_project():
    plan = {"url": "https://www.lodhagroup.com/sites/default/files/3bed-study.webp",
            "alt": "Lodha Magnus - 3 Bed Residence with Study Unit Plan in Pune"}
    assert profile._caption(plan, "plan", "Lodha Camelot") == "Lodha Camelot floor plan"


def test_a_caption_keeps_an_alt_that_names_this_project_or_no_project():
    own = {"url": "https://www.lodhagroup.com/sites/default/files/3bed.webp", "alt": "Lodha Camelot - 3 Bed Residence Unit Plan in Kharadi"}
    assert profile._caption(own, "plan", "Lodha Camelot") == "Lodha Camelot - 3 Bed Residence Unit Plan in Kharadi"
    room = {"url": "https://b.in/x/a.jpg", "alt": "Living room"}
    assert profile._caption(room, "photo", "Lodha Camelot") == "Living room"
