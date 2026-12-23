"""Each AI provider on Health, from the calls it was sent. The AI row is green while any provider answers, so Gemini alone could
stop, and everything only Gemini does with it, with nothing red."""
from datetime import datetime, timedelta, timezone

from app.modules.admin import health, watch
from app.modules.admin.service import AdminService
from app.platform import llm_calls

from ..fakes import FakeDb

GEMINI, GROQ = "generativelanguage.googleapis.com", "api.groq.com"


async def calls(db, host, *outcomes, now=None, **extra):
    """Oldest first, a minute apart, the last one a minute ago."""
    now = now or datetime.now(timezone.utc)
    for i, o in enumerate(reversed(outcomes), 1):
        await db.get_collection(llm_calls.COLLECTION).insert_one({"host": host, "outcome": o, "error": None, "at": now - timedelta(minutes=i), **extra})


async def rows(db):
    async def ping():   # some provider answers, so the AI row stays green
        return {"ok": True, "configured": True}
    return {r["key"]: r for r in await watch.health_rows(AdminService(db), ping)}


async def test_gemini_refusing_while_the_others_answer_is_red_and_names_what_depends_on_it():
    db = FakeDb()
    await calls(db, GEMINI, "ok", *["quota"] * 6)
    await calls(db, GROQ, *["ok"] * 9)
    got = await rows(db)
    assert got["ai"]["status"] == "ok" and got["ai_groq"]["status"] == "ok"
    g = got["gemini"]
    assert g["status"] == "bad" and "last 6 calls failed" in g["text"] and "out of quota" in g["text"] and "ai.studio/spend" in g["fix"]
    assert {"Pictures from above", "Site from above"} <= set(g["stops"])
    assert "gemini" in watch.alarms(list(got.values()))


async def test_gemini_is_fine_again_with_its_first_answers():
    db = FakeDb()
    await calls(db, GEMINI, *["quota"] * 3, *["ok"] * 5)
    assert (await rows(db))["gemini"]["status"] == "ok"


async def test_a_free_provider_out_of_quota_is_amber_and_rings_nobody():
    db = FakeDb()
    await calls(db, GROQ, *["quota"] * 8)
    got = await rows(db)
    assert got["ai_groq"]["status"] == "warn" and "ai_groq" not in watch.alarms(list(got.values()))


async def test_calls_we_cut_short_and_old_ones_say_nothing():
    db = FakeDb()
    await calls(db, GEMINI, *["timeout"] * 6, error="CancelledError")
    await calls(db, GEMINI, *["quota"] * 6, now=datetime.now(timezone.utc) - timedelta(hours=7))
    assert await llm_calls.by_host(db, datetime.now(timezone.utc) - health.PROVIDER_WINDOW) == {}
