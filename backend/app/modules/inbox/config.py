"""Settings of the lead response clock (inbox/clock.py, inbox/desk.py), read at call time from the server's .env.

  LEAD_CLOCK            off | shadow | on. shadow (the default) works out every reminder, owner alert and reassignment and writes
                        it on the lead's clock as "would have", without telling anyone or moving a lead, so the minutes can be
                        tuned on real leads before anything rings (spec, 6 Dec 2026: three days in shadow first).
  LEAD_CLOCK_MOVE_OWNER_LEADS   true: a lead the owner still holds is passed to the next agent covering its area when its time
                        runs out. Off by default: the owner decided on 31 Oct 2026 that leads are not passed by themselves.
  LEAD_CLOCK_ROUND_ROBIN  true: a lead taken back from an agent goes on to the next available agent covering its area. Off by
                        default: with one agent (House Deal) it comes back to the owner, and agents must agree to the rule first.
  LEAD_CLOCK_WHATSAPP   false turns off the WhatsApp alerts from our number (hot and warm leads to their agent, every escalation
                        to the owner). On by default: with the phone push and Studio's own sound it is one of the three alerts.
                        Outside a person's 24 hours each one is a utility template, a few paise from the Meta prepaid balance
                        (Admin > Health warns before that runs out). No paid calling service is used (spec, 6 Dec 2026).
"""
import os
from dataclasses import dataclass

MODES = ("off", "shadow", "on")


def _on(name: str) -> bool:
    return (os.environ.get(name) or "").strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class ClockConfig:
    mode: str = "shadow"
    move_owner_leads: bool = False
    round_robin: bool = False
    whatsapp: bool = True

    @property
    def live(self) -> bool:
        """Alerts go out and leads move."""
        return self.mode == "on"

    @property
    def running(self) -> bool:
        """The clock is worked out at all (shadow or on)."""
        return self.mode in ("shadow", "on")


def load() -> ClockConfig:
    mode = (os.environ.get("LEAD_CLOCK") or "shadow").strip().lower()
    return ClockConfig(
        mode=mode if mode in MODES else "shadow",
        move_owner_leads=_on("LEAD_CLOCK_MOVE_OWNER_LEADS"),
        round_robin=_on("LEAD_CLOCK_ROUND_ROBIN"),
        whatsapp=(os.environ.get("LEAD_CLOCK_WHATSAPP") or "true").strip().lower() not in ("0", "false", "no", "off"),
    )
