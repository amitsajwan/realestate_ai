"""Reading a day and time from a chat message (app/platform/when.py): the words buyers wrote in the 7-14 Dec 2026 chats, and the
picker's own titles read back."""
from datetime import datetime, timedelta

import pytest

from app.platform import when

IST = timedelta(hours=5, minutes=30)
# Monday 14 Dec 2026, 8:07 am in Pune (the time "Contact after 4 p.m" was written), as the code's clock holds it: naive UTC
NOW = datetime(2026, 12, 14, 8, 7) - IST


def ist(day: int, h: int, m: int = 0) -> datetime:
    return datetime(2026, 12, day, h, m) - IST


def span(text, now=NOW, kind="call"):
    w = when.read(text, now, kind)
    return (w.start, w.end) if w else None


@pytest.mark.parametrize("text,start,end", [
    ("Contact after 4 p.m", ist(14, 16), ist(14, 18)),
    ("call me after 4pm", ist(14, 16), ist(14, 18)),
    ("tomorrow morning", ist(15, 10), ist(15, 12)),
    ("Visit timing tomorrow morning", ist(15, 10), ist(15, 12)),
    ("kal shaam", ist(15, 16), ist(15, 19, 30)),
    ("udya sakali", ist(15, 10), ist(15, 12)),
    ("Saturday 11 am", ist(19, 11), ist(19, 12)),
    ("between 4 and 6 pm", ist(14, 16), ist(14, 18)),
    ("5 baje", ist(14, 17), ist(14, 18)),
    ("at 3", ist(14, 15), ist(14, 16)),
    ("20 Dec 11 am", ist(20, 11), ist(20, 12)),
    ("before 1 pm", ist(14, 11), ist(14, 13)),
])
def test_the_words_buyers_write_are_read_as_a_window_in_india_time(text, start, end):
    assert span(text) == (start, end)


def test_words_with_no_day_or_time_are_not_a_window():
    for text in ("2 BHK", "Is it up to 30 lakhs?", "Address", "Please send all details", "Yes", "budget 50 lakh", "Hinjewadi"):
        assert when.read(text, NOW) is None, text


def test_a_time_outside_working_hours_is_moved_to_the_next_time_we_work():
    w = when.read("call me at 9 pm", NOW)
    assert (w.start, w.end, w.moved) == (ist(15, 10), ist(15, 12), True)
    w = when.read("9 am", NOW, "visit")
    assert w.start == ist(14, 10, 30) and w.moved


def test_a_time_already_past_today_is_tomorrow():
    evening = ist(14, 18, 30)
    assert span("after 4 pm", now=evening) == (ist(15, 16), ist(15, 18))
    w = when.read("today morning", evening)
    assert (w.start, w.end, w.moved) == (ist(15, 10), ist(15, 12), True)


def test_a_day_alone_is_that_working_day_and_not_exact():
    w = when.read("Saturday", NOW, "visit")
    assert (w.start, w.end, w.exact) == (ist(19, 10, 30), ist(19, 18), False)


def test_now_is_the_next_half_hour_inside_working_hours_and_our_opening_outside():
    at_noon = ist(14, 12)
    w = when.read("call me now", at_noon)
    assert (w.start, w.end, w.moved) == (at_noon, at_noon + timedelta(minutes=30), False)
    w = when.read("abhi", NOW)   # 8 am: we open at 10
    assert w.start == ist(14, 10) and w.moved


def test_every_offered_call_window_reads_back_from_its_title():
    for now in (NOW, ist(14, 14, 40), ist(14, 19, 10)):
        offers = when.offers("call", now)
        assert len(offers) == 4
        for w in offers:
            t = when.title(w, now)
            assert len(t) <= 24
            back = when.read(t, now)
            assert (back.start, back.end) == (w.start, w.end), t


def test_every_offered_visit_reads_back_and_leaves_the_team_time_to_plan():
    for now in (NOW, ist(14, 15)):
        offers = when.offers("visit", now, 8)
        assert len(offers) == 8 and all(w.start - now >= timedelta(hours=2) for w in offers)
        for w in offers:
            back = when.read(when.title(w, now), now, "visit")
            assert (back.start, back.end) == (w.start, w.end), when.title(w, now)


def test_a_call_block_already_begun_is_offered_from_the_next_half_hour():
    now = ist(14, 14, 40)
    first = when.offers("call", now)[0]
    assert (first.start, first.end) == (ist(14, 15), ist(14, 16))
    assert when.title(first, now) == "Today 3-4 pm"


def test_the_label_says_the_window_as_a_reply_would():
    assert when.label(when.read("after 4 pm", NOW), NOW) == "today between 4 and 6 pm"
    assert when.label(when.read("tomorrow 11 am to 1 pm", NOW), NOW) == "tomorrow between 11 am and 1 pm"
    assert when.label(when.read("Saturday 11 am", NOW), NOW) == "Sat 19 Dec at 11 am"


def test_every_offered_window_fits_a_whatsapp_button_and_reads_back_from_it():
    for now in (NOW, ist(14, 14, 40), ist(14, 19, 10), ist(18, 16)):
        for kind in ("call", "visit"):
            for w in when.offers(kind, now, 8):
                b = when.button(w, now)
                assert len(b) <= 20, b
                back = when.read(b, now, kind)
                assert (back.start, back.end) == (w.start, w.end), b


def test_a_time_said_after_the_day_is_read_on_that_day_and_the_days_date_lends_it_no_hour():
    saturday = when.read("Saturday", NOW, "visit")   # Sat 19 Dec: said back as "Sat 19 Dec", whose 19 is no hour
    assert when.read_on(saturday, "11 am", NOW, "visit") == when.Window(ist(19, 11), ist(19, 12), True, False)
    morning = when.read_on(saturday, "Morning", NOW, "visit")
    assert morning.start.date() == ist(19, 11).date() and morning.exact
    assert when.read_on(saturday, "not sure yet", NOW, "visit") is None
