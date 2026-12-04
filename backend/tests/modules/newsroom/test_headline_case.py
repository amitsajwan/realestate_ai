"""Names and months keep their capitals in what the site shows (presentation.proper_case). The model's sentence case lowered them:
"Godrej serene project pushes completion to october 2028" was live on 2026-12-01."""
from app.modules.newsroom import presentation as pr
from app.modules.newsroom import public

DOC = {
    "_id": "d56e1ca396a6f475", "status": "published",
    "raw": {"title": "Godrej Serene in Ravet moves its completion date", "text": "The project Godrej Serene in Ravet, Pune."},
    "facts": {"facts": [{"text": "Godrej Serene filed a completion date of 30 October 2028 with MahaRERA"}]},
    "draft": {"title": "godrej serene project pushes completion to october 2028",
              "text": "MahaRERA records show the ravet development has delayed its handover to 30 october 2028."},
}


def test_a_lowered_project_name_and_month_get_their_capitals_back():
    assert pr.headline(DOC) == "Godrej Serene project pushes completion to October 2028"


def test_may_as_a_verb_and_ordinary_words_stay_as_written():
    text = pr.proper_case("this may affect buyers; the project is in ravet", DOC)
    assert text == "This may affect buyers; the project is in Ravet"


def test_a_word_the_model_capitalised_is_never_lowered():
    assert pr.proper_case("MahaRERA shows Godrej Serene", DOC) == "MahaRERA shows Godrej Serene"


def test_the_public_story_shows_the_capitals_in_its_headline_and_summary():
    v = public.view(DOC)
    assert v["headline"] == "Godrej Serene project pushes completion to October 2028"
    assert "Ravet" in v["summary"] and "30 October 2028" in v["summary"]


def test_our_view_and_what_to_check_show_only_when_they_carry_a_fact():
    general = "Improved metro connectivity could make nearby neighborhoods more attractive to homebuyers and renters."
    assert public.grounded(general) == ""
    assert public.grounded("A 12-month delay moves possession to 2028.") != ""
    assert public.grounded("Check registration P52100047405 on the MahaRERA portal.") != ""
    doc = {**DOC, "draft": {**DOC["draft"], "text": DOC["draft"]["text"] + "\n\nOur view: " + general}}
    assert public.view(doc)["our_view"] == ""


def test_what_to_check_may_point_to_the_official_record_to_open():
    assert public.grounded("Read the official notice for the latest status.", public._RECORD_TO_OPEN) != ""
    assert public.grounded("Read the official notice for the latest status.") == ""   # not enough for "Our view"
