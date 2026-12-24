"""The pipeline board's totals (Studio > Leads > Pipeline, docs/plan/studio-crm.md step 4): per stage, how many buyers and the
deals' worth, over every lead of the account. The board's cards come from the lead list, which stops at 200, so the totals are
counted here and never added up from the cards.

Worth, per stage:
  open stages   the expected deal value the agent typed on the lead (`deal_value_inr`); a lead without one is counted, not guessed
                from its budget, and `valued` says how many had one
  won           the deal price recorded when it was marked Won, for deals closed in the last CLOSED_DAYS
  lost          only counted, in the last CLOSED_DAYS, with the most given reason
  not_interested  only counted, in the last CLOSED_DAYS: never part of lost
"""
from collections import Counter
from datetime import datetime, timedelta
from typing import Iterable, List, Optional

from .stages import ALL, CLOSED, OPEN

CLOSED_DAYS = 30
FIELDS = {"stage": 1, "deal_value_inr": 1, "outcome": 1, "last_activity_at": 1}


def _closed_at(doc: dict) -> Optional[datetime]:
    at = (doc.get("outcome") or {}).get("closed_at")
    return at if isinstance(at, datetime) else doc.get("last_activity_at")


def summary(docs: Iterable[dict], now: datetime) -> dict:
    since = now - timedelta(days=CLOSED_DAYS)
    stages = {s: {"stage": s, "count": 0, "value_inr": 0, "valued": 0} for s in ALL}
    reasons: Counter = Counter()
    for d in docs:
        s = d.get("stage") or "new"
        if s not in stages:
            continue
        if s in CLOSED:
            at = _closed_at(d)
            if not at or at < since:
                continue
        row = stages[s]
        row["count"] += 1
        worth = (d.get("outcome") or {}).get("deal_price_inr") if s == "won" else None if s in CLOSED else d.get("deal_value_inr")
        if worth:
            row["value_inr"] += int(worth)
            row["valued"] += 1
        if s == "lost" and (d.get("outcome") or {}).get("lost_reason"):
            reasons[d["outcome"]["lost_reason"]] += 1
    rows: List[dict] = list(stages.values())
    open_rows = [stages[s] for s in OPEN]
    return {
        "stages": rows,
        "open": {"count": sum(r["count"] for r in open_rows), "value_inr": sum(r["value_inr"] for r in open_rows),
                 "valued": sum(r["valued"] for r in open_rows)},
        "closed_days": CLOSED_DAYS,
        "top_lost_reason": reasons.most_common(1)[0][0] if reasons else None,
    }
