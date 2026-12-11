"""The owner's Names list: pages that carry a MahaRERA placeholder name while buyers' sites sell the project under another."""
import asyncio
from datetime import datetime, timezone

import pytest

from app.modules.areastats import names
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


def run(coro):
    return asyncio.run(coro)


def proj(regno, name, found, state="confirmed", **kw):
    ident = {"state": state, "name": found, "brand": "Lodha", "builder_page": "https://lodha.example/x", "sites": 9, "name_sites": 8,
             "rival": None, "evidence": [{"site": f"s{i}.com", "url": f"https://s{i}.com/p", "title": "t"} for i in range(7)]}
    return {"_id": regno, "regno": regno, "name": name, "page_slug": regno.lower(), "locality": "hinjawadi", "identity": ident, **kw}


def seed(*docs):
    db = FakeDb()
    for d in docs:
        run(db.get_collection("projects").insert_one(d))
    return db


def listed(db):
    return [r["regno"] for r in run(names.rename_list(db))]


def test_a_page_whose_buyers_name_differs_is_listed_with_its_evidence_capped_at_five():
    db = seed(proj("P1", "Hinjewadi Phase 3 - Tower 15", "Lodha Sylvan"))
    row = run(names.rename_list(db))[0]
    assert row["proposed"] == "Lodha Sylvan" and row["name_sites"] == 8 and row["sites"] == 9 and len(row["evidence"]) == 5


def test_only_register_primaries_in_a_settled_state_with_a_different_name_and_no_override_are_listed():
    db = seed(
        proj("OK", "Hinjewadi Project", "Lodha Panache"),
        proj("SAME", "Lodha Sylvan", "Lodha Sylvan"),
        proj("WEAK", "Hinjewadi Premium", "Lodha Magnus", state="weak"),
        proj("MEMBER", "Hinjewadi Tower 2", "Lodha Sylvan", cluster_primary="OK"),
        proj("OWNED", "Pune Wakad Project", "Lodha Altero", marketed_name_override="Lodha Altero Wakad"),
        proj("OUT", "Somewhere Project", "Lodha Zed", locality="nowhere"),
        proj("CONF", "Wakad Project", "Lodha Bella", state="conflict"),
    )
    assert sorted(listed(db)) == ["CONF", "OK"]


def test_hot_pages_come_first_then_the_most_seen_in_google():
    db = seed(proj("A", "Hinjewadi Project", "Lodha Panache", gsc_impressions=500),
              proj("B", "Hinjewadi Premium", "Lodha Magnus", gsc_impressions=5),
              proj("C", "Pune Wakad Project", "Lodha Altero", hot_score=70, gsc_impressions=1))
    assert listed(db) == ["C", "A", "B"]


def test_accepting_sets_the_override_and_keeps_the_answer_and_the_row_leaves_the_list():
    db = seed(proj("P1", "Hinjewadi Phase 3 - Tower 15", "Lodha Sylvan"))
    run(names.accept_name(db, "P1", "  Lodha   Sylvan ", "owner1", NOW))
    doc = run(db.get_collection("projects").find_one({"_id": "P1"}))
    assert doc["marketed_name_override"] == "Lodha Sylvan" and doc["name_override_by"] == "owner1" and doc["name_override_at"] == NOW
    ans = run(db.get_collection("identity_answers").find_one({"_id": "P1"}))
    assert ans["right_name"] == "Lodha Sylvan" and ans["brand"] == "Lodha" and ans["checked_from"] == "studio" and ans["by"] == "owner1"
    assert listed(db) == []
    assert [a["name"] for a in run(names.accepted(db))] == ["Lodha Sylvan"]


def test_skipping_takes_the_row_off_the_list_and_leaves_the_name():
    db = seed(proj("P1", "Hinjewadi Project", "Lodha Panache"))
    run(names.skip_name(db, "P1", "owner1", NOW))
    assert listed(db) == []
    assert not run(db.get_collection("projects").find_one({"_id": "P1"})).get("marketed_name_override")


def test_undo_removes_the_override_marks_the_answer_undone_and_brings_the_row_back():
    db = seed(proj("P1", "Hinjewadi Project", "Lodha Panache"))
    run(names.accept_name(db, "P1", "Lodha Panache", "owner1", NOW))
    run(names.undo_name(db, "P1", "owner1", NOW))
    assert "marketed_name_override" not in run(db.get_collection("projects").find_one({"_id": "P1"}))
    assert run(db.get_collection("identity_answers").find_one({"_id": "P1"}))["undone"] is True
    assert listed(db) == ["P1"]


@pytest.mark.parametrize("bad", ["", "   ", "x" * 81])
def test_an_empty_or_too_long_name_is_refused(bad):
    db = seed(proj("P1", "Hinjewadi Project", "Lodha Panache"))
    with pytest.raises(ValueError):
        run(names.accept_name(db, "P1", bad, "owner1", NOW))
    assert listed(db) == ["P1"]


def test_an_unknown_registration_is_refused():
    with pytest.raises(KeyError):
        run(names.accept_name(FakeDb(), "NOPE", "Lodha Sylvan", "owner1", NOW))


def test_accepting_and_undoing_mark_the_page_changed_so_it_is_remade_within_minutes():
    db = seed(proj("PR1260002502408", "Hinjewadi Phase 3 - Tower 15", "Lodha Sylvan"))
    run(names.accept_name(db, "PR1260002502408", "Lodha Sylvan", "owner", NOW))
    doc = run(db.get_collection("projects").find_one({"_id": "PR1260002502408"}))
    assert doc["shown_changed_at"] == NOW
    later = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    run(names.undo_name(db, "PR1260002502408", "owner", later))
    doc = run(db.get_collection("projects").find_one({"_id": "PR1260002502408"}))
    assert doc["shown_changed_at"] == later and "marketed_name_override" not in doc


@pytest.mark.parametrize("given,kept", [
    ("Shedge Skylines in Mahalunge, Pune", "Shedge Skylines"),
    ("Unique Prestigia Lohegaon", "Unique Prestigia"),
    ("Raghukul Vrundavan Nanded", "Raghukul Vrundavan"),
    ("Sky Wagholi", "Sky Wagholi"),                    # two words must stay
    ("Godrej Park Springs", "Godrej Park Springs"),    # not a place name
    ("Vyana at The Reserve", "Vyana at The Reserve"),  # "The Reserve" is no Pune place
])
def test_an_accepted_name_loses_a_place_at_its_end_because_the_title_adds_the_right_one(given, kept):
    db = seed(proj("PM1260002601779", "SKYLINES", "Shedge Skylines"))
    assert run(names.accept_name(db, "PM1260002601779", given, "owner", NOW))["name"] == kept
