"""The admin tests read every module's Health rows, as the running app does (app/wiring.py passes them)."""
import pytest

from app import wiring
from app.modules.admin import watch


@pytest.fixture(autouse=True)
def health_sources():
    watch.configure(wiring.health_sources())
