"""Starting a Cloud Run Job from the VM and telling whether one still runs: the Cloud Run Admin API with the VM's own service
account (its metadata token). No business knowledge: the callers say which job and when (reels.render_job does the same for
the renderer with its own copy, to be folded in here separately)."""
from datetime import datetime, timedelta
from typing import Any, Dict

import httpx

RUN_API = "https://run.googleapis.com/v2"
METADATA_TOKEN = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"


async def token(client: httpx.AsyncClient) -> str:
    r = await client.get(METADATA_TOKEN, headers={"Metadata-Flavor": "Google"}, timeout=10)
    r.raise_for_status()
    return r.json()["access_token"]


def alive(latest: Dict[str, Any], now: datetime, max_run: timedelta) -> bool:
    """An execution can still be running: no completion time and younger than the job's limit (one that never started, its
    image gone, has no completion time either, so age decides too)."""
    if not latest or latest.get("completionTime"):
        return False
    try:
        created = datetime.strptime(str(latest.get("createTime"))[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=now.tzinfo)
    except ValueError:
        return True   # no readable time: never start a second execution on a guess
    return now - created < max_run


async def running(client: httpx.AsyncClient, tok: str, job: str, now: datetime, max_run: timedelta) -> bool:
    r = await client.get(f"{RUN_API}/{job}", headers={"Authorization": f"Bearer {tok}"}, timeout=20)
    r.raise_for_status()
    return alive(r.json().get("latestCreatedExecution") or {}, now, max_run)


async def start(client: httpx.AsyncClient, tok: str, job: str) -> str:
    r = await client.post(f"{RUN_API}/{job}:run", headers={"Authorization": f"Bearer {tok}"}, json={}, timeout=30)
    r.raise_for_status()
    return str((r.json().get("metadata") or {}).get("name") or "")
