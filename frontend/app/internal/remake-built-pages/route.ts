import { revalidatePath } from 'next/cache'

/** `next build` makes the pages with no [segment] (/, /news, /posts, /projects/upcoming, ...) without their data, since the
 *  build has no API, and each is kept as made until it is remade. So deploy/gcp/rolling.sh asks here, before the new container
 *  takes visitors, for every page to be remade on its next visit, then visits the main ones (2026-12-04: until then those pages
 *  were rendered on every visit instead, and sent `no-store`). A new container keeps nothing else, so nothing is lost. */

// the container's own address (rolling.sh calls http://<container ip>:3000); a visitor comes through Caddy, which passes the
// site's name as Host (Next adds X-Forwarded-For to every request, so that header tells nothing)
const OWN_ADDRESS = /^(?:\d{1,3}(?:\.\d{1,3}){3}|localhost)(?::\d+)?$/

/** Only the deploy's own request, made to the container's address. */
export async function POST(request: Request): Promise<Response> {
  if (!OWN_ADDRESS.test(request.headers.get('host') ?? '')) return new Response('Not here.', { status: 403 })
  revalidatePath('/', 'layout')
  return Response.json({ remade_on_next_visit: 'every page' })
}
