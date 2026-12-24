/** The pipeline board's rules (Studio > Leads > Pipeline, docs/plan/studio-crm.md step 4). The column totals come from the server
 * (GET /inbox/pipeline) because the card list stops at 1000 leads; `pipelineTotals` here is the same count, for fixture mode. */
import { formatPrice } from './format'
import { needsYou } from './leads'
import type { Coverage } from './desk'
import { ALL_STAGES, OPEN_STAGES, STAGES, isClosed, perStage } from './stages'
import type { Lead, LeadDetail, LostReason, PipelineColumn, PipelineStage, PipelineTotals, Stage } from './types'

export const CLOSED_DAYS = 30
const DAY = 86_400_000

const closedAt = (l: Pick<Lead, 'outcome' | 'last_activity_at'>) => new Date(l.outcome?.closed_at ?? l.last_activity_at).getTime()

/** Closed leads show the last CLOSED_DAYS only, so the board stays about what is moving. */
export function onBoard(l: Pick<Lead, 'stage' | 'outcome' | 'last_activity_at'>, now: Date): boolean {
  return !isClosed(l.stage) || now.getTime() - closedAt(l) <= CLOSED_DAYS * DAY
}

// ---- columns: the admin names, orders, hides and adds them; each counts as one of the seven stages, so no report changes --------------
/** One column per stage, until the admin sets others (and on a server from before columns). */
export const DEFAULT_COLUMNS: PipelineColumn[] = STAGES.map((s) => ({ id: s.key, name: s.label, stage: s.key, hidden: false }))

/** The column a lead sits in: the one it was put in while that still stands for its stage, else the first of its stage. */
export function columnOf(l: Pick<Lead, 'stage' | 'column'>, columns: PipelineColumn[]): PipelineColumn {
  const mine = columns.filter((c) => c.stage === l.stage)
  return mine.find((c) => c.id === l.column) ?? mine[0] ?? DEFAULT_COLUMNS.find((c) => c.stage === l.stage)!
}

/** The part of a PATCH that puts a lead in a column. A move to the first column of another stage names no column: the stage says it. */
export function placeIn(col: PipelineColumn, l: Pick<Lead, 'stage'>, columns: PipelineColumn[]): { stage?: Stage; column?: string } {
  const first = columns.find((c) => c.stage === col.stage)?.id === col.id
  if (col.stage === l.stage) return { column: col.id }
  return { stage: col.stage, ...(first ? {} : { column: col.id }) }
}

/** The leads of each column, in the order given; closed ones of the last CLOSED_DAYS. */
export function columnsOf(leads: Lead[], columns: PipelineColumn[], now: Date): Record<string, Lead[]> {
  const out: Record<string, Lead[]> = Object.fromEntries(columns.map((c) => [c.id, []]))
  for (const l of leads) if (onBoard(l, now)) out[columnOf(l, columns).id]?.push(l)
  return out
}

/** A card's worth: the deal price once won, else the value the agent typed. */
export function cardValue(l: Pick<Lead, 'stage' | 'outcome' | 'deal_value_inr'>): number | null {
  if (l.stage === 'won') return l.outcome?.deal_price_inr ?? null
  if (isClosed(l.stage)) return null
  return l.deal_value_inr ?? null
}

/** A column's line under its name: "₹1.65 Cr · 2 of 4 with a value". Nothing is guessed for a lead without a value. */
export function totalLine(row: PipelineStage | undefined): string {
  if (!row || row.count === 0 || (isClosed(row.stage) && row.stage !== 'won')) return ''
  if (row.valued === 0) return row.stage === 'won' ? 'No deal prices yet' : 'No values yet'
  const worth = formatPrice(row.value_inr)
  return row.valued === row.count ? worth : `${worth} · ${row.valued} of ${row.count} with a value`
}

/** Same count as backend tracking/pipeline.summary, over stored fixture leads. */
export function pipelineTotals(leads: Array<Lead | LeadDetail>, now: Date): PipelineTotals {
  const rows = perStage<PipelineStage>((stage) => ({ stage, count: 0, value_inr: 0, valued: 0 }))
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
  const open = OPEN_STAGES.map((s) => rows[s])
  const top = (Object.entries(reasons) as Array<[LostReason, number]>).sort((a, b) => b[1] - a[1])[0]
  return {
    stages: ALL_STAGES.map((s) => rows[s]),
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

/** Who works a lead now: the agent the desk gave it to, else the sales person it is assigned to. Null when nobody was given it. */
export const workerOf = (l: Pick<Lead, 'holder' | 'assigned'>) => l.holder ?? l.assigned ?? null

/** Nobody has it yet and it is still open, so it can be given out. */
export const isUnassigned = (l: Pick<Lead, 'holder' | 'assigned' | 'stage'>) => !isClosed(l.stage) && !workerOf(l)

/** The people working leads, most leads first: [{id, name, count}]. */
export function workersOf(leads: Lead[]): Array<{ id: string; name: string; count: number }> {
  const m = new Map<string, { id: string; name: string; count: number }>()
  for (const l of leads) {
    const w = workerOf(l)
    if (w) m.set(w.id, { id: w.id, name: w.name, count: (m.get(w.id)?.count ?? 0) + 1 })
  }
  return [...m.values()].sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
}

// ---- the Dashboard's overview, by agent or area (owner, 21 Dec 2026: "group by agents, areas, filter, drill down") --

/** Waiting on us: an open lead nobody has reached yet, whose last message is the buyer's, or whose WhatsApp never arrived. */
export function waitingOnUs(l: Pick<Lead, 'stage' | 'contact'>): boolean {
  return !isClosed(l.stage) && needsYou(l.contact)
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
  const w = workerOf(l)
  if (dim === 'agent') return w ? { key: w.id, name: w.name } : { key: NOT_GIVEN, name: 'Not given yet' }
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
 *  count in each column of the board (closed ones: the last CLOSED_DAYS). A parent is the sum of its rows. Most waiting on us
 *  first, then most open; "Not given yet" goes first and places we do not know last. */
export function overviewOf(leads: Lead[], by: OverviewBy, now: Date, setup: Setup = {}): OverviewRow {
  const on = leads.filter((l) => onBoard(l, now))
  const keysOfZone = new Map(zonesOf(leads, setup).map((z) => [z.zone, z.areas.map((a) => a.key)]))
  const rank = (key: string) => (key === NOT_GIVEN ? 0 : UNPLACED.includes(key) ? 2 : 1)

  const build = (mine: Lead[], depth: number, row: Omit<OverviewRow, 'stages' | 'open' | 'waiting' | 'total' | 'children'>): OverviewRow => {
    const stages = perStage(() => 0)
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
    return { ...row, stages, total: mine.length, open: mine.filter((l) => !isClosed(l.stage)).length,
      waiting: mine.filter(waitingOnUs).length, children }
  }
  return build(on, 0, { id: '', name: 'Everyone', level: 0, who: [], areas: [] })
}
