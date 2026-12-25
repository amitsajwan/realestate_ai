"""Settings of the owner's assistant (docs/plan/studio-assistant.md), read at call time so a key removed from .env and a
restarted backend take effect at once.

ASSISTANT_KEYS holds one entry per device, comma separated: `<name>:<scope>:<sha256 hex of the key>`, for example
`pc:act:9f86d0...,mobile:read:2c26b4...`. Only the hash is on the server; the key itself is in the device's MCP config. Removing
an entry revokes that device's key. Scope `read` may call read routes only; `act` may also call the allowlisted acts.
ASSISTANT_OWNER_ID names the account the assistant's calls run as (an owner); without it the first superuser is used.
"""
import hashlib
import os
import re
from dataclasses import dataclass
from typing import Dict, Optional

SCOPES = ("read", "act")
_HEX = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Key:
    name: str    # the device: pc, mobile
    scope: str   # read | act


@dataclass(frozen=True)
class Config:
    keys: Dict[str, Key]          # sha256 hex -> Key
    owner_id: Optional[str]
    calls_per_minute: int
    acts_per_day: int
    photo_acts_per_day: int = 400   # photo changes have their own day (gate.PHOTO_CHANGES), apart from every other act
    brochure_acts_per_day: int = 1000   # and so do brochure checks (gate.BROCHURE_CHECKS)


def parse_keys(raw: str) -> Dict[str, Key]:
    out: Dict[str, Key] = {}
    for part in (raw or "").split(","):
        bits = [b.strip() for b in part.strip().split(":")]
        if len(bits) != 3:
            continue
        name, scope, digest = bits[0], bits[1].lower(), bits[2].lower()
        if name and scope in SCOPES and _HEX.match(digest):
            out[digest] = Key(name=name, scope=scope)
    return out


def digest(key: str) -> str:
    return hashlib.sha256(key.strip().encode()).hexdigest()


def load() -> Config:
    return Config(keys=parse_keys(os.environ.get("ASSISTANT_KEYS") or ""),
                  owner_id=(os.environ.get("ASSISTANT_OWNER_ID") or "").strip() or None,
                  calls_per_minute=int(os.environ.get("ASSISTANT_CALLS_PER_MINUTE") or 60),
                  acts_per_day=int(os.environ.get("ASSISTANT_ACTS_PER_DAY") or 200),
                  photo_acts_per_day=int(os.environ.get("ASSISTANT_PHOTO_ACTS_PER_DAY") or 400),
                  brochure_acts_per_day=int(os.environ.get("ASSISTANT_BROCHURE_ACTS_PER_DAY") or 1000))
