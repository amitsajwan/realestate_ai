"""Which items of a long list to look at next, when each one is looked at again only after months (docs/plan/maharera-photo-upkeep-2026-12-19.md).

MahaRERA sheets, project photos and builder domains all work the same way: an item is checked, left alone for a long time, and comes
back early only when it changed. `pick_due` takes the items that are due and returns the `budget` highest-scored ones, so a night's
work is a fixed size however long the list is. Plain functions over datetimes of one kind (all naive or all aware); the caller says
what "checked", "changed" and "score" mean. No business knowledge here.
"""
import heapq
from datetime import datetime, timedelta
from typing import Callable, Iterable, List, Optional, TypeVar

T = TypeVar("T")


def is_due(checked_at: Optional[datetime], changed_at: Optional[datetime], now: datetime, every: timedelta) -> bool:
    """Never checked; changed since it was last checked; or last checked `every` ago or longer."""
    if checked_at is None:
        return True
    if changed_at is not None and changed_at > checked_at:
        return True
    return now - checked_at >= every


def pick_due(items: Iterable[T], now: datetime, every: timedelta, budget: int,
             checked_at: Callable[[T], Optional[datetime]], changed_at: Callable[[T], Optional[datetime]],
             score: Callable[[T], float]) -> List[T]:
    """The `budget` due items with the highest score, best first. Equal scores keep the order the items came in, so a run is
    repeatable. A budget of 0 or less gives nothing."""
    if budget <= 0:
        return []
    due = ((score(x), -i, x) for i, x in enumerate(items) if is_due(checked_at(x), changed_at(x), now, every))
    return [x for _, _, x in heapq.nlargest(budget, due, key=lambda t: (t[0], t[1]))]
