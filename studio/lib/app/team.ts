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
  presales: 'Every lead and every buyer number: answers buyers, assigns leads and approves numbers. No SEO, site, content or settings.',
  sales: 'The leads given to them: chats, calls, visits, follow-ups. A buyer number shows once the team approves it.',
  agent: 'A partner agent: their own leads and listings. A buyer number the team gives them shows once approved.',
}

/** What a role may do (backend onboarding/roles.py CAN). The server checks every route; screens ask `roleCan` to decide what to
 *  show. A new role is one more row here and there, never a new `if role ===` (owner, 18 Dec 2026: "think for future also"). */
export type Permission = 'all_leads' | 'assign_leads' | 'see_numbers' | 'approve_numbers' | 'whatsapp_reply' | 'whatsapp_templates'
  | 'listings' | 'marketing' | 'owner_screens' | 'team'
const NONE: Record<Permission, boolean> = {
  all_leads: false, assign_leads: false, see_numbers: false, approve_numbers: false, whatsapp_reply: false, whatsapp_templates: false,
  listings: false, marketing: false, owner_screens: false, team: false,
}
const LEAD_DESK = { all_leads: true, assign_leads: true, see_numbers: true, approve_numbers: true }
const WORKS_LEADS = { whatsapp_reply: true, whatsapp_templates: true }
export const ROLE_CAN: Record<Role, Record<Permission, boolean>> = {
  admin: Object.fromEntries(Object.keys(NONE).map((k) => [k, true])) as Record<Permission, boolean>,
  presales: { ...NONE, ...LEAD_DESK, ...WORKS_LEADS },
  sales: { ...NONE, ...WORKS_LEADS },
  agent: { ...NONE, ...WORKS_LEADS, listings: true, marketing: true },
}

export function roleCan(role: Role | null, permission: Permission): boolean {
  return role !== null && !!ROLE_CAN[role]?.[permission]
}

export interface Me {
  role: Role
  can: Partial<Record<Permission, boolean>>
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
  /** on, and (where sign-in needs an invite) their number has one */
  can_sign_in?: boolean
}

/** What adding or switching on a team member returns: their row, and their personal sign-in code once, when one was made. */
export interface MemberAccess extends Member {
  created?: boolean
  code: string | null
  whatsapp_message: string | null
  whatsapp_url: string | null
}

export function isRole(v: unknown): v is Role {
  return typeof v === 'string' && (ROLES as string[]).includes(v)
}

/** Admin and presales work every lead and pass them on. */
export function managesLeads(role: Role | null): boolean {
  return roleCan(role, 'assign_leads')
}

/** Presales and sales are the house's own staff: no listings, marketing or own website of theirs in Studio. */
export function isStaff(role: Role | null): boolean {
  return role === 'presales' || role === 'sales'
}

/** Screens of an agent's own business, shut for staff (they would show an empty, confusing page). */
export const AGENT_BUSINESS_PATHS = ['/studio/listings', '/studio/content', '/studio/results', '/studio/radar', '/studio/area-photos']

/** The Desk (team summary and Coverage) is for the people who manage leads: admin and pre-sales. */
export function deskPath(path: string): boolean {
  return path === '/studio/desk' || path.startsWith('/studio/desk/')
}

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
  addMember: (phone: string, name: string, role: Role) => call<MemberAccess>('/member', { method: 'POST', json: { phone, name, role } }),
  setActive: (userId: string, active: boolean) =>
    call<MemberAccess>(`/member/${encodeURIComponent(userId)}/active`, { method: 'PUT', json: { active } }),
}
