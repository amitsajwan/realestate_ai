"""The one door the assistant's key comes through (docs/plan/studio-assistant.md section 2A).

A request carrying `X-Assistant-Key` is let in only when the key's hash is in ASSISTANT_KEYS (else 401), the route is on the
allowlist (else 403), the key's scope allows the route's tier (else 403) and it is inside the limits (else 429). Let in, it runs
as the owner: the gate hands the route a two-minute owner token in place of whatever the caller sent, so the routes and login
(core/auth_backend.py, Rule 9) are unchanged and the owner's own calls are untouched. Every call is written to the log.

The gate also strips `X-Assistant-Name` from every request and sets it only after the checks, so a route may trust it to know
which device called (/assistant/ops, /assistant/ask-index).
"""
import json
import logging
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Callable, Deque, Dict, Optional
from urllib.parse import urlsplit, urlunsplit

from fastapi_users.authentication import JWTStrategy
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.database import get_database
from app.modules.newsroom.config import load as newsroom_config

from . import allowlist
from . import log as alog
from .config import Config, digest, load

log = logging.getLogger(__name__)

HEADER = b"x-assistant-key"
NAME_HEADER = b"x-assistant-name"
TEAM_HEADER = b"x-studio-team"   # the assistant is always at the owner's own desk
MAX_PHOTO_TOOL_BODY = 15 * 1024 * 1024
PHOTO_TOOLS = {"photo_upload", "photo_replace"}
# every photo change (allowlist, "project photo tools"): reversible and logged with a change id, so they get their own day,
# photo_acts_per_day, apart from the other acts' acts_per_day. Sharing one 200 stopped a night of photo work at "200 acts
# today already" while other acts filled the rest (owner, 2026-12-18: "increase limit so that images work can continue")
PHOTO_CHANGES = {"photo_upload", "photo_order", "photo_set_main", "photo_label", "photo_remove", "photo_replace", "photo_revert"}
# brochure checks (a tick, drop or undo of one brochure item, each logged with a change id) get a day of their own too,
# brochure_acts_per_day. A first pass over the waiting builder brochures stopped at "200 acts today already" with hundreds
# still waiting (owner, 2026-12-25: "raise the limit")
BROCHURE_CHECKS = {"brochure_check", "brochure_check_undo"}
OWN_DAYS = PHOTO_CHANGES | BROCHURE_CHECKS


def _logged_args(action: str, query: str, body: bytes) -> Optional[str]:
    """Keep photo actions auditable without putting image payloads or signed image URLs in assistant logs."""
    raw = body.decode("utf-8", "replace")
    if action not in PHOTO_TOOLS:
        return (query + " " + raw).strip() or None
    try:
        data = json.loads(raw)
    except ValueError:
        return (query + " [invalid photo payload omitted]").strip() or None
    if isinstance(data, dict):
        if isinstance(data.get("image_base64"), str):
            data["image_base64"] = f"[omitted: {len(data['image_base64'])} base64 characters]"
        for field in ("image_url", "source_url"):
            value = data.get(field)
            if isinstance(value, str):
                u = urlsplit(value)
                data[field] = urlunsplit((u.scheme, u.netloc, u.path, "[query omitted]" if u.query else "", ""))
        raw = json.dumps(data, ensure_ascii=False)
    return (query + " " + raw).strip() or None
PREFIX = "/api/v1"
TOKEN_SECONDS = 120


def _keep(raw: bytes, fields) -> bytes:
    try:
        data = json.loads(raw)
    except ValueError:
        return b'{"detail": "answer withheld"}'
    if not isinstance(data, dict):
        return b'{"detail": "answer withheld"}'
    return json.dumps({k: data[k] for k in fields if k in data}, default=str).encode()


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AssistantGate:
    def __init__(self, app, get_db: Callable = get_database, clock: Callable[[], datetime] = _now,
                 config: Callable[[], Config] = load, strategy: Optional[JWTStrategy] = None):
        self.app = app
        self.get_db = get_db
        self.clock = clock
        self.config = config
        self.strategy = strategy or JWTStrategy(secret=settings.jwt_secret_key, lifetime_seconds=TOKEN_SECONDS,
                                                algorithm=settings.jwt_algorithm)
        self._minute: Dict[str, Deque[float]] = defaultdict(deque)
        self._owner_id: Optional[str] = None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = [(k, v) for k, v in scope.get("headers") or [] if k != NAME_HEADER]
        key = next((v.decode("latin-1") for k, v in headers if k == HEADER), None)
        if not key:
            return await self.app({**scope, "headers": headers}, receive, send)
        await self._gated(scope, headers, key, receive, send)

    async def _owner(self, db, cfg: Config) -> Optional[str]:
        if cfg.owner_id:
            return cfg.owner_id
        named = [i for i in newsroom_config().owner_ids if i]   # the owner Studio already knows (NEWSROOM_OWNER_IDS)
        if named:
            return named[0]
        if self._owner_id is None:
            doc = await db.get_collection("users").find_one({"is_superuser": True, "is_active": True})
            self._owner_id = str(doc["_id"]) if doc else None
        return self._owner_id

    def _over_minute(self, name: str, per_minute: int) -> bool:
        t, q = time.monotonic(), self._minute[name]
        while q and t - q[0] > 60:
            q.popleft()
        if len(q) >= per_minute:
            return True
        q.append(t)
        return False

    async def _gated(self, scope, headers, key: str, receive, send):
        cfg, db, now = self.config(), self.get_db(), self.clock()
        method, path = scope["method"], scope["path"]
        query = (scope.get("query_string") or b"").decode("latin-1")
        rel = path[len(PREFIX):] if path.startswith(PREFIX + "/") else None
        k = cfg.keys.get(digest(key))
        rule = allowlist.find(method, rel, query) if rel is not None else None

        async def refuse(status: int, detail: str, name: str, action: str):
            await alog.record(db, key=name, action=action, tier="act", method=method, path=path, status=status, now=now,
                              answer=detail)
            await JSONResponse({"detail": detail}, status_code=status)(scope, receive, send)

        if k is None:
            return await refuse(401, "Unknown or revoked assistant key", "?", "refused")
        if rule is None:
            return await refuse(403, f"{method} {path} is not on the assistant's allowlist", k.name, "refused")
        if rule.tier == "act" and k.scope != "act":
            return await refuse(403, f"The {k.name} key may only read", k.name, rule.action)
        if self._over_minute(k.name, cfg.calls_per_minute):
            return await refuse(429, f"More than {cfg.calls_per_minute} calls a minute", k.name, rule.action)
        if rule.tier == "act" and rule.action in PHOTO_CHANGES:
            if await alog.acts_today(db, k.name, now, actions=PHOTO_CHANGES) >= cfg.photo_acts_per_day:
                return await refuse(429, f"{cfg.photo_acts_per_day} photo changes today already", k.name, rule.action)
        elif rule.tier == "act" and rule.action in BROCHURE_CHECKS:
            if await alog.acts_today(db, k.name, now, actions=BROCHURE_CHECKS) >= cfg.brochure_acts_per_day:
                return await refuse(429, f"{cfg.brochure_acts_per_day} brochure checks today already", k.name, rule.action)
        elif rule.tier == "act" and await alog.acts_today(db, k.name, now, besides=OWN_DAYS) >= cfg.acts_per_day:
            return await refuse(429, f"{cfg.acts_per_day} acts today already", k.name, rule.action)
        owner = await self._owner(db, cfg)
        if owner is None:
            return await refuse(503, "No owner account for the assistant to act as (ASSISTANT_OWNER_ID)", k.name, rule.action)

        token = await self.strategy.write_token(SimpleNamespace(id=owner))
        inner = [(n, v) for n, v in headers if n not in (b"authorization", b"cookie", HEADER, TEAM_HEADER)]
        inner += [(b"authorization", f"Bearer {token}".encode()), (NAME_HEADER, k.name.encode())]

        body = b""
        if rule.tier == "act":   # read the request once to log its arguments, then hand the same bytes on
            more = True
            while more:
                msg = await receive()
                body += msg.get("body", b"")
                if rule.action in PHOTO_TOOLS and len(body) > MAX_PHOTO_TOOL_BODY:
                    return await refuse(413, "Photo upload request is too large", k.name, rule.action)
                more = msg.get("more_body", False)
            sent = False

            async def replay():
                nonlocal sent
                if sent:
                    return await receive()
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            inner_receive = replay
        else:
            inner_receive = receive

        seen = {"status": 500, "answer": b"", "start": None, "held": b""}

        async def watch(msg):
            if msg["type"] == "http.response.start":
                seen["status"] = msg["status"]
                if rule.keep:   # the answer is held whole and cut down before it goes out
                    seen["start"] = msg
                    return
            elif msg["type"] == "http.response.body":
                if rule.keep:
                    seen["held"] += msg.get("body", b"")
                    if msg.get("more_body"):
                        return
                    body_out = _keep(seen["held"], rule.keep) if seen["status"] < 400 else seen["held"]
                    start = seen["start"]
                    hdrs = [(n, v) for n, v in start.get("headers", []) if n.lower() != b"content-length"]
                    await send({**start, "headers": hdrs + [(b"content-length", str(len(body_out)).encode())]})
                    await send({"type": "http.response.body", "body": body_out, "more_body": False})
                    return
                if rule.tier == "act" and len(seen["answer"]) < alog.TRIM:
                    seen["answer"] += msg.get("body", b"")[: alog.TRIM]
            await send(msg)

        try:
            await self.app({**scope, "headers": inner}, inner_receive, watch)
        finally:
            try:
                await alog.record(db, key=k.name, action=rule.action, tier=rule.tier, method=method, path=path,
                                  status=seen["status"], now=now,
                                  args=_logged_args(rule.action, query, body),
                                  answer=seen["answer"].decode("utf-8", "replace") or None)
            except Exception:
                log.exception("assistant: could not log %s %s", method, path)
