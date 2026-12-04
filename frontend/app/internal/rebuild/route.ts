import { revalidatePath } from 'next/cache'
import { internalCaller } from '@/lib/site/internalGate'
import { routeOf } from '@/proxy'

/** The backend's page_rebuild loop (backend app/modules/seo/rebuild.py) has pages remade here when their sitemap date moves, when
 *  they enter or leave the sitemap, and once a night. A page is kept under the route that serves it (proxy.ts routeOf:
 *  /pune/kharadi is kept as /projects/area/kharadi), so that is the path given to Next. revalidatePath expires the kept copy: the
 *  next request makes it again while it waits, which is why the loop asks for each page straight after, before a visitor does. */
const MAX_PATHS = 20
const PUBLIC_PATH = /^\/(?:[a-z0-9-]+(?:\/[a-z0-9-]+)*)?$/

/** When this process started: a new one keeps no pages, so the loop has them all made again. */
const STARTED = new Date().toISOString()

export async function GET(request: Request): Promise<Response> {
  if (!internalCaller(request)) return new Response('Not here.', { status: 403 })
  return Response.json({ started: STARTED })
}

export async function POST(request: Request): Promise<Response> {
  if (!internalCaller(request)) return new Response('Not here.', { status: 403 })
  const body = (await request.json().catch(() => null)) as { paths?: unknown } | null
  const paths = Array.isArray(body?.paths) ? body.paths : null
  if (!paths || paths.length === 0 || paths.length > MAX_PATHS
      || !paths.every((p): p is string => typeof p === 'string' && p.length <= 300 && PUBLIC_PATH.test(p))) {
    return Response.json({ error: `paths: 1 to ${MAX_PATHS} site addresses` }, { status: 400 })
  }
  // one page each, never a layout: a layout would expire every page under it at once
  const remade = [...new Set(paths.map(routeOf))]
  for (const p of remade) revalidatePath(p)
  return Response.json({ remade, started: STARTED })
}
