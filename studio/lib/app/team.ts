/** Studio roles (backend /team, onboarding/roles.py). The server decides each route; these rules only say which screens to show.
 *  admin: everything. presales: every lead of the house and assigning them, no SEO, site, content or settings. sales: an in-house
 *  closer with the leads given to them. agent: a partner agent with their own leads and listings. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { getToken } from './session'

export type Role = 'admin' | 'presales' | 'sales' | 'agent'
export const ROLES: Role[] = ['admin', 'presales', 'sales', 'agent']

export const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', presales: 'Pre-sales', sales: 'Sales', agent: 'Agent' }
export const ROLE_NOTE: Record<Role, string> = {
  admin: 'Everything in Studio, the team included.',
  presales: 'Every lead: answers buyers and assigns leads to agents and sales. No SEO, site, content or settings.',
  sales: 'The leads given to them: calls, visits, follow-ups.',
  agent: 'A partner agent: their own leads and listings.',
}

export interface Me {
  role: Role
  can: { all_leads: boolean; assign_leads: boolean; listings: boolean; marketing: boolean; owner_screens: boolean; team: boolean }
  owner: boolean
}

export interface Member {
  user_id: string
  phone: string
  name: string
  owner: boolean
  role: Role
  active: boolean
  role_set_at: string | null
}

export function isRole(v: unknown): v is Role {
  return typeof v === 'string' && (ROLES as string[]).includes(v)
}

/** Admin and presales work every lead and pass them on. */
export function managesLeads(role: Role | null): boolean {
  return role === 'admin' || role === 'presales'
}

/** Presales and sales are the house's own staff: no listings, marketing or own website of theirs in Studio. */
export function isStaff(role: Role | null): boolean {
  return role === 'presales' || role === 'sales'
}

/** Screens of an agent's own business, shut for staff (they would show an empty, confusing page). */
export const AGENT_BUSINESS_PATHS = ['/studio/listings', '/studio/content', '/studio/results', '/studio/radar', '/studio/area-photos']

export function agentBusinessPath(path: string): boolean {
  return AGENT_BUSINESS_PATHS.some((p) => path === p || path.startsWith(p + '/'))
}

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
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
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1/team${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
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

export const teamApi = {
  me: () => call<Me>('/me'),
  list: async (): Promise<Member[]> => (await call<{ items: Member[] }>('')).items ?? [],
  setRole: (phone: string, role: Role) => call<Member>('/role', { method: 'PUT', json: { phone, role } }),
}
