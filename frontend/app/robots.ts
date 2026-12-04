import type { MetadataRoute } from 'next'
import { getMarketingConfig } from '@/lib/marketing/config'

/** The signed-in app and one-off links stay out of search; everything public is crawlable. Three sitemaps: the index of every
 *  page, the Google News one with the last two days' stories (app/news-sitemap.xml), and the projects' videos from space
 *  (app/video-sitemap.xml). No `Host` line: Google ignores it and
 *  Search Console flags it; each page's canonical names the domain. */
export const PRIVATE_PATHS = [
  '/api/', '/studio', '/join', '/login', '/register', '/i/',
  '/dashboard', '/onboarding', '/profile', '/properties', '/analytics', '/social-publishing',
]

/** Views made of other pages, in more combinations than a crawler could ever finish: a compare list of any 2-3 of ~1,900 projects.
 *  On 2026-11-29 crawlers walking them held the site's CPU at 100% until every page timed out; each project they show has its own
 *  page, open to every crawler. Caddy turns away the crawlers that ignore this (deploy/gcp/Caddyfile). */
export const CRAWL_TRAPS = ['/*?*compare=', '/compare']

/** Crawlers that only collect text for model training: they bring no search visits and no citations, and on 2026-12-04 they made
 *  ~5,000 of the ~14,000 robot page loads by 07:00 while the site's CPU sat at 100%. The AI search and answer fetchers
 *  (OAI-SearchBot, ChatGPT-User, PerplexityBot, Claude-SearchBot, Claude-User, Bingbot, Googlebot) stay open. Google-Extended is
 *  kept open too: it is a token, not a crawler, and Gemini's answers lean on it. */
export const TRAINING_ONLY = ['GPTBot', 'ClaudeBot', 'anthropic-ai', 'CCBot', 'meta-externalagent', 'Amazonbot', 'Bytespider', 'cohere-ai']

export default function robots(): MetadataRoute.Robots {
  const base = getMarketingConfig().siteUrl
  return {
    rules: [
      { userAgent: '*', allow: '/', disallow: [...PRIVATE_PATHS, ...CRAWL_TRAPS] },
      { userAgent: TRAINING_ONLY, disallow: '/' },
    ],
    sitemap: [`${base}/sitemap.xml`, `${base}/news-sitemap.xml`, `${base}/video-sitemap.xml`],
  }
}
