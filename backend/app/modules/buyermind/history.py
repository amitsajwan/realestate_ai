"""The whole record of one buyer, as the mind reads it (owner, 30 Dec 2026: "have our ai suggest based on full data"): every
message of every chat, the team's notes and the calls, oldest first. Phone numbers are taken out. Pure.

The notes are private. They are marked so in the text, and `notes` gives them back on their own: nothing a buyer could read may
quote one, and no figure counts as checked because a note says it (service.py)."""
from datetime import datetime
from typing import List

from app.modules.tracking import numbers
from app.modules.tracking.botoff import person_note

MAX_ENTRIES = 60
MAX_WORDS_EACH = 300
WHO = {"them": "BUYER", "bot": "US, the bot"}


def _at(value) -> datetime:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).rstrip("Z"))
    except ValueError:
        return datetime.min


def _clean(text) -> str:
    return numbers.redact(" ".join(str(text or "").split())[:MAX_WORDS_EACH]) or ""


def read(threads: List[dict], lead: dict) -> dict:
    """`threads` are chats as Studio shows them (from: them | bot | you). -> {"lines": [...], "notes": [team notes' words],
    "buyer": [the buyer's own words]}."""
    entries = []
    for t in threads or []:
        channel = t.get("channel") or "chat"
        for m in t.get("thread") or []:
            who = WHO.get(m.get("from")) or f"US, {m.get('by_name') or 'the team'}"
            entries.append((_at(m.get("at")), f"{channel} · {who}: {_clean(m.get('text'))}", "them" if m.get("from") == "them" else ""))
    for n in lead.get("notes") or []:
        kind = "TEAM NOTE (private)" if person_note(n) else "RECORD"
        entries.append((_at(n.get("ts")), f"{kind}: {_clean(n.get('text'))}", "note" if person_note(n) else ""))
    for k in lead.get("calls") or []:
        entries.append((_at(k.get("ts")), f"CALL: {str(k.get('outcome') or '').replace('_', ' ')}", ""))
    entries.sort(key=lambda e: e[0])
    entries = entries[-MAX_ENTRIES:]
    return {"lines": [f"{at:%d %b %H:%M} {line}" if at != datetime.min else line for at, line, _ in entries],
            "notes": [_clean(n.get("text")) for n in lead.get("notes") or [] if person_note(n)],
            "buyer": [line.split(": ", 1)[1] for _, line, kind in entries if kind == "them"]}
