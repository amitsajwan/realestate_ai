"""MahaRERA's open extensions and complaints answers (app/modules/agentprojects/maharera.py), on Godrej Ivara's real answers with
the complainants' names replaced (tests/modules/areastats/fixtures)."""
import copy
import json
from pathlib import Path

from app.modules.agentprojects import maharera

FIX = Path(__file__).parents[1] / "areastats" / "fixtures"
EXTENSIONS = json.loads((FIX / "maharera_extensions_ivara.json").read_text(encoding="utf-8"))
COMPLAINTS = json.loads((FIX / "maharera_complaints_ivara.json").read_text(encoding="utf-8"))
REGNO, MID = "PR1260002502426", 61337


def test_ivaras_one_extension_is_mahareras_own_2026_order():
    assert maharera.parse_extensions(EXTENSIONS, REGNO, MID) == [
        {"from": "2032-08-16", "to": "2032-12-16", "on": None, "kind": "blanket", "reason": None}]


def test_extensions_for_another_project_are_refused():
    assert maharera.parse_extensions(EXTENSIONS, "P52100055341", MID) is None
    assert maharera.parse_extensions(EXTENSIONS, REGNO, 1) is None


def test_a_project_never_extended_has_no_extensions_and_a_broken_answer_none():
    assert maharera.parse_extensions({"status": "1", "responseObject": None}, REGNO, MID) == []
    assert maharera.parse_extensions({"status": "0"}, REGNO, MID) is None
    assert maharera.parse_extensions(None, REGNO, MID) is None


def test_a_builders_extension_keeps_its_short_reason():
    body = copy.deepcopy(EXTENSIONS)
    body["responseObject"][0].update(extensionCertificateDmsRefNo="ext-1", projectExtensionApplicationNo="PR1260002502426/E1",
                                     projectDelayReason="Delay in environment clearance " * 10)
    got = maharera.parse_extensions(body, REGNO, MID)[0]
    assert got["kind"] == "builder" and len(got["reason"]) == maharera.REASON_MAX


def test_complaints_keep_number_date_status_and_type_and_never_a_name():
    got = maharera.parse_complaints(COMPLAINTS, MID)
    assert [c["no"] for c in got] == ["CC12606547", "CC12604093", "CC12603684"]   # newest first
    assert got[0] == {"no": "CC12606547", "on": "2026-10-07", "status": "Roznama Approved", "kind": "Regular"}
    text = repr(got)
    assert "Buyer" not in text and "Manjari" not in text and all(set(c) == {"no", "on", "status", "kind"} for c in got)


def test_a_broken_complaints_answer_is_none():
    assert maharera.parse_complaints({"status": "0"}, MID) is None
    assert maharera.parse_complaints({"status": "1", "responseObject": "x"}, MID) is None
