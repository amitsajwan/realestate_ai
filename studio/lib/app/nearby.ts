/** Projects near the one a lead is about: how a distance and the sizes read, and the words that go into the reply box. */
import { siteUrl } from '@shared/brand'
import type { NearbyProject } from './types'

/** "400 m", "1.2 km"; '' when the distance is not known. */
export function distanceText(km: number | null | undefined): string {
  if (km == null || !isFinite(km)) return ''
  const metres = Math.round(km * 10) * 100
  return metres < 1000 ? `${Math.max(metres, 100)} m` : `${Number(km.toFixed(1))} km`
}

export function sizesText(bhk: NearbyProject['bhk']): string {
  const s = Array.isArray(bhk) ? bhk.join(', ') : (bhk ?? '').trim()
  return s && /^[\d.,\s/&-]+$/.test(s) ? `${s} BHK` : s
}

/** The page's full address: a buyer cannot open "/pune/kharadi/x" from a chat. */
export function fullUrl(url: string): string {
  return url.startsWith('/') ? siteUrl() + url : url
}

/** What "Send to buyer" puts in the reply box: the project's name and its page. The person reads it and presses Send. */
export function shareText(p: Pick<NearbyProject, 'name' | 'area' | 'url'>): string {
  const area = p.area && !p.name.toLowerCase().includes(p.area.toLowerCase()) ? `, ${p.area}` : ''
  return `${p.name}${area}\n${fullUrl(p.url)}`
}

/** `text` after what the person already typed: a project is added to their message, never written over it. */
export function addToDraft(draft: string | undefined, text: string): string {
  const had = (draft ?? '').trimEnd()
  return had ? `${had}\n\n${text}` : text
}
