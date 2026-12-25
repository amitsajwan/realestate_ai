"""Give the floor plans already uploaded as photos their own kind (projectphotos.service.move_plans), after each is looked at.

  cd backend
  PYTHONPATH=. python scripts/move_floor_plans.py --out plans.csv                  # 1. what would move, changes nothing
  PYTHONPATH=. python scripts/move_floor_plans.py --reviewed plans.csv             # 2. a dry run of the reviewed list
  PYTHONPATH=. python scripts/move_floor_plans.py --reviewed plans.csv --apply     # 3. move the rows marked ok
  PYTHONPATH=. python scripts/move_floor_plans.py --report                         # the reader's photos that look like plans

Step 1 lists every live upload whose caption names a plan (the night photo run of 2026-12-25 captioned them "Floor plan: ..."),
with what the caption says it is. Open each picture (the `page` address), then write a verdict in the `verdict` column: ok, or why
not (wrong project, wrong type, unreadable, watermark, duplicate). Correct kind, unit_type, tower or size_sqft in the file where
the picture says otherwise. Only the rows marked ok move: a caption alone can be wrong ("Floor plan of the clubhouse lawn").

Each project changed gets one change, printed with its id, that the Studio assistant undoes with photo_revert, and its page is
remade within minutes. Running it again finds only what is left. --project REGNO does one project.

--report changes nothing at all: the builder-site reader named pictures wrongly before, so its photos that look like plans, by
their words or their pixels, are only listed, for the owner to relabel in Studio.
"""
import argparse
import asyncio
import csv
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402

from app.core import brand  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.modules.newsroom.store import PROJECTS  # noqa: E402
from app.modules.projectphotos import plans, service  # noqa: E402

COLUMNS = ("id", "regno", "main", "from", "kind", "plan_type", "unit_type", "tower", "size_sqft", "caption", "page", "verdict", "note")
REPORT = ("regno", "project", "why", "alt", "page")


def reviewed(path: str) -> dict:
    """{id: what the reviewer left in the row} for the rows marked ok."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    missing = {"id", "kind", "verdict"} - set(rows[0] if rows else COLUMNS)
    if missing:
        raise SystemExit(f"{path} has no {', '.join(sorted(missing))} column")
    return {r["id"]: {k: (r.get(k) or "").strip() for k in service.MIGRATED} for r in rows if r["verdict"].strip().lower() == "ok"}


def table(rows: list, columns: tuple) -> None:
    said = [[str("" if r.get(c) is None else r.get(c))[:60] for c in columns] for r in rows]
    width = [max(len(c), *(len(x[i]) for x in said)) if said else len(c) for i, c in enumerate(columns)]
    for line in [list(columns), *said]:
        print("  ".join(v.ljust(w) for v, w in zip(line, width)).rstrip())


def looks_like_plan(photo: dict, uploads: Path) -> str:
    """Why one of the reader's photos may be a plan: its words, else its pixels (white paper, little colour, long walls); "" if not."""
    if plans.read_caption(photo.get("alt")):
        return "its words"
    from PIL import Image
    from app.modules.photoquality.checks import plan_like
    try:
        with Image.open(uploads / str(photo.get("path") or "")) as im:
            return "how it looks" if plan_like(im.convert("RGB")) else ""
    except OSError:   # the file is gone or unreadable: the page does not show it either
        return ""


async def report(db, regno: str = None) -> list:
    """Photos the page shows that the builder-site reader filed, less the ones the owner already handled in the tool."""
    from app.modules.areastats.pages import shown_pictures
    handled = {(d["regno"], d.get("url")) for d in await db.get_collection(service.PHOTOS).find({}).to_list(None)
               if d.get("status") == "removed" or not plans.is_photo(d)}
    out = []
    async for doc in db.get_collection(PROJECTS).find({"profile.photos.0": {"$exists": True}, **({"_id": regno} if regno else {})}):
        for p in shown_pictures(doc["profile"]["photos"]):
            url = "/uploads/" + str(p.get("path") or "")
            why = (str(doc["_id"]), url) not in handled and p.get("path") and looks_like_plan(p, service.UPLOADS)
            if why:
                out.append({"regno": doc["_id"], "project": doc.get("name"), "why": why, "alt": p.get("alt"), "page": brand.SITE + url})
    return out


def save(path: str, rows: list, columns: tuple) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"written to {path}")


async def main(a) -> None:
    client = AsyncIOMotorClient(settings.mongodb_url)
    db = client[settings.database_name]
    try:
        if a.report:
            rows = await report(db, a.project)
            table(rows, REPORT)
            print(f"{len(rows)} of the reader's photos look like plans. Nothing changed: relabel the real ones in Studio.")
            if a.out:
                save(a.out, rows, REPORT)
            return
        ok = reviewed(a.reviewed) if a.reviewed else None
        rows = [{**r, "page": brand.SITE + (r["url"] or ""), "verdict": "", "note": ""} for r in await service.plan_rows(db, a.project)]
        if ok is not None:
            rows = [{**r, **{k: v for k, v in ok[r["id"]].items() if v}, "verdict": "ok"} for r in rows if r["id"] in ok]
        table(rows, COLUMNS)
        print(f"{len(rows)} pictures in {len({r['regno'] for r in rows})} projects" + (" marked ok" if ok is not None else ""))
        if not a.apply:
            print("Dry run: nothing changed.")
            if a.out:
                save(a.out, rows, COLUMNS)
            return
        chosen = {r["id"]: ok[r["id"]] for r in rows}
        print(json.dumps(await service.move_plans(db, chosen, "script:move_floor_plans", datetime.now(timezone.utc)), indent=2))
    finally:
        client.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", type=lambda s: s.strip().upper(), help="one MahaRERA registration")
    ap.add_argument("--out", help="write the table to this CSV file")
    ap.add_argument("--reviewed", help="the CSV with a verdict on each picture; only the rows marked ok move")
    ap.add_argument("--apply", action="store_true", help="move them; without it nothing changes")
    ap.add_argument("--report", action="store_true", help="list the builder-site reader's photos that look like plans")
    args = ap.parse_args()
    if args.apply and (not args.reviewed or args.report):
        ap.error("--apply needs --reviewed: only pictures somebody looked at are moved")
    asyncio.run(main(args))
