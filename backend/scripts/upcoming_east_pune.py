"""The coming-soon projects shown on /upcoming, kept short on purpose (owner 2026-11-02: "dont disclose much").

  cd backend && PYTHONPATH=. python scripts/upcoming_east_pune.py              # in the backend container on the VM
  cd backend && PYTHONPATH=. python scripts/upcoming_east_pune.py --dry-run    # print what it would set, write nothing

Idempotent. Each record says only the builder, the area and the home types. The old Esbee record (esbee-upper-kharadi) is hidden,
because the owner places the project in Wagholi; next.config sends its old address to the new one. They are never on the hot
banner (areastats.spotlight). No prices or offers: the schema has no field for them.

The owner confirmed on 2026-11-02 that the Vilas Javdekar project is new, not Yashwin Enchante Phase 2 (P52100077455, registered).
"""
import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import settings  # noqa: E402
from app.modules.areastats import upcoming  # noqa: E402

OLD_ESBEE = "esbee-upper-kharadi"
READ_ON = "2026-11-02"


def _record(slug, name, builder, area, logo, summary, source, projects):
    homes = [{"bhk": b, "source": source, "to_confirm": True} for b in (2, 3)]
    return {"slug": slug, "name": name, "builder": builder, "area": area, "logo": logo, "summary": summary, "note": "2 & 3 BHK · coming soon",
            "homes": homes, "facts": [{"label": "Status", "value": "Not yet registered with MahaRERA", "source": "Avasetu's check of the register"}],
            "sources": [{"name": source, "url": "", "read_on": READ_ON}], "builder_projects": projects}


RECORDS = [
    _record("esbee-wagholi", "Esbee new project", "Esbee Realty", "wagholi", "/upcoming/logos/esbee.png",
            "A new Esbee Realty project planned in Wagholi. It is not yet registered with MahaRERA; details come out when it is.",
            "An agent's website", ["mizura-residences-by-esbee-manjari", "esbee-azura-mundhwa"]),
    _record("ceratec-central-park", "Ceratec Central Park", "Ceratec Group", "wagholi", "/upcoming/logos/ceratec.webp",
            "A Ceratec Group project planned in Wagholi. It is not yet registered with MahaRERA; details come out when it is.",
            "Ceratec's website", ["ceratec-west-winds-hinjawadi", "tower-1o8-baner", "presidential-towers-ravet"]),
    _record("vilas-javdekar-upper-kharadi", "Vilas Javdekar new project", "Vilas Javdekar", "upper_kharadi", "/upcoming/logos/vj.png",
            "A new Vilas Javdekar project listed in Upper Kharadi. It is not yet registered with MahaRERA; details come out when it is.",
            "A Housing.com listing", ["vj-indilife-kharadi", "yashwin-enchante-phase-1-wagholi", "palladio-presidential-towers-phase-1-hadapsar",
                                      "palladio-laviento-baner"]),
]


async def main(dry_run: bool) -> None:
    db = AsyncIOMotorClient(settings.mongodb_url)[settings.database_name]
    now = datetime.now(timezone.utc)
    if dry_run:
        print([r["slug"] for r in RECORDS], "hide", OLD_ESBEE)
        return
    for r in RECORDS:
        await upcoming.put(db, r, now)
    await db.get_collection(upcoming.COLLECTION).update_one({"_id": OLD_ESBEE}, {"$set": {"status": "hidden", "updated_at": now}})
    print("Done:", [r["slug"] for r in RECORDS])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    asyncio.run(main(ap.parse_args().dry_run))
