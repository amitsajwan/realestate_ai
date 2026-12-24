"""Tracking over the shared in-memory database (not a test module)."""
from app.modules.tracking.service import TrackingService

from ..fakes import FakeDb
from ..qual_helpers import Clock


async def make():
    db, clock = FakeDb(), Clock()
    await db.get_collection("agent_public_profiles").insert_one({"_id": "P1", "slug": "rahul", "agent_id": "A1", "is_public": True})
    return TrackingService(db, now=clock), db, clock
