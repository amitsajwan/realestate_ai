import { promises as fs } from 'node:fs'
import path from 'node:path'
import { revalidatePath } from 'next/cache'
import { internalCaller } from '@/lib/site/internalGate'

/** `next build` makes the pages with no [segment] (/, /news, /posts, /projects/upcoming, ...) without their data, since the
 *  build has no API, and each is kept as made until it is remade. So deploy/gcp/rolling.sh asks here, before the new container
 *  takes visitors, for those pages to be remade on their next visit, then visits the main ones (2026-12-04: until then those pages
 *  were rendered on every visit instead, and sent `no-store`). Only the build's own pages: until 2026-12-23 this named every page,
 *  which would throw away the copies kept from the last container (cache-handler.js). The backend's page_rebuild loop then makes
 *  the rest one at a time. */
export async function POST(request: Request): Promise<Response> {
  if (!internalCaller(request)) return new Response('Not here.', { status: 403 })
  const manifest = JSON.parse(await fs.readFile(path.join(process.cwd(), '.next', 'prerender-manifest.json'), 'utf8'))
  const built = Object.keys(manifest.routes ?? {})
  for (const route of built) revalidatePath(route)
  return Response.json({ remade_on_next_visit: built.length })
}
