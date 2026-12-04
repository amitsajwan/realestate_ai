#!/usr/bin/env bash
# Runs ON THE VM from cron on Sunday night, 04:00 IST Monday (install_restart_cron.ps1; daily until 2026-12-04): every process starts fresh once a week, with no gap for visitors.
# On 2026-11-29 the site's process, 12 hours old and growing, slowed until every page timed out; a fresh one was fast again.
#   bash ~/app/deploy/gcp/nightly_restart.sh            # same images as now; logs to ~/restart.log
# The web services swap (rolling.sh): a new container answers before the old one stops. The worker roles and the embedder restart
# in place one at a time; buyers never wait on them, and the loops' leases let the next run take over a cut-short round.
set -uo pipefail
cd "$(dirname "$0")"   # deploy/gcp
LOG="${RESTART_LOG:-$HOME/restart.log}"
exec >>"$LOG" 2>&1
echo "$(date -u +%FT%TZ) nightly restart: start"
. ./rolling.sh
failed=""
# Not the site (frontend): since 2026-12-04 its pages are kept as long as its container lives and remade only when they change
# (backend seo/rebuild.py), so a nightly fresh container would start every page cold. Its memory limit restarts it if it ever
# grows (docker-compose.yml mem_limit). The backend and Studio still restart here until their memory has been watched a week.
for svc in backend studio; do
  swap "$svc" || failed="$failed $svc"
done
for svc in conversations newsroom media embedder; do
  sudo docker compose restart "$svc" >/dev/null || failed="$failed $svc"
  sleep 5
done
sudo docker compose ps --format '{{.Service}} {{.Status}}'
# a failed swap leaves the old container serving: the 15-minute health check (health_check.sh) warns if anything stays down
echo "$(date -u +%FT%TZ) nightly restart: done${failed:+ (did not restart:$failed)}"
tail -n 2000 "$LOG" > "$LOG.tmp" && cat "$LOG.tmp" > "$LOG" && rm -f "$LOG.tmp"
