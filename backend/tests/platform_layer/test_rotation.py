"""Picking what is due from a long list that is looked at again only after months (platform/rotation.py)."""
from datetime import datetime, timedelta

from app.platform.rotation import is_due, pick_due

NOW = datetime(2026, 12, 19, 9, 0)
EVERY = timedelta(days=120)


def item(name, checked=None, changed=None, score=0.0):
    return {"name": name, "checked": checked, "changed": changed, "score": score}


def pick(items, budget=10):
    return [x["name"] for x in pick_due(items, NOW, EVERY, budget, lambda x: x["checked"], lambda x: x["changed"],
                                        lambda x: x["score"])]


def test_an_item_never_checked_is_due():
    assert is_due(None, None, NOW, EVERY)


def test_an_item_checked_recently_is_left_alone():
    assert not is_due(NOW - timedelta(days=30), None, NOW, EVERY)


def test_an_item_comes_back_after_the_interval():
    assert is_due(NOW - EVERY, None, NOW, EVERY)
    assert not is_due(NOW - EVERY + timedelta(seconds=1), None, NOW, EVERY)


def test_a_change_after_the_last_check_brings_it_back_early():
    checked = NOW - timedelta(days=10)
    assert is_due(checked, checked + timedelta(days=1), NOW, EVERY)
    assert not is_due(checked, checked - timedelta(days=1), NOW, EVERY)


def test_the_budget_takes_the_highest_scores_first():
    items = [item("a", score=1), item("b", score=9), item("c", score=5)]
    assert pick(items, budget=2) == ["b", "c"]


def test_only_due_items_use_up_the_budget():
    items = [item("recent", checked=NOW - timedelta(days=5), score=99), item("old", score=1)]
    assert pick(items) == ["old"]


def test_equal_scores_keep_the_order_they_came_in():
    items = [item("first", score=3), item("second", score=3), item("third", score=3)]
    assert pick(items, budget=2) == ["first", "second"]


def test_no_budget_gives_nothing():
    assert pick([item("a")], budget=0) == []
    assert pick([item("a")], budget=-3) == []
