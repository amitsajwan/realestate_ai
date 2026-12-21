#!/usr/bin/env bash
# The automatic deploy (.github/workflows/deploy.yml), run on GitHub's machine after the images of a commit are built:
#   1. remembers what each app on the VM runs now (IMAGE_TAG, FRONTEND_TAG, STUDIO_TAG in deploy/gcp/images.tags),
#   2. copies deploy/ of the new commit to the VM and runs deploy/gcp/vm_update.sh there for the apps in APPS (pull, restart),
#   3. checks each app it moved: the API's health address, the site's home page, Studio's /join. An app that does not pass is
#      put back on its previous images alone, and the deploy fails, so the owner gets GitHub's failure email; the other apps
#      stay on the new commit. When the API fails, every app goes back (the site and Studio both stand on it).
# Needs (set once by deploy/gcp/ci_deploy_setup.ps1): an ssh key for the VM user in ~/.ssh/deploy_key, the VM's host key in
# ~/.ssh/known_hosts, and DEPLOY_SSH_USER, DEPLOY_SSH_HOST in the environment.
#   SHA=<commit> [APPS="backend frontend studio"] bash deploy/gcp/ci_deploy.sh
set -euo pipefail

: "${SHA:?SHA (the commit to deploy) is required}"
: "${DEPLOY_SSH_USER:?}"
: "${DEPLOY_SSH_HOST:?}"
REMOTE_DIR="${REMOTE_DIR:-app}"
HEALTH_URL="${HEALTH_URL:-https://avasetu.in/api/v1/health}"
SITE_URL="${SITE_URL:-${HEALTH_URL%%/api/*}/}"
# Studio's sign-in page, which Caddy sends to the studio container: its page names Studio's own assets (/studio-static)
STUDIO_URL="${STUDIO_URL:-${HEALTH_URL%%/api/*}/join}"
HEALTH_TRIES="${HEALTH_TRIES:-12}"
HEALTH_WAIT="${HEALTH_WAIT:-10}"
HEALTH_SETTLE="${HEALTH_SETTLE:-20}"
APPS="${APPS:-backend frontend studio}"
[[ "$SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "SHA must be a full 40-character commit" >&2; exit 2; }
for app in $APPS; do
  case "$app" in backend|frontend|studio) ;; *) echo "APPS takes backend, frontend and studio, not '$app'" >&2; exit 2 ;; esac
done
[ -n "${APPS// /}" ] || { echo "APPS is empty: nothing to deploy" >&2; exit 2; }
HERE="$(cd "$(dirname "$0")" && pwd)"

SSH_OPTS=(-i "$HOME/.ssh/deploy_key" -o IdentitiesOnly=yes -o UserKnownHostsFile="$HOME/.ssh/known_hosts" -o StrictHostKeyChecking=yes -o ConnectTimeout=20 -o ServerAliveInterval=15)
TARGET="$DEPLOY_SSH_USER@$DEPLOY_SSH_HOST"
# shellcheck disable=SC2029  # the commands are built here on purpose (sha and folder are checked above)
vm() { ssh "${SSH_OPTS[@]}" "$TARGET" "$@"; }

# Copy deploy/ of one commit to the VM and run vm_update.sh with the rest of the arguments (apps, each with its commit). The
# bundle always carries this checkout's vm_update.sh: an older commit's does not know one app from another, and a rollback must
# still work.
ship() {
  local bundle_sha="$1" bundle dir
  shift
  bundle="$(mktemp --suffix=.tgz)"
  dir="$(mktemp -d)"
  git archive "$bundle_sha" deploy | tar x -C "$dir"
  cp "$HERE/vm_update.sh" "$dir/deploy/gcp/vm_update.sh"
  cp "$HERE/rolling.sh" "$dir/deploy/gcp/rolling.sh"
  tar czf "$bundle" -C "$dir" deploy
  rm -rf "$dir"
  scp "${SSH_OPTS[@]}" "$bundle" "$TARGET:pune-property.tgz"
  rm -f "$bundle"
  vm "set -e; mkdir -p $REMOTE_DIR; tar xzf ~/pune-property.tgz -C $REMOTE_DIR; bash $REMOTE_DIR/deploy/gcp/vm_update.sh $bundle_sha $*"
}

# Each app's check. Studio's only for a commit that has Studio as its own app (studio/, 2026-11-03).
app_ok() {
  local body
  case "$1" in
    backend)
      body="$(curl -fsS --max-time 15 "$HEALTH_URL" 2>/dev/null || true)"
      jq -e '.status == "healthy"' >/dev/null 2>&1 <<<"$body" ;;
    frontend)
      # the user agent the page rebuild uses (rolling.sh): kept out of the visit log, never shed as a robot
      [ "$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 -A avasetu-rebuild "$SITE_URL")" = 200 ] ;;
    studio)
      git cat-file -e "$2:studio/Dockerfile" 2>/dev/null || return 0
      curl -fsS --max-time 15 "$STUDIO_URL" 2>/dev/null | grep -q '/studio-static/_next/' ;;
  esac
}

# failing <app=sha ...>: asks each app until it passes or the tries run out, and prints the apps that never passed
failing() {
  local left=("$@") next pair i
  sleep "$HEALTH_SETTLE"
  for ((i = 1; i <= HEALTH_TRIES && ${#left[@]} > 0; i++)); do
    next=()
    for pair in "${left[@]}"; do app_ok "${pair%%=*}" "${pair#*=}" || next+=("$pair"); done
    left=("${next[@]+"${next[@]}"}")
    [ ${#left[@]} -eq 0 ] || sleep "$HEALTH_WAIT"
  done
  for pair in "${left[@]+"${left[@]}"}"; do echo "${pair%%=*}"; done
}

# a failed connection stops here, before anything on the VM changed
# images.tags since 2026-12-21; before that the tags were in .env (vm_update.sh moves them on its first run)
TAGS="$(vm "cd $REMOTE_DIR/deploy/gcp && grep -hE '^(IMAGE_TAG|FRONTEND_TAG|STUDIO_TAG|DEPLOYED_SHA)=' images.tags .env 2>/dev/null || true")" \
  || { echo "::error::Cannot reach $TARGET over ssh: nothing was changed"; exit 1; }
tag_of() { grep -m1 "^$1=" <<<"$TAGS" | cut -d= -f2 | tr -d '[:space:]' || true; }
declare -A PREV=()
PREV[backend]="$(tag_of IMAGE_TAG)"
PREV[frontend]="$(tag_of FRONTEND_TAG)"; PREV[frontend]="${PREV[frontend]:-${PREV[backend]}}"
PREV[studio]="$(tag_of STUDIO_TAG)"; PREV[studio]="${PREV[studio]:-${PREV[backend]}}"
echo "The VM runs backend ${PREV[backend]:-unknown}, site ${PREV[frontend]:-unknown}, Studio ${PREV[studio]:-unknown}; deploying $SHA to: $APPS"
# the commit last deployed (vm_update.sh writes it; an app whose code did not change keeps an older tag)
LIVE="$(tag_of DEPLOYED_SHA)"; LIVE="${LIVE:-${PREV[backend]}}"
if [[ "$LIVE" == "$SHA" ]]; then
  if [[ -n "${SKIP_IF_LIVE:-}" ]]; then echo "::notice::Already on $SHA: nothing to do"; exit 0; fi
  echo "Already on $SHA: restarting it anyway"
fi

# vm_update.sh ends in failure when an app did not come up (it is left on its previous images) or the bundle could not be
# shipped; the checks still run, so the deploy says which apps are healthy, and then it fails.
SHIPPED=1
# shellcheck disable=SC2086
ship "$SHA" $APPS || { SHIPPED=""; echo "::error::vm_update.sh did not finish for $SHA (see above)"; }
CHECK=()
for app in $APPS; do CHECK+=("$app=$SHA"); done
mapfile -t BAD < <(failing "${CHECK[@]}")
if [ ${#BAD[@]} -eq 0 ]; then
  if [ -n "$SHIPPED" ]; then echo "::notice::Deployed $SHA ($APPS): healthy"; exit 0; fi
  echo "::error::Every app answers, but not every app moved to $SHA (see vm_update.sh above). Fix it and push again."
  exit 1
fi
echo "::error::$SHA did not pass the check of: ${BAD[*]}"

# Put back what failed: every app when the API did, otherwise only the apps that failed, on the new commit's deploy files.
BACK=()
if [[ " ${BAD[*]} " == *" backend "* ]]; then BACK=($APPS); else BACK=("${BAD[@]}"); fi
ARGS=()
for app in "${BACK[@]}"; do
  [[ "${PREV[$app]}" =~ ^[0-9a-f]{40}$ ]] || { echo "::error::No previous images for $app to go back to ('${PREV[$app]}'): it needs a look now."; continue; }
  ARGS+=("$app=${PREV[$app]}")
done
[ ${#ARGS[@]} -gt 0 ] || exit 1
BUNDLE="$SHA"; [[ " ${BACK[*]} " == *" backend "* ]] && BUNDLE="${PREV[backend]}"
echo "Putting back: ${ARGS[*]}"
if ship "$BUNDLE" "${ARGS[@]}"; then
  mapfile -t STILL < <(failing "${ARGS[@]}")
  if [ ${#STILL[@]} -eq 0 ]; then
    echo "::error::Put back ${ARGS[*]} (healthy). Fix $SHA and push again."
  else
    echo "::error::After putting back, ${STILL[*]} still fails its check: it needs a look now."
  fi
else
  echo "::error::Putting back ${ARGS[*]} did not finish: the site needs a look now."
fi
exit 1
