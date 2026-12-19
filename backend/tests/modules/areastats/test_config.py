"""The MahaRERA desk's settings (areastats/config.py): off by default, numbers from the environment."""
from app.modules.areastats import config


def test_the_desk_is_off_unless_asked_for(monkeypatch):
    monkeypatch.delenv("MAHARERA_DESK", raising=False)
    assert config.load().desk is False
    monkeypatch.setenv("MAHARERA_DESK", "on")
    assert config.load().desk is True


def test_the_daily_budget_and_gap_have_defaults_and_can_be_set(monkeypatch):
    monkeypatch.delenv("MAHARERA_READS_PER_DAY", raising=False)
    monkeypatch.delenv("MAHARERA_OPEN_GAP_S", raising=False)
    c = config.load()
    assert (c.reads_per_day, c.open_gap_s) == (100, 20)
    monkeypatch.setenv("MAHARERA_READS_PER_DAY", "50")
    monkeypatch.setenv("MAHARERA_OPEN_GAP_S", "30")
    c = config.load()
    assert (c.reads_per_day, c.open_gap_s) == (50, 30)


def test_a_bad_number_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("MAHARERA_READS_PER_DAY", "lots")
    assert config.load().reads_per_day == 100


def test_plan_detection_is_on_unless_turned_off(monkeypatch):
    monkeypatch.delenv("PLAN_DETECT", raising=False)
    assert config.load().plan_detect is True
    monkeypatch.setenv("PLAN_DETECT", "off")
    assert config.load().plan_detect is False
