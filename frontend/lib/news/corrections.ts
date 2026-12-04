import { dontCacheThisRender } from '@/lib/site/noCacheOnError'
import { fixturesForced, serverApiBase } from '@/lib/site/api'
import { FIXTURE_CORRECTIONS } from './fixtures'

/** One correction in the log, as GET /api/v1/public/news/corrections returns it: the story it was made to and what changed. */
export interface CorrectionEntry { id: string; slug: string; headline: string; date: string; text: string }

export type CorrectionsResult = { ok: true; items: CorrectionEntry[] } | { ok: false; items: [] }

const str = (v: unknown): string => (typeof v === 'string' ? v.trim() : '')

/** Keep only rows with words and a story to point at; a slug that is not a plain address is dropped, so no row becomes a bad link.
 *  `slug` falls back to `id` (the story's address either way). */
export function cleanCorrectionsLog(raw: unknown): CorrectionEntry[] {
  const rows = Array.isArray(raw) ? raw : raw && typeof raw === 'object' && Array.isArray((raw as { items?: unknown }).items) ? (raw as { items: unknown[] }).items : []
  return rows.flatMap((x): CorrectionEntry[] => {
    const o = x as Record<string, unknown>
    if (!o || typeof o !== 'object') return []
    const slug = str(o.slug) || str(o.id)
    const text = str(o.text)
    if (!text || !/^[A-Za-z0-9-]+$/.test(slug)) return []
    return [{ id: str(o.id) || slug, slug, headline: str(o.headline), date: str(o.date), text }]
  })
}

/** The corrections log, cached 60 s. An outage is ok:false (the page says the log is not loading), never an empty log. */
export async function fetchCorrections(): Promise<CorrectionsResult> {
  if (fixturesForced()) return { ok: true, items: FIXTURE_CORRECTIONS }
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), 4000)
  try {
    const res = await fetch(`${serverApiBase()}/api/v1/public/news/corrections`, { headers: { Accept: 'application/json' }, next: { revalidate: 60 }, signal: ctrl.signal })
    // the endpoint is new (2026-11-28): until the backend has it, a 404 means no log yet, not an outage
    if (res.status === 404) return { ok: true, items: [] }
    if (!res.ok) { await dontCacheThisRender(); return { ok: false, items: [] } }
    return { ok: true, items: cleanCorrectionsLog(await res.json()) }
  } catch {
    await dontCacheThisRender()
    return { ok: false, items: [] }
  } finally {
    clearTimeout(timer)
  }
}
