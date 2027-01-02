"""A day and time a person writes in a chat, read as a real window in time (docs/plan/buyer-asks.md).

14 Dec 2026 review: a buyer wrote "Contact after 4 p.m" and the bot read it as a question nobody could answer; a site visit "tomorrow
morning" was kept as those words, so nothing happened *at* that time. `read` turns such words into a window (start, end): "after 4 p.m"
-> today 4 to 6 pm, "tomorrow morning" -> tomorrow 10 am to 12 pm, "Saturday 11 am", "kal shaam", "udya sakali", "between 4 and 6 pm".
The window is moved inside the hours a person works (a call 10:00-19:30, a visit 10:30-18:00, India time) and never lies in the past;
`moved` says it was moved, so the reply can say the time we will really call.

`offers` gives the next windows to pick from, and `title` writes one in words `read` reads back: WhatsApp returns a tapped list row as
its title, and the website sends a quick reply as its text, so a tap and a typed answer take the same road.

Plain functions over naive UTC datetimes (the rest of the code's clock); India time is only used inside. No business knowledge here.
"""
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import List, Optional, Tuple

IST = timedelta(hours=5, minutes=30)
HOURS = {"call": (time(10, 0), time(19, 30)), "visit": (time(10, 30), time(18, 0))}
CALL_BLOCKS = ((10, 12), (12, 14), (14, 16), (16, 18), (18, 19.5))   # the windows a call is offered in
VISIT_SLOTS = (11, 16)                                                # the hours a visit is offered at, for one hour each
SOON = timedelta(minutes=15)   # a window must still have this much left to be offered or kept for today
NOW_SPAN = timedelta(minutes=30)


@dataclass(frozen=True)
class Window:
    start: datetime   # naive UTC
    end: datetime
    exact: bool       # they named a time or a part of the day, not only a day
    moved: bool       # what they named was outside working hours or already past, and was moved to the next time we work


_WEEKDAYS = {
    0: r"mon(?:day)?|somvar|सोमवार", 1: r"tue(?:s|sday)?|mangalvar|mangalwar|मंगलवार|मंगळवार", 2: r"wed(?:nesday)?|budhvar|budhwar|बुधवार",
    3: r"thu(?:rs|rsday)?|guruvar|guruwar|गुरुवार", 4: r"fri(?:day)?|shukravar|shukrawar|शुक्रवार",
    5: r"sat(?:urday)?|shanivar|shaniwar|शनिवार", 6: r"sun(?:day)?|ravivar|raviwar|रविवार",
}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_B = r"(?<![\wऀ-ॿ])"   # a word's edge that also holds for Devanagari, where \b does not
_E = r"(?![\wऀ-ॿ])"


def _word(rx: str) -> re.Pattern:
    return re.compile(_B + "(?:" + rx + ")" + _E, re.I)


TODAY = _word(r"today|tonight|aaj|aj|आज|this\s+(?:morning|afternoon|evening)")
TOMORROW = _word(r"tomorrow|tomorow|tommorow|tommorrow|tmrw|tmr|kal|udya|udyaa|उद्या|कल")
DAY_AFTER = _word(r"day\s+after\s+tomorrow|parso|parson|parva|परसों|परवा")
WEEKEND = _word(r"(?:this\s+)?weekend")
NEXT_WEEK = _word(r"next\s+week|agle\s+hafte|पुढच्या\s+आठवड्यात")
WEEKDAY = {d: _word(rx) for d, rx in _WEEKDAYS.items()}
DATE_DM = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s*{_MON}\b", re.I)
DATE_MD = re.compile(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", re.I)
DATE_NUM = re.compile(r"\b(\d{1,2})\s*/\s*(\d{1,2})\b")
NOW_WORD = _word(r"(?:right\s+)?now|asap|abhi|abhi\s+ke\s+abhi|ata|aata|lagech|अभी|आता|लगेच")
NOT_NOW = re.compile(r"\b(?:not|no|nahi|nahin|nako)\s+(?:right\s+)?(?:now|abhi|ata|aata)\b|\babhi\s+(?:nahi|nahin)\b|अभी\s+नहीं|आता\s+नको", re.I)

_MER = r"(a\.?\s?m\.?|p\.?\s?m\.?|baje|bje|vajta|vajata|o'?\s?clock|बजे|वाजता)"
_CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?"
RANGE = re.compile(rf"(?:between\s+)?{_CLOCK}\s*{_MER}?\s*(?:-|–|to|and|se|ते)\s*{_CLOCK}\s*{_MER}", re.I)
AFTER = re.compile(rf"(?:after|aft|from|ke\s+baad|nantar|नंतर|के\s+बाद)\s+{_CLOCK}\s*{_MER}?|{_CLOCK}\s*{_MER}?\s*(?:ke\s+baad|nantar|नंतर|के\s+बाद|onwards)",
                   re.I)
BEFORE = re.compile(rf"(?:before|till|until|by|se\s+pehle|पूर्वी)\s+{_CLOCK}\s*{_MER}?", re.I)
AT = re.compile(rf"(?:at|around|@|approx|about|sharp)?\s*{_CLOCK}\s*{_MER}", re.I)
AT_BARE = re.compile(rf"(?:at|around|@)\s+{_CLOCK}\b(?!\s*(?:bhk|lakh|lac|cr|k\b|%|sq))", re.I)
PARTS = (   # (words, start hour, end hour) in India time
    (_word(r"lunch|lunch\s*time"), 13, 14),
    (_word(r"after\s+(?:work|office)|office\s+ke\s+baad|office\s+nantar"), 18, 19.5),
    (_word(r"morning|subah|subha|sakali|sakaali|सुबह|सकाळी"), 10, 12),
    (_word(r"noon|afternoon|dopahar|dopaher|dupari|दोपहर|दुपारी"), 12, 16),
    (_word(r"evening|eve|shaam|sham|sandhyakali|sandhyakaali|शाम|संध्याकाळी"), 16, 19.5),
    (_word(r"night|raat|ratri|रात|रात्री"), 18.5, 19.5),
)
ANY_TIME = _word(r"any\s*time|anytime|kabhi\s+bhi|kadhihi|कभी\s+भी|कधीही")


def _local(t: datetime) -> datetime:
    return t + IST


def _utc(d: date, hour: float) -> datetime:
    return datetime.combine(d, time(0)) + timedelta(hours=hour) - IST


def _hour(h: str, m: Optional[str], mer: Optional[str], hint_pm: bool = True) -> Optional[float]:
    """'4', None, 'p.m' -> 16.0. Without am/pm, 1-7 is read as afternoon (nobody asks for a call at 4 in the night) and 8-11 as morning."""
    hh, mm = int(h), int(m or 0)
    if hh > 23 or mm > 59:
        return None
    mer = (mer or "").lower().replace(".", "").replace(" ", "")
    if mer.startswith("p") and hh < 12:
        hh += 12
    elif mer.startswith("a") and hh == 12:
        hh = 0
    elif not mer.startswith(("a", "p")) and hint_pm and 1 <= hh <= 7:
        hh += 12
    return hh + mm / 60


def _day(text: str, today: date) -> Optional[date]:
    """The day they name, in India time; None when they name none."""
    for rx in (DATE_DM, DATE_MD):
        m = rx.search(text)
        if m:
            day, mon = (m.group(1), m.group(2)) if rx is DATE_DM else (m.group(2), m.group(1))
            try:
                d = date(today.year, _MONTHS.index(mon[:3].lower()) + 1, int(day))
            except ValueError:
                continue
            return d if d >= today else d.replace(year=today.year + 1)
    m = DATE_NUM.search(text)
    if m and 1 <= int(m.group(2)) <= 12:
        try:
            d = date(today.year, int(m.group(2)), int(m.group(1)))
            return d if d >= today else d.replace(year=today.year + 1)
        except ValueError:
            pass
    if DAY_AFTER.search(text):
        return today + timedelta(days=2)
    if TOMORROW.search(text):
        return today + timedelta(days=1)
    if TODAY.search(text):
        return today
    if NEXT_WEEK.search(text):
        return today + timedelta(days=7 - today.weekday())
    if WEEKEND.search(text):
        return today if today.weekday() >= 5 else today + timedelta(days=5 - today.weekday())
    for wd, rx in WEEKDAY.items():
        if rx.search(text):
            return today + timedelta(days=(wd - today.weekday()) % 7)
    return None


def _span(text: str) -> Tuple[Optional[Tuple[float, float]], bool]:
    """(start hour, end hour) in India time and whether it was a clock time; (None, False) when they name no time of day."""
    m = RANGE.search(text)
    if m:
        mer2 = m.group(6)
        a = _hour(m.group(1), m.group(2), m.group(3) or mer2)
        b = _hour(m.group(4), m.group(5), mer2)
        if a is not None and b is not None and b > a:
            return (a, b), True
    m = AFTER.search(text)
    if m:
        h, mm, mer = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6))
        a = _hour(h, mm, mer)
        if a is not None:
            return (a, a + 2), True
    m = BEFORE.search(text)
    if m:
        b = _hour(m.group(1), m.group(2), m.group(3))
        if b is not None:
            return (b - 2, b), True
    m = AT.search(text) or AT_BARE.search(text)
    if m:
        a = _hour(m.group(1), m.group(2), m.group(3) if m.re is AT else None)
        if a is not None:
            return (a, a + 1), True
    for rx, a, b in PARTS:
        if rx.search(text):
            return (a, b), False
    return None, False


def _fit(d: date, a: float, b: float, kind: str, now: datetime) -> Tuple[datetime, datetime, bool]:
    """The window on day `d` from hour a to b, moved inside working hours and out of the past: (start, end, moved)."""
    open_, close = HOURS[kind]
    lo, hi = open_.hour + open_.minute / 60, close.hour + close.minute / 60
    moved = False
    for _ in range(14):
        s, e = max(a, lo), min(b, hi)
        if s != a or e != b:
            moved = moved or s > a or e < b and e - s < (b - a) / 2
        if e - s < 0.5:   # nothing (or a sliver) of it inside working hours: the opening hours of that day, or the next
            if a >= hi:
                d, a, b, moved = d + timedelta(days=1), lo, lo + 2, True
                continue
            s, e, moved = lo, min(lo + 2, hi), True
        start, end = _utc(d, s), _utc(d, e)
        if end - now >= SOON:
            return max(start, now), end, moved
        d, a, b, moved = d + timedelta(days=1), a, b, True   # past already: the same hours on the next day
    return _utc(d, lo), _utc(d, lo + 2), True


def read(text: str, now: datetime, kind: str = "call") -> Optional[Window]:
    """The window the words name, or None when they name no day and no time. `kind` is "call" or "visit" (its working hours)."""
    t = " ".join(str(text or "").split())
    if not t:
        return None
    today = _local(now).date()
    if NOT_NOW.search(t):   # "not now", "abhi nahi": a no, never a time
        return None
    if NOW_WORD.search(t) and not (_day(t, today) or _span(t)[0]):
        lo = _local(now)
        if HOURS[kind][0] <= lo.time() <= HOURS[kind][1]:
            return Window(now, now + NOW_SPAN, True, False)
        s, e, _ = _fit(today, 0, 0.1, kind, now)   # out of hours: our next opening
        return Window(s, e, True, True)
    d = _day(t, today)
    span, clock = _span(t)
    if span is None:
        if d is None:
            return None
        lo, hi = HOURS[kind]
        span = (lo.hour + lo.minute / 60, hi.hour + hi.minute / 60)
        s, e, moved = _fit(d, *span, kind, now)
        return Window(s, e, ANY_TIME.search(t) is not None, moved)
    if d is None:   # a time alone is today's, or tomorrow's when today's has passed
        d = today
        if _utc(d, span[1]) - now < SOON:
            d = today + timedelta(days=1)
    s, e, moved = _fit(d, span[0], span[1], kind, now)
    return Window(s, e, True, moved)


def _clock(h: datetime, with_mer: bool = True) -> str:
    hh = h.hour % 12 or 12
    out = f"{hh}:{h.minute:02d}" if h.minute else str(hh)
    return f"{out} {'am' if h.hour < 12 else 'pm'}" if with_mer else out


def _range(w: Window) -> str:
    a, b = _local(w.start), _local(w.end)
    if (a.hour < 12) == (b.hour < 12):
        return f"{_clock(a, False)}-{_clock(b)}"
    return f"{_clock(a)}-{_clock(b)}"


def read_on(day: Window, text: str, now: datetime, kind: str = "call") -> Optional[Window]:
    """The time the words name, on the day already agreed ("Saturday", then "11 am" or "morning"); None when they name no time.
    Read apart from the day, because a day said back as "Sat 3 Oct" would lend its 3 to the hour."""
    t = " ".join(str(text or "").split())
    if not t or NOT_NOW.search(t):
        return None
    span, _ = _span(t)
    if span is None:
        return None
    s, e, moved = _fit(_local(day.start).date(), span[0], span[1], kind, now)
    return Window(s, e, True, moved)


def _dayname(w: Window, now: datetime) -> str:
    d, today = _local(w.start).date(), _local(now).date()
    if d == today:
        return "Today"
    if d == today + timedelta(days=1):
        return "Tomorrow"
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def title(w: Window, now: datetime) -> str:
    """A window in at most 24 characters that `read` reads back to the same window: 'Today 4-6 pm', 'Sat 20 Dec 11 am-12 pm'."""
    return f"{_dayname(w, now)} {_range(w)}"[:24]


def button(w: Window, now: datetime) -> str:
    """A window in at most 20 characters (a WhatsApp reply button) that `read` reads back to the same window, for windows inside the
    coming week: 'Sat 11 am', 'Tomorrow 10 am-12 pm', 'Today 4-6 pm'. An hour-long window is said by its start alone."""
    day = _dayname(w, now)
    day = day if day in ("Today", "Tomorrow") else _local(w.start).strftime("%a")
    a = _local(w.start)
    span = _clock(a) if w.end - w.start == timedelta(hours=1) else _range(w)
    return f"{day} {span}"[:20]


def day_label(w: Window, now: datetime) -> str:
    """The window's day alone, as a reply says it: 'today', 'tomorrow', 'Sun 4 Oct'."""
    day = _dayname(w, now)
    return day.lower() if day in ("Today", "Tomorrow") else day


def label(w: Window, now: datetime) -> str:
    """A window as a reply says it: 'today between 4 and 6 pm', 'tomorrow, 10 am-12 pm'."""
    day = _dayname(w, now)
    day = day.lower() if day in ("Today", "Tomorrow") else day
    a, b = _local(w.start), _local(w.end)
    if b - a <= NOW_SPAN + timedelta(minutes=1) and w.start <= now + timedelta(minutes=1):
        return "in the next 30 minutes"
    if b - a == timedelta(hours=1):   # a visit slot: said by its start
        return f"{day} at {_clock(a)}"
    if (a.hour < 12) == (b.hour < 12):
        return f"{day} between {_clock(a, False)} and {_clock(b)}"
    return f"{day} between {_clock(a)} and {_clock(b)}"


def offers(kind: str, now: datetime, n: int = 4) -> List[Window]:
    """The next `n` windows to pick from: for a call the next two-hour blocks we work in; for a visit the next days at 11 am and 4 pm."""
    out: List[Window] = []
    today = _local(now).date()
    for k in range(14):
        d = today + timedelta(days=k)
        spans = CALL_BLOCKS if kind == "call" else tuple((h, h + 1) for h in VISIT_SLOTS)
        for a, b in spans:
            s, e = _utc(d, a), _utc(d, b)
            if kind == "visit" and s - now < timedelta(hours=2):   # a visit needs the team's time to plan it
                continue
            if s < now:   # a block already begun starts at the next half hour ('Today 3-4 pm' at 2:40), never at an odd minute
                s = now + timedelta(minutes=(-(_local(now).minute % 30)) % 30 or 30) - timedelta(seconds=now.second, microseconds=now.microsecond)
            if e - s >= timedelta(minutes=45):
                out.append(Window(s, e, True, False))
            if len(out) >= n:
                return out
    return out


def visit_days(now: datetime, n: int = 2) -> List[Window]:
    """The visit times to offer: the first slot of the next days, a weekend day first (most buyers visit on Saturday or Sunday), in
    time order. Both chats offer these (whatsapp/visit_flow.py, chat/booking.py)."""
    by_day = {}
    for w in offers("visit", now, 12):
        by_day.setdefault((w.start + IST).date(), w)
    days = sorted(by_day)
    weekend = [d for d in days if d.weekday() >= 5 and (d - days[0]).days < 7]
    picked = (weekend + [d for d in days if d not in weekend])[:n]
    return sorted((by_day[d] for d in picked), key=lambda w: w.start)


# days named without a date a slot could be read from: "weekends", "any day", "next week", "Saturdays"
DAYS = re.compile(r"\b(?:week\s*ends?|week\s*days?|any\s*(?:day|time)|next\s+week|(?:mon|tues|wednes|thurs|fri|satur|sun)days?|"
                  r"shanivar|ravivar)\b|शनिवार|रविवार|सोमवार|वीकेंड|कधीही|कभी\s+भी", re.I)
_FAR = re.compile(r"\b(?:months?|years?|weeks?)\b|\b(?:after|in)\s+(?:\d+|a\s+few|few|some|two|three)\s+days?\b|महीन|महिन|हफ्त|आठवड",
                  re.I)   # "after 2 months" would read as 2 o'clock, "after 15 days" as a date


def preference(words: str, now: datetime) -> str:
    """The days a buyer named for a visit, as the team reads them later: their own words, with the date when they name one
    ("tomorrow (Sat 3 Jan)"), since "tomorrow" goes stale. No slot is made of them: a person books after checking with sales."""
    words = " ".join(words.split())[:80]
    w = None if _FAR.search(words) else read(words, now, "visit")
    if not w:
        return words
    day = _local(w.start)
    date = f"{day.strftime('%a')} {day.day} {day.strftime('%b')}"
    return words if date.lower() in words.lower() else f"{words} ({date})"
