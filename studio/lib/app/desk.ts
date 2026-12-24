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
export interface CovArea {
  id: string
  name: string
  rule: Rule
  buyers_30d: number
  next: { agent_id: string; name: string } | null
  gap: boolean
}
export interface CovZone { id: string; name: string; builtin: boolean; rule: Rule; areas: CovArea[]; buyers_30d: number }
export interface CovAgent { agent_id: string; name: string; has_whatsapp: boolean; available: boolean }
export interface CovHistory { at: string; by: string | null; action: string; target: string }
export interface Coverage {
  zones: CovZone[]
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

/** Who gets the leads, in one line: "Agent: House Deal", "Agents in turns: A, B", "Agent: House Deal (from East Pune)", "Agent: not set". */
export function ruleLine(rule: Rule, zone?: { name: string; rule: Rule }): string {
  if (rule.mode === 'inherit') return zone && zone.rule.mode !== 'inherit' ? `${ruleLine(zone.rule)} (from ${zone.name})` : 'Agent: not set'
  if (rule.mode === 'presales') return 'Agent: presales decide'
  const who = rule.agent_names.length ? rule.agent_names.join(', ') : 'nobody yet'
  return `${rule.mode === 'partner' ? 'Agent' : 'Agents in turns'}: ${who}`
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
  moveArea: (id: string, zoneId: string) =>
    call<{ id: string }>(`/coverage/areas/${encodeURIComponent(id)}`, { method: 'PATCH', json: { zone_id: zoneId } }),
  setRule: (level: 'area' | 'zone', id: string, mode: Mode, agents: string[]) =>
    call<{ id: string }>(`/coverage/rules/${level}/${encodeURIComponent(id)}`, { method: 'PUT', json: { mode, agents } }),
}

// ---- demo mode: a small, believable desk -----------------------------------------------------------------------------------------
const none: Rule = { mode: 'inherit', agents: [], cursor: 0, agent_names: [] }
function fixture(path: string, method?: string): unknown {
  if (method && method !== 'GET') return { id: 'demo' }
  if (path.startsWith('/coverage')) {
    const partner: Rule = { mode: 'partner', agents: ['hd'], cursor: 0, agent_names: ['House Deal'] }
    const area = (id: string, name: string, buyers_30d = 0, rule: Rule = none): CovArea =>
      ({ id, name, rule, buyers_30d, next: rule === none ? null : { agent_id: 'hd', name: 'House Deal' }, gap: buyers_30d > 0 && rule === none })
    const zone = (id: string, name: string, ...areas: CovArea[]): CovZone =>
      ({ id, name, builtin: true, rule: none, areas, buyers_30d: areas.reduce((n, a) => n + a.buyers_30d, 0) })
    return {
      zones: [zone('east-pune', 'East Pune', area('hadapsar', 'Hadapsar', 2), area('kharadi', 'Kharadi'), area('wagholi', 'Wagholi', 9, partner)),
        zone('west-pune', 'West Pune', area('baner', 'Baner', 4)), zone('central-pune', 'Central Pune', area('shivajinagar', 'Shivajinagar')),
        zone('south-pune', 'South Pune', area('kothrud', 'Kothrud')), zone('pimpri-chinchwad', 'Pimpri-Chinchwad', area('ravet', 'Ravet')),
        zone('others', 'Others', area('chakan', 'Chakan'))],
      agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }], gaps: 2, history: [],
    } satisfies Coverage
  }
  return null
}
