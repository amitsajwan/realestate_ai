/** The words around a site visit: how it went, what stops them, and the buyer's own answer on WhatsApp (backend tracking/visitresult.py). */
import type { Stopping, VisitResult } from './types'

export const VISIT_RESULTS: Array<{ key: VisitResult; label: string }> = [
  { key: 'liked', label: 'Liked it' }, { key: 'thinking', label: 'Thinking about it' }, { key: 'not_for_me', label: 'Not for them' }, { key: 'missed', label: 'Did not come' },
]
export const STOPPING: Array<{ key: Stopping; label: string }> = [
  { key: 'price', label: 'Price' }, { key: 'location', label: 'Location' }, { key: 'size', label: 'Size or layout' }, { key: 'possession', label: 'Possession date' },
  { key: 'loan', label: 'Home loan' }, { key: 'family', label: 'Family has to agree' }, { key: 'comparing', label: 'Comparing projects' }, { key: 'other', label: 'Something else' },
]
export const resultWord = (r: VisitResult) => VISIT_RESULTS.find((x) => x.key === r)?.label ?? r
export const stoppingWord = (s: Stopping | null | undefined) => (s && STOPPING.find((x) => x.key === s)?.label) || ''

const SAID: Record<string, string> = { liked: 'Liked it', not_for_me: 'Not for me', missed: 'Could not come' }
/** "Liked it", or their own words in quotes. */
export const saidWord = (s: string) => SAID[s] ?? `“${s}”`
