#!/usr/bin/env bash
# Sourced by vm_update.sh (a deploy) and nightly_restart.sh (the weekly restart, Monday 04:00 IST), from deploy/gcp on the VM.
#
# swap <service>: replace a web container without a gap. A new container of the service starts beside the old one (compose
# --scale 2, with whatever image and settings .env names now), is asked until it answers and its main pages are warm, and only
# then is the old one stopped. Caddy proxies to the service's name, which Docker answers with every running container of it, and
# retries a refused connection for 30 s (Caddyfile lb_try_duration), so visitors move to the new one without an error.
# A new container that never answers is removed and the old one keeps serving: swap then returns 1.
#
# Only the stateless web services swap: backend, frontend, studio (no fixed host ports, no container_name). The worker roles, the
# embedder, qdrant and mongo are recreated in place as before; buyers never wait on them.

SWAP_WAIT_S="${SWAP_WAIT_S:-240}"

# where a service is asked whether it is ready, and the pages that are worth rendering once before it takes visitors
swap_probe() {
  case "$1" in
    backend)  echo "8000 /api/v1/health" ;;
    frontend) echo "3000 /robots.txt / /projects /news /pune/kharadi /pune/wagholi /pune/upper-kharadi" ;;
    studio)   echo "3000 /join" ;;
    *)        return 1 ;;
  esac
}

swap_ip() {
  sudo docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1" 2>/dev/null | head -c 64
}

swap_ready() {   # <ip> <port> <path>: the backend must say healthy, a site page must answer 200
  local body
  if [ "$3" = /api/v1/health ]; then
    body="$(curl -fsS -m 10 "http://$1:$2$3" 2>/dev/null)" && printf '%s' "$body" | grep -q '"healthy"'
  else
    # as the rebuild loop: a busy machine answers robots 429 (frontend proxy.ts shedRobot), and curl's own name is a robot's
    [ "$(curl -s -o /dev/null -w '%{http_code}' -m 30 -A avasetu-rebuild "http://$1:$2$3")" = 200 ]
  fi
}

swap() {
  local svc="$1" probe port first warm old new ip t
  probe="$(swap_probe "$svc")" || { echo "swap: $svc is not a web service" >&2; return 2; }
  read -r port first warm <<<"$probe"
  old="$(sudo docker compose ps -q "$svc" 2>/dev/null)"
  if [ -z "$old" ]; then
    echo "swap $svc: nothing running, starting it"
    sudo docker compose up -d --no-build --no-deps "$svc"
    return
  fi
  if [ "$(printf '%s\n' "$old" | wc -l)" -gt 1 ]; then   # a swap that was cut short: keep the newest, as a fresh start
    printf '%s\n' "$old" | head -n -1 | xargs -r sudo docker rm -f >/dev/null
    old="$(printf '%s\n' "$old" | tail -n1)"
  fi
  echo "swap $svc: starting a new container beside $(sudo docker inspect -f '{{.Name}}' "$old" | tr -d /)"
  sudo docker compose up -d --no-build --no-deps --no-recreate --scale "$svc=2" "$svc" >/dev/null
  new="$(sudo docker compose ps -q "$svc" | grep -v "^$old" | head -n1 || true)"   # vm_update.sh runs with pipefail
  [ -n "$new" ] || { echo "swap $svc: the new container did not start; the old one keeps serving" >&2; return 1; }
  ip="$(swap_ip "$new")"
  for ((t = 0; t < SWAP_WAIT_S; t += 3)); do
    swap_ready "$ip" "$port" "$first" && break
    sleep 3
  done
  if ! swap_ready "$ip" "$port" "$first"; then
    echo "swap $svc: the new container did not answer in ${SWAP_WAIT_S}s; removed, the old one keeps serving" >&2
    sudo docker logs --tail 30 "$new" 2>&1 | sed 's/^/  new: /' >&2
    sudo docker rm -f "$new" >/dev/null
    return 1
  fi
  # the site's pages made at build time have no data (the build has no API): have them remade before anyone sees them
  # (frontend app/internal/remake-built-pages), then render each warm page; a first visit to a remade page makes it
  # (the token when .env sets one, frontend lib/site/internalGate.ts; the user agent keeps these reads out of the visit log)
  local tok
  tok="$(grep -m1 '^SITE_INTERNAL_TOKEN=' .env 2>/dev/null | cut -d= -f2- || true)"
  [ "$svc" = frontend ] && curl -fsS -o /dev/null -m 10 --retry 3 --retry-all-errors -A avasetu-rebuild -X POST -H "X-Internal-Token: $tok" \
    "http://$ip:$port/internal/remake-built-pages" || true
  # the warm pages are made by the new release, not answered with the copy kept from the last one (frontend cache-handler.js)
  [ "$svc" = frontend ] && curl -fsS -o /dev/null -m 10 --retry 3 --retry-all-errors -A avasetu-rebuild -X POST -H "X-Internal-Token: $tok" -H 'Content-Type: application/json' \
    -d "{\"paths\":[$(printf '"%s",' $warm | sed 's/,$//')]}" "http://$ip:$port/internal/rebuild" || true
  for p in $warm; do curl -s -o /dev/null -m 60 -A avasetu-rebuild "http://$ip:$port$p" || true; done
  # a graceful stop: the old container finishes the requests it holds (up to 20 s) while new ones already reach the new one
  sudo docker stop -t 20 "$old" >/dev/null && sudo docker rm "$old" >/dev/null
  echo "swap $svc: now $(sudo docker inspect -f '{{.Name}}' "$new" | tr -d /) (ready after ~${t}s)"
}
