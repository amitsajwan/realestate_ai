"""Two leads that are the same person, made one (docs/plan/studio-crm.md step 3): a buyer who enquired from the website and later
called from another number, or one an agent added by hand who had already written on WhatsApp.

The lead the agent keeps takes the other's history: its notes, calls and stage changes in time order, its website visits (events),
its chats (wiring relinks the conversations, which other modules own), what it said it wants, its second number, the earlier of the
two "came in" dates, and a STOP or "wrong number" said on either. The other lead is removed. `lead_merges` (_id = the removed
lead's id) keeps a pointer, so a link or an alert that still names it opens the kept one (TrackingService.lead_detail), and a copy
of both leads as they were, so the merge can be undone (`undone`).
"""
import re
from datetime import datetime
from typing import Optional

from . import eoi, requirement as reqmod, scoring
from .stages import OPEN

LISTS = ("notes", "calls", "stage_changes")        # a person's record on the lead, kept in time order
SETS = ("anon_ids", "asked_projects", "interest_codes")   # ids the lead is found by
COPY_WHEN_MISSING = ("first_touch", "utm", "whatsapp", "dm", "consent", "visit_request", "callback_time", "project_slug",
                     "follow_up_due_at", "deal_value_inr", "message", "not_a_lead")
MERGES = "lead_merges"
# a name we made up when the buyer gave none: a real one from the other lead takes its place
PLACEHOLDER = re.compile(r"^(?:(?:whatsapp|messenger|instagram|facebook) buyer|website visitor|interested visitor|platform interest|@.*)$", re.I)
CHAT_KEYS = ("whatsapp", "dm")


def _ts(x: dict) -> datetime:
    t = x.get("ts")
    return t if isinstance(t, datetime) else datetime.min


def _earlier(a: Optional[datetime], b: Optional[datetime]) -> Optional[datetime]:
    if isinstance(a, datetime) and isinstance(b, datetime):
        return min(a, b)
    return a if isinstance(a, datetime) else b


def stage_of(keep: dict, other: dict) -> str:
    """The kept lead's stage, unless both are open and the other is further on (a buyer at site visit on one number is not new on
    the other)."""
    k, o = keep.get("stage") or "new", other.get("stage") or "new"
    if k in OPEN and o in OPEN and OPEN.index(o) > OPEN.index(k):
        return o
    return k


def combine(keep: dict, other: dict, now: datetime, by: str) -> dict:
    """The fields to $set on the kept lead."""
    out: dict = {}
    for k in LISTS:
        rows = list(keep.get(k) or []) + list(other.get(k) or [])
        if rows:
            out[k] = sorted(rows, key=_ts)
    for k in SETS:
        vals = list(dict.fromkeys(list(keep.get(k) or []) + list(other.get(k) or [])))
        if vals:
            out[k] = vals
    if keep.get("eoi") or other.get("eoi"):
        out["eoi"] = eoi.combine(keep.get("eoi"), other.get("eoi"))
    for k in COPY_WHEN_MISSING:
        if keep.get(k) in (None, "", {}, []) and other.get(k) not in (None, "", {}, []):
            out[k] = other[k]
    if isinstance(keep.get("follow_up_due_at"), datetime) and isinstance(other.get("follow_up_due_at"), datetime):
        out["follow_up_due_at"] = min(keep["follow_up_due_at"], other["follow_up_due_at"])
    # one reminder per lead: the one still to ring, the sooner when both are (a rung one has nothing left to say)
    waiting = [r for r in (keep.get("reminder"), other.get("reminder")) if r and r.get("at") and not r.get("alerted_at")]
    if waiting:
        out["reminder"] = min(waiting, key=lambda r: r["at"])
    phones = [p for p in [*(keep.get("other_phones") or []), other.get("phone"), *(other.get("other_phones") or [])]
              if p and p != keep.get("phone")]
    if phones:
        out["other_phones"] = list(dict.fromkeys(phones))[:5]
    mine, theirs = (keep.get("name") or "").strip(), (other.get("name") or "").strip()
    if theirs and (not mine or (PLACEHOLDER.match(mine) and not PLACEHOLDER.match(theirs))):
        out["name"] = other["name"]
    for k in CHAT_KEYS:   # they said STOP on that chat: it stays said
        if (other.get(k) or {}).get("opted_out") and not (keep.get(k) or {}).get("opted_out"):
            out[k] = {**(keep.get(k) or other[k]), "opted_out": True, "opted_out_at": other[k].get("opted_out_at")}
    if other.get("requirement"):
        req = other["requirement"]
        fields = {k: req.get(k) for k in ("unit_kind", "bhk", "budget_min_inr", "budget_max_inr", "timeline", "financing") if req.get(k) is not None}
        if req.get("localities"):
            fields["localities"] = req["localities"]
        sources = dict(req.get("field_sources") or {})
        if fields:
            out["requirement"] = reqmod.merge(keep.get("requirement"), fields, sources)
    out["score_base"] = max(keep.get("score_base") or 0, other.get("score_base") or 0)
    came = _earlier(keep.get("created_at"), other.get("created_at"))
    if came:
        out["created_at"] = came
    out["stage"] = stage_of(keep, other)
    out["last_activity_at"] = now
    own = [t for t in (scoring.buyer_at(keep), scoring.buyer_at(other)) if t]
    if own:
        out["buyer_at"] = max(own)   # merging is our act, not the buyer's
    who = other.get("name") or "another lead"
    out.setdefault("notes", list(keep.get("notes") or []))
    out["notes"] = out["notes"] + [{"text": f"Merged with {who} ({other.get('phone') or 'no number'}): same buyer.", "ts": now,
                                    "stage": out["stage"], "by": by}]
    out["merged_from"] = list(keep.get("merged_from") or []) + [other["_id"], *(other.get("merged_from") or [])]
    return out


def undone(record: dict, keep: dict) -> tuple:
    """(fields to $set, fields to $unset) that take the other lead's part out of the kept lead again. What was written on it since
    the merge stays: a field is put back only while it still holds what the merge set, and from the lists only the other's rows and
    the merge's own note are taken."""
    before, theirs = record["before"]["keep"], record["before"]["other"]
    back: dict = {}
    gone: list = []
    for field, value in record["set"].items():
        if field in LISTS or field in SETS:
            drop = [x for x in theirs.get(field) or [] if x not in (before.get(field) or [])]
            if field == "notes":
                drop += [n for n in keep.get("notes") or [] if n.get("ts") == record["at"] and str(n.get("text")).startswith("Merged with ")]
            back[field] = [x for x in keep.get(field) or [] if x not in drop]
        elif keep.get(field) == value:
            if field in before:
                back[field] = before[field]
            else:
                gone.append(field)
    if "number_shown_to" in before and "number_shown_to" not in keep:
        back["number_shown_to"] = before["number_shown_to"]
    return back, gone
