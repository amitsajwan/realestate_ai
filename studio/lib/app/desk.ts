/** The Desk: Coverage for admin and pre-sales (backend /coverage, inbox/coverage.py; docs/plan/studio-coverage.md): which agents get
 *  the leads of which area. The server decides who may read (admin and pre-sales) and who may change (admin). The leads by agent and
 *  area are the overview on top of Pipeline (lib/app/pipeline.ts). */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { authHeaders } from './chair'
import { getToken } from './session'
import { isFixtureMode } from './client'

export type Mode = 'inherit' | 'partner' | 'turns' | 'presales'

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

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  if (isFixtureMode()) return fixture(path, init.method) as T
  const headers: Record<string, string> = { Accept: 'application/json' }
  Object.assign(headers, authHeaders(getToken()))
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

export const deskApi = {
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
        { id: 'west-pune', name: 'West Pune', builtin: true, rule: none, areas: [baner], buyers_30d: 4 },
        { id: 'central-pune', name: 'Central Pune', builtin: true, rule: none, areas: [], buyers_30d: 0 },
        { id: 'others', name: 'Others', builtin: true, rule: none, areas: [], buyers_30d: 0 }],
      unsorted: [{ key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', buyers_30d: 2 }],
      places: [{ key: 'wagholi', name: 'Wagholi', zone_id: 'east-pune', area_id: 'wagholi' }, { key: 'baner', name: 'Baner', zone_id: 'west-pune', area_id: 'baner' },
        { key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', area_id: null },
        { key: 'shivajinagar', name: 'Shivajinagar', zone_id: 'central-pune', area_id: null }, { key: 'kothrud', name: 'Kothrud', zone_id: 'others', area_id: null }],
      agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }], gaps: 1, history: [],
    } satisfies Coverage
  }
  return null
}
