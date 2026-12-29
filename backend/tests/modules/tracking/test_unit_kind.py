"""Home, shop or office (owner, 2026-12-29: "Why our system don't understand commercial or home"): what a buyer's words ask for, and
that the shops near a home or the office they work at are not taken for one they want."""
import pytest

from app.modules.tracking.requirement import infer_from_message, parse_unit_kind


@pytest.mark.parametrize("text,kind", [
    ("Office", "office"), ("Shop", "shop"), ("Home", "home"), ("shop chahiye", "shop"), ("I want a shop in Kharadi", "shop"),
    ("office space to buy", "office"), ("दुकान चाहिए", "shop"), ("showroom", "shop"), ("commercial property", "commercial"),
    ("2 BHK", "home"),
])
def test_their_words_say_what_kind_of_unit(text, kind):
    assert parse_unit_kind(text) == kind


@pytest.mark.parametrize("text", ["Is there a shop nearby?", "near my office", "home loan?", "what is the price"])
def test_shops_nearby_or_where_they_work_say_nothing(text):
    assert parse_unit_kind(text) is None


def test_the_kind_is_part_of_the_requirement():
    assert infer_from_message("need an office in Kharadi")["unit_kind"] == "office"
