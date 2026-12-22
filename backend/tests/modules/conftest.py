"""Shared by the module tests."""
import pytest

from app.modules.onboarding import seats

from tests.modules.fakes import FakeDb


@pytest.fixture(autouse=True)
def _nobody_is_in_a_team(monkeypatch):
    """Every signed-in route asks which chair the person sits in (onboarding/seats.py). With no database open in the tests, nobody is in
    an agent's team, so each sits at their own desk; a test about teams puts its own database here."""
    db = FakeDb()
    monkeypatch.setattr(seats, "get_database", lambda: db)
