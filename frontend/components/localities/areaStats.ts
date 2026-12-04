/**
 * MahaRERA facts for an area page: GET /api/v1/public/areas/{slug}/stats (contract in docs/plan/pune-areas.md).
 * Server-side, revalidated like the other public data in lib/site/api.ts. Anything unexpected (outage, 404, 0 projects, a
 * malformed body) gives null and the page simply leaves the section out: it must never break or show an error.
 */
import { fixturesForced, serverApiBase, KEEP_S } from '@/lib/site/api'
import type { FacetLink } from '@/lib/site/facets'
import { placePath, type RegisterPlace } from '@/lib/site/register'
import { projectSlugOf } from '@/lib/site/paths'

export interface AreaStatsProject {
  name: string
  regno: string
  promoter?: string | null
  completion?: string | null // filed completion date, YYYY-MM-DD
  updated?: string | null // MahaRERA "Last Modified", YYYY-MM-DD: listed or updated, never "registered"
  url?: string | null
  /** Our own project page (/projects/<slug>), linked before MahaRERA. */
  page?: string | null
}

export interface AreaStats {
  area: { key: string; name: string; slug: string; tier: string }
  as_of: string
  projects: number
  completing: Array<{ year: number; projects: number }>
  /** projects registered with MahaRERA per year, the first year with one to as_of's, empty years as 0 ("How <area> grew") */
  registered: Array<{ year: number; projects: number }>
  units_total: number | null
  units_booked: number | null
  recent: AreaStatsProject[]
  source: string
  /** possession dates the builder moved (the city tracker only; backend areastats.pages.date_moves) */
  date_moves?: DateMoves | null
}

export interface DateMove { name: string; page: string | null; regno: string; months: number; from: string; to: string }
/** Among home projects still being built with both filed dates: how many the builder moved 3+ months later (net of MahaRERA's
 *  2026 blanket extension), how many changed by the extension alone, the median move and the biggest moves. */
export interface DateMoves { with_dates: number; moved: number; extension_only: number; median_months: number | null; biggest: DateMove[] }

const DAY_RE = /^\d{4}-\d{2}-\d{2}$/

/** The report's figures, kept only when they add up; null otherwise (the page then shows no row for the area). */
export function cleanDateMoves(raw: unknown): DateMoves | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  const n = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0
  if (!n(r.with_dates) || !n(r.moved) || !n(r.extension_only) || r.moved + r.extension_only > r.with_dates) return null
  const biggest = (Array.isArray(r.biggest) ? r.biggest : []).filter((b): b is DateMove => !!b && typeof b.name === 'string'
    && typeof b.regno === 'string' && n(b.months) && DAY_RE.test(b.from) && DAY_RE.test(b.to))
    .map((b) => ({ ...b, page: typeof b.page === 'string' && /^\/(?:projects|pune\/[a-z0-9-]+)\/[a-z0-9-]+$/.test(b.page) && !!projectSlugOf(b.page) ? b.page : null }))
  return { with_dates: r.with_dates, moved: r.moved, extension_only: r.extension_only,
    median_months: n(r.median_months) ? r.median_months : null, biggest }
}

const DAY = /^\d{4}-\d{2}-\d{2}$/
const count = (v: unknown): v is number => typeof v === 'number' && Number.isInteger(v) && v >= 0

/** Keeps only what the page can show truthfully; null when there is nothing to show. */
export function cleanAreaStats(raw: unknown, slug: string): AreaStats | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  const area = r.area as AreaStats['area'] | undefined
  if (!area || area.slug !== slug || !count(r.projects) || r.projects === 0 || typeof r.as_of !== 'string' || !DAY.test(r.as_of)) return null
  const completing = (Array.isArray(r.completing) ? r.completing : [])
    .filter((c): c is { year: number; projects: number } => !!c && count(c.year) && count(c.projects) && c.projects > 0)
    .sort((a, b) => a.year - b.year)
  // whole non-negative counts only, one per year, oldest first; a year after as_of's is a typo, not a registration
  const byYear = new Map<number, number>()
  for (const c of Array.isArray(r.registered) ? r.registered : []) {
    if (c && count(c.year) && c.year >= 2000 && c.year <= +r.as_of.slice(0, 4) && count(c.projects) && !byYear.has(c.year)) byYear.set(c.year, c.projects)
  }
  const registered = [...byYear].map(([year, projects]) => ({ year, projects })).sort((a, b) => a.year - b.year)
  const total = count(r.units_total) && r.units_total > 0 ? r.units_total : null
  const booked = count(r.units_booked) && total !== null && r.units_booked <= total ? r.units_booked : null
  const recent = (Array.isArray(r.recent) ? r.recent : [])
    .filter((p): p is AreaStatsProject => !!p && typeof p.name === 'string' && p.name.trim() !== '' && typeof p.regno === 'string')
    .slice(0, 5)
    .map((p) => ({ ...p, url: typeof p.url === 'string' && /^https:\/\/[a-z0-9.-]*maharera[a-z0-9.-]*\.gov\.in\//i.test(p.url) ? p.url : null,
      page: typeof p.page === 'string' && /^\/(?:projects|pune\/[a-z0-9-]+)\/[a-z0-9-]+$/.test(p.page) && !!projectSlugOf(p.page) ? p.page : null }))
  return {
    area, as_of: r.as_of, projects: r.projects, completing, registered,
    units_total: booked === null ? null : total, units_booked: booked,
    recent, source: typeof r.source === 'string' && r.source ? r.source : 'MahaRERA public records',
    date_moves: cleanDateMoves(r.date_moves),
  }
}

export async function getAreaStats(slug: string): Promise<AreaStats | null> {
  if (fixturesForced()) return null
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), 5000)
  try {
    const res = await fetch(serverApiBase() + '/api/v1/public/areas/' + encodeURIComponent(slug) + '/stats', {
      headers: { Accept: 'application/json' },
      next: { revalidate: KEEP_S },
      signal: ctrl.signal,
    })
    if (!res.ok) return null
    return cleanAreaStats(await res.json(), slug)
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

/** Where an area's counts lead: its project list and, per completion year, its "possession <year>" list. Only pages that
 *  exist get a link (a possession list lives only once the grow job made it live, so most years stay plain text), and each
 *  page gives its own count: the register's figure here also counts projects those lists leave out. */
export interface RecordLinks { all: string | null; years: Record<number, string> }

export function recordLinks(area: { key: string; slug: string }, places: RegisterPlace[], facets: FacetLink[]): RecordLinks {
  const place = places.find((p) => (p.key === area.key || p.slug === area.slug) && p.projects > 0)
  const years: Record<number, string> = {}
  for (const f of facets) {
    if (f.place === area.key && f.intent === 'all' && f.possession && !f.builder && !f.bhk && !f.budget
      && /^\/(?:pune|projects\/area)\/[a-z0-9-]+\/possession-\d{4}$/.test(f.path)) years[f.possession] = f.path
  }
  return { all: place ? placePath(place.slug) : null, years }
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** "2026-10-04" -> "4 October 2026" (no time zone surprises: the string is split, not parsed as a Date). */
export function longDate(day: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day || '')
  if (!m || +m[2] < 1 || +m[2] > 12) return ''
  return `${+m[3]} ${MONTHS[+m[2] - 1]} ${m[1]}`
}

export interface CityStats { asOf: string; areas: AreaStats[]; source: string }

// the last figures read in this process: a slow or failed read shows them rather than an empty page that asks to leave search
// (2026-11-01: /pune-maharera-tracker answered Googlebot noindex after one such read, as on 10-30)
let lastCity: CityStats | null = null

/** Every area's facts for the city tracker page: GET /api/v1/public/areas/stats. Areas with no projects are left out. When the
 *  API cannot be read, the last figures this process read; null in fixture mode or before any read has worked (also at build
 *  time, when no backend runs). */
export async function getCityStats(): Promise<CityStats | null> {
  if (fixturesForced()) return null
  try {
    const res = await fetch(serverApiBase() + '/api/v1/public/areas/stats', {
      headers: { Accept: 'application/json' },
      next: { revalidate: KEEP_S },
      signal: AbortSignal.timeout(8000),
    })
    const city = res.ok ? cleanCityStats(await res.json()) : null
    if (city) lastCity = city
    return city ?? lastCity
  } catch {
    return lastCity
  }
}

export function cleanCityStats(raw: unknown): CityStats | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  const areas = (Array.isArray(r.areas) ? r.areas : [])
    .map((a) => cleanAreaStats(a, (a as AreaStats | null)?.area?.slug ?? ''))
    .filter((a): a is AreaStats => a !== null)
  if (!areas.length) return null
  const asOf = areas.map((a) => a.as_of).sort().pop() as string
  return { asOf, areas, source: typeof r.source === 'string' && r.source ? r.source : 'MahaRERA public records' }
}
