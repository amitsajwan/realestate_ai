"""The site and the backend mean the same thing by each page word (docs/plan/page-facts.md, "Definitions"): every value in
shared/site/definitions.ts equals app.core.definitions."""
import re
from pathlib import Path

from app.core import definitions

TS = Path(__file__).resolve().parents[2] / "shared" / "site" / "definitions.ts"
LINE = re.compile(r"^export const ([A-Z_]+) = (.+)$", re.M)


def _ts_values() -> dict:
    out = {}
    for name, raw in LINE.findall(TS.read_text(encoding="utf-8")):
        raw = raw.strip()
        out[name] = raw[1:-1] if raw[:1] in "'\"" else {"true": True, "false": False}[raw] if raw in ("true", "false") else int(raw)
    return out


def _py_values() -> dict:
    return {k: v for k, v in vars(definitions).items() if k.isupper()}


def test_every_definition_is_in_both_copies():
    assert set(_ts_values()) == set(_py_values())


def test_the_site_and_the_backend_hold_the_same_values():
    ts, py = _ts_values(), _py_values()
    assert {k: ts[k] for k in py} == py


def test_a_switch_is_read_as_true_or_false_not_a_number():
    ts = _ts_values()
    assert ts["COMPLAINTS_SHOWN"] is definitions.COMPLAINTS_SHOWN is False
