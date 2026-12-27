// The one line each fold on the project page shows while it is closed (docs/plan/phone-project-page.md step 2). Every number is read
// through lib/site/register (the whole project's counts and dates by projectScope, CLAUDE.md rule 11) or from the block the fold
// holds, so the line and the text inside it cannot disagree.
import { completionChange, completionPassedOf, longDay, mainRegistration, wholeProject as projectScope } from './register'
import type { CompareStars, RegisterProject } from './register'
import type { AirBlock, BeingBuiltBlock, ChangeLine, RentBlock, SchoolsBlock } from './research'

const num = (v: number) => v.toLocaleString('en-IN')
const plural = (n: number, one: string, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`

/** "Completion date not moved by the builder. 1 registration, first filed 21 Feb 2024": the finding first (owner 2026-12-27), whether
 *  the filed completion date moved (the main registration's, as the possession section says) or has passed, then how many MahaRERA
 *  registrations the page stands for and when the earliest was filed. */
export function recordSummary(p: RegisterProject, facts?: { maharera?: { registered_on?: string | null } | null } | null): string {
  const whole = projectScope(p)
  const filed = [mainRegistration(p).details?.registered_on ?? facts?.maharera?.registered_on, ...(p.towers ?? []).map((t) => t.registered_on)]
    .filter((d): d is string => !!d).sort()[0]
  const change = completionChange(p)
  const moved = !change || change.kind === 'unknown' ? null
    : `${whole ? "Main registration's completion" : 'Completion'} date ${change.kind === 'moved' ? 'moved later' : 'not moved by the builder'}`
  return [completionPassedOf(p) ? 'Filed completion date has passed' : null, moved,
    [plural(whole?.registrations ?? 1, 'registration'), filed ? `first filed ${longDay(filed)}` : null].filter(Boolean).join(', ')]
    .filter(Boolean).join('. ')
}

const yearShare = (text: string | null) => { const m = /(\d+)% (?:of its homes booked )?a year/.exec(text ?? ''); return m ? Number(m[1]) : null }

/** "Selling faster than the middle Chakan project: 24% of homes booked a year, against 12%": the answer, not two figures to compare
 *  (owner 2026-12-27). Both shares are read from the row's own words, which the fold shows, so the line cannot say another figure.
 *  Without both it says the first measure that has a figure and an area middle, else the first with a figure, as the row does. */
export function compareSummary(c: CompareStars): string | null {
  const rows = c.rows.filter((r) => r.value_text)
  const pace = rows.find((x) => x.rule === 'booked_share_per_year')
  const mine = yearShare(pace?.value_text ?? null), middle = yearShare(pace?.area_median_text ?? null)
  if (mine != null && middle != null) {
    const how = mine > middle ? 'faster than' : mine < middle ? 'slower than' : 'as fast as'
    return `Selling ${how} the middle ${c.place} project: ${mine}% of homes booked a year${mine === middle ? '' : `, against ${middle}%`}`
  }
  const r = rows.find((x) => x.rule === 'booked_share_per_year' && x.area_median_text) ?? rows.find((x) => x.area_median_text) ?? rows[0]
  if (!r) return null
  return `${r.label} ${r.value_text}${r.area_median_text ? `; ${r.area_median_text}` : ''}`.replace(/\.$/, '')
}

/** "34 projects being built within 2 km" */
export function beingBuiltSummary(b: BeingBuiltBlock): string {
  return `${plural(b.projects, 'project')} being built within ${b.within_km} km`
}

/** "5 CBSE schools within 3 km", or all boards when the project has no CBSE school in the count. */
export function schoolsSummary(b: SchoolsBlock): string | null {
  const t = b.total_within_km
  if (!t?.count) return null
  const cbse = t.by_board?.CBSE
  return cbse ? `${plural(cbse, 'CBSE school')} within ${t.km} km` : `${plural(t.count, 'school')} within ${t.km} km`
}

/** "2 BHK asked about ₹26,000 a month" (the middle ask of the first size). */
export function rentSummary(b: RentBlock): string | null {
  const r = b.rows?.[0]
  return r ? `${r.bhk} asked about ₹${num(r.median)} a month` : null
}

/** "PM2.5 18 µg/m³ at Hadapsar station" */
export function airSummary(b: AirBlock): string | null {
  return b.pm25 && b.station ? `PM2.5 ${b.pm25.mean} µg/m³ at ${b.station}` : null
}

/** "3 changes nearby: Wagholi elevated road and 2 more" */
export function changesSummary(changes: ChangeLine[]): string | null {
  if (!changes.length) return null
  return changes.length === 1 ? `1 change nearby: ${changes[0].name}` : `${changes.length} changes nearby, from ${changes[0].name}`
}
