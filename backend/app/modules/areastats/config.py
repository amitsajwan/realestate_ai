"""Settings for the MahaRERA reading desk and the picture reader (docs/plan/maharera-photo-upkeep-2026-12-19.md), read from the environment
in one place per rule 5 of CLAUDE.md. The desk is off until MAHARERA_DESK=on: it only fills a daily list of registrations for a person
to read. PLAN_DETECT is on unless PLAN_DETECT=off: the builder-site reader then tells floor plans by what they show, not only by name."""
import os
from dataclasses import dataclass

TRUE = ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Config:
    desk: bool = False
    reads_per_day: int = 100   # registrations queued for reading each day
    open_gap_s: int = 20       # seconds between one MahaRERA page opening and the next, so MahaRERA never feels the desk
    plan_detect: bool = True   # a picture named like a photo that is drawn like a floor plan goes to the plans


def _int(name: str, default: int) -> int:
    try:
        return max(0, int((os.environ.get(name) or "").strip()))
    except ValueError:
        return default


def load() -> Config:
    return Config(desk=(os.environ.get("MAHARERA_DESK") or "").strip().lower() in TRUE,
                  reads_per_day=_int("MAHARERA_READS_PER_DAY", Config.reads_per_day),
                  open_gap_s=_int("MAHARERA_OPEN_GAP_S", Config.open_gap_s),
                  plan_detect=(os.environ.get("PLAN_DETECT") or "").strip().lower() not in ("0", "false", "no", "off"))
