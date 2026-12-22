/** The pipeline board's rules (Studio > Leads > Pipeline, docs/plan/studio-crm.md step 4). The column totals come from the server
 * (GET /inbox/pipeline) because the card list stops at 200 leads; `pipelineTotals` here is the same count, for fixture mode. */
import { formatPrice } from './format'
import { byUrgency } from './leadCard'
import type { Coverage } from './desk'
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

/** The cards of each column: who needs us first (leadCard.byUrgency); Won and Lost by latest activity. */
export function columnsOf(leads: Lead[], now: Date): Record<Stage, Lead[]> {
  const out = Object.fromEntries(BOARD_STAGES.map((s) => [s, [] as Lead[]])) as Record<Stage, Lead[]>
  for (const l of leads) if (out[l.stage] && onBoard(l, now)) out[l.stage].push(l)
  for (const s of BOARD_STAGES) out[s].sort(OPEN.includes(s) ? byUrgency(now) : (a, b) => b.last_activity_at.localeCompare(a.last_activity_at))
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

/** The area line under it: the area, and the rest of the requirement line, without repeating the area or what `said` (the line above)
 *  already says: "1 BHK in Hinjewadi" is not followed by "Hinjewadi · 1 BHK". */
export function wantsLine(l: Pick<Lead, 'area' | 'requirement_line'>, said = ''): string {
  const above = ` ${said.toLowerCase()} `
  const rest = (l.requirement_line ?? '').split(' · ').filter((p) => p && p !== l.area)
  return [l.area ?? '', ...rest].filter((p) => p && !above.includes(` ${p.toLowerCase()} `)).join(' · ')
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

// ---- the overview and filters a manager reads on top of the board (owner, 21 Dec 2026: "group by agents, areas, filter, drill down") --

/** Waiting on us: an open lead nobody has reached yet, whose last message is the buyer's, or whose WhatsApp never arrived. */
export function waitingOnUs(l: Pick<Lead, 'stage' | 'contact'>): boolean {
  if (!OPEN.includes(l.stage)) return false
  const s = l.contact?.state
  return s === 'not_contacted' || s === 'waiting_you' || s === 'not_delivered'
}

export type OverviewBy = 'agent' | 'area'
export const NOT_GIVEN = 'unassigned'
export const NO_AREA = 'none'

type Placed = Pick<Lead, 'area' | 'place'>
type Dim = 'agent' | 'zone' | 'area'
/** The grid's levels for each way of grouping: what a row opens into. */
const LEVELS: Record<OverviewBy, Dim[]> = { agent: ['agent', 'zone', 'area'], area: ['zone', 'area', 'agent'] }

/** Coverage as set up in More > Coverage: for each Pune place, the admin's area holding it (else the place itself) and that area's
 *  zone, so the pipeline groups buyers the way leads are given out. */
export type Setup = Record<string, { area: string; name: string; zone: string }>

export function setupOf(c: Pick<Coverage, 'zones' | 'places'> | null | undefined): Setup {
  if (!c) return {}
  const zoneName = Object.fromEntries(c.zones.map((z) => [z.id, z.name]))
  const area = Object.fromEntries(c.zones.flatMap((z) => z.areas.map((a) => [a.id, { name: a.name, zone: z.name }])))
  const out: Setup = {}
  for (const p of c.places) {
    const a = p.area_id ? area[p.area_id] : undefined
    if (a) out[p.key] = { area: `a:${p.area_id}`, name: a.name, zone: a.zone }
    else if (zoneName[p.zone_id]) out[p.key] = { area: p.key, name: p.name, zone: zoneName[p.zone_id] }
  }
  return out
}

/** A lead's area: the Coverage area holding its place, else the known Pune place, else the words as written, else "Area not known". */
export function areaOf(l: Placed, setup: Setup = {}): { key: string; name: string; zone: string } {
  const s = l.place ? setup[l.place.key] : undefined
  if (s) return { key: s.area, name: s.name, zone: s.zone }
  if (l.place) return { key: l.place.key, name: l.place.name, zone: l.place.zone }
  const a = (l.area ?? '').trim()
  return a ? { key: a.toLowerCase(), name: a, zone: 'Other places' } : { key: NO_AREA, name: 'Area not known', zone: 'Area not known' }
}

function partOf(l: Lead, dim: Dim, setup: Setup): { key: string; name: string } {
  if (dim === 'agent') return l.holder ? { key: l.holder.id, name: l.holder.name } : { key: NOT_GIVEN, name: 'Not given yet' }
  const a = areaOf(l, setup)
  return dim === 'area' ? { key: a.key, name: a.name } : { key: a.zone, name: a.zone }
}

const UNPLACED = ['Other places', 'Area not known', NO_AREA]

export interface AreaZone { zone: string; count: number; areas: Array<{ key: string; name: string; count: number }> }

/** The areas the buyers asked about under their zones, most buyers first, places we do not know last. */
export function zonesOf(leads: Lead[], setup: Setup = {}): AreaZone[] {
  const zones = new Map<string, Map<string, { key: string; name: string; count: number }>>()
  for (const l of leads) {
    const r = areaOf(l, setup)
    const areas = zones.get(r.zone) ?? new Map()
    const a = areas.get(r.key) ?? { key: r.key, name: r.name, count: 0 }
    a.count++
    areas.set(r.key, a)
    zones.set(r.zone, areas)
  }
  return [...zones.entries()]
    .map(([zone, m]) => {
      const areas = [...m.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
      return { zone, areas, count: areas.reduce((n, a) => n + a.count, 0) }
    })
    .sort((a, b) => Number(UNPLACED.includes(a.zone)) - Number(UNPLACED.includes(b.zone)) || b.count - a.count || a.zone.localeCompare(b.zone))
}

export interface OverviewRow {
  /** the path to this row, unique in the grid ('' is Everyone) */
  id: string
  name: string
  level: number
  /** the filter that shows this row's buyers: the agents and area keys (empty means all) */
  who: string[]
  areas: string[]
  stages: Record<Stage, number>
  open: number
  waiting: number
  total: number
  children: OverviewRow[]
}

/** The grid: Everyone, then agents (each opening into zones and areas) or zones (each opening into areas and agents), with the
 *  count in each column of the board (Won and Lost: the last CLOSED_DAYS). A parent is the sum of its rows. Most waiting on us
 *  first, then most open; "Not given yet" goes first and places we do not know last. */
export function overviewOf(leads: Lead[], by: OverviewBy, now: Date, setup: Setup = {}): OverviewRow {
  const on = leads.filter((l) => BOARD_STAGES.includes(l.stage) && onBoard(l, now))
  const keysOfZone = new Map(zonesOf(leads, setup).map((z) => [z.zone, z.areas.map((a) => a.key)]))
  const rank = (key: string) => (key === NOT_GIVEN ? 0 : UNPLACED.includes(key) ? 2 : 1)

  const build = (mine: Lead[], depth: number, row: Omit<OverviewRow, 'stages' | 'open' | 'waiting' | 'total' | 'children'>): OverviewRow => {
    const stages = Object.fromEntries(BOARD_STAGES.map((s) => [s, 0])) as Record<Stage, number>
    for (const l of mine) stages[l.stage]++
    const dim = LEVELS[by][depth]
    const groups = new Map<string, { name: string; leads: Lead[] }>()
    if (dim) {
      for (const l of mine) {
        const p = partOf(l, dim, setup)
        const g = groups.get(p.key) ?? { name: p.name, leads: [] }
        g.leads.push(l)
        groups.set(p.key, g)
      }
    }
    const children = [...groups.entries()]
      .map(([key, g]) => ({ key, row: build(g.leads, depth + 1, {
        id: `${row.id}/${key}`, name: g.name, level: depth + 1,
        who: dim === 'agent' ? [key] : row.who,
        areas: dim === 'area' ? [key] : dim === 'zone' ? keysOfZone.get(key) ?? [] : row.areas,
      }) }))
      .sort((a, b) => rank(a.key) - rank(b.key) || b.row.waiting - a.row.waiting || b.row.open - a.row.open || a.row.name.localeCompare(b.row.name))
      .map((c) => c.row)
    return { ...row, stages, total: mine.length, open: mine.filter((l) => OPEN.includes(l.stage)).length,
      waiting: mine.filter(waitingOnUs).length, children }
  }
  return build(on, 0, { id: '', name: 'Everyone', level: 0, who: [], areas: [] })
}

export interface BoardFilter {
  /** holders' ids and NOT_GIVEN; empty is everyone */
  who: string[]
  /** area keys (areaOf), NO_AREA among them; empty is every area */
  areas: string[]
  waiting: boolean
  q: string
}
export const NO_FILTER: BoardFilter = { who: [], areas: [], waiting: false, q: '' }

const fold = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')

/** The leads a filter keeps: who has them, their areas, waiting on us, and a search over name, project, area and what they asked. */
export function filterLeads(leads: Lead[], f: BoardFilter, setup: Setup = {}): Lead[] {
  const q = fold(f.q.trim())
  return leads.filter((l) =>
    (!f.who.length || f.who.includes(l.holder?.id ?? NOT_GIVEN)) &&
    (!f.areas.length || f.areas.includes(areaOf(l, setup).key)) &&
    (!f.waiting || waitingOnUs(l)) &&
    (!q || fold([l.name, l.project?.name, l.area, l.message, l.requirement_line].filter(Boolean).join(' ')).includes(q)))
}

/** How many filters are on, for the "Clear" button. */
export function filterCount(f: BoardFilter): number {
  return (f.who.length ? 1 : 0) + (f.areas.length ? 1 : 0) + (f.waiting ? 1 : 0) + (f.q.trim() ? 1 : 0)
}
