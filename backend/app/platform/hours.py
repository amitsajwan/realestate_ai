"""The team's working hours, 9 am to 9 pm IST every day, and time counted inside them: the lead response clock (inbox/clock.py) and
the follow-up times the system sets (tracking/due.py) stand still outside them. Stored times are naive UTC."""
from datetime import datetime, timedelta

IST = timedelta(hours=5, minutes=30)
WORK_START, WORK_END = 9, 21          # IST hours: the clock runs between them, every day


def local(at: datetime) -> datetime:
    return at + IST


def utc(local: datetime) -> datetime:
    return local - IST


def in_hours(at: datetime) -> bool:
    return WORK_START <= local(at).hour < WORK_END


def day_bounds(local: datetime):
    day = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return day + timedelta(hours=WORK_START), day + timedelta(hours=WORK_END)


def working_minutes(start: datetime, end: datetime) -> float:
    """Minutes between `start` and `end` that fall inside working hours (IST)."""
    if end <= start:
        return 0.0
    a, b = local(start), local(end)
    total = 0.0
    day = a.replace(hour=0, minute=0, second=0, microsecond=0)
    while day <= b:
        lo, hi = day_bounds(day)
        s, e = max(a, lo), min(b, hi)
        if e > s:
            total += (e - s).total_seconds() / 60
        day += timedelta(days=1)
    return total


def add_working(start: datetime, minutes: float) -> datetime:
    """The moment `minutes` working minutes after `start`."""
    t = local(start)
    left = float(minutes)
    while True:
        lo, hi = day_bounds(t)
        if t < lo:
            t = lo
        if t >= hi:
            t = lo + timedelta(days=1)
            continue
        room = (hi - t).total_seconds() / 60
        if left <= room:
            return utc(t + timedelta(minutes=left))
        left -= room
        t = lo + timedelta(days=1)
