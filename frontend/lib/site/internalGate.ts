import { timingSafeEqual } from 'crypto'

/** Who may call the site's internal endpoints (app/internal/*): only the deploy and the backend's page_rebuild loop. Three gates:
 *  - Caddy answers /internal/* with a 404, so no request from outside reaches them (deploy/gcp/Caddyfile);
 *  - the request names the container by its address (http://<container ip>:3000), never the site's name, which every request
 *    through Caddy carries (Next adds X-Forwarded-For to every request, so that header tells nothing);
 *  - when SITE_INTERNAL_TOKEN is set (deploy/gcp/.env, the frontend and newsroom containers), the same token in
 *    X-Internal-Token. A remake costs a render, so these endpoints would otherwise be a way to load the CPU. */
const OWN_ADDRESS = /^(?:\d{1,3}(?:\.\d{1,3}){3}|localhost)(?::\d+)?$/

export function internalCaller(request: Request): boolean {
  if (!OWN_ADDRESS.test(request.headers.get('host') ?? '')) return false
  const want = (process.env.SITE_INTERNAL_TOKEN || '').trim()
  if (!want) return true
  const got = Buffer.from(request.headers.get('x-internal-token') ?? '')
  const need = Buffer.from(want)
  return got.length === need.length && timingSafeEqual(got, need)
}
