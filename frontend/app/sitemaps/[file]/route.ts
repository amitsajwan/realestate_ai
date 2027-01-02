import { movedEntries } from '@/lib/site/movedSitemap'
import { sitemapGroups, urlsetXml } from '@/lib/site/sitemap'

export const dynamic = 'force-dynamic'
// made on each request, so its reads are too: the site's reads are kept a day for the kept pages (lib/site/api KEEP_S), and a
// sitemap read from them would not move when a page changes (the rebuild loop and IndexNow read it)
export const fetchCache = 'force-no-store'

const NAME = /^([a-z0-9]+(?:-[a-z0-9]+)*)\.xml$/

/** One sitemap of the index (/sitemap.xml): /sitemaps/core.xml, /sitemaps/area-kharadi.xml, ... */
export async function GET(_req: Request, { params }: { params: Promise<{ file: string }> }): Promise<Response> {
  const name = NAME.exec((await params).file)?.[1]
  // "moved" is the temporary list of old addresses, outside the index (lib/site/movedSitemap)
  const entries = name === 'moved' ? await movedEntries() : name ? (await sitemapGroups()).get(name) : undefined
  if (!entries?.length) return new Response('Not found', { status: 404 })
  return new Response(urlsetXml(entries), { headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=300' } })
}
