/**
 * The one possession-date status every project card says (audit 2026-12-11, P0): kept by the builder, moved by the builder,
 * passed, or no date yet. One rule (check.ts: checkState, monthsLater net of MahaRERA's 2026 extension), one set of words, so a
 * card can never say "date not moved" beside "date revised". MahaRERA's own extension is a note under "not moved by the
 * builder", never a move: the 4 months of Order 66/2026 are MahaRERA's, not the builder's (Majestique, 2026-12-11).
 */
import { checkState, extensionMonths, monthsLater as monthsLaterOf, type CheckState } from './check'
import { monthYear } from './register'

export interface DateStatusInput {
  /** the filed completion date now (a several-registration card: the earliest part's) */
  now?: string | null
  /** the date filed at registration */
  first?: string | null
  registeredOn?: string | null
  /** already worked out (net of MahaRERA's extension) when the dates themselves are not at hand; else worked out from them */
  monthsLater?: number | null
  /** a several-registration card: the latest part's date, which decides whether the whole project's date has passed */
  latest?: string | null
}

export interface DateStatus {
  state: Exclude<CheckState, 'dated'>
  label: string
  /** a second, smaller line: why, or what to ask */
  note: string | null
}

const months = (m: number) => `${m} month${m === 1 ? '' : 's'}`

/** null when there is nothing to say beyond the date itself (the date filed at registration is unknown). */
export function dateStatus(x: DateStatusInput, today = new Date()): DateStatus | null {
  const later = x.monthsLater !== undefined ? x.monthsLater : monthsLaterOf(x.now, x.first, x.registeredOn)
  const due = x.latest || x.now
  const state = checkState(due, later, today)
  switch (state) {
    case 'no_date': return { state, label: 'No date filed yet', note: null }
    case 'passed': return { state, label: `Was due ${monthYear(due)}`, note: 'Ask for the occupancy certificate' }
    case 'moved': return { state, label: x.first ? `Moved from ${monthYear(x.first)}` : `Moved ${months(later ?? 0)} later`, note: 'by the builder' }
    case 'unchanged': {
      // a few days later in the same month is no change at all, so no note either
      const ext = x.first && x.now && monthYear(x.now) !== monthYear(x.first) && x.now > x.first ? extensionMonths(x.now, x.registeredOn) : 0
      return { state, label: 'Date not moved by builder', note: ext ? `MahaRERA's 2026 order added ${months(ext)}` : null }
    }
    default: return null
  }
}
