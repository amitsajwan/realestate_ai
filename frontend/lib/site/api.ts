import { fixtureAgent, fixtureListing, fixtureListings } from './fixtures'
import type { AgentProfile, CatalogProject, ListingsPage, PropertyFactsView, PublicListing, PublicProject } from './types'
import { badStatus, failed, withRetry, type Got } from './retry'

// Server-side data access for the public site. Server components need an ABSOLUTE url:
// SITE_API_URL (server-only) > NEXT_PUBLIC_API_URL > http://localhost:8000.

export function serverApiBase(): string {
  const env = process.env.SITE_API_URL || process.env.NEXT_PUBLIC_API_URL || process.env.NEXT_PUBLIC_API_BASE_URL
  return (env || 'http://localhost:8000').replace(/\/+$/, '')
}

/** How long a kept public page (project, area, list, guide, research) and the reads it is made from last before a visit has it
 *  remade: a day. Not how fresh pages are: the backend's page_rebuild loop (backend/app/modules/seo/rebuild.py) has a page remade
 *  within minutes of its sitemap date moving, and once a night in any case, so a visit, a crawler's included, never waits on a
 *  render and never starts one (2026-12-04, docs/plan/seo-system.md section 11). A page is remade at the shortest of its own
 *  `revalidate` and its reads' windows, so every read of such a page uses this; pages repeat the number as a literal (Next
 *  reads `export const revalidate` at build time) and __tests__/site/page-caching.test.ts keeps them equal. */
export const KEEP_S = 86400
/** Agents' own pages and listings: an agent's edit shows within this. A kept page that reads them passes KEEP_S instead. */
const AGENT_S = 30

export const fixturesForced = (): boolean => process.env.SITE_USE_FIXTURES === '1'
const isDev = (): boolean => process.env.NODE_ENV !== 'production'

type Result<T> = Got<T>

/** Retried (./retry): while a deploy restarts the API the page waits for it, and a slow or failed call gets one more try: a slow
 *  page is better than an error page for buyers and for Google, which slows its crawl after 5xx answers. A 404 is final. */
async function getJson<T>(path: string, ms = 5000, keep = AGENT_S): Promise<Result<T>> {
  return withRetry(() => getJsonOnce<T>(path, ms, keep))
}

async function getJsonOnce<T>(path: string, ms: number, keep: number): Promise<Result<T>> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), ms)
  try {
    const res = await fetch(serverApiBase() + path, {
      headers: { Accept: 'application/json' },
      next: { revalidate: keep },
      signal: ctrl.signal,
    })
    if (res.status === 404) return { ok: false, notFound: true }
    if (!res.ok) return badStatus(res.status)
    return { ok: true, data: (await res.json()) as T }
  } catch (e) {
    return failed(e)
  } finally {
    clearTimeout(timer)
  }
}

/**
 * An outage (timeout, 5xx, network) must NOT look like "page not found": that would show buyers a wrong 404 and can
 * get the page dropped from Google. Only a genuine 404 from the API means not-found; anything else throws so the
 * error boundary renders a temporary-error page that is not cached as a 404.
 */
function unavailable(): never {
  throw new Error('Agent site data is temporarily unavailable')
}

/** True when an unreachable API in development should fall back to fixtures. */
const devFallback = (r: Result<unknown>): boolean => !r.ok && !r.notFound && isDev()

export async function getAgent(slug: string, keep = AGENT_S): Promise<AgentProfile | null> {
  if (fixturesForced()) return fixtureAgent(slug)
  const r = await getJson<AgentProfile>('/api/v1/agent/public/' + encodeURIComponent(slug), 5000, keep)
  if (r.ok) return r.data
  if (devFallback(r)) return fixtureAgent(slug)
  return r.notFound ? null : unavailable()
}

export async function getListings(slug: string, keep = AGENT_S): Promise<ListingsPage> {
  if (fixturesForced()) return fixtureListings(slug) || { items: [], total: 0 }
  const r = await getJson<ListingsPage>('/api/v1/public/agents/' + encodeURIComponent(slug) + '/listings?limit=60', 5000, keep)
  if (r.ok) return { items: r.data.items || [], total: r.data.total || 0 }
  if (devFallback(r)) return fixtureListings(slug) || { items: [], total: 0 }
  return r.notFound ? { items: [], total: 0 } : unavailable()
}

export async function getListing(slug: string, id: string): Promise<PublicListing | null> {
  if (fixturesForced()) return fixtureListing(slug, id)
  const r = await getJson<PublicListing>('/api/v1/public/listings/' + encodeURIComponent(id))
  if (r.ok) {
    // A listing must be shown only under its own agent's site.
    const owner = r.data.agent && r.data.agent.slug
    return owner && owner !== slug ? null : r.data
  }
  if (devFallback(r)) return fixtureListing(slug, id)
  return r.notFound ? null : unavailable()
}

/** Lookup used by the legacy /listings/:id share link so it can canonicalize to the owning agent page. */
export async function getListingById(id: string): Promise<PublicListing | null> {
  if (fixturesForced()) {
    for (const slug of ['demo', 'rohan-kulkarni-aundh']) {
      const listing = fixtureListing(slug, id)
      if (listing) return listing
    }
    return null
  }
  const r = await getJson<PublicListing>('/api/v1/public/listings/' + encodeURIComponent(id))
  if (r.ok) return r.data
  return r.notFound ? null : unavailable()
}

/** The agent's live builder projects (agentprojects module); empty for agents without any, or under fixtures. */
export async function getProjects(slug: string): Promise<PublicProject[]> {
  if (fixturesForced()) return []
  const r = await getJson<{ items: PublicProject[] }>('/api/v1/public/agents/' + encodeURIComponent(slug) + '/projects')
  if (r.ok) return r.data.items || []
  if (devFallback(r)) return []
  return r.notFound ? [] : unavailable()
}

export async function getProject(slug: string, project: string): Promise<PublicProject | null> {
  if (fixturesForced()) return null
  const r = await getJson<PublicProject>('/api/v1/public/agents/' + encodeURIComponent(slug) + '/projects/' + encodeURIComponent(project))
  if (r.ok) return r.data
  if (devFallback(r)) return null
  return r.notFound ? null : unavailable()
}

/** Real (never sample) listings in a locality across all public agents; empty on any outage so the page still renders. */
export async function getLocalityListings(locality: string): Promise<PublicListing[]> {
  if (fixturesForced()) return []
  const r = await getJson<ListingsPage>('/api/v1/public/localities/' + encodeURIComponent(locality) + '/listings?limit=12', 5000, KEEP_S)
  return r.ok ? r.data.items || [] : []
}

/** Best guess at the agent's city for the hero. */
export function agentCity(agent: AgentProfile, listings: PublicListing[]): string {
  if (agent.city) return agent.city
  if (listings.length) return listings[0].city
  return ''
}

export interface SitemapEntries {
  listings: Array<{ agent_slug: string; id: string; updated_at?: string | null; locality?: string | null; rera_no?: string | null; project_name?: string | null }>
  projects: Array<{ agent_slug: string; slug: string; updated_at?: string | null; rera_no?: string | null }>
}

/** Agent pages a search engine may index (the backend leaves out the demo agent, preview sites and samples). Never throws: an
 *  outage gives empty lists, so sitemap.xml still lists the fixed pages. */
export async function getSitemapEntries(keep = AGENT_S): Promise<SitemapEntries> {
  if (fixturesForced()) return { listings: [], projects: [] }
  const [l, p] = await Promise.all([
    getJson<{ items: SitemapEntries['listings'] }>('/api/v1/public/sitemap/listings', 5000, keep),
    getJson<{ items: SitemapEntries['projects'] }>('/api/v1/public/sitemap/projects', 5000, keep),
  ])
  return { listings: l.ok ? l.data.items : [], projects: p.ok ? p.data.items : [] }
}

/** Avasetu's shared project pages, optionally for one locality. Empty under fixtures or when the API is down (a list page then
 *  says there is nothing yet rather than failing). */
export async function getCatalog(locality?: string): Promise<CatalogProject[]> {
  if (fixturesForced()) return []
  const r = await getJson<{ items: CatalogProject[] }>('/api/v1/public/projects' + (locality ? '?locality=' + encodeURIComponent(locality) : ''), 5000, KEEP_S)
  return r.ok ? r.data.items : []
}

/** How long a project page waits for its own data before the temporary-error page (a 500). A busy API answered project pages in
 *  5 s or more while a crawl read the area lists, and 1 in 12 of them reached Google as a 500 (2026-11-08): a slow page is
 *  better than an error page, for buyers and for Google. Optional extras on the page keep their short wait. */
export const PAGE_DATA_MS = 15000

/** One shared project page, or null when there is no such project. An outage throws (see unavailable()). */
export async function getCatalogProject(slug: string): Promise<CatalogProject | null> {
  if (fixturesForced()) return null
  const r = await getJson<CatalogProject>('/api/v1/public/projects/' + encodeURIComponent(slug), PAGE_DATA_MS, KEEP_S)
  if (r.ok) return r.data
  if (r.notFound) return null
  return unavailable()
}

/** The verified facts we keep for a property, or null. Optional extra on a page: any failure just hides the box. */
export async function getPropertyFacts(q: { rera?: string | null; project?: string | null; locality?: string | null; listing?: string | null }): Promise<PropertyFactsView | null> {
  if (fixturesForced() || !(q.rera || q.project)) return null
  const p = new URLSearchParams()
  if (q.rera) p.set('rera', q.rera)
  if (q.project) p.set('project', q.project)
  if (q.locality) p.set('locality', q.locality)
  if (q.listing) p.set('listing', q.listing)   // that listing's own price sheet and photos, not the project's latest listing
  // a project page's facts are kept with the page; one listing's (an agent's page) follow the agent's edits
  const r = await getJson<PropertyFactsView>('/api/v1/public/property-facts?' + p.toString(), 5000, q.listing ? AGENT_S : KEEP_S)
  return r.ok ? r.data : null
}
