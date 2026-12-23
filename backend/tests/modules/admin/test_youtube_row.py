"""The YouTube row on Admin -> Health. From 22 Nov to 22 Dec 2026 every upload (149) failed with 'youtube token 400:
invalid_grant', because Google had cancelled the sign-in of an OAuth app left in Testing, and no row said so."""
from datetime import datetime, timedelta

import pytest

from app.modules.admin import health
from app.modules.social.distribution import COLLECTION, youtube_summary

from ..fakes import FakeDb

NOW = datetime(2026, 12, 23, 10, 0)
WEEK_AGO = NOW - timedelta(days=7)


async def ledger(db, key: str, **doc):
    await db.get_collection(COLLECTION).insert_one({"_id": key, **doc})


@pytest.mark.asyncio
async def test_a_week_of_failed_uploads_with_none_out_is_red_and_says_how_to_sign_in_again():
    db = FakeDb()
    await ledger(db, "youtube:old-reel", status="sent", sent_at=NOW - timedelta(days=31), permalink="https://youtu.be/x")
    for i in range(3):
        await ledger(db, f"youtube:reel-{i}", status="failed", error="youtube token 400: invalid_grant",
                     failed_at=NOW - timedelta(hours=i + 1))
    await ledger(db, "calendar:abc", status="failed", error="not ours", failed_at=NOW)
    s = await youtube_summary(db, WEEK_AGO)
    assert (s["sent"], s["failed"]) == (0, 3) and "invalid_grant" in s["last_error"]
    row = health.youtube_row(True, True, "public", s)
    assert row["status"] == "bad" and "3 uploads failed" in row["text"] and "youtube_token.py" in row["fix"]


@pytest.mark.asyncio
async def test_uploads_going_out_public_are_green_and_private_ones_warn():
    db = FakeDb()
    await ledger(db, "youtube:news-1", status="sent", sent_at=NOW - timedelta(hours=2))
    await ledger(db, "youtube:news-2", status="sent", sent_at=NOW - timedelta(days=2))
    s = await youtube_summary(db, WEEK_AGO)
    assert s["sent"] == 2 and s["last_sent_at"] == NOW - timedelta(hours=2)
    assert health.youtube_row(True, True, "public", s)["status"] == "ok"
    private = health.youtube_row(True, True, "private", s)
    assert private["status"] == "warn" and "YOUTUBE_PRIVACY=public" in private["fix"]


def test_some_failures_beside_uploads_warn_and_a_missing_key_is_red():
    assert health.youtube_row(True, True, "public", {"sent": 4, "failed": 1, "last_error": "quota"})["status"] == "warn"
    assert health.youtube_row(True, False, "public", None)["status"] == "bad"
    assert health.youtube_row(False, False, "public", None)["status"] == "warn"
