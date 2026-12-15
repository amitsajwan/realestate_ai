/** The pipeline board's rules (Studio > Leads > Pipeline, docs/plan/studio-crm.md step 4). The column totals come from the server
 * (GET /inbox/pipeline) because the card list stops at 200 leads; `pipelineTotals` here is the same count, for fixture mode. */
import { formatPrice } from './format'
import type { Lead, LeadDetail, LostReason, PipelineStage, PipelineTotals, Stage } from './types'

export const BOARD_STAGES: Stage[] = ['new', 'contacted', 'site_visit', 'negotiating', 'won', 'lost']
const OPEN: Stage[] = ['new', 'contacted', 'site_visit', 'negotiating']
export const CLOSED_DAYS = 30
const DAY = 86_400_000

const closedAt = (l: Pick<Lead, 'outcome' | 'last_activity_at'>) => new Date(l.outcome?.closed_at ?? l.last_activity_at).getTime()

/** Won and Lost show the last CLOSED_DAYS only, so the board stays about what is moving. */
export function onBoard(l: Pick<Lead, 'stage' | 'outcome' | 'last_activity_at'>, now: Date): boolean {
  return OPEN.includes(l.stage) || now.getTime() - closedAt(l) <= CLOSED_DAYS * DAY
}

/** The cards of each column, latest activity first. */
export function columnsOf(leads: Lead[], now: Date): Record<Stage, Lead[]> {
  const out = Object.fromEntries(BOARD_STAGES.map((s) => [s, [] as Lead[]])) as Record<Stage, Lead[]>
  for (const l of leads) if (out[l.stage] && onBoard(l, now)) out[l.stage].push(l)
  for (const s of BOARD_STAGES) out[s].sort((a, b) => b.last_activity_at.localeCompare(a.last_activity_at))
  return out
}

/** A card's worth: the deal price once won, else the value the agent typed. */
export function cardValue(l: Pick<Lead, 'stage' | 'outcome' | 'deal_value_inr'>): number | null {
  if (l.stage === 'won') return l.outcome?.deal_price_inr ?? null
  if (l.stage === 'lost') return null
  return l.deal_value_inr ?? null
}

/** A column's line under its name: "₹1.65 Cr · 2 of 4 with a value". Nothing is guessed for a lead without a value. */
export function totalLine(row: PipelineStage | undefined): string {
  if (!row || row.count === 0 || row.stage === 'lost') return ''
  if (row.valued === 0) return row.stage === 'won' ? 'No deal prices yet' : 'No values yet'
  const worth = formatPrice(row.value_inr)
  return row.valued === row.count ? worth : `${worth} · ${row.valued} of ${row.count} with a value`
}

/** What moving a card asks first: nothing (same column), the Won or Lost sheet, or a note (as on the lead). */
export function moveStep(from: Stage, to: Stage): 'none' | 'won' | 'lost' | 'note' {
  if (from === to) return 'none'
  if (to === 'won' || to === 'lost') return to
  return 'note'
}

/** Same count as backend tracking/pipeline.summary, over stored fixture leads. */
export function pipelineTotals(leads: Array<Lead | LeadDetail>, now: Date): PipelineTotals {
  const rows = Object.fromEntries(BOARD_STAGES.map((s) => [s, { stage: s, count: 0, value_inr: 0, valued: 0 }])) as Record<Stage, PipelineStage>
  const reasons: Partial<Record<LostReason, number>> = {}
  for (const l of leads) {
    if (!rows[l.stage] || !onBoard(l, now)) continue
    const r = rows[l.stage]
    r.count++
    const v = cardValue(l)
    if (v) { r.value_inr += v; r.valued++ }
    const why = l.stage === 'lost' ? l.outcome?.lost_reason : null
    if (why) reasons[why] = (reasons[why] ?? 0) + 1
  }
  const open = OPEN.map((s) => rows[s])
  const top = (Object.entries(reasons) as Array<[LostReason, number]>).sort((a, b) => b[1] - a[1])[0]
  return {
    stages: BOARD_STAGES.map((s) => rows[s]),
    open: { count: open.reduce((n, r) => n + r.count, 0), value_inr: open.reduce((n, r) => n + r.value_inr, 0), valued: open.reduce((n, r) => n + r.valued, 0) },
    closed_days: CLOSED_DAYS,
    top_lost_reason: top ? top[0] : null,
  }
}

/** What the buyer asked about, for a pipeline card: the project page, else the listing they enquired on, else their own words
 *  (shortened), else how they reached us. The team reads a card without opening the lead (owner, 15 Dec 2026). */
export function aboutOf(l: Pick<Lead, 'project' | 'message' | 'channel'>, listingTitle?: string): string {
  if (l.project?.name) return l.project.name
  if (listingTitle) return listingTitle
  const said = (l.message ?? '').replace(/^(instagram|facebook|messenger|whatsapp|website chat)( comment| dm| message)?:\s*/i, '')
    .replace(/^[“"]|[”"]$/g, '').trim()
  if (said) return `“${said.length > 70 ? `${said.slice(0, 68).trimEnd()}…` : said}”`
  return l.channel === 'studio' ? 'Added by hand' : ''
}

/** The area line under it: the area, and the rest of the requirement line without repeating the area. */
export function wantsLine(l: Pick<Lead, 'area' | 'requirement_line'>): string {
  const rest = (l.requirement_line ?? '').split(' · ').filter((p) => p && p !== l.area)
  return [l.area ? `📍 ${l.area}` : '', ...rest].filter(Boolean).join(' · ')
}

export type HolderFilter = 'all' | 'unassigned' | string

/** The desk's filter: everyone, the buyers nobody was given yet, or one person's. */
export function byHolder(leads: Lead[], f: HolderFilter): Lead[] {
  if (f === 'all') return leads
  if (f === 'unassigned') return leads.filter((l) => !l.holder)
  return leads.filter((l) => l.holder?.id === f)
}

/** The people holding buyers, most buyers first: [{id, name, count}]. */
export function holdersOf(leads: Lead[]): Array<{ id: string; name: string; count: number }> {
  const m = new Map<string, { id: string; name: string; count: number }>()
  for (const l of leads) {
    if (!l.holder) continue
    const h = m.get(l.holder.id) ?? { ...l.holder, count: 0 }
    h.count += 1
    m.set(l.holder.id, h)
  }
  return [...m.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
}
