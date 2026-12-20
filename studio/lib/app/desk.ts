/** The Desk: the team summary and Coverage for admin and pre-sales (backend /lead-desk/summary and /coverage, inbox/summary.py and
 *  inbox/coverage.py; docs/plan/studio-coverage.md). Every lead of the house is in one bucket by whose turn it is; Coverage says which
 *  agents get the leads of which area. The server decides who may read (admin and pre-sales) and who may change (admin). */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { getToken } from './session'
import { isFixtureMode } from './client'

export type Bucket = 'us' | 'buyer' | 'moving' | 'won' | 'lost'
export type GroupBy = 'agent' | 'area' | 'zone'
export type Mode = 'inherit' | 'partner' | 'turns' | 'presales'

export const GROUPS: { key: GroupBy; label: string }[] = [
  { key: 'agent', label: 'Agent' },
  { key: 'area', label: 'Area' },
  { key: 'zone', label: 'Zone' },
]
export const WINDOWS = [7, 30, 90]

export interface SummaryRow {
  key: string
  name: string
  us: number
  buyer: number
  moving: number
  won: number
  lost: number
  late: number
  total: number
  /** How long the one waiting longest has waited ("3 days"); null when nobody waits on us. */
  oldest: string | null
  oldest_hours: number
  /** A place no area holds yet (an area view). */
  unsorted?: boolean
  /** Per agent: median time to the first call, and "4 of 5" reached in time. */
  first_call?: string | null
  contacted_in_time?: string | null
}

export interface SummaryTotals { us: number; buyer: number; moving: number; won: number; lost: number; late: number; total: number; unassigned: number }

export interface Summary {
  days: number
  group_by: GroupBy
  totals: SummaryTotals
  rows: SummaryRow[]
  areas: { id: string; name: string }[]
  definitions: Record<string, string>
  selected_areas: string[]
}

export interface SummaryLead {
  lead_id: string
  name: string | null
  project: string | null
  area: string | null
  holder: string
  holder_id: string
  bucket: Bucket
  late: boolean
  waited: string | null
  suggested: { agent_id: string; name: string; why: string } | null
}

export interface SummaryLeads { key: string; bucket: string; total: number; items: SummaryLead[] }

export interface Rule { mode: Mode; agents: string[]; cursor: number; agent_names: string[] }
export interface CovPlace { key: string; name: string; buyers_30d: number }
export interface CovArea {
  id: string
  name: string
  rule: Rule
  inherits: boolean
  places: CovPlace[]
  buyers_30d: number
  next: { agent_id: string; name: string } | null
  gap: boolean
  presales: boolean
}
export interface CovZone { id: string; name: string; builtin: boolean; rule: Rule; areas: CovArea[]; buyers_30d: number }
export interface CovUnsorted { key: string; name: string; zone_id: string; buyers_30d: number }
export interface CovAgent { agent_id: string; name: string; has_whatsapp: boolean; available: boolean }
export interface CovHistory { at: string; by: string | null; action: string; target: string }
export interface Coverage {
  zones: CovZone[]
  unsorted: CovUnsorted[]
  places: { key: string; name: string; zone_id: string; area_id: string | null }[]
  agents: CovAgent[]
  gaps: number
  history: CovHistory[]
}

/** The five columns, in the order a presales person reads them: what needs us first. */
export const BUCKETS: { key: Bucket; label: string; tone: string }[] = [
  { key: 'us', label: 'Waiting on us', tone: 'red' },
  { key: 'buyer', label: 'With the buyer', tone: 'amber' },
  { key: 'moving', label: 'Moving', tone: 'green' },
  { key: 'won', label: 'Won', tone: 'gray' },
  { key: 'lost', label: 'Lost', tone: 'gray' },
]

export const MODE_LABEL: Record<Mode, string> = {
  inherit: 'Same as the zone',
  partner: 'One partner',
  turns: 'Take turns',
  presales: 'Presales decide',
}
export const MODE_NOTE: Record<Mode, string> = {
  inherit: 'No rule of its own: the zone decides.',
  partner: 'One agent gets every lead here.',
  turns: 'Agents get leads one after another, skipping anyone who is away.',
  presales: 'Nobody by themselves. Presales give each lead out.',
}

/** What a rule says in one line: "One partner: House Deal", "In turns: A, B", "Presales decide". */
export function ruleLine(rule: Rule, zone = false): string {
  if (rule.mode === 'inherit') return zone ? 'No rule' : 'Same as the zone'
  if (rule.mode === 'presales') return 'Presales decide'
  const who = rule.agent_names.length ? rule.agent_names.join(', ') : 'nobody yet'
  return `${rule.mode === 'partner' ? 'One partner' : 'In turns'}: ${who}`
}

/** A cell's colour: red when something there is late, amber when leads wait on us, else none. Shade by waiting, never by size. */
export function cellTone(row: Pick<SummaryRow, 'us' | 'late'>): 'late' | 'waiting' | 'none' {
  return row.late > 0 ? 'late' : row.us > 0 ? 'waiting' : 'none'
}

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  if (isFixtureMode()) return fixture(path, init.method) as T
  const headers: Record<string, string> = { Accept: 'application/json' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  let body: string | undefined
  if (init.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  let res: Response
  try {
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your internet.')
  }
  const text = await res.text()
  let data: unknown = null
  if (text) {
    try { data = JSON.parse(text) } catch { data = { detail: text.slice(0, 200) } }
  }
  if (!res.ok) throw parseErrorBody(data, res.status)
  return data as T
}

const q = (o: Record<string, string | number | undefined>) =>
  Object.entries(o).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`).join('&')

export const deskApi = {
  summary: (groupBy: GroupBy, days: number, areas: string[]) =>
    call<Summary>(`/lead-desk/summary?${q({ group_by: groupBy, days, areas: areas.join(',') })}`),
  cell: (groupBy: GroupBy, key: string, bucket: string, days: number, areas: string[]) =>
    call<SummaryLeads>(`/lead-desk/summary/leads?${q({ group_by: groupBy, key, bucket, days, areas: areas.join(',') })}`),
  coverage: () => call<Coverage>('/coverage'),
  addZone: (name: string) => call<{ id: string }>('/coverage/zones', { method: 'POST', json: { name } }),
  renameZone: (id: string, name: string) => call<{ id: string }>(`/coverage/zones/${encodeURIComponent(id)}`, { method: 'PATCH', json: { name } }),
  retireZone: (id: string) => call<{ id: string }>(`/coverage/zones/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  addArea: (name: string, zoneId: string, places: string[]) =>
    call<{ id: string }>('/coverage/areas', { method: 'POST', json: { name, zone_id: zoneId, places } }),
  changeArea: (id: string, patch: { name?: string; zone_id?: string; places?: string[] }) =>
    call<{ id: string }>(`/coverage/areas/${encodeURIComponent(id)}`, { method: 'PATCH', json: patch }),
  mergeArea: (id: string, into: string) => call<{ id: string }>(`/coverage/areas/${encodeURIComponent(id)}/merge`, { method: 'POST', json: { into } }),
  retireArea: (id: string) => call<{ id: string }>(`/coverage/areas/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  setRule: (level: 'area' | 'zone', id: string, mode: Mode, agents: string[]) =>
    call<{ id: string }>(`/coverage/rules/${level}/${encodeURIComponent(id)}`, { method: 'PUT', json: { mode, agents } }),
}

// ---- demo mode: a small, believable desk -----------------------------------------------------------------------------------------
const none: Rule = { mode: 'inherit', agents: [], cursor: 0, agent_names: [] }
function fixture(path: string, method?: string): unknown {
  if (method && method !== 'GET') return { id: 'demo' }
  if (path.startsWith('/coverage')) {
    const partner: Rule = { mode: 'partner', agents: ['hd'], cursor: 0, agent_names: ['House Deal'] }
    const wagholi: CovArea = { id: 'wagholi', name: 'Wagholi', rule: partner, inherits: false, places: [{ key: 'wagholi', name: 'Wagholi', buyers_30d: 9 }],
      buyers_30d: 9, next: { agent_id: 'hd', name: 'House Deal' }, gap: false, presales: false }
    const baner: CovArea = { id: 'baner', name: 'Baner', rule: none, inherits: true, places: [{ key: 'baner', name: 'Baner', buyers_30d: 4 }],
      buyers_30d: 4, next: null, gap: true, presales: false }
    return {
      zones: [{ id: 'east-pune', name: 'East Pune', builtin: true, rule: none, areas: [wagholi], buyers_30d: 9 },
        { id: 'west-pune', name: 'West Pune', builtin: true, rule: none, areas: [baner], buyers_30d: 4 }],
      unsorted: [{ key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', buyers_30d: 2 }],
      places: [{ key: 'wagholi', name: 'Wagholi', zone_id: 'east-pune', area_id: 'wagholi' }, { key: 'baner', name: 'Baner', zone_id: 'west-pune', area_id: 'baner' },
        { key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', area_id: null }],
      agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }], gaps: 1, history: [],
    } satisfies Coverage
  }
  if (path.includes('/summary/leads')) {
    return { key: 'house', bucket: 'us', total: 1, items: [{ lead_id: 'demo', name: 'Demo buyer', project: 'Demo Heights', area: 'Wagholi', holder: 'Unassigned (with the house)',
      holder_id: 'house', bucket: 'us', late: true, waited: '3 days', suggested: { agent_id: 'hd', name: 'House Deal', why: 'Wagholi (one partner)' } }] } satisfies SummaryLeads
  }
  const row = (key: string, name: string, v: Partial<SummaryRow>): SummaryRow => ({ key, name, us: 0, buyer: 0, moving: 0, won: 0, lost: 0, late: 0, total: 0, oldest: null, oldest_hours: 0, ...v })
  return {
    days: 30, group_by: 'agent', selected_areas: [], areas: [{ id: 'wagholi', name: 'Wagholi' }, { id: 'baner', name: 'Baner' }],
    totals: { us: 4, buyer: 3, moving: 2, won: 1, lost: 0, late: 2, total: 10, unassigned: 3 },
    rows: [row('house', 'Unassigned (with the house)', { us: 3, late: 2, total: 3, oldest: '3 days', oldest_hours: 72 }),
      row('hd', 'House Deal', { us: 1, buyer: 3, moving: 2, won: 1, total: 7, oldest: '5 h', oldest_hours: 5, first_call: '55 h', contacted_in_time: '0 of 7' })],
    definitions: { us: 'The buyer is waiting for us.', late: 'Waiting past its response time.', buyer: 'It is the buyer’s turn.', moving: 'A visit is booked or a price is being talked about.', closed: 'Won or lost.' },
  } satisfies Summary
}
