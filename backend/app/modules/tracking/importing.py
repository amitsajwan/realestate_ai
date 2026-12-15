"""An agent's existing buyers brought into Leads from a pasted list or a CSV (docs/plan/studio-crm.md step 2).

Every row is checked before anything is saved, and the preview says what will happen to each: added, already a lead here (skipped,
so a buyer the agent already has keeps their history), repeated higher up the list, or not usable (no name, not an Indian mobile).
Imported buyers are the agent's already: they carry `imported_at`, start no first-response clock (inbox.clock.start_of) and are not
counted as leads that came in (leadcount.is_lead), so an import of 300 old clients does not read as 300 new enquiries anywhere.
"""
from typing import Dict, List, Optional

from app.platform.text import normalize_indian_mobile

from .schemas import ImportRow


def phone_of(raw: str) -> Optional[str]:
    """The number as stored (+91 and 10 digits), or None when it is not an Indian mobile."""
    try:
        return normalize_indian_mobile(raw or "")
    except ValueError:
        return None


def check(rows: List[ImportRow], existing: Dict[str, dict]) -> List[dict]:
    """One result per row, in order: {line, name, phone, status: add | exists | repeat | invalid, reason?, lead_id?, lead_name?}.
    `existing`: this account's leads by stored number."""
    seen: Dict[str, int] = {}
    out = []
    for i, r in enumerate(rows, start=1):
        name = " ".join((r.name or "").split())
        phone = phone_of(r.phone)
        row: dict = {"line": i, "name": name, "phone": phone or (r.phone or "").strip()}
        if len(name) < 2:
            row.update(status="invalid", reason="No name")
        elif len(name) > 100:
            row.update(status="invalid", reason="Name is too long")
        elif not phone:
            row.update(status="invalid", reason="Not a 10-digit Indian mobile" if (r.phone or "").strip() else "No number")
        elif phone in existing:
            lead = existing[phone]
            row.update(status="exists", reason="Already in your leads", lead_id=lead["_id"], lead_name=lead.get("name") or "")
        elif phone in seen:
            row.update(status="repeat", reason=f"Same number as row {seen[phone]}")
        else:
            seen[phone] = i
            row["status"] = "add"
        out.append(row)
    return out


def counts(results: List[dict]) -> Dict[str, int]:
    out = {"add": 0, "exists": 0, "repeat": 0, "invalid": 0}
    for r in results:
        out[r["status"]] += 1
    return out
