"""Read every saved MahaRERA sheet's kept page again with today's parser, and say what changed.

  cd backend && PYTHONPATH=. python scripts/maharera_reparse.py             # dry run: lists changes, writes nothing
  cd backend && PYTHONPATH=. python scripts/maharera_reparse.py --apply     # saves them

The kept page text is never changed, so a sheet can be read again whenever the parser improves. `--apply` keeps each sheet's capture
time, and moves a project page's date only when what the page shows changed (landsheet.reparse). Run the dry run first and read it.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.modules.areastats import landsheet  # noqa: E402


async def _main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="save the new readings (default: only list them)")
    args = ap.parse_args()
    db = AsyncIOMotorClient(settings.mongodb_url)[settings.database_name]
    out = await landsheet.reparse(db, apply=args.apply)
    for item in out:
        print(json.dumps(item, default=str))
    errors = sum(1 for i in out if "error" in i)
    print(f"{len(out) - errors} sheets {'changed' if args.apply else 'would change'}, {errors} no longer read", file=sys.stderr)


if __name__ == "__main__":
    asyncio.run(_main())
