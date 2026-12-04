/**
 * A tracker's reference section (backend core/pune_infra, docs/plan/search-trends-2026-12.md T2-T4): our own map of the villages,
 * the site or the stations, how far our areas are, and our projects near it. What buyers search beside the news: "pune ring
 * road villages list", "ring road pune map", "purandar airport location map", "line 3 stations list" (Google Trends 2026-12-04).
 *
 * GET /api/v1/public/register/near-reference/{slug}   project pages near the places (areastats hubs.near_reference)
 */
import { AREA_CENTRES } from '@/lib/site/areaCentres'
import { PAGE_DATA_MS, serverApiBase, KEEP_S } from '@/lib/site/api'
import type { ActiveProject } from '@/lib/site/hubs'
import type { ReferencePoint } from './trackers'

export interface NearReference extends ActiveProject { path?: string; near: string }

const SLUG = /^[a-z0-9-]{2,80}$/

export async function getNearReference(slug: string): Promise<NearReference[]> {
  if (!SLUG.test(slug)) return []
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), PAGE_DATA_MS)
  try {
    const res = await fetch(`${serverApiBase()}/api/v1/public/register/near-reference/${slug}`, { next: { revalidate: KEEP_S }, signal: ctrl.signal })
    const data = res.ok ? await res.json() : []
    return Array.isArray(data) ? data.filter((r) => r && typeof r.slug === 'string' && typeof r.name === 'string') : []
  } catch {
    return []   // the section still shows its facts and map; only the project list is missing
  } finally {
    clearTimeout(timer)
  }
}

/** Straight-line distance in km (haversine). */
export function kmBetween(a: { lat: number; lng: number }, b: { lat: number; lng: number }): number {
  const r = (d: number) => (d * Math.PI) / 180
  const h = Math.sin(r(b.lat - a.lat) / 2) ** 2 + Math.cos(r(a.lat)) * Math.cos(r(b.lat)) * Math.sin(r(b.lng - a.lng) / 2) ** 2
  return 2 * 6371 * Math.asin(Math.sqrt(h))
}

/** Our areas' centres: the five checked by hand (areaCentres.ts) and the middles of the three drawn area maps' frames (backend
 *  areastats/areamap.py MAPS boxes: Kharadi, Upper Kharadi, Wagholi). */
export const OUR_AREAS: { slug: string; name: string; lat: number; lng: number }[] = [
  { slug: 'kharadi', name: 'Kharadi', lat: 18.551, lng: 73.948 },
  { slug: 'upper-kharadi', name: 'Upper Kharadi', lat: 18.56, lng: 73.9685 },
  { slug: 'wagholi', name: 'Wagholi', lat: 18.575, lng: 73.988 },
  { slug: 'lohegaon', name: 'Lohegaon', lat: AREA_CENTRES.lohegaon.lat, lng: AREA_CENTRES.lohegaon.lon },
  { slug: 'keshav-nagar', name: 'Keshav Nagar', lat: AREA_CENTRES['keshav-nagar'].lat, lng: AREA_CENTRES['keshav-nagar'].lon },
  { slug: 'hinjawadi', name: 'Hinjawadi', lat: AREA_CENTRES.hinjawadi.lat, lng: AREA_CENTRES.hinjawadi.lon },
  { slug: 'wakad', name: 'Wakad', lat: AREA_CENTRES.wakad.lat, lng: AREA_CENTRES.wakad.lon },
  { slug: 'baner', name: 'Baner', lat: AREA_CENTRES.baner.lat, lng: AREA_CENTRES.baner.lon },
]

/** How far each of our areas is from a point, nearest first, rounded to the km (a straight line, said so on the page). */
export function areaDistances(to: { lat: number; lng: number }): { slug: string; name: string; km: number }[] {
  return OUR_AREAS.map((a) => ({ slug: a.slug, name: a.name, km: Math.round(kmBetween(a, to)) })).sort((x, y) => x.km - y.km)
}

export interface Drawn { name: string; kind: string; status?: string; x: number; y: number; area?: boolean }

/** Where each place falls on a W x H drawing: an equirectangular frame around the placed points (and our areas when `withAreas`),
 *  with a margin, longitude scaled by the latitude's cosine so distances look right. Places without a position are left out. */
export function project(points: ReferencePoint[], W: number, H: number, withAreas = false, pad = 28): Drawn[] {
  const placed = points.filter((p) => p.lat !== undefined && p.lng !== undefined).map((p) => ({ ...p, lat: p.lat as number, lng: p.lng as number }))
  const areas = withAreas ? OUR_AREAS.map((a) => ({ name: a.name, kind: 'area', lat: a.lat, lng: a.lng, area: true })) : []
  const all = [...placed, ...areas]
  if (!all.length) return []
  const k = Math.cos((all.reduce((s, p) => s + p.lat, 0) / all.length) * Math.PI / 180)
  const xs = all.map((p) => p.lng * k), ys = all.map((p) => p.lat)
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const s = Math.min((W - 2 * pad) / Math.max(x1 - x0, 1e-6), (H - 2 * pad) / Math.max(y1 - y0, 1e-6))
  const ox = (W - s * (x1 - x0)) / 2, oy = (H - s * (y1 - y0)) / 2
  return all.map((p) => ({ name: p.name, kind: p.kind, status: (p as ReferencePoint).status, area: (p as { area?: boolean }).area,
    x: Math.round(ox + (p.lng * k - x0) * s), y: Math.round(H - (oy + (p.lat - y0) * s)) }))
}
