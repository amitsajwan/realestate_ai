import { getMarketingConfig } from '@/lib/marketing/config'
import { fetchNews } from '@/lib/news/data'
import { NEWS_SITEMAP_TIMEOUT_MS, newsSitemapXml } from '@/lib/news/sitemap'

// Built when Google asks (never at build time, when the API is not there); the news list itself is cached for a minute
export const dynamic = 'force-dynamic'
// made on each request, so its reads are too: the site's reads are kept a day for the kept pages (lib/site/api KEEP_S), and a
// sitemap read from them would not move when a page changes (the rebuild loop and IndexNow read it)
export const fetchCache = 'force-no-store'

/** The Google News sitemap: the stories of the last two days (lib/news/sitemap.ts). Named in robots.txt beside the index.
 *  When the news API cannot be read it answers 503 with Retry-After and no cache: an empty 200 (what it sent before, cached for
 *  five minutes) tells Google the site has no news, a 503 tells it to come back. */
export async function GET(): Promise<Response> {
  let res = await fetchNews(50, undefined, NEWS_SITEMAP_TIMEOUT_MS)
  if (!res.ok) res = await fetchNews(50, undefined, NEWS_SITEMAP_TIMEOUT_MS)
  if (!res.ok) {
    return new Response('News list unavailable, try again shortly.\n', {
      status: 503, headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Retry-After': '120', 'Cache-Control': 'no-store' } })
  }
  const xml = newsSitemapXml(getMarketingConfig().siteUrl, res.items)
  return new Response(xml, { headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=300' } })
}
