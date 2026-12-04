import { revalidatePath } from 'next/cache'
import { internalCaller } from '@/lib/site/internalGate'

/** `next build` makes the pages with no [segment] (/, /news, /posts, /projects/upcoming, ...) without their data, since the
 *  build has no API, and each is kept as made until it is remade. So deploy/gcp/rolling.sh asks here, before the new container
 *  takes visitors, for every page to be remade on its next visit, then visits the main ones (2026-12-04: until then those pages
 *  were rendered on every visit instead, and sent `no-store`). A new container keeps nothing else, so nothing is lost; the
 *  backend's page_rebuild loop then makes the rest one at a time. Only on a fresh container: on one that has kept pages, this
 *  would have every one of them made again on its next visit at once. */
export async function POST(request: Request): Promise<Response> {
  if (!internalCaller(request)) return new Response('Not here.', { status: 403 })
  revalidatePath('/', 'layout')
  return Response.json({ remade_on_next_visit: 'every page' })
}
