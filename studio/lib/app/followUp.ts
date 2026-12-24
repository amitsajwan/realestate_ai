/** The follow-up a person sets on a lead: the ready times, a date and time of their own, and how the next one reads. */
import { utcMs } from './leads'
import { isClosed } from './stages'
import type { Lead } from './types'

export interface QuickTime { key: 'today' | 'tomorrow' | 'days3' | 'week'; label: string; iso: string }

/** The day `days` from now at `hour`, on this phone's clock. */
function at(now: Date, days: number, hour: number): Date {
  const d = new Date(now)
  d.setDate(d.getDate() + days)
  d.setHours(hour, 0, 0, 0)
  return d
}

/** Today 6 pm (only while it is still ahead), tomorrow, in 3 days and next week at 10 am. */
export function quickTimes(now: Date = new Date()): QuickTime[] {
  const six = at(now, 0, 18)
  return [
    // a minute to spare: a reminder in the past is refused
    ...(six.getTime() - now.getTime() > 60_000 ? [{ key: 'today' as const, label: 'Today 6 pm', iso: six.toISOString() }] : []),
    { key: 'tomorrow', label: 'Tomorrow 10 am', iso: at(now, 1, 10).toISOString() },
    { key: 'days3', label: 'In 3 days', iso: at(now, 3, 10).toISOString() },
    { key: 'week', label: 'Next week', iso: at(now, 7, 10).toISOString() },
  ]
}

const two = (n: number) => String(n).padStart(2, '0')

/** A datetime-local value ("2026-12-24T17:30") for a moment, on this phone's clock. */
export function toLocalInput(d: Date): string {
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}`
}

/** A datetime-local value as the moment it means on this phone's clock, or why it cannot be used. */
export function fromLocalInput(value: string, now: Date = new Date()): { iso?: string; error?: string } {
  // spelled out, not new Date(value): the parts are this phone's clock whatever the browser makes of a zoneless string
  const m = /^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d)/.exec(value)
  if (!m) return { error: 'Pick a date and a time.' }
  const d = new Date(+m[1], +m[2] - 1, +m[3], +m[4], +m[5])
  if (isNaN(d.getTime())) return { error: 'Pick a date and a time.' }
  if (d.getTime() <= now.getTime()) return { error: 'That time has passed. Pick a later one.' }
  return { iso: d.toISOString() }
}

/** "today, 6:00 pm", "tomorrow, 10:00 am", "Thu 24 Dec, 5:30 pm": a time of a follow-up, on this phone's clock. */
export function whenText(iso: string | null | undefined, now: Date = new Date()): string {
  const ms = utcMs(iso)
  if (isNaN(ms)) return ''
  const d = new Date(ms)
  const clock = d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true }).toLowerCase()
  const same = (o: Date) => o.toDateString() === d.toDateString()
  if (same(now)) return `today, ${clock}`
  if (same(at(now, 1, 12))) return `tomorrow, ${clock}`
  if (same(at(now, -1, 12))) return `yesterday, ${clock}`
  return `${d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }).replace(',', '')}, ${clock}`
}

/** The same for a phone's one line: "today 6:00 pm", "24 Dec 5:30 pm"; once it has passed the day is enough ("yesterday"). */
export function shortWhen(iso: string, overdue: boolean, now: Date = new Date()): string {
  const [day, clock] = whenText(iso, now).replace(/^[A-Z][a-z]{2} /, '').split(', ')
  return overdue && day !== 'today' ? day : [day, clock].filter(Boolean).join(' ')
}

/** "Thu 24 Dec, 10:00 am", named by its date even when it is today or tomorrow. */
export function dateText(iso: string): string {
  return whenText(iso, new Date(0))
}

/**
 * The next follow-up on a lead: the reminder a person set while it is still ahead, else the date the lead carries. Null for a
 * closed lead and for one with no date. `alert` is true when an alert goes out at that time.
 */
export function nextFollowUp(lead: Pick<Lead, 'stage' | 'follow_up' | 'reminder_at'>, now: Date = new Date()): { iso: string; overdue: boolean; alert: boolean } | null {
  if (isClosed(lead.stage)) return null
  const reminder = utcMs(lead.reminder_at)
  if (reminder > now.getTime()) return { iso: lead.reminder_at!, overdue: false, alert: true }
  const due = lead.follow_up?.due_at
  if (!due || isNaN(utcMs(due))) return null
  return { iso: due, overdue: !!lead.follow_up?.overdue, alert: false }
}
