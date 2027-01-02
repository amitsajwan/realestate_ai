import type { MetadataRoute } from 'next'
import { getMarketingConfig } from '@/lib/marketing/config'
import { movedListed } from '@/lib/site/movedSitemap'

/** The signed-in app and one-off links stay out of search; everything public is crawlable. Three sitemaps: the index of every
 *  page, the Google News one with the last two days' stories (app/news-sitemap.xml), and the projects' videos from space
 *  (app/video-sitemap.xml). No `Host` line: Google ignores it and
 *  Search Console flags it; each page's canonical names the domain. */
export const PRIVATE_PATHS = [
  '/api/', '/studio', '/join', '/login', '/register', '/i/',
  '/dashboard', '/onboarding', '/profile', '/properties', '/analytics', '/social-publishing',
]

/** The home finder's filtered views (components/site/finder): area x size x budget x move-in x type x sort x view, each its own
 *  address, on /projects and on every agent's site. Each names the plain page as canonical, and its links are nofollow, yet
 *  Search Console (2026-12-04) knew ~41,000 addresses for ~6,600 real pages, the 403 list was all /agent/house-deal?... views,
 *  and 845 real pages (builders, area comparisons, guides, news) sat "Discovered, not crawled". The plain /projects and
 *  /agent/<slug>, and an agent's listing and project pages without a query, stay open. */
export const FINDER_FILTERS = ['/agent/*?', '/projects?']

/** Views made of other pages, in more combinations than a crawler could ever finish: a compare list of any 2-3 of ~1,900 projects.
 *  On 2026-11-29 crawlers walking them held the site's CPU at 100% until every page timed out; each project they show has its own
 *  page, open to every crawler. Caddy turns away the crawlers that ignore this (deploy/gcp/Caddyfile). */
/** Next.js's page data for a click inside the site (`?_rsc=`): Googlebot fetched one for every link it rendered, 39% of its requests
 *  in Search Console's Crawl stats (2026-12-04), and no index keeps them. Each page is whole as HTML, so Google renders it without
 *  them; Caddy already answers a robot's prefetch 403 (deploy/gcp/Caddyfile), and this keeps Google from asking at all. */
export const RSC_PAYLOADS = ['/*?_rsc=', '/*&_rsc=']

export const CRAWL_TRAPS = ['/*?*compare=', '/compare', ...FINDER_FILTERS, ...RSC_PAYLOADS]

/** Builders' brochures we keep (backend areastats/profile.brochure_file): a buyer gets one through the floor plans form, which
 *  makes an enquiry (owner 2026-12-11: "download button should get us the number"). The PDF is the builder's, so it is no page
 *  of ours for search either. */
export const BROCHURE_FILES = ['/uploads/*.pdf']

/** Crawlers that only collect text for model training: they bring no search visits and no citations, and on 2026-12-04 they made
 *  ~5,000 of the ~14,000 robot page loads by 07:00 while the site's CPU sat at 100%. The AI search and answer fetchers
 *  (OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot, Claude-User, Bingbot, Googlebot) stay open. Google-Extended is
 *  kept open too: it is a token, not a crawler, and Gemini's answers lean on it. */
export const TRAINING_ONLY = ['GPTBot', 'ClaudeBot', 'anthropic-ai', 'CCBot', 'meta-externalagent', 'Amazonbot', 'Bytespider', 'cohere-ai']

/** SEO tools' crawlers: on 2026-12-17 Ahrefs read 2,389 pages, Semrush 809 and Moz 163, against Google's 676. They are asked to
 *  wait 10 seconds between reads (they honour Crawl-delay; Google ignores it and is not in this group). Not shut out: the owner may
 *  use one of these tools. A robot follows only the most specific group naming it, so the group repeats the shared rules. */
export const SEO_TOOLS = ['AhrefsBot', 'SemrushBot', 'rogerbot', 'dotbot', 'MJ12bot']
export const SEO_TOOL_DELAY_S = 10

export default function robots(): MetadataRoute.Robots {
  const base = getMarketingConfig().siteUrl
  return {
    rules: [
      { userAgent: '*', allow: '/', disallow: [...PRIVATE_PATHS, ...CRAWL_TRAPS, ...BROCHURE_FILES] },
      { userAgent: SEO_TOOLS, allow: '/', disallow: [...PRIVATE_PATHS, ...CRAWL_TRAPS, ...BROCHURE_FILES], crawlDelay: SEO_TOOL_DELAY_S },
      { userAgent: TRAINING_ONLY, disallow: '/' },
    ],
    // the moved pages' old addresses too, while Google reads the move (lib/site/movedSitemap)
    sitemap: [`${base}/sitemap.xml`, `${base}/news-sitemap.xml`, `${base}/video-sitemap.xml`,
      ...(movedListed() ? [`${base}/sitemaps/moved.xml`] : [])],
  }
}
