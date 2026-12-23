"""What the VM's own check found (deploy/gcp/health_check.sh, every 15 minutes: containers, backups, the site from the VM),
brought to Studio's Health. It wrote to a log on the VM and to an alert address that may never have been set, so a stopped
container or a week without a backup could reach nobody.

The script pipes its result into `python -m app.modules.admin.vmcheck`, one line each: `backup_age_h 7`, `fail <name>: <what>`.
Kept in `system_watch` (owned by admin/watch.py), document `_vm`.
"""
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional

from app.platform.components import BAD, OK, WARN, ago, iso, row
from app.platform.heartbeats import _aware

COLLECTION = "system_watch"
REPORT_LATE = timedelta(hours=1)     # four rounds missed
BACKUP_MAX_H = 36                    # as health_check.sh
OWN_ROW = ("backup", "disk", "loops")   # said by a Health row of their own
MAX_LINES, MAX_TEXT = 40, 200


def parse(lines: Iterable[str]) -> dict:
    age: Optional[int] = None
    fails: List[str] = []
    for line in list(lines)[:MAX_LINES]:
        word, _, rest = line.strip().partition(" ")
        if word == "backup_age_h" and rest.strip().isdigit():
            age = int(rest)
        elif word == "fail" and rest.strip():
            fails.append(rest.strip()[:MAX_TEXT])
    return {"backup_age_h": age, "fails": fails}


async def keep(db, report: dict, now: datetime) -> None:
    await db.get_collection(COLLECTION).update_one({"_id": "_vm"}, {"$set": {**report, "at": now}}, upsert=True)


def rows(report: Optional[dict], now: datetime) -> List[Dict]:
    """The Server check and Backups rows."""
    at = _aware((report or {}).get("at"))
    label, cron = "Server check", "On the VM: crontab -l should run deploy/gcp/health_check.sh every 15 minutes (docs/operator/OPERATOR_GUIDE.md)"
    if at is None:
        return [row("vm_check", label, WARN, "Has not reported yet: containers and backups are not watched from here", cron)]
    if now - at > REPORT_LATE:
        return [{**row("vm_check", label, BAD, f"Last reported {ago((now - at).total_seconds())} ago: containers and backups are not watched",
                       cron), "last_run_at": iso(at)}]
    fails = [f for f in report.get("fails") or [] if not f.startswith(OWN_ROW)]
    check = row("vm_check", label, BAD, "; ".join(fails)[:400], "On the VM: sudo docker ps, then ~/health.log") if fails else \
        row("vm_check", label, OK, "Containers and the site answer")
    age = report.get("backup_age_h")
    if age is None:
        backup = row("backup", "Backups", BAD, "No backup of the database was found on the server", "On the VM: run deploy/gcp/backup.sh and check its cron line")
    elif age > BACKUP_MAX_H:
        backup = row("backup", "Backups", BAD, f"The newest backup is {ago(age * 3600)} old", "On the VM: run deploy/gcp/backup.sh and read what it says")
    else:
        backup = row("backup", "Backups", OK, f"The newest is {age} hours old")
    return [{**check, "last_run_at": iso(at)}, backup]


async def _main() -> int:
    from motor.motor_asyncio import AsyncIOMotorClient

    from app.core.config import settings
    client = AsyncIOMotorClient(settings.mongodb_url, serverSelectionTimeoutMS=10000)
    try:
        await keep(client[settings.database_name], parse(sys.stdin), datetime.now(timezone.utc))
    finally:
        client.close()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main()))
