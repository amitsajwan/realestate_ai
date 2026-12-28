"""A share says 100% only when it is all of it: "100% booked" stood beside "1 of 546 open" (Pristine Allure, 2026-12-27)."""
from app.platform.text import share_pct


def test_a_share_is_100_only_when_nothing_is_left():
    assert share_pct(545, 546) == 99
    assert share_pct(546, 546) == 100
    assert share_pct(80, 212) == 38
    assert share_pct(0.9982, 1) == 99
