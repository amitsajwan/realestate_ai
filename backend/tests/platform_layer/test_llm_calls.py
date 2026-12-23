"""The AI call log: one event per HTTP attempt of a gateway chat call, labelled with one of six outcomes, written to
`llm_calls` without ever changing, slowing or failing the call it describes."""
import asyncio
import json
from datetime import datetime, timezone

import httpx
import pytest

from app.platform import llm, llm_calls
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)
FORBIDDEN = ("system", "user", "messages", "prompt", "answer", "content")


@pytest.fixture
def events():
    seen: list[dict] = []
    previous = llm.observe(seen.append)
    yield seen
    llm.observe(previous)


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    nap = asyncio.sleep
    monkeypatch.setattr(llm.asyncio, "sleep", lambda s: nap(0))   # the one-second pause before a retry


def _ok(content, usage=None):
    body = {"choices": [{"message": {"content": content}}]}
    if usage:
        body["usage"] = usage
    return httpx.Response(200, json=body)


def _client(*answers):
    """A client that answers each request with the next of `answers` (a Response, or an exception to raise)."""
    queue = list(answers)

    def handler(request):
        a = queue.pop(0)
        if isinstance(a, Exception):
            raise a
        return a
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _llm(*answers, model="m1"):
    return llm.GroqLLM("key-abcdef", model=model, client=_client(*answers), health=llm.ModelHealth())


async def test_a_good_json_answer_is_one_ok_event_with_its_tokens(events):
    g = _llm(_ok('{"a": 1}', {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}))
    assert await g.json("sys", "usr") == {"a": 1}
    assert len(events) == 1
    e = events[0]
    assert e["outcome"] == "ok" and e["kind"] == "json" and e["model"] == "m1" and e["status"] == 200
    assert e["host"] == "api.groq.com" and e["attempt"] == 1 and e["prompt_tokens"] == 100 and e["output_tokens"] == 20
    assert isinstance(e["ms"], int) and e["call"] and e["task"] is None


async def test_an_event_never_holds_the_prompt_or_the_answer(events):
    g = _llm(_ok('{"secret": "buyer 98200"}'))
    await g.json("system words", "buyer 98200 wants 2BHK")
    text = json.dumps(events[0], default=str)
    assert "98200" not in text and "system words" not in text
    assert not set(events[0]) & set(FORBIDDEN)


async def test_the_caller_names_its_task(events):
    token = llm.TASK.set("seo_doctor")
    try:
        await _llm(_ok("hello")).text("s", "u")
    finally:
        llm.TASK.reset(token)
    assert events[0]["task"] == "seo_doctor" and events[0]["kind"] == "text"


async def test_a_429_is_quota_and_the_next_model_answers(events):
    g = _llm(httpx.Response(429), _ok('{"a": 1}'), model="m1,m2")
    assert await g.json("s", "u") == {"a": 1}
    assert [(e["model"], e["outcome"], e["status"], e["attempt"]) for e in events] == [("m1", "quota", 429, 1), ("m2", "ok", 200, 2)]
    assert events[0]["call"] == events[1]["call"]
    assert events[0]["prompt_tokens"] is None


async def test_a_402_or_503_is_an_http_error_with_its_status(events):
    g = _llm(httpx.Response(402), httpx.Response(503), model="m1,m2")
    assert await g.json("s", "u") is None
    assert [(e["outcome"], e["status"]) for e in events] == [("http_error", 402), ("http_error", 503)]


async def test_a_timeout_is_labelled_timeout(events):
    g = _llm(httpx.ReadTimeout("slow"))
    assert await g.text("s", "u") is None
    assert events[0]["outcome"] == "timeout" and events[0]["error"] == "ReadTimeout" and events[0]["status"] is None


async def test_a_cancelled_call_is_labelled_timeout_and_still_cancels(events):
    started = asyncio.Event()

    async def hang(request):
        started.set()
        await asyncio.Event().wait()
    g = llm.GroqLLM("key", model="m1", client=httpx.AsyncClient(transport=httpx.MockTransport(hang)), health=llm.ModelHealth())
    call = asyncio.create_task(g.json("s", "u"))
    await started.wait()
    call.cancel()
    with pytest.raises(asyncio.CancelledError):
        await call
    assert events[0]["outcome"] == "timeout" and events[0]["error"] == "CancelledError"


async def test_a_connection_error_is_an_http_error(events):
    g = _llm(httpx.ConnectError("refused"))
    assert await g.json("s", "u") is None
    assert events[0]["outcome"] == "http_error" and events[0]["error"] == "ConnectError"


async def test_unparseable_json_is_bad_output(events):
    assert await _llm(_ok("not json at all")).json("s", "u") is None
    assert events[0]["outcome"] == "bad_output" and events[0]["status"] == 200


async def test_json_that_is_not_an_object_is_bad_output(events):
    assert await _llm(_ok("[1, 2]")).json("s", "u") is None
    assert events[0]["outcome"] == "bad_output"


async def test_empty_text_is_no_answer(events):
    assert await _llm(_ok("   ")).text("s", "u") is None
    assert events[0]["outcome"] == "no_answer"


async def test_a_step_with_neither_content_nor_tool_calls_is_no_answer(events):
    msg = await _llm(_ok("")).step([{"role": "user", "content": "hi"}])
    assert msg == {"content": ""}
    assert events[0]["outcome"] == "no_answer" and events[0]["kind"] == "step"


async def test_a_step_that_calls_a_tool_is_ok(events):
    tool = {"choices": [{"message": {"content": None, "tool_calls": [{"id": "1", "function": {"name": "f", "arguments": "{}"}}]}}]}
    msg = await _llm(httpx.Response(200, json=tool)).step([{"role": "user", "content": "hi"}])
    assert msg["tool_calls"] and events[0]["outcome"] == "ok"


async def test_a_round_robin_chain_shares_one_chain_id(events):
    busy = _llm(httpx.Response(500), httpx.Response(500))   # one model is tried twice before the provider gives up
    chain = llm.OrderedLLM([busy, _llm(_ok('{"a": 1}'))])
    assert await chain.json("s", "u") == {"a": 1}
    assert [e["outcome"] for e in events] == ["http_error", "http_error", "ok"]
    assert events[0]["chain"] and len({e["chain"] for e in events}) == 1
    assert events[0]["call"] == events[1]["call"] != events[2]["call"]
    assert llm._CHAIN.get() is None


async def test_a_call_outside_a_chain_has_no_chain(events):
    await _llm(_ok("hi")).text("s", "u")
    assert events[0]["chain"] is None


async def test_a_broken_observer_changes_nothing_the_call_returns():
    def broken(event):
        raise RuntimeError("observer bug")
    previous = llm.observe(broken)
    try:
        assert await _llm(_ok('{"a": 1}')).json("s", "u") == {"a": 1}
    finally:
        llm.observe(previous)


async def test_with_no_observer_calls_answer_as_before():
    previous = llm.observe(None)
    try:
        assert await _llm(_ok("hi")).text("s", "u") == "hi"
    finally:
        llm.observe(previous)


async def test_the_recorder_writes_each_event_with_its_time():
    db = FakeDb()
    rec = llm_calls.Recorder(lambda: db, clock=lambda: NOW)
    previous = llm.observe(rec)
    try:
        await _llm(httpx.Response(429), _ok('{"a": 1}'), model="m1,m2").json("s", "u")
        await asyncio.gather(*rec.pending)
    finally:
        llm.observe(previous)
    rows = db.get_collection(llm_calls.COLLECTION).docs
    assert [r["outcome"] for r in rows] == ["quota", "ok"] and all(r["at"] == NOW for r in rows)


async def test_the_recorder_drops_events_when_too_many_writes_wait():
    gate = asyncio.Event()

    class Slow:
        def get_collection(self, name):
            return self

        async def insert_one(self, doc):
            await gate.wait()

    rec = llm_calls.Recorder(lambda: Slow(), clock=lambda: NOW, max_pending=2)
    for _ in range(5):
        rec({"outcome": "ok"})
    assert len(rec.pending) == 2 and rec.dropped == 3
    gate.set()
    await asyncio.gather(*rec.pending)


async def test_the_recorder_drops_quietly_with_no_database_or_loop():
    rec = llm_calls.Recorder(lambda: None)
    rec({"outcome": "ok"})
    assert rec.dropped == 1

    def down():
        raise RuntimeError("not connected")
    rec = llm_calls.Recorder(down)
    rec({"outcome": "ok"})
    assert rec.dropped == 1


def test_outside_an_event_loop_the_recorder_drops_the_event():
    rec = llm_calls.Recorder(lambda: FakeDb())
    rec({"outcome": "ok"})
    assert rec.dropped == 1 and not rec.pending


async def test_a_failed_insert_is_logged_not_raised():
    class Down:
        def get_collection(self, name):
            return self

        async def insert_one(self, doc):
            raise RuntimeError("mongo gone")

    rec = llm_calls.Recorder(lambda: Down(), clock=lambda: NOW)
    rec({"outcome": "ok"})
    await asyncio.gather(*rec.pending)


def test_install_puts_a_recorder_in_the_gateway():
    previous = llm.observe(None)
    try:
        rec = llm_calls.install(lambda: None)
        assert llm.observe(previous) is rec
    finally:
        llm.observe(previous)


def test_the_six_outcomes():
    assert llm.OUTCOMES == ("ok", "timeout", "quota", "http_error", "bad_output", "no_answer")


async def test_gemini_calls_outside_the_gateway_are_in_the_log(events, monkeypatch):
    from app.platform import gemini
    monkeypatch.setenv("GEMINI_API_KEY", "k-secret")
    answers = [httpx.Response(429, text="quota"), httpx.Response(200, json={"candidates": []}),
               httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"a": 1}'}]}}]})]
    real = httpx.AsyncClient
    monkeypatch.setattr(gemini.httpx, "AsyncClient",
                        lambda **kw: real(transport=httpx.MockTransport(lambda request: answers.pop(0))))
    assert await gemini.read([b"x"], "what is it", models=("m1", "m2", "m3")) == {"a": 1}
    assert [(e["model"], e["outcome"], e["status"]) for e in events] == [("m1", "quota", 429), ("m2", "no_answer", 200), ("m3", "ok", 200)]
    assert {e["host"] for e in events} == {gemini.HOST} and "k-secret" not in json.dumps(events, default=str)


def test_the_reel_voice_and_pictures_are_in_the_log(events, monkeypatch):
    from app.modules.reels import pictures, voice
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setattr(voice.httpx, "post", lambda *a, **kw: httpx.Response(403, text="no"))
    with pytest.raises(voice.VoiceError):
        voice.gemini_speech("Hello")
    with pytest.raises(pictures.PictureError):
        pictures.draw("a home")
    assert {e["kind"] for e in events} == {"speech", "picture"} and {(e["outcome"], e["status"]) for e in events} == {("http_error", 403)}


async def test_a_call_made_in_a_thread_is_written_too():
    """The reels speak and draw in a worker thread, where there is no running loop of its own."""
    db = FakeDb()
    previous = llm._observer
    recorder = llm_calls.install(lambda: db)

    def draw():
        with llm.observed("picture", "h", "m") as seen:
            seen["status"] = 200
    try:
        await asyncio.to_thread(draw)
        for _ in range(100):
            if await db.get_collection(llm_calls.COLLECTION).count_documents({}):
                break
            await asyncio.sleep(0.01)
    finally:
        llm.observe(previous)
    assert await db.get_collection(llm_calls.COLLECTION).count_documents({"kind": "picture", "outcome": "ok"}) == 1 and recorder.dropped == 0
