"""The VM's own check reaches Studio's Health: it used to write to a log on the VM and to an address that may not be set."""
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.admin import vmcheck

from ..fakes import FakeDb

NOW = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)


async def rows_after(*lines, later=timedelta(0)):
    db = FakeDb()
    await vmcheck.keep(db, vmcheck.parse(lines), NOW)
    return {r["key"]: r for r in vmcheck.rows(await db.get_collection(vmcheck.COLLECTION).find_one({"_id": "_vm"}), NOW + later)}


async def test_a_good_report_is_two_green_rows():
    got = await rows_after("backup_age_h 7\n")
    assert got["vm_check"]["status"] == got["backup"]["status"] == "ok" and "7 hours" in got["backup"]["text"]


async def test_a_stopped_container_and_an_old_backup_are_red():
    got = await rows_after("backup_age_h 80", "fail container qdrant: not found", "fail backup: newest backup is 80h old", "fail loops newsroom: x")
    assert got["vm_check"]["status"] == "bad" and got["vm_check"]["text"] == "container qdrant: not found"   # the others have own rows
    assert got["backup"]["status"] == "bad" and "3 days" in got["backup"]["text"]


async def test_no_backup_at_all_is_red():
    assert (await rows_after("fail backup: no backup found"))["backup"]["status"] == "bad"


async def test_a_check_that_stopped_reporting_is_red_and_says_nothing_about_backups():
    got = await rows_after("backup_age_h 7", later=timedelta(hours=5))
    assert got["vm_check"]["status"] == "bad" and "5 hours ago" in got["vm_check"]["text"] and "backup" not in got


def test_a_check_that_never_reported_is_amber():
    assert [r["status"] for r in vmcheck.rows(None, NOW)] == ["warn"]


def test_the_scripts_lines_are_the_ones_read_here():
    """The block of health_check.sh that writes the report, run on its own with a stand-in for docker."""
    script = (Path(__file__).parents[4] / "deploy/gcp/health_check.sh").read_text()
    block = script[script.index('  { [ -n "${AGE_H:-}" ]'):script.index("  } | timeout 60")] + "  }"
    out = subprocess.run(["bash", "-uc", f'AGE_H=9; FAILS=("container qdrant: not found" "site: no answer")\n{block}'], capture_output=True, text=True)
    assert vmcheck.parse(out.stdout.splitlines()) == {"backup_age_h": 9, "fails": ["container qdrant: not found", "site: no answer"]}
    empty = subprocess.run(["bash", "-uc", f"FAILS=()\n{block}"], capture_output=True, text=True)
    assert empty.returncode == 0 and vmcheck.parse(empty.stdout.splitlines()) == {"backup_age_h": None, "fails": []}


def test_the_server_check_asks_for_the_site_by_our_own_name():
    """The site answers 429 to plain curl while the machine is busy (frontend/proxy.ts), so a check without our name calls a busy
    site a dead one."""
    from pathlib import Path
    script = (Path(__file__).resolve().parents[4] / "deploy" / "gcp" / "health_check.sh").read_text(encoding="utf-8")
    asks = [line for line in script.splitlines() if "curl " in line and "https://$HOST/" in line]
    assert asks and all("-A AvasetuHealth/1.0" in line for line in asks)
