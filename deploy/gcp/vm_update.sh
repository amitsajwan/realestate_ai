#!/usr/bin/env bash
# Runs ON THE VM, from the unpacked deploy/ bundle: point apps at the images of a commit, pull them and restart.
# Used by the automatic deploy (.github/workflows/deploy.yml, deploy/gcp/ci_deploy.sh) and by deploy.ps1 (no -Build), so both
# deploy the same way.
#   bash ~/app/deploy/gcp/vm_update.sh <sha> [app[=<sha>] ...]
# The three apps ship apart (owner, 2026-12-21: Studio and the site are released on their own):
#   backend   the api and the worker roles (IMAGE_TAG)
#   frontend  the public site (FRONTEND_TAG)
#   studio    Studio, /studio and /join (STUDIO_TAG)
# With no app named, all three move to <sha>. An app named alone moves to <sha>, app=<other sha> to another commit's images
# (rolling one app back), and an app not named keeps the images it runs.
# The tags live in deploy/gcp/images.tags, written into docker-compose.override.yml (which compose reads by itself), never in
# .env: the backend and the worker roles load all of .env as their environment, so a tag there would change their settings,
# and restart them, on every deploy of the site or Studio. The secrets in .env are kept as they are.
set -euo pipefail

usage() { echo "usage: vm_update.sh <40-character commit sha> [backend|frontend|studio[=<sha>] ...]" >&2; exit 2; }
is_sha() { [[ "$1" =~ ^[0-9a-f]{40}$ ]]; }
SHA="${1:-}"
is_sha "$SHA" || usage
shift
[ $# -gt 0 ] || set -- backend frontend studio

cd "$(dirname "$0")"   # deploy/gcp
test -f .env || { echo 'ERROR: deploy/gcp/.env missing on the VM'; exit 1; }

tag_var() { case "$1" in backend) echo IMAGE_TAG ;; frontend) echo FRONTEND_TAG ;; studio) echo STUDIO_TAG ;; esac; }
# the compose services that run each app's image
services() { case "$1" in backend) echo "backend conversations newsroom media embedder" ;; *) echo "$1" ;; esac; }

declare -A WANT=()
for arg in "$@"; do
  app="${arg%%=*}"
  sha="$SHA"; [[ "$arg" == *=* ]] && sha="${arg#*=}"
  [ -n "$(tag_var "$app")" ] && is_sha "$sha" || usage
  WANT[$app]="$sha"
done

TAGS=images.tags
TAG_KEYS='^(IMAGE_TAG|FRONTEND_TAG|STUDIO_TAG|DEPLOYED_SHA)='
get_in() { grep -m1 "^$2=" "$1" 2>/dev/null | cut -d= -f2 || true; }
get_var() { get_in "$TAGS" "$1"; }
REGISTRY="$(get_in .env IMAGE_REGISTRY)"
REGISTRY="${REGISTRY:-asia-south1-docker.pkg.dev/trader-502012/avasetu}"   # docker-compose.yml's default

# images.tags -> docker-compose.override.yml: each service's image at its app's tag
write_override() {
  local b f st svc
  b="$(get_var IMAGE_TAG)"; f="$(get_var FRONTEND_TAG)"; st="$(get_var STUDIO_TAG)"
  {
    echo "# Written by vm_update.sh from images.tags: which commit's images each app runs. Do not edit; redeploy instead."
    echo "services:"
    if [ -n "$b" ]; then for svc in $(services backend); do echo "  $svc: {image: \"$REGISTRY/backend:$b\"}"; done; fi
    if [ -n "$f" ]; then echo "  frontend: {image: \"$REGISTRY/frontend:$f\"}"; fi
    if [ -n "$st" ]; then echo "  studio: {image: \"$REGISTRY/studio:$st\"}"; fi
  } > docker-compose.override.yml.new
  mv docker-compose.override.yml.new docker-compose.override.yml
}
set_var() {
  { grep -v "^$1=" "$TAGS" 2>/dev/null || true; echo "$1=$2"; } > "$TAGS.new"
  mv "$TAGS.new" "$TAGS"
  write_override
}

# Once: the tags move out of .env (where deploys before 2026-12-21 kept them) into images.tags. "cat >" keeps the .env's
# permissions. This one change to .env restarts the backend's services once.
if [ ! -f "$TAGS" ]; then
  grep -E "$TAG_KEYS" .env > "$TAGS" || true
fi
if grep -qE "$TAG_KEYS" .env; then
  grep -vE "$TAG_KEYS" .env > /tmp/env.new || true
  cat /tmp/env.new > .env
  rm -f /tmp/env.new
fi

# What each app runs now. The site and Studio fell back to IMAGE_TAG while their own tag was unset, so both are written out
# before IMAGE_TAG moves: otherwise a backend-only deploy would carry them along.
declare -A OLD=()
OLD[backend]="$(get_var IMAGE_TAG)"
for app in frontend studio; do
  OLD[$app]="$(get_var "$(tag_var "$app")")"
  OLD[$app]="${OLD[$app]:-${OLD[backend]}}"
done
put_back() { for app in backend frontend studio; do [ -n "${OLD[$app]}" ] && set_var "$(tag_var "$app")" "${OLD[$app]}"; done; return 0; }
put_back
for app in "${!WANT[@]}"; do set_var "$(tag_var "$app")" "${WANT[$app]}"; done

sudo gcloud auth configure-docker asia-south1-docker.pkg.dev --quiet >/dev/null 2>&1 || true
# room for the new images first (2026-10-22: the disk was 97% full): images no container uses and the build cache. The images
# the apps run now are in use, so they stay, and a rollback to them needs no download.
df -h / | tail -1
sudo docker image prune -a -f >/dev/null || true
sudo docker builder prune -a -f >/dev/null 2>&1 || true
df -h / | tail -1
# Only images the VM does not have: an app kept on an older commit (its code unchanged) can be put back on it after the
# registry has dropped that tag.
# (Named here, not asked of "compose config --images <service>": that lists the services it depends on too, so the site's
# answer was the backend's image and its own was never pulled, 2026-12-21.)
PULL=""
for app in "${!WANT[@]}"; do
  sudo docker image inspect "$REGISTRY/$app:${WANT[$app]}" >/dev/null 2>&1 || PULL="$PULL $(services "$app")"
done
# a failed pull (no space, registry down) leaves everything as it is: the tags go back to what runs
# shellcheck disable=SC2086
if [ -n "$PULL" ] && ! sudo docker compose pull $PULL; then
  put_back
  echo "ERROR: could not pull the images of${PULL}; nothing was restarted, every app keeps what it ran" >&2
  df -h / | tail -1
  exit 1
fi

# The web services swap: the new container answers before the old one stops, so a deploy has no gap (rolling.sh). One that does
# not come up leaves the old one serving and fails the deploy, so ci_deploy.sh puts that app back the same way.
# An app whose code a commit left as it was keeps its running container: each image carries the git tree of its folder and
# shared/ it was built from (.github/workflows/images.yml, label avasetu.source). For the site that keeps its saved pages
# (they live as long as its container, backend seo/rebuild.py); for Studio, agents' open screens on the build they loaded; for
# the backend, the worker roles (a Studio-only or site-only push never cuts off a reel being drawn). The backend's api container
# stands for the worker roles: they always run the same IMAGE_TAG.
SWAPS=""
for app in backend frontend studio; do
  [ -n "${WANT[$app]:-}" ] || continue
  run_id="$(sudo docker compose ps -q "$app" 2>/dev/null | head -n1 || true)"
  if [ -n "$run_id" ]; then
    run_img="$(sudo docker inspect -f '{{.Config.Image}}' "$run_id" 2>/dev/null || true)"
    run_src="$(sudo docker inspect -f '{{index .Config.Labels "avasetu.source"}}' "$run_id" 2>/dev/null || true)"
    new_src="$(sudo docker image inspect -f '{{index .Config.Labels "avasetu.source"}}' "$REGISTRY/$app:${WANT[$app]}" 2>/dev/null || true)"
    if [ -n "$run_src" ] && [ "$run_src" != "<no value>" ] && [ "$run_src" = "$new_src" ]; then
      set_var "$(tag_var "$app")" "${run_img##*:}"
      # same code, but its compose settings changed (a new setting in .env or docker-compose.yml): still swap, or the
      # "up -d" below would recreate it in place, with a gap
      run_hash="$(sudo docker inspect -f '{{index .Config.Labels "com.docker.compose.config-hash"}}' "$run_id" 2>/dev/null || true)"
      new_hash="$(sudo docker compose config --hash "$app" 2>/dev/null | awk '{print $2}' || true)"
      if [ -n "$run_hash" ] && [ -n "$new_hash" ] && [ "$run_hash" != "$new_hash" ]; then
        echo "$app: its code is unchanged ($run_src) but its settings changed: swapping to a new container on ${run_img##*:}"
        SWAPS="$SWAPS $app"
        continue
      fi
      echo "$app: its code is unchanged ($run_src); the running container stays (${run_img##*:})"
      continue
    fi
  fi
  SWAPS="$SWAPS $app"
done
. ./rolling.sh
# An app that does not come up goes back to its previous tag too, so no later restart picks up the broken image, and
# the other apps still go on; the script then ends in failure.
# The backend swaps first: when it does not come up nothing else moves (the site and Studio stand on the API).
FAILED=""
for svc in $SWAPS; do
  swap "$svc" && continue
  if [ "$svc" = backend ]; then
    put_back
    echo "ERROR: the backend of ${WANT[backend]} did not come up; nothing moved, every app keeps what it ran" >&2
    exit 1
  fi
  set_var "$(tag_var "$svc")" "${OLD[$svc]}"
  FAILED="$FAILED $svc"
  echo "ERROR: $svc of ${WANT[$svc]} did not come up; it still runs its previous image (${OLD[$svc]})" >&2
done
# The rest are recreated in place when their image moved (workers, embedder: only with the backend); the swapped
# services already match and are left alone. A second "up -d" starts any service the first one left stopped (2026-10-15: a
# deploy left the backend down for ~3 minutes)
sudo docker compose up -d --no-build --remove-orphans || { echo 'first up failed, retrying'; sleep 10; sudo docker compose up -d --no-build; }
sleep 8
sudo docker compose up -d --no-build
# Caddy reads its Caddyfile through a single-file mount, which keeps the old file after the bundle replaces it: when the routes
# changed (2026-11-03: /studio and /join go to the studio container), recreate Caddy so it reads the new one (a second or two).
# A file Caddy cannot load (a name listed both there and in .env's REDIRECT_HOSTS, say) would take the whole site down, so
# it is checked first; a bad one is swapped back for the one Caddy is running, and the deploy says so.
running="$(mktemp)"
if ! sudo docker compose exec -T caddy cat /etc/caddy/Caddyfile >"$running" 2>/dev/null || ! cmp -s "$running" Caddyfile; then
  if sudo docker compose run --rm --no-deps -T caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile; then
    echo 'Caddyfile changed: recreating caddy'
    sudo docker compose up -d --no-build --force-recreate --no-deps caddy
  else
    [ ! -s "$running" ] || cat "$running" >Caddyfile
    echo 'ERROR: the new Caddyfile does not load: Caddy keeps the old one' >&2
    FAILED="$FAILED caddy"
  fi
fi
rm -f "$running"
sudo docker compose ps
sudo docker image prune -a -f --filter until=72h >/dev/null || true
rm -f ~/pune-property.tgz
# the commit whose deploy this was, apart from the images each app runs (ci_deploy.sh: a commit already live is not redeployed)
set_var DEPLOYED_SHA "$SHA"
for app in backend frontend studio; do v="$(tag_var "$app")"; echo "$v=$(get_var "$v")"; done
[ -z "$FAILED" ] || { echo "ERROR: did not come up:$FAILED" >&2; exit 1; }
