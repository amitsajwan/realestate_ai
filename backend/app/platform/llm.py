"""The AI gateway: injectable LLM + speech-to-text clients with model and provider failover. Tests inject fakes; no network
is touched by default paths.

Moved from ai_listing/llm.py (MODERNIZATION step 2); the listing extraction and translation prompts stay in ai_listing.
"""
import asyncio
import base64
import contextvars
import itertools
import json
import logging
import os
import time
import uuid
from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional, Protocol

import httpx

log = logging.getLogger(__name__)

# Any OpenAI-compatible provider works: set AI_LLM_BASE_URL + AI_LLM_API_KEY + AI_LISTING_LLM_MODEL.
# Defaults target Groq (its llama-3.1-8b-instant was retired 2026-08-16; free tier serves gpt-oss-120b).
# Examples: Google Gemini  https://generativelanguage.googleapis.com/v1beta/openai  (model gemini-2.5-flash)
#           OpenRouter     https://openrouter.ai/api/v1  (a ":free" model id, e.g. a Qwen or DeepSeek variant)
LLM_BASE_URL = os.environ.get("AI_LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
STT_BASE_URL = os.environ.get("AI_STT_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
GROQ_CHAT_URL = f"{LLM_BASE_URL}/chat/completions"
GROQ_STT_URL = f"{STT_BASE_URL}/audio/transcriptions"
LLM_MODEL = os.environ.get("AI_LISTING_LLM_MODEL", "openai/gpt-oss-120b")
STT_MODEL = os.environ.get("AI_LISTING_STT_MODEL", "whisper-large-v3")
LLM_TIMEOUT = 20.0  # total budget for one text-AI call, all failover attempts included
STT_TIMEOUT = 30.0
STT_BUDGET = 45.0   # total budget for one transcription, all failover attempts included


def extra_keys(var: str) -> list[str]:
    """More keys for one provider (GROQ_API_KEYS, OPENROUTER_API_KEYS: comma-separated), each its own rate limit."""
    return [k.strip() for k in (os.environ.get(var) or "").split(",") if k.strip()]


def groq_api_key() -> Optional[str]:
    key = os.environ.get("AI_LLM_API_KEY") or os.environ.get("GROQ_API_KEY")
    if not key:
        try:
            from app.core.config import settings
            key = getattr(settings, "GROQ_API_KEY", None) or getattr(settings, "groq_api_key", None)
        except Exception:  # settings unavailable -> deterministic only
            key = None
    return key or None


# Who wants to know what each answer cost: a caller sets it around its calls (areastats.budget meters the enrichment's Gemini
# spend). It gets {"url", "model", "prompt_tokens", "output_tokens"} for every answer that came back; output counts thinking
# too where the provider reports it (Gemini bills its thinking as output). A context variable, so concurrent callers each see
# only their own answers.
UsageHook = Callable[[dict], None]
USAGE: contextvars.ContextVar[Optional[UsageHook]] = contextvars.ContextVar("llm_usage", default=None)

# The AI call log (ARCHITECTURE §8, platform/llm_calls.py): one event per HTTP attempt of a chat call, handed to the installed
# observer. A caller may name its task (TASK.set("seo_doctor")) so the log can be read by task. The event never holds the prompt
# or the answer. Observing changes nothing a call returns and a broken observer is logged, never raised.
TASK: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("llm_task", default=None)
_CHAIN: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("llm_chain", default=None)
OUTCOMES = ("ok", "timeout", "quota", "http_error", "bad_output", "no_answer")
Observer = Callable[[dict], None]
_observer: Optional[Observer] = None


def observe(fn: Optional[Observer]) -> Optional[Observer]:
    """Install the call-event observer (None removes it); returns the one it replaces, so a test can put it back."""
    global _observer
    previous, _observer = _observer, fn
    return previous


def _status_outcome(status: int) -> str:
    return "quota" if status == 429 else "http_error"


class _Attempts:
    """The attempts of one provider call: `wrap` times each send and labels how it ended; `settle` labels the last one once the
    answer is read (bad_output, no_answer); `emit` hands one event per attempt to the observer."""

    def __init__(self, kind: str, host: str):
        self.kind, self.host = kind, host
        self.call = uuid.uuid4().hex[:12]
        self.rows: list[dict] = []
        self.tokens: dict = {}

    def wrap(self, send):
        async def timed(model: str, timeout: float) -> httpx.Response:
            row: dict = {"model": model, "status": None, "error": None}
            self.rows.append(row)
            start = time.monotonic()
            try:
                r = await send(model, timeout)
            except httpx.TimeoutException as e:
                row.update(outcome="timeout", error=type(e).__name__)
                raise
            except asyncio.CancelledError:
                row.update(outcome="timeout", error="CancelledError")
                raise
            except Exception as e:
                row.update(outcome="http_error", error=type(e).__name__)
                raise
            finally:
                row["ms"] = int((time.monotonic() - start) * 1000)
            row["status"] = r.status_code
            row["outcome"] = "ok" if r.is_success else _status_outcome(r.status_code)
            return r
        return timed

    def settle(self, outcome: str, error: Optional[str] = None) -> None:
        if self.rows and self.rows[-1].get("outcome") == "ok":
            self.rows[-1].update(outcome=outcome, error=error)

    def read_tokens(self, r: httpx.Response) -> None:
        try:
            u = r.json().get("usage") or {}
            prompt = int(u.get("prompt_tokens") or 0)
            out = max(int(u.get("total_tokens") or 0) - prompt, int(u.get("completion_tokens") or 0))
            self.tokens = {"prompt_tokens": prompt, "output_tokens": out}
        except Exception:
            self.tokens = {}

    def emit(self) -> None:
        fn = _observer
        if fn is None:
            return
        for i, row in enumerate(self.rows, 1):
            last = i == len(self.rows)
            event = {"task": TASK.get(), "kind": self.kind, "host": self.host, "model": row["model"], "ms": row.get("ms"),
                     "outcome": row.get("outcome") or "no_answer", "status": row.get("status"), "error": row.get("error"),
                     "prompt_tokens": self.tokens.get("prompt_tokens") if last else None,
                     "output_tokens": self.tokens.get("output_tokens") if last else None,
                     "call": self.call, "chain": _CHAIN.get(), "attempt": i}
            try:
                fn(event)
            except Exception:   # the log must never cost the call
                log.exception("LLM call observer failed")


@contextmanager
def observed(kind: str, host: str, model: str) -> Iterator[dict]:
    """One provider call made outside the gateway (platform/gemini.py, the reel voice and pictures), told to the same observer: a
    provider that refuses only those would otherwise read as fine. The caller sets `status` on the yielded row, and `outcome` when
    a good status brought nothing usable; an exception is labelled as the gateway labels it, and goes on its way."""
    calls = _Attempts(kind, host)
    row: dict = {"model": model, "status": None, "error": None, "outcome": "ok"}
    calls.rows.append(row)
    start = time.monotonic()
    try:
        yield row
    except Exception as e:
        if row["outcome"] == "ok":
            row.update(outcome="timeout" if isinstance(e, httpx.TimeoutException) else "http_error", error=type(e).__name__)
        raise
    finally:
        if row["outcome"] == "ok" and (row["status"] or 0) >= 400:
            row["outcome"] = _status_outcome(row["status"])
        row["ms"] = int((time.monotonic() - start) * 1000)
        calls.emit()


def _report_usage(url: str, model: str, r: httpx.Response) -> None:
    hook = USAGE.get()
    if hook is None:
        return
    try:
        u = r.json().get("usage") or {}
        prompt = int(u.get("prompt_tokens") or 0)
        total = int(u.get("total_tokens") or 0)
        out = max(total - prompt, int(u.get("completion_tokens") or 0))
        hook({"url": url, "model": model, "prompt_tokens": prompt, "output_tokens": out})
    except Exception:   # a meter must never cost the answer
        log.exception("LLM usage hook failed")


class LLM(Protocol):
    async def json(self, system: str, user: str, temperature: float = 0) -> Optional[dict[str, Any]]:
        """JSON-mode completion: one JSON object, or None on any failure."""

    async def text(self, system: str, user: str, timeout: Optional[float] = None) -> Optional[str]:
        """Plain-text completion, or None on any failure."""


class TranscriptionError(Exception):
    pass


class Transcriber(Protocol):
    async def transcribe(self, data: bytes, filename: str, content_type: str, language: Optional[str] = None) -> str: ...


FAILOVER_STATUS = (402, 404, 429, 500, 503)  # out of credit, model retired, daily quota used up, provider error, busy: try the next model
JSON_MAX_TOKENS = 3000   # room for a whole campaign pitch; a short answer stops early anyway
GEMINI_MAX_TOKENS = 12000   # Gemini counts its thinking in it too


def _json_text(content: str) -> str:
    """A JSON answer without a ```json fence a model may wrap it in."""
    t = (content or "").strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t[3:]
        t = t.rsplit("```", 1)[0]
    return t.strip()


def model_order(spec: str) -> list[str]:
    """'a,b,c' -> tried in that order (free tiers give every model its own daily quota); a single model gets one retry."""
    models = [m.strip() for m in (spec or "").split(",") if m.strip()]
    return models * 2 if len(models) == 1 else models


RETIRED_COOLDOWN = 24 * 3600.0   # a 404 model (retired free model) is skipped for a day
NO_ACCESS_COOLDOWN = 3600.0      # 401/402/403 (bad key, no credit): skipped for an hour, then tried again
BUSY_COOLDOWN = 60.0              # a 429 model is rested this long, or as long as the provider's Retry-After says
SLOW_COOLDOWN = 5 * 60.0          # a model that timed out: rested, so the next call does not wait on it again
MAX_COOLDOWN = 15 * 60.0
CHAIN_BUDGET = 45.0               # one call across every provider: past it no further provider is tried (the caller falls back)


class ModelHealth:
    """Which (provider url, model) pairs to skip for now, shared by every client in the process: a retired or rate-limited
    model is not asked again on each call (it was costing a 404 or 429 round trip before every useful answer)."""

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.until: dict[tuple[str, str], float] = {}

    def usable(self, url: str, order: list[str]) -> list[str]:
        """`order` without models that are resting; all of them when every model rests (better a try than nothing)."""
        now = self.clock()
        ok = [m for m in order if self.until.get((url, m), 0) <= now]
        return ok or list(order)

    def resting(self, url: str, models: list[str]) -> bool:
        now = self.clock()
        return bool(models) and all(self.until.get((url, m), 0) > now for m in models)

    def note(self, url: str, model: str, r: httpx.Response) -> None:
        if r.status_code == 404:
            self.until[(url, model)] = self.clock() + RETIRED_COOLDOWN
        elif r.status_code in (401, 402, 403):
            self.until[(url, model)] = self.clock() + NO_ACCESS_COOLDOWN
        elif r.status_code == 429:
            try:
                wait = float(r.headers.get("retry-after") or BUSY_COOLDOWN)
            except ValueError:
                wait = BUSY_COOLDOWN
            self.until[(url, model)] = self.clock() + min(max(wait, 5.0), MAX_COOLDOWN)

    def slow(self, url: str, model: str) -> None:
        self.until[(url, model)] = self.clock() + SLOW_COOLDOWN


HEALTH = ModelHealth()
_TURN = itertools.count()


async def post_with_failover(order: list[str], send, per_attempt: float, budget: float, health: Optional[ModelHealth] = None,
                             url: str = "") -> httpx.Response:
    """send(model, timeout) -> Response. Moves to the next model on FAILOVER_STATUS or a timeout/connection error
    (a busy provider can take 20 s just to say 503) and stops when the overall budget is spent. With `health`, resting
    models are skipped and every 404/429 is remembered for the next call."""
    start = time.monotonic()
    r: Optional[httpx.Response] = None
    last_exc: Optional[Exception] = None
    if health is not None:
        order = health.usable(url, order)
    for i, model in enumerate(order):
        remaining = budget - (time.monotonic() - start)
        if i > 0 and remaining < 1.0:
            break
        try:
            r = await send(model, min(per_attempt, max(remaining, 1.0)))
            last_exc = None
        except httpx.TransportError as e:
            r, last_exc = None, e
            if health is not None and isinstance(e, httpx.TimeoutException):
                health.slow(url, model)
            continue
        if health is not None:
            health.note(url, model, r)
        if r.status_code in FAILOVER_STATUS and i < len(order) - 1:
            await asyncio.sleep(1.0 if order[i + 1] == model else 0)
            continue
        return r
    if r is not None:
        return r
    raise last_exc if last_exc else httpx.ConnectError("no model configured")


class GroqLLM:
    """OpenAI-compatible chat client (Groq, Gemini's OpenAI endpoint, OpenRouter...). `model` may be a comma-separated failover list."""

    def __init__(self, api_key: str, model: str = LLM_MODEL, timeout: float = LLM_TIMEOUT,
                 client: Optional[httpx.AsyncClient] = None, url: Optional[str] = None, health: Optional["ModelHealth"] = None):
        self.api_key, self.model, self.timeout, self._client = api_key, model, timeout, client
        self.url = url or GROQ_CHAT_URL
        self.health = health if health is not None else HEALTH
        self.host = httpx.URL(self.url).host
        self.health_key = f"{self.url}#{(api_key or '')[-6:]}"   # one rate limit per key: a busy key rests, the others go on

    def resting(self) -> bool:
        """Every model of this provider is resting (retired or rate-limited): a round-robin tries it last."""
        return self.health.resting(self.health_key, list(dict.fromkeys(model_order(self.model))))

    async def _chat(self, system: str, user: str, temperature: float = 0) -> Optional[dict[str, Any]]:
        order = model_order(self.model)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        sent = {"model": order[0] if order else ""}

        async def send(model: str, timeout: float) -> httpx.Response:
            sent["model"] = model
            # max_tokens: some providers default to ~256 (Cloudflare), which cut a campaign brief or pitch short
            body = {"model": model, "temperature": temperature, "response_format": {"type": "json_object"}, "max_tokens": JSON_MAX_TOKENS,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            if self.url == GEMINI_OPENAI_URL:   # Gemini's thinking counts in max_tokens: a Hindi script ran out at 3000 and came
                body.update(max_tokens=GEMINI_MAX_TOKENS, reasoning_effort="low")   # back cut off (JSONDecodeError, 2026-10-16)
            if self._client:
                return await self._client.post(self.url, json=body, headers=headers, timeout=timeout)
            async with httpx.AsyncClient(timeout=timeout) as c:
                return await c.post(self.url, json=body, headers=headers)

        calls = _Attempts("json", self.host)
        try:
            r = await post_with_failover(order, calls.wrap(send), per_attempt=self.timeout / 2 if len(set(order)) > 1 else self.timeout,
                                         budget=self.timeout, health=self.health, url=self.health_key)
            r.raise_for_status()
            _report_usage(self.url, sent["model"], r)
            calls.read_tokens(r)
            try:
                data = json.loads(_json_text(r.json()["choices"][0]["message"]["content"]))
            except Exception as e:
                calls.settle("bad_output", type(e).__name__)
                raise
            if not isinstance(data, dict):
                calls.settle("bad_output", type(data).__name__)
            return data if isinstance(data, dict) else None
        except Exception as e:  # timeout, HTTP, bad JSON: caller falls back silently
            status = getattr(getattr(e, "response", None), "status_code", None)
            log.info("LLM json call failed at %s: %s%s", self.host, type(e).__name__, f" (HTTP {status})" if status else "")
            return None
        finally:
            calls.emit()

    async def text(self, system: str, user: str, timeout: Optional[float] = None) -> Optional[str]:
        """Plain-text completion (used to polish post copy). None on any failure: the caller keeps its own text."""
        budget = timeout or max(self.timeout, 30.0)
        order = model_order(self.model)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        sent = {"model": order[0] if order else ""}

        async def send(model: str, t: float) -> httpx.Response:
            sent["model"] = model
            body = {"model": model, "temperature": 0.4,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            if self._client:
                return await self._client.post(self.url, json=body, headers=headers, timeout=t)
            async with httpx.AsyncClient(timeout=t) as c:
                return await c.post(self.url, json=body, headers=headers)

        calls = _Attempts("text", self.host)
        try:
            r = await post_with_failover(order, calls.wrap(send), per_attempt=budget / 2 if len(set(order)) > 1 else budget, budget=budget,
                                         health=self.health, url=self.health_key)
            r.raise_for_status()
            _report_usage(self.url, sent["model"], r)
            calls.read_tokens(r)
            try:
                out = (r.json()["choices"][0]["message"]["content"] or "").strip() or None
            except Exception as e:
                calls.settle("bad_output", type(e).__name__)
                raise
            if out is None:
                calls.settle("no_answer")
            return out
        except Exception as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            log.info("LLM text call failed at %s: %s%s", self.host, type(e).__name__, f" (HTTP {status})" if status else "")
            return None
        finally:
            calls.emit()

    async def json(self, system: str, user: str, temperature: float = 0) -> Optional[dict[str, Any]]:
        """Public JSON-mode call (used by the comment assistant). None on any failure. `temperature` above 0 for creative work
        (the creative room's pitches converged on one name at 0)."""
        return await self._chat(system, user, temperature)

    async def step(self, messages: list[dict], tools: Optional[list[dict]] = None, json_mode: bool = False,
                   effort: Optional[str] = None, timeout: Optional[float] = None) -> Optional[dict[str, Any]]:
        """One turn of a conversation that may call tools (platform/toolloop.py): the assistant's message as the provider sent it
        ({"content", "tool_calls", "reasoning"...}), or None on any failure. `effort` asks a reasoning model to think harder
        ("low" / "medium" / "high"); it is sent only when given, as not every provider takes it."""
        budget = timeout or max(self.timeout, 30.0)
        order = model_order(self.model)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        sent = {"model": order[0] if order else ""}

        async def send(model: str, t: float) -> httpx.Response:
            sent["model"] = model
            body: dict[str, Any] = {"model": model, "temperature": 0, "messages": messages, "max_tokens": JSON_MAX_TOKENS}
            if tools:
                body["tools"] = tools
            if json_mode:
                body["response_format"] = {"type": "json_object"}
            if effort:
                body["reasoning_effort"] = effort
            if self.url == GEMINI_OPENAI_URL:   # Gemini counts its thinking in max_tokens (see _chat)
                body.update(max_tokens=GEMINI_MAX_TOKENS, reasoning_effort=effort or "low")
            if self._client:
                return await self._client.post(self.url, json=body, headers=headers, timeout=t)
            async with httpx.AsyncClient(timeout=t) as c:
                return await c.post(self.url, json=body, headers=headers)

        calls = _Attempts("step", self.host)
        try:
            r = await post_with_failover(order, calls.wrap(send), per_attempt=budget / 2 if len(set(order)) > 1 else budget, budget=budget,
                                         health=self.health, url=self.health_key)
            r.raise_for_status()
            _report_usage(self.url, sent["model"], r)
            calls.read_tokens(r)
            try:
                msg = r.json()["choices"][0]["message"]
            except Exception as e:
                calls.settle("bad_output", type(e).__name__)
                raise
            if not isinstance(msg, dict):
                calls.settle("bad_output", type(msg).__name__)
            elif not msg.get("content") and not msg.get("tool_calls"):
                calls.settle("no_answer")
            return msg if isinstance(msg, dict) else None
        except Exception as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            log.info("LLM step failed at %s: %s%s", self.host, type(e).__name__, f" (HTTP {status})" if status else "")
            return None
        finally:
            calls.emit()


class GroqTranscriber:
    def __init__(self, api_key: str, model: str = STT_MODEL, timeout: float = STT_TIMEOUT,
                 client: Optional[httpx.AsyncClient] = None):
        self.api_key, self.model, self.timeout, self._client = api_key, model, timeout, client

    async def transcribe(self, data: bytes, filename: str, content_type: str, language: Optional[str] = None) -> str:
        form = {"model": self.model, "response_format": "json", "temperature": "0"}
        if language:
            form["language"] = language
        files = {"file": (filename or "audio", data, content_type or "application/octet-stream")}
        headers = {"Authorization": f"Bearer {self.api_key}"}
        try:
            if self._client:
                r = await self._client.post(GROQ_STT_URL, data=form, files=files, headers=headers, timeout=self.timeout)
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as c:
                    r = await c.post(GROQ_STT_URL, data=form, files=files, headers=headers)
            r.raise_for_status()
            return (r.json().get("text") or "").strip()
        except Exception as e:
            raise TranscriptionError(f"transcription failed ({type(e).__name__})") from e


GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
_GEMINI_STT_PROMPT = (
    "Analyse this voice note. First decide whether a human is clearly speaking intelligible words (not silence, noise, hum or music). "
    "If not, set speech_detected to false and transcript to an empty string. If yes, set speech_detected to true and give the exact "
    "transcript of the words spoken. The speaker is Indian and may use Hindi, Marathi, English or a mix: write Hindi and Marathi in "
    "Devanagari, English in Latin letters, and every number as digits. No commentary or translation. Never guess or invent words."
)
# Asking for a flag first is what stops the model from inventing sentences for silence (a plain "transcribe" prompt does that).
_GEMINI_STT_SCHEMA = {"type": "OBJECT", "properties": {"speech_detected": {"type": "BOOLEAN"}, "transcript": {"type": "STRING"}},
                      "required": ["speech_detected", "transcript"]}


class GeminiTranscriber:
    """Speech-to-text through Gemini's audio understanding (generateContent with inline audio). Free tier via Google AI Studio.
    `model` (or AI_GEMINI_STT_MODEL) may be a comma-separated failover list: each model has its own free daily quota."""

    def __init__(self, api_key: str, model: Optional[str] = None, timeout: float = STT_TIMEOUT,
                 client: Optional[httpx.AsyncClient] = None):
        self.api_key = api_key
        self.model = model or os.environ.get("AI_GEMINI_STT_MODEL") or "gemini-3.5-flash"
        self.timeout, self._client = timeout, client

    async def transcribe(self, data: bytes, filename: str, content_type: str, language: Optional[str] = None) -> str:
        mime = (content_type or "").split(";")[0].strip().lower()
        if mime in ("", "application/octet-stream"):
            mime = {".mp3": "audio/mp3", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4"}.get(
                os.path.splitext(filename or "")[1].lower(), "audio/webm")
        if mime == "audio/x-m4a":
            mime = "audio/mp4"
        prompt = _GEMINI_STT_PROMPT + (f" The spoken language is probably '{language}'." if language else "")
        body = {"contents": [{"parts": [{"text": prompt}, {"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "responseSchema": _GEMINI_STT_SCHEMA}}
        headers = {"x-goog-api-key": self.api_key}  # header, not ?key=, so the key never lands in a URL or log line
        order = model_order(self.model)

        async def send(model: str, timeout: float) -> httpx.Response:
            url = f"{GEMINI_BASE_URL}/models/{model}:generateContent"
            if self._client:
                return await self._client.post(url, json=body, headers=headers, timeout=timeout)
            async with httpx.AsyncClient(timeout=timeout) as c:
                return await c.post(url, json=body, headers=headers)

        try:
            r = await post_with_failover(order, send, per_attempt=min(self.timeout, 20.0), budget=max(self.timeout, STT_BUDGET))
            r.raise_for_status()
            parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts") or []
            out = json.loads("".join(p.get("text", "") for p in parts))
            if not (isinstance(out, dict) and out.get("speech_detected") is True):
                return ""
            return str(out.get("transcript") or "").strip()
        except Exception as e:
            raise TranscriptionError(f"transcription failed ({type(e).__name__})") from e


class FallbackLLM:
    """Spreads calls over the providers round-robin (Groq, OpenRouter, ...): each call starts at the next provider and falls
    back to the others, so no single free tier takes every call and hits its rate limit. A provider whose models are all
    resting (ModelHealth) goes last. The first usable answer wins."""

    def __init__(self, providers):
        self.providers = list(providers)

    def _order(self) -> list:
        start = next(_TURN) % len(self.providers)   # shared: every client in the process takes its turn
        turn = self.providers[start:] + self.providers[:start]
        resting = lambda p: bool(getattr(p, "resting", lambda: False)())  # noqa: E731
        return [p for p in turn if not resting(p)] + [p for p in turn if resting(p)]

    async def _first(self, method: str, *args, **kw):
        start = time.monotonic()
        chain = _CHAIN.set(_CHAIN.get() or uuid.uuid4().hex[:12])   # the attempts of every provider tried share one chain id
        try:
            for p in self._order():
                if time.monotonic() - start > CHAIN_BUDGET:
                    log.info("LLM %s call: no answer within %.0f s, the caller goes on without", method, CHAIN_BUDGET)
                    break
                out = await getattr(p, method)(*args, **kw)
                if out:
                    return out
            return None
        finally:
            _CHAIN.reset(chain)

    async def json(self, system: str, user: str, temperature: float = 0):
        return await self._first("json", system, user, temperature=temperature)

    async def text(self, system: str, user: str, timeout: Optional[float] = None):
        return await self._first("text", system, user, timeout)

    async def step(self, messages: list[dict], tools: Optional[list[dict]] = None, json_mode: bool = False,
                   effort: Optional[str] = None, timeout: Optional[float] = None):
        """One tool-loop turn from the first provider that answers. Messages are plain OpenAI-style, so the next turn may go to
        another provider without losing the conversation."""
        return await self._first("step", messages, tools=tools, json_mode=json_mode, effort=effort, timeout=timeout)


OPENROUTER_BASE = "https://openrouter.ai/api/v1"
GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
GITHUB_MODELS_URL = "https://models.github.ai/inference/chat/completions"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
# More free OpenAI-compatible providers, used when their key is set: (key env, url, model env, default models).
EXTRA_TEXT_PROVIDERS = (
    ("GITHUB_MODELS_TOKEN", GITHUB_MODELS_URL, "AI_GITHUB_MODEL", "openai/gpt-4.1-mini,openai/gpt-4o-mini"),
    ("SAMBANOVA_API_KEY", "https://api.sambanova.ai/v1/chat/completions", "AI_SAMBANOVA_MODEL", "DeepSeek-V3.2,gpt-oss-120b"),
)
# Off unless asked for (owner, 2026-10-14: drop the models that do not work): NVIDIA timed out on every call (20 s lost per
# failover) and OpenRouter's free preview models were weak and spent their 50 requests a day by noon.
OPT_IN_TEXT_PROVIDERS = (("NVIDIA_API_KEY", NVIDIA_URL, "AI_NVIDIA_MODEL", "openai/gpt-oss-20b"),)
# Cloudflare Workers AI (10,000 free neurons a day): the URL carries the account id.
CLOUDFLARE_URL = "https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions"
CLOUDFLARE_MODEL = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"


def provider_hosts() -> set[str]:
    """The hosts of every AI provider with a key set (Studio's Health has a row for each)."""
    return {p.host for p in text_providers()} | ({httpx.URL(GEMINI_BASE_URL).host} if os.environ.get("GEMINI_API_KEY") else set())


def text_providers() -> list["GroqLLM"]:
    """Every text provider with a key set, in failover order: the configured provider (Groq by default) and its extra keys,
    an optional OpenAI-compatible backup and OpenRouter keys, Gemini, GitHub Models, NVIDIA, Cloudflare Workers AI."""
    key = groq_api_key()
    primary = GroqLLM(key) if key else None
    providers = [primary] if primary else []
    providers += [GroqLLM(k) for k in extra_keys("GROQ_API_KEYS") if k != key]

    fallback_key = os.environ.get("AI_LLM_FALLBACK_API_KEY")
    fallback_base = os.environ.get("AI_LLM_FALLBACK_BASE_URL", "").rstrip("/")
    fallback_model = os.environ.get("AI_LLM_PROVIDER_FALLBACK_MODEL", "openai/gpt-oss-120b")
    if fallback_key and fallback_base:
        providers.append(GroqLLM(fallback_key, model=fallback_model, url=f"{fallback_base}/chat/completions"))
    if _on("AI_OPENROUTER_TEXT"):
        providers += [GroqLLM(k, model=fallback_model, url=f"{OPENROUTER_BASE}/chat/completions")
                      for k in extra_keys("OPENROUTER_API_KEYS") if k != fallback_key]

    gkey = os.environ.get("GEMINI_API_KEY")
    if (os.environ.get("AI_LLM_FALLBACK") or "on").strip().lower() != "off" and gkey:
        backup = GroqLLM(gkey, model=os.environ.get("AI_LLM_FALLBACK_MODEL", "gemini-flash-latest,gemini-flash-lite-latest"), url=GEMINI_OPENAI_URL)
        providers.append(backup)
    for key_var, url, model_var, model in EXTRA_TEXT_PROVIDERS + (OPT_IN_TEXT_PROVIDERS if _on("AI_NVIDIA_TEXT") else ()):
        if os.environ.get(key_var):
            providers.append(GroqLLM(os.environ[key_var], model=os.environ.get(model_var, model), url=url))
    cf_key, cf_account = os.environ.get("CLOUDFLARE_API_TOKEN"), os.environ.get("CLOUDFLARE_ACCOUNT_ID")
    if cf_key and cf_account:
        providers.append(GroqLLM(cf_key, model=os.environ.get("AI_CLOUDFLARE_MODEL", CLOUDFLARE_MODEL),
                                 url=CLOUDFLARE_URL.format(account=cf_account)))
    return providers


class OrderedLLM(FallbackLLM):
    """Always the first provider first (a resting one goes last): critical_llm's Gemini, then the rest."""

    def _order(self) -> list:
        resting = lambda p: bool(getattr(p, "resting", lambda: False)())  # noqa: E731
        return [p for p in self.providers if not resting(p)] + [p for p in self.providers if resting(p)]


def _on(var: str) -> bool:
    return (os.environ.get(var) or "").strip().lower() in ("1", "on", "true", "yes")


GEMINI_CRITICAL_MODEL = "gemini-3.8-flash,gemini-flash-latest"   # Google's recommended flash (2026-11-20), then its alias


def critical_llm() -> Optional[LLM]:
    """For the work that decides what goes out (the creative room): Gemini first when its key is set (AI_CRITICAL_MODEL), then
    every text provider. A Gemini with no credit answers 402 and the next provider answers at once."""
    providers = text_providers()
    gkey = os.environ.get("GEMINI_API_KEY")
    if gkey:
        providers = [GroqLLM(gkey, model=os.environ.get("AI_CRITICAL_MODEL", GEMINI_CRITICAL_MODEL), url=GEMINI_OPENAI_URL)] + [
            p for p in providers if p.url != GEMINI_OPENAI_URL]
    if not providers:
        return None
    return providers[0] if len(providers) == 1 else OrderedLLM(providers)


GEMINI_LITE_MODEL = "gemini-3.5-flash-lite"   # Google's stable recommended Flash-Lite (2026-11-20)


def gemini_llm(lite: bool = False) -> Optional["GroqLLM"]:
    """Gemini alone, for a caller that pays for it on purpose and meters it (areastats.budget): the critical models, or the
    lite one (AI_GEMINI_LITE_MODEL). None without GEMINI_API_KEY."""
    gkey = os.environ.get("GEMINI_API_KEY")
    if not gkey:
        return None
    model = (os.environ.get("AI_GEMINI_LITE_MODEL", GEMINI_LITE_MODEL) if lite
             else os.environ.get("AI_CRITICAL_MODEL", GEMINI_CRITICAL_MODEL))
    return GroqLLM(gkey, model=model, url=GEMINI_OPENAI_URL)


def free_llm() -> Optional[LLM]:
    """Every text provider but Gemini (the free tiers), round-robin like default_llm; None when none is set."""
    providers = [p for p in text_providers() if p.url != GEMINI_OPENAI_URL]
    if not providers:
        return None
    return providers[0] if len(providers) == 1 else FallbackLLM(providers)


def default_llm() -> Optional[LLM]:
    """All configured text providers behind one round-robin client (or the only one); None when no key is set."""
    providers = text_providers()
    if not providers:
        return None
    return providers[0] if len(providers) == 1 else FallbackLLM(providers)


def default_transcriber() -> Optional[Transcriber]:
    """AI_STT_PROVIDER=gemini uses Gemini audio (key: AI_STT_API_KEY or GEMINI_API_KEY); anything else uses Groq Whisper."""
    if (os.environ.get("AI_STT_PROVIDER") or "").strip().lower() == "gemini":
        gkey = os.environ.get("AI_STT_API_KEY") or os.environ.get("GEMINI_API_KEY")
        return GeminiTranscriber(gkey) if gkey else None
    key = os.environ.get("AI_STT_API_KEY") or groq_api_key()
    return GroqTranscriber(key) if key else None
