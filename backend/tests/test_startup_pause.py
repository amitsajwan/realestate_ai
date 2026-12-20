"""The cache-building loops wait out a boot pause before their first cycle (app/platform/startup.py)."""
import asyncio

import pytest

from app.modules.knowledge import index as knowledge_index
from app.modules.projectphotos import sizes
from app.modules.seo import rebuild
from app.platform import startup


def test_the_boot_pause_is_fifteen_minutes():
    assert startup.DELAY_S == 15 * 60


def test_after_boot_sleeps_the_whole_pause(monkeypatch):
    slept = []

    async def fake_sleep(s):
        slept.append(s)
    monkeypatch.setattr(startup.asyncio, "sleep", fake_sleep)
    asyncio.run(startup.after_boot("x"))
    assert slept == [15 * 60]


@pytest.mark.parametrize("module,cycle_name", [(sizes, "cycle"), (rebuild, "run_once"), (knowledge_index, "refresh")])
def test_no_cycle_runs_before_the_pause_is_over(monkeypatch, module, cycle_name):
    ran = []

    async def cycle(*a, **k):
        ran.append(1)
        return {}

    async def pause(name):
        raise asyncio.CancelledError   # the worker stops during the pause

    monkeypatch.setattr(module, cycle_name, cycle)
    monkeypatch.setattr(startup, "after_boot", pause)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(module.loop())
    assert ran == []


def test_the_first_cycle_runs_once_the_pause_is_over(monkeypatch):
    order = []

    async def cycle(*a, **k):
        order.append("cycle")
        raise asyncio.CancelledError   # stop after the first cycle

    async def pause(name):
        order.append("pause")

    monkeypatch.setattr(sizes, "cycle", cycle)
    monkeypatch.setattr(startup, "after_boot", pause)
    monkeypatch.setattr("app.core.database.get_database", lambda: object())
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(sizes.loop())
    assert order == ["pause", "cycle"]
