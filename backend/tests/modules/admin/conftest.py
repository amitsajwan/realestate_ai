"""The admin tests read every module's Health rows, as the running app does (app/wiring.py passes them)."""
import pytest

from app import wiring
from app.modules.admin import health, watch


@pytest.fixture(autouse=True)
def health_sources():
    watch.configure(wiring.health_sources())


@pytest.fixture(autouse=True)
def no_site_to_ask(monkeypatch):
    """No network in tests: the site and robots.txt answer from here (the rows themselves are tested on their own)."""
    async def site(db, now):
        return health.site_row([{"path": "/", "status": 200, "seconds": 0.4}])

    async def robots(db, now):
        return health.row("robots", "robots.txt", health.OK, "Loads")
    monkeypatch.setattr(watch, "_site_row", site)
    monkeypatch.setattr(watch, "_robots_row", robots)
