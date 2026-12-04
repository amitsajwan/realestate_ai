#!/usr/bin/env bash
# Runs ON THE VM, from the unpacked deploy/ bundle: point the app at the images of one commit, pull them and restart.
# Used by the automatic deploy (.github/workflows/deploy.yml) and by deploy.ps1 (no -Build), so both deploy the same way.
#   bash ~/app/deploy/gcp/vm_update.sh <40-character commit sha>
# The secrets in deploy/gcp/.env are kept; only IMAGE_TAG changes.
set -euo pipefail

SHA="${1:-}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "usage: vm_update.sh <40-character commit sha>" >&2; exit 2; }

cd "$(dirname "$0")"   # deploy/gcp
test -f .env || { echo 'ERROR: deploy/gcp/.env missing on the VM'; exit 1; }

# grep -v ends the file with a newline; "cat >" keeps the .env's permissions
set_var() {
  grep -v "^$1=" .env > /tmp/env.new || true
  echo "$1=$2" >> /tmp/env.new
  cat /tmp/env.new > .env
  rm -f /tmp/env.new
}
set_tag() { set_var IMAGE_TAG "$1"; set_var FRONTEND_TAG "$1"; }
OLD_TAG="$(grep -m1 '^IMAGE_TAG=' .env | cut -d= -f2 || true)"
OLD_FRONTEND_TAG="$(grep -m1 '^FRONTEND_TAG=' .env | cut -d= -f2 || true)"
set_tag "$SHA"

sudo gcloud auth configure-docker asia-south1-docker.pkg.dev --quiet >/dev/null 2>&1 || true
# room for the new images first (2026-10-22: the disk was 97% full): images no container uses and the build cache. The images
# the site runs now are in use, so they stay, and a rollback to them needs no download.
df -h / | tail -1
sudo docker image prune -a -f >/dev/null || true
sudo docker builder prune -a -f >/dev/null 2>&1 || true
df -h / | tail -1
# a failed pull (no space, registry down) leaves the site as it is: .env goes back to the commit it runs
if ! sudo docker compose pull backend conversations newsroom media embedder qdrant frontend studio; then
  [[ -n "$OLD_TAG" ]] && set_tag "$OLD_TAG" && set_var FRONTEND_TAG "${OLD_FRONTEND_TAG:-$OLD_TAG}"
  echo "ERROR: could not pull the images of $SHA; nothing was restarted (IMAGE_TAG back to ${OLD_TAG:-unset})" >&2
  df -h / | tail -1
  exit 1
fi
# The web services swap: the new container answers before the old one stops, so a deploy has no gap (rolling.sh). One that does
# not come up leaves the old one serving and fails the deploy, so ci_deploy.sh puts the previous commit back the same way.
# The site (frontend) keeps its pages as long as its container lives (pages are remade only when they change, backend
# seo/rebuild.py), so a commit that leaves the site's code as it was keeps the running container: each image carries the git
# tree of frontend/ and shared/ it was built from (.github/workflows/images.yml, label avasetu.source).
SWAPS="backend frontend studio"
RUN_ID="$(sudo docker compose ps -q frontend 2>/dev/null | head -n1 || true)"
if [ -n "$RUN_ID" ]; then
  RUN_IMG="$(sudo docker inspect -f '{{.Config.Image}}' "$RUN_ID" 2>/dev/null || true)"
  RUN_SRC="$(sudo docker inspect -f '{{index .Config.Labels "avasetu.source"}}' "$RUN_ID" 2>/dev/null || true)"
  NEW_SRC="$(sudo docker image inspect -f '{{index .Config.Labels "avasetu.source"}}' "${RUN_IMG%:*}:$SHA" 2>/dev/null || true)"
  if [ -n "$RUN_SRC" ] && [ "$RUN_SRC" != "<no value>" ] && [ "$RUN_SRC" = "$NEW_SRC" ]; then
    set_var FRONTEND_TAG "${RUN_IMG##*:}"
    SWAPS="backend studio"
    echo "frontend: the site's code is unchanged ($RUN_SRC); the running site and its kept pages stay (${RUN_IMG##*:})"
  fi
fi
. ./rolling.sh
for svc in $SWAPS; do
  swap "$svc" || { echo "ERROR: $svc of $SHA did not come up; the site still runs the previous $svc" >&2; exit 1; }
done
# the rest are recreated in place (workers, embedder, qdrant); the swapped services already match and are left alone.
# A second "up -d" starts any service the first one left stopped (2026-10-15: a deploy left the backend down for ~3 minutes)
sudo docker compose up -d --no-build --remove-orphans || { echo 'first up failed, retrying'; sleep 10; sudo docker compose up -d --no-build; }
sleep 8
sudo docker compose up -d --no-build
# Caddy reads its Caddyfile through a single-file mount, which keeps the old file after the bundle replaces it: when the routes
# changed (2026-11-03: /studio and /join go to the studio container), recreate Caddy so it reads the new one (a second or two).
sudo docker compose exec -T caddy cat /etc/caddy/Caddyfile 2>/dev/null | cmp -s - Caddyfile \
  || { echo 'Caddyfile changed: recreating caddy'; sudo docker compose up -d --no-build --force-recreate --no-deps caddy; }
sudo docker compose ps
sudo docker image prune -a -f --filter until=72h >/dev/null || true
rm -f ~/pune-property.tgz
echo "IMAGE_TAG=$SHA"
