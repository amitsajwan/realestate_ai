"""Collect project floor-plan candidates for owner review; does not publish or draw them.

  cd backend && PYTHONPATH=. python scripts/collect_floor_plans.py PR1260002501386
  cd backend && PYTHONPATH=. python scripts/collect_floor_plans.py --targets --max 30

Run where uploads/ is (normally the backend container on the VM). Candidates are reviewed in Studio > Site > Floor plans.
Only builder-site plans can be approved; portal copies remain private research leads.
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
from app.modules.areastats import planfind, plans3d  # noqa: E402
from app.modules.newsroom.store import Store  # noqa: E402


async def collect(store: Store, doc: dict, dry_run: bool, refresh: bool) -> dict:
    if doc.get("cluster_primary"):
        doc = await store.project(doc["cluster_primary"]) or doc
    old = doc.get("plan_sources") or {}
    if old.get("plans") and not refresh:
        return {"regno": doc.get("regno") or doc["_id"], "found": len(old["plans"]), "why": "already collected"}
    now = datetime.now(timezone.utc)
    fields = await planfind.collect(store, doc, now)
    plans = (fields.get("plan_sources") or {}).get("plans") or []
    if not dry_run:
        await store.set_project(doc["_id"], **fields)
    return {"regno": doc.get("regno") or doc["_id"], "found": len(plans), "sites": len((fields.get("plan_sources") or {}).get("read") or []),
            "saved": not dry_run}


async def main(regno: str, targets: bool, max_projects: int, dry_run: bool, refresh: bool) -> None:
    client = AsyncIOMotorClient(settings.mongodb_url)
    try:
        store = Store(client[settings.database_name])
        if targets:
            today = datetime.now(timezone.utc).date()
            docs = [d for d in await store.all_projects() if plans3d.target(d, today) and not d.get("cluster_primary")]
            docs.sort(key=lambda d: (-int(d.get("hot_score") or 0), -int(d.get("gsc_impressions") or 0)))
            for doc in docs[:max(1, max_projects)]:
                try:
                    print(json.dumps(await collect(store, doc, dry_run, refresh), ensure_ascii=False), flush=True)
                except Exception as e:
                    print(json.dumps({"regno": doc.get("regno") or doc["_id"], "error": type(e).__name__}), flush=True)
        else:
            doc = await store.project(regno.strip().upper())
            if not doc:
                sys.exit(f"{regno}: not in the register")
            print(json.dumps(await collect(store, doc, dry_run, refresh), ensure_ascii=False, default=str, indent=1))
    finally:
        client.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("regno", nargs="?", default="")
    ap.add_argument("--targets", action="store_true")
    ap.add_argument("--max", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    if not args.targets and not args.regno:
        ap.error("give a regno or --targets")
    asyncio.run(main(args.regno, args.targets, args.max, args.dry_run, args.refresh))
