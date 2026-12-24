"""Move every existing floor plan in the project photo data into its own kind (projectphotos.move_floor_plans).

  cd backend && PYTHONPATH=. python scripts/move_floor_plans.py --dry-run   # list what would move
  cd backend && PYTHONPATH=. python scripts/move_floor_plans.py             # move them

Safe to run again: a row already of the kind floor_plan is left alone, so a second run moves only plans added since (the night
photo run of 2026-12-25 uploaded its plans with captions opening "Floor plan:"). Each project changed gets one change the
Studio assistant can undo with photo_revert, and its page is remade within minutes. The pages read a "Floor plan:" caption as a
floor plan even before this runs, so the order of deploy and run does not matter.
"""
import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.modules.projectphotos.service import move_floor_plans  # noqa: E402


async def main(dry_run: bool) -> None:
    client = AsyncIOMotorClient(settings.mongodb_url)
    try:
        out = await move_floor_plans(client[settings.database_name], "script:move_floor_plans", datetime.now(timezone.utc), dry_run)
        print(json.dumps(out, indent=2))
    finally:
        client.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="list the rows that would move, change nothing")
    asyncio.run(main(ap.parse_args().dry_run))
