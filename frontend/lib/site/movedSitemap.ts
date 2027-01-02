/**
 * The temporary sitemap of moved addresses (/sitemaps/moved.xml, ranked plan of 2 Jan 2027, idea 5): the old /projects/... and
 * /guides/... addresses Google still shows. Reading them again shows Google their 308 to /pune/... sooner. Google asks for this
 * list during a move and to drop it after (developers.google.com, "Site moves with URL changes"), so it ends on MOVED_UNTIL.
 * It is not in the sitemap index, which lists only final addresses; robots.txt names it while it lasts.
 */
import { getMarketingConfig } from '@/lib/marketing/config'
import { serverApiBase } from './api'
import { foldedInto } from './placeHub'
import { projectPath } from './paths'
import { getRegisterProjects } from './register'
import type { SitemapEntry } from './sitemap'

export const MOVED_UNTIL = '2027-04-01'
export const movedListed = (now: Date = new Date()): boolean => now.toISOString().slice(0, 10) < MOVED_UNTIL

/** Only addresses that do answer 308: every old area address, a guide folded into its place, and a register project that has a
 *  place. An address still served where it is must not be listed as moved. */
export async function movedEntries(now: Date = new Date()): Promise<SitemapEntry[]> {
  if (!movedListed(now)) return []
  let paths: string[]
  try {
    const res = await fetch(serverApiBase() + '/api/v1/public/moved-addresses', { cache: 'no-store', signal: AbortSignal.timeout(8000) })
    if (!res.ok) return []
    const data = (await res.json()) as { paths?: unknown }
    paths = Array.isArray(data.paths) ? data.paths.filter((p): p is string => typeof p === 'string' && /^\/[a-z0-9/-]+$/.test(p)) : []
  } catch {
    return []
  }
  const register = await getRegisterProjects(undefined, true)
  const placed = new Set(register.filter((r) => projectPath(r) !== `/projects/${r.slug}`).map((r) => r.slug))
  const moved = (p: string) => p.startsWith('/projects/area/') || (p.startsWith('/guides/') && !!foldedInto(p))
    || placed.has(/^\/projects\/([a-z0-9-]+)(\/[a-z0-9-]+)*$/.exec(p)?.[1] ?? '')
  const base = getMarketingConfig().siteUrl
  return paths.filter(moved).map((p) => ({ url: base + p }))
}
