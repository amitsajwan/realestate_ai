"""The title hold: no new title or description changes until HOLD_UNTIL. After the site-wide drop of 2026-10-26 Google should see a
still site while the thin pages leave search (docs/plan/seo-system.md section 11). Moved from 11-17 on 2026-11-07: no fix had
earned its keep (185 titles measured: median gain 0; link slot -0.2; refresh -1.05), so read them again first.

In `core` (moved from seo/actions on 2026-12-04, which re-exports it) so areastats, which seo imports, can wait for the same date:
a title change made now takes effect on its own the day the hold ends. Brought forward a day to 2026-12-14 (owner: "titles you can
start today"): the templates were written and tested, waiting only for the date."""
from datetime import datetime, timezone

HOLD_UNTIL = datetime(2026, 12, 14, tzinfo=timezone.utc)


def on_hold(now: datetime) -> bool:
    """True while new fixes wait (HOLD_UNTIL)."""
    return now < HOLD_UNTIL
