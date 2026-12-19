"""What changed between two readings of one registration's MahaRERA page (docs/plan/maharera-photo-upkeep-2026-12-19.md, 1.6).

A sheet is read again every 3 months, or when MahaRERA issues a new certificate. The figures barely move, so a change is news: more
homes filed, land added or taken away, open space changed. Plain functions over two sheets; `landsheet.save` keeps what they find in
`maharera_sheet_changes` (areastats' collection), and a `big` change is the kind a tracker or story may be made from, by a person.
"""
from typing import List, Optional

BIG_SHARE = 0.05            # land, open space or built-up area moving by more than this share is big
TRACKED = (("land_sqm", "land area"), ("layout_sqm", "layout area"), ("open_space_sqm", "recreational open space"),
           ("sanctioned_sqm", "sanctioned built-up area"))


def _homes(sheet: dict) -> Optional[int]:
    return (sheet.get("buildings") or {}).get("homes")


def _towers(sheet: dict) -> Optional[int]:
    return (sheet.get("buildings") or {}).get("towers")


def diff(old: Optional[dict], new: dict) -> List[dict]:
    """[{field, label, old, new, big}] for what moved from `old` to `new`; nothing for a first reading or no change. A figure missing
    from either side (not read) is not a change."""
    if not old:
        return []
    out: List[dict] = []
    for key, label in TRACKED:
        a, b = old.get(key), new.get(key)
        if a is None or b is None or a == b:
            continue
        out.append({"field": key, "label": label, "old": a, "new": b, "big": a > 0 and abs(b - a) / a > BIG_SHARE})
    for key, label, get in (("homes", "homes", _homes), ("towers", "towers", _towers)):
        a, b = get(old), get(new)
        if a is not None and b is not None and a != b:
            out.append({"field": key, "label": label, "old": a, "new": b, "big": key == "homes"})
    return out


def say(change: dict) -> str:
    """One change in a plain sentence, for the owner's list."""
    a, b = change["old"], change["new"]
    unit = " m2" if change["field"].endswith("_sqm") else ""
    return f"{change['label']}: {a:g}{unit} to {b:g}{unit}"
