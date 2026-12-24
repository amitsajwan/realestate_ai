/** The steps across the top of a lead: what is behind it, what is next, what is still ahead. */
import { whenText } from './followUp'
import { clockTime } from './format'
import { isClosed, OPEN_STAGES, stageLabel } from './stages'
import { resultWord } from './visit'
import type { Lead } from './types'

export interface LeadStep { label: string; detail: string; state: 'done' | 'next' | 'ahead' }

/**
 * Came in > Contacted > Site visit > Negotiating > Closed. An open lead is done up to its state and the one after is next. Site visit
 * is the exception: the state is set when the visit is booked, so it is done once someone says how it went. A closed lead is done
 * throughout, except a visit nobody recorded.
 */
export function stepsOf(l: Pick<Lead, 'stage' | 'created_at' | 'visit_at' | 'visit' | 'outcome'>, now: Date = new Date()): LeadStep[] {
  const closed = isClosed(l.stage)
  const went = !!l.visit && l.visit.result !== 'missed'
  const reached = closed ? OPEN_STAGES.length : (OPEN_STAGES as string[]).indexOf(l.stage)
  const upTo = l.stage === 'site_visit' && !went ? 1 : reached
  const visit = l.visit ? resultWord(l.visit.result) : l.visit_at ? whenText(l.visit_at, now) : ''
  const detail = [l.created_at ? clockTime(l.created_at, now) : '', '', visit, '', closed ? stageLabel(l.stage) : '']
  return ['Came in', 'Contacted', 'Site visit', 'Negotiating', 'Closed'].map((label, i) => {
    const skipped = closed && ((i === 2 && !went) || (i === 3 && l.stage !== 'won'))
    return { label, detail: detail[i], state: skipped ? 'ahead' : closed || i <= upTo ? 'done' : i === upTo + 1 ? 'next' : 'ahead' }
  })
}
