import { loadavg } from 'os'
import { NextResponse } from 'next/server'
import type { NextFetchEvent, NextRequest } from 'next/server'
import { LIST_SEGMENT, NOT_PROJECTS, OLD_PLACE_ROOT, PUNE_ROOT, placePath } from '@/lib/site/paths'
import { foldedInto } from '@/lib/site/placeHub'
import { LAUNCH_KEPT_PATHS, isLive, launchForHost } from '@/lib/site/launch'

/**
 * AI search visit log (backend app/modules/seo/aivisits.py, docs/plan/seo-system.md "AI search"): a page request that may be an AI
 * fetcher (ChatGPT-User, OAI-SearchBot, PerplexityBot, Bingbot ...) or a visitor from an AI answer (chatgpt.com, perplexity.ai,
 * utm_source=chatgpt.com), and from 2026-11-18 any other robot (Google's URL inspection, link previews, SEO tools, headless browsers,
 * scripts), is sent to the backend's /internal/seo/visit after the response, which keeps only what it recognises.
 * Never delays or changes the page; any failure is dropped. Ordinary visitors from Google or typed URLs are not sent at all.
 */
const MAYBE_AI_UA = /bot|gpt|perplexity|claude|crawler|spider|google-extended|meta-externalagent|cohere|mistral|duckassist/i
// robots that do not call themselves bots (owner, 2026-11-18: "we need such visits to understand if google crawler or something
// else is reading our site"): Google's URL inspection and other readers, link previews, headless browsers and scripts
const OTHER_ROBOT_UA = /inspectiontool|googleother|slurp|facebookexternalhit|whatsapp|lighthouse|headless|python|curl\/|wget|scrapy|go-http-client|okhttp|axios|node-fetch|java\//i

function ownHost(host: string | null, referer: string): boolean {
  try {
    return !!host && new URL(referer).host === host
  } catch {
    return true
  }
}

/** The backend's page_rebuild loop (backend app/modules/seo/rebuild.py), which remakes and reads pages: not a visit. */
export const REBUILD_UA = 'avasetu-rebuild'

export function shouldLog(ua: string, referer: string, host: string | null, utmSource: string | null): boolean {
  if (ua.startsWith(REBUILD_UA)) return false
  return MAYBE_AI_UA.test(ua) || OTHER_ROBOT_UA.test(ua) || !!utmSource || (!!referer && !ownHost(host, referer))
}

/** While the machine is busy, robots wait (2026-12-04: after a deploy the new site container keeps no pages, and the crawlers
 *  re-reading the site rendered every one of ~2,300 project pages cold: the CPU sat at 100% for hours). A robot then gets a 429
 *  with Retry-After, which crawlers read as "slow down", and comes back; the backend's page_rebuild loop warms the pages meanwhile
 *  at its own slow pace (same load mark, seo/rebuild.py LOAD_MAX). People are never turned away, nor are Google's crawlers
 *  (Search ranks by them and they read ~1 page a minute) or link previews (a person sharing a link), nor, from 2026-12-16, the
 *  readers behind AI answers and Bing (ANSWER_UA). SEO tools, training crawlers, scripts and the rest still wait. */
export const SHED_LOAD = 1.5
export const SHED_RETRY_S = 300
const NEVER_SHED_UA = /googlebot|google-inspectiontool|storebot-google|facebookexternalhit|whatsapp|twitterbot|linkedinbot|telegrambot|slackbot|discordbot|avasetu/i

/** Read a page because a person asked an assistant about it (ChatGPT-User), or build the search index those answers come from
 *  (OAI-SearchBot, Bingbot). ChatGPT sent 9 of the 25 leads in the week to 2026-12-16, more than Google, and a 429 here is an answer
 *  without us. They read little (about 600 of the day's 10,000 robot reads); Applebot reads more than twice that, so it still waits.
 *  The names are the "answer" and "search" ones of the backend's visit log (backend app/modules/seo/aivisits.py AGENTS). */
const ANSWER_UA = /chatgpt-user|oai-searchbot|perplexity-user|perplexitybot|claude-user|claude-searchbot|mistralai-user|duckassistbot|bingbot/i

/** robots.txt is how a robot learns the rules (and the deploy's readiness check reads it). /internal/* is the deploy and the rebuild
 *  loop (Caddy answers it 404 from outside): the deploy asks with curl, a robot's name, for the pages the build made without data to
 *  be remade, and it asks while the machine is at its busiest. It was told to come back later, so they stayed empty (2026-12-23). */
const alwaysAnswered = (path: string) => path === '/robots.txt' || path.startsWith('/internal/')

export function shedRobot(ua: string, load: number, path = ''): boolean {
  if (alwaysAnswered(path) || load <= SHED_LOAD || !ua || ua.startsWith(REBUILD_UA) || NEVER_SHED_UA.test(ua) || ANSWER_UA.test(ua)) return false
  return MAYBE_AI_UA.test(ua) || OTHER_ROBOT_UA.test(ua)
}

/** Every other robot has a pace, busy machine or not. On 2026-12-23 two robots nobody here gains from ("AwarioBot" and one that only
 *  says "crawler") made 21,000 of the day's 31,000 page reads. robots.txt asks the SEO tools to wait 10 seconds between reads
 *  (app/robots.ts); here that pace, counted per minute, holds for every robot by its name, except those in NEVER_SHED_UA and
 *  ANSWER_UA, and the search engines below (`searchbot`: Amazon's, Microsoft's and Exa's AI search all call their reader that). Past it: 429, and when to come back. */
export const ROBOT_READS_A_MINUTE = 6
const ENGINE_UA = /searchbot|exauser|applebot|yandex|duckduckbot|baiduspider|slurp|petalbot|seznam|youbot|yeti|googleother|adsbot-google|pinterestbot|lighthouse/i
const ROBOT_NAME = /[a-z0-9_.-]*(?:bot|crawler|spider)[a-z0-9_.-]*/i
const MAX_NAMES = 500   // names are the robots' own words, so there is a limit to how many are remembered
let minute = { at: 0, reads: new Map<string, number>() }

/** Counts this read; the seconds a robot past its pace should wait, else 0. */
export function overPace(ua: string, path = '', now = Date.now()): number {
  if (alwaysAnswered(path) || !ua || ua.startsWith(REBUILD_UA) || NEVER_SHED_UA.test(ua) || ANSWER_UA.test(ua) || ENGINE_UA.test(ua)) return 0
  const name = (ROBOT_NAME.exec(ua) ?? OTHER_ROBOT_UA.exec(ua) ?? MAYBE_AI_UA.exec(ua))?.[0].toLowerCase()
  if (!name || name.startsWith('cubot')) return 0   // a person (Cubot makes phones)
  const at = Math.floor(now / 60_000)
  if (minute.at !== at) minute = { at, reads: new Map() }
  const key = minute.reads.has(name) || minute.reads.size < MAX_NAMES ? name : 'every other name'
  const reads = (minute.reads.get(key) ?? 0) + 1
  minute.reads.set(key, reads)
  return reads > ROBOT_READS_A_MINUTE ? Math.max(1, Math.ceil(((at + 1) * 60_000 - now) / 1000)) : 0
}

function machineLoad(): number {
  try {
    return loadavg()[0]
  } catch {
    return 0
  }
}

export async function proxy(request: NextRequest, event: NextFetchEvent) {
  if (shedRobot(request.headers.get('user-agent') || '', machineLoad(), request.nextUrl.pathname)) {
    return new NextResponse('Busy; please come back in a few minutes.', { status: 429, headers: { 'Retry-After': String(SHED_RETRY_S) } })
  }
  const wait = overPace(request.headers.get('user-agent') || '', request.nextUrl.pathname)
  if (wait) {
    return new NextResponse('One page every 10 seconds, please.', { status: 429, headers: { 'Retry-After': String(wait) } })
  }
  logVisit(request, event)
  return route(request)
}

/** Area and project addresses (lib/site/paths.ts, owner 2026-12-04): `/pune/<place>/...` is served by the page code that has always
 *  served `/projects/area/<place>/...` and `/projects/<slug>`, and those old addresses answer 308 to the new ones, so Google moves
 *  its index and every old link (WhatsApp, posts, other sites) still lands on the page. */
/** The page route that serves a public address: `/pune/<place>[/<list>...]` is `/projects/area/<place>[/<list>...]`, and
 *  `/pune/<place>/<slug>[/...]` is `/projects/<slug>[/...]`; any other address serves itself. A page is kept (and remade, by
 *  app/internal/rebuild) under this route path, not the address it was asked by. route() rewrites by it. */
const PLAIN_PROJECTS = '/projects/all'   // app/projects/all: /projects without a filter, kept

export function routeOf(path: string): string {
  if (path === '/projects') return PLAIN_PROJECTS
  const pune = /^\/pune\/([a-z0-9-]+)(?:\/([a-z0-9-]+)((?:\/[a-z0-9-]+)*))?$/.exec(path)
  if (!pune) return path
  const [, place, first, rest = ''] = pune
  if (!first) return `${OLD_PLACE_ROOT}/${place}`
  if (LIST_SEGMENT.test(first)) return `${OLD_PLACE_ROOT}/${place}/${first}${rest}`
  return `/projects/${first}${rest}`
}

export async function route(request: NextRequest): Promise<NextResponse> {
  const url = request.nextUrl
  const path = url.pathname.replace(/\/+$/, '') || '/'
  const to = (p: string) => new URL(p + url.search, url.origin)   // the query goes along (src=whatsapp, utm_source)

  // a launch's own domain (lib/site/launch.ts) is that one page, answered there with 200 (owner, 2026-12-30): the launch page
  // once MahaRERA has registered the project, the information page until then. Any other address on it goes to its front
  const launch = launchForHost(request.headers?.get('host'))
  if (launch) {
    if (path === '/') return NextResponse.rewrite(to(isLive(launch) ? launch.path : launch.info.path))
    return LAUNCH_KEPT_PATHS.has(path) ? NextResponse.next() : NextResponse.redirect(to('/'), 307)
  }

  // a page folded into its place hub (lib/site/placeHub.ts) goes straight to the hub's section, from its old /projects/area/
  // address too, never through a second redirect; the query goes before the section's #
  const oldPlace = /^\/projects\/area\/([a-z0-9-]+)((?:\/[a-z0-9-]+)*)$/.exec(path)
  const folded = foldedInto(oldPlace ? placePath(oldPlace[1]) + oldPlace[2] : path)
  if (folded) {
    const [page, section] = folded.split('#')
    return NextResponse.redirect(new URL(page + url.search + (section ? '#' + section : ''), url.origin), 308)
  }
  if (oldPlace) return NextResponse.redirect(to(placePath(oldPlace[1]) + oldPlace[2]), 308)

  const pune = /^\/pune\/([a-z0-9-]+)(?:\/([a-z0-9-]+)((?:\/[a-z0-9-]+)*))?$/.exec(path)
  if (pune) {
    const [, place, first, rest = ''] = pune
    if (first && !LIST_SEGMENT.test(first)) {
      // a project: under the wrong place (it moved) or at a renamed slug, it goes to its one address
      const known = (await addresses())?.get(first)
      if (known && known !== `${PUNE_ROOT}/${place}/${first}`) return NextResponse.redirect(to(known + rest), 308)
    }
    return NextResponse.rewrite(to(routeOf(path)))
  }

  if (path === PLAIN_PROJECTS) return NextResponse.redirect(to('/projects'), 308)
  if (path === '/projects' && !url.search) return NextResponse.rewrite(to(PLAIN_PROJECTS))

  const oldProject = /^\/projects\/([a-z0-9-]+)((?:\/[a-z0-9-]+)*)$/.exec(path)
  if (oldProject && !NOT_PROJECTS.has(oldProject[1])) {
    const known = (await addresses())?.get(oldProject[1]) ?? await canonicalProjectPath(oldProject[1])
    if (known && known !== `/projects/${oldProject[1]}`) return NextResponse.redirect(to(known + oldProject[2]), 308)
  }
  return NextResponse.next()
}

/** An old slug may still resolve to a register page while missing from the address index. Use that page's canonical path.
 *  Answers, misses too, are kept FALLBACK_MS for up to FALLBACK_MAX slugs: robots ask for the same unknown /projects/<x> many times
 *  a day, and each ask was a backend read with a 3 s timer (2026-12-18). A failed read is not kept. */
export const FALLBACK_MS = 5 * 60 * 1000
export const FALLBACK_MAX = 2000
const fallback = new Map<string, { at: number; path: string | null }>()

async function canonicalProjectPath(slug: string): Promise<string | null> {
  const hit = fallback.get(slug)
  if (hit && Date.now() - hit.at < FALLBACK_MS) {
    fallback.delete(slug)   // most recently used last: the oldest is the first key
    fallback.set(slug, hit)
    return hit.path
  }
  let path: string | null = null
  try {
    const res = await fetch(`${apiBase()}/api/v1/public/register/projects/${encodeURIComponent(slug)}`, { signal: AbortSignal.timeout(3000) })
    if (!res.ok && res.status !== 404) return null   // an outage: ask again next time
    if (res.ok) {
      const body = await res.json() as { path?: unknown }
      path = typeof body.path === 'string' && body.path.startsWith('/') && !body.path.startsWith('//') ? body.path : null
    }
  } catch {
    return null
  }
  fallback.delete(slug)
  fallback.set(slug, { at: Date.now(), path })
  while (fallback.size > FALLBACK_MAX) fallback.delete(fallback.keys().next().value as string)
  return path
}

// slug -> address, from the backend (GET /public/register/addresses), kept ADDRESSES_MS. A failed read keeps the last good map (or
// none): an old address then renders where it is, with the canonical naming the new one, rather than failing.
const ADDRESSES_MS = 5 * 60 * 1000
let book: { at: number; map: Map<string, string> | null; loading: Promise<void> | null } = { at: 0, map: null, loading: null }

async function addresses(): Promise<Map<string, string> | null> {
  if (Date.now() - book.at > ADDRESSES_MS && !book.loading) {
    book.loading = fetch(`${apiBase()}/api/v1/public/register/addresses`, { signal: AbortSignal.timeout(3000) })
      .then(async (res) => {
        const body = res.ok ? ((await res.json()) as { addresses?: Record<string, string> }) : null
        if (body?.addresses) book.map = new Map(Object.entries(body.addresses))
      })
      .catch(() => undefined)
      .finally(() => { book = { ...book, at: Date.now(), loading: null } })
  }
  if (!book.map && book.loading) await book.loading   // the first request after a start waits for the map once
  return book.map
}

/** For tests: forget the map. */
export function resetAddresses(): void {
  book = { at: 0, map: null, loading: null }
  fallback.clear()
}

const apiBase = () => (process.env.SITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')

function logVisit(request: NextRequest, event: NextFetchEvent): void {
  // client-side navigations and prefetches are not page loads
  if (request.headers.get('rsc') || request.headers.get('next-router-prefetch') || request.headers.get('purpose') === 'prefetch') {
    return
  }
  const ua = request.headers.get('user-agent') || ''
  const referer = request.headers.get('referer') || ''
  const utm = request.nextUrl.searchParams.get('utm_source')
  if (shouldLog(ua, referer, request.headers.get('host'), utm)) {
    const base = (process.env.SITE_API_URL || 'http://localhost:8000').replace(/\/+$/, '')
    event.waitUntil(
      fetch(`${base}/internal/seo/visit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ua: ua.slice(0, 500), referer: referer.slice(0, 500), path: request.nextUrl.pathname.slice(0, 500), utm_source: utm?.slice(0, 80) ?? null }),
        signal: AbortSignal.timeout(2000),
      }).then(() => undefined, () => undefined),
    )
  }
}

export const config = {
  // pages, robots.txt and llms.txt; never the app's assets, images, the API or the sitemaps
  matcher: ['/((?!_next/|api/|uploads/|sitemaps/|.*\\.(?:png|jpe?g|gif|webp|avif|svg|ico|css|js|map|woff2?|ttf|xml|json)$).*)'],
}
