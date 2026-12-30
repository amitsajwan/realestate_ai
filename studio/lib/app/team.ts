/** Studio roles (backend /team, onboarding/roles.py). The server decides each route; these rules only say which screens to show.
 *  admin: everything. presales: every lead of the house and assigning them, plus any agent's listings; no SEO, site, content or
 *  settings. sales: an in-house closer with the leads given to them, plus the house's listings. agent: a partner agent with their
 *  own leads and listings. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { authHeaders, OWN } from './chair'
import { getToken } from './session'
import { isFixtureMode } from './client'
import { fixtureTeam } from './fixtures-team'
import type { LeadDetail } from './types'

export type Role = 'admin' | 'presales' | 'sales' | 'agent'
export const ROLES: Role[] = ['admin', 'presales', 'sales', 'agent']

export const ROLE_LABEL: Record<Role, string> = { admin: 'Admin', presales: 'Pre-sales', sales: 'Sales', agent: 'Agent' }
export const ROLE_NOTE: Record<Role, string> = {
  admin: 'Everything in Studio, the team included.',
  presales: 'Every lead and every buyer number: answers buyers, assigns leads and approves numbers. Adds and updates any agent’s listings. No SEO, site, content or settings.',
  sales: 'The leads given to them: chats, calls, visits, follow-ups. A buyer number shows once the team approves it. Adds and updates Avasetu’s listings.',
  agent: 'A partner agent: their own leads and listings. A buyer number the team gives them shows once approved.',
}

/** What a role may do (backend onboarding/roles.py CAN). The server checks every route; screens ask `roleCan` to decide what to
 *  show. A new role is one more row here and there, never a new `if role ===` (owner, 18 Dec 2026: "think for future also"). */
export type Permission = 'all_leads' | 'assign_leads' | 'see_numbers' | 'approve_numbers' | 'whatsapp_reply' | 'whatsapp_templates'
  | 'listings' | 'all_listings' | 'remove_listings' | 'marketing' | 'owner_screens' | 'team'
const NONE: Record<Permission, boolean> = {
  all_leads: false, assign_leads: false, see_numbers: false, approve_numbers: false, whatsapp_reply: false, whatsapp_templates: false,
  listings: false, all_listings: false, remove_listings: false, marketing: false, owner_screens: false, team: false,
}
const LEAD_DESK = { all_leads: true, assign_leads: true, see_numbers: true, approve_numbers: true }
const WORKS_LEADS = { whatsapp_reply: true, whatsapp_templates: true }
export const ROLE_CAN: Record<Role, Record<Permission, boolean>> = {
  admin: Object.fromEntries(Object.keys(NONE).map((k) => [k, true])) as Record<Permission, boolean>,
  presales: { ...NONE, ...LEAD_DESK, ...WORKS_LEADS, listings: true, all_listings: true },
  sales: { ...NONE, ...WORKS_LEADS, listings: true },
  agent: { ...NONE, ...WORKS_LEADS, listings: true, remove_listings: true, marketing: true },
}

export function roleCan(role: Role | null, permission: Permission): boolean {
  return role !== null && !!ROLE_CAN[role]?.[permission]
}

/** One place a person may sit in: their own desk (`team` "own"), or sales in the team of the agent whose account id `team` is. */
export interface ChairOption {
  team: string
  name: string
  role: Role
}

export interface Me {
  role: Role
  can: Partial<Record<Permission, boolean>>
  owner: boolean
  /** The chair in use, and the ones this person has (docs/plan/agent-teams.md). Missing on a server from before teams. */
  team?: string
  sales_chair?: boolean
  runs_team?: boolean
  chairs?: ChairOption[]
}

/** The chair in use, as screens read it (useChair). */
export interface Chair {
  team: string
  role: Role
  /** Sales in an agent's team: only the leads assigned to them. */
  sales_chair: boolean
  /** An agent at their own desk: adds sales people and gives them leads. */
  runs_team: boolean
  chairs: ChairOption[]
}

/** /team/me as a chair. A server from before teams says only the role: one chair, no team. */
export function chairOf(me: Me): Chair {
  const chairs = (Array.isArray(me.chairs) ? me.chairs : []).filter((c) => c && typeof c.team === 'string' && isRole(c.role))
  return { team: me.team ?? OWN, role: me.role, sales_chair: !!me.sales_chair, runs_team: !!me.runs_team, chairs }
}

/** "Avasetu · Pre-sales", "House Deal · Sales". */
export function chairName(c: ChairOption): string {
  return `${c.name?.trim() || (c.team === OWN ? 'My own desk' : 'My team')} · ${ROLE_LABEL[c.role]}`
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

/** One of an agent's own sales people (GET /team/mine). */
export interface TeamPerson {
  user_id: string
  name: string
  phone: string
  active: boolean
  added_at: string | null
  /** Open leads this agent gave them. */
  open_leads: number
  /** The places (keys of teamApi.places) whose new leads go to them by themselves; absent on an older server. */
  areas?: string[]
  area_names?: string[]
}

/** One of the agent's own areas, to pick for a sales person. */
export interface TeamPlace { key: string; name: string; zone: string }

/** "Kharadi, Wagholi", and not a wall of names. */
export const listNames = (names: string[]) => (names.length > 5 ? `${names.slice(0, 4).join(', ')} and ${names.length - 4} more` : names.join(', '))

/** The most leads the server gives out in one go. */
export const MAX_ASSIGN = 200

/** Who in the agent's team works a lead, and whether they were shown the buyer's number: on every lead the server sends. */
export interface LeadTeam {
  assigned?: { id: string; name: string; at: string | null } | null
  number_shown_to_assigned?: boolean
}

export function firstName(name: string | null | undefined, otherwise = 'them'): string {
  return (name ?? '').trim().split(/\s+/)[0] || otherwise
}

export const countOf = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

export function isRole(v: unknown): v is Role {
  return typeof v === 'string' && (ROLES as string[]).includes(v)
}

/** Admin and presales work every lead and pass them on. */
export function managesLeads(role: Role | null): boolean {
  return roleCan(role, 'assign_leads')
}

/** Presales and sales are the house's own staff: no marketing or own website of theirs in Studio. Sales work the house's
 *  listings, pre-sales any agent's. */
export function isStaff(role: Role | null): boolean {
  return role === 'presales' || role === 'sales'
}

/** What sales do not open besides an agent's business: the lead board is where agents ask us for buyers (22 Dec 2026). */
export function salesShutPath(path: string): boolean {
  return ['/studio/lead-board', '/studio/import'].some((p) => path === p || path.startsWith(p + '/'))
}

/** Where an agent adds their own sales people. */
export const MY_TEAM_PATH = '/studio/my-team'

/** Screens of an agent's own business, shut for staff (they would show an empty, confusing page). */
export const AGENT_BUSINESS_PATHS = ['/studio/content', '/studio/results', '/studio/radar', '/studio/area-photos']

/** The Desk (team summary and Coverage) is for the people who manage leads: admin and pre-sales. */
export function deskPath(path: string): boolean {
  return path === '/studio/desk' || path.startsWith('/studio/desk/')
}

/** Whether this path is shut for house or team staff. The listings are the house staff's too (owner, 30 Dec 2026), except
 *  marketing them, and for sales the activity of a listing (its numbers are of the leads on their own account). Someone sitting
 *  as sales in an agent's team (`salesChair`) opens none of them: those are the agent's. */
export function agentBusinessPath(path: string, role: Role | null = null, salesChair = false): boolean {
  if (AGENT_BUSINESS_PATHS.some((p) => path === p || path.startsWith(p + '/'))) return true
  if (path !== '/studio/listings' && !path.startsWith('/studio/listings/')) return false
  if (salesChair || !roleCan(role, 'listings')) return true
  const screen = path.split('/')[4] ?? ''
  return (screen === 'marketing' && !roleCan(role, 'marketing')) || (screen === 'activity' && role === 'sales')
}

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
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

const real = {
  me: () => call<Me>('/team/me'),
  list: async (): Promise<Member[]> => (await call<{ items: Member[] }>('/team')).items ?? [],
  setRole: (phone: string, role: Role) => call<Member>('/team/role', { method: 'PUT', json: { phone, role } }),
  addMember: (phone: string, name: string, role: Role) => call<MemberAccess>('/team/member', { method: 'POST', json: { phone, name, role } }),
  setActive: (userId: string, active: boolean) =>
    call<MemberAccess>(`/team/member/${encodeURIComponent(userId)}/active`, { method: 'PUT', json: { active } }),
  /** An agent's own sales people. */
  mine: async (): Promise<TeamPerson[]> => (await call<{ items: TeamPerson[] }>('/team/mine')).items ?? [],
  addMine: (phone: string, name: string, areas?: string[]) => call<MemberAccess>('/team/mine', { method: 'POST', json: { phone, name, areas } }),
  /** Whose leads go to them by themselves. `openToo`: also the open ones there that nobody has. */
  setAreas: (userId: string, areas: string[], openToo: boolean) =>
    call<TeamPerson>(`/team/mine/${encodeURIComponent(userId)}/areas`, { method: 'PUT', json: { areas, open_too: openToo } }),
  places: async (): Promise<TeamPlace[]> => (await call<{ items: TeamPlace[] }>('/team/places')).items ?? [],
  setMineActive: (userId: string, active: boolean) =>
    call<Partial<MemberAccess> | null>(`/team/mine/${encodeURIComponent(userId)}/active`, { method: 'PUT', json: { active } }),
  /** Give a lead to one of them, or null to take it back. */
  assign: (leadId: string, userId: string | null) =>
    call<LeadDetail>(`/inbox/leads/${encodeURIComponent(leadId)}/assign`, { method: 'PUT', json: { user_id: userId } }),
  /** Give several leads to one of them. */
  assignMany: (leadIds: string[], userId: string) =>
    call<{ assigned: number; skipped: number }>('/inbox/leads/assign', { method: 'POST', json: { lead_ids: leadIds, user_id: userId } }),
  /** Show the buyer's number to the person who has the lead, or hide it. */
  showNumber: (leadId: string, show: boolean) =>
    call<LeadDetail>(`/inbox/leads/${encodeURIComponent(leadId)}/number/team`, { method: 'PUT', json: { show } }),
}

export const teamApi: typeof real = {
  ...real,
  me: () => (isFixtureMode() ? fixtureTeam.me() : real.me()),
  mine: () => (isFixtureMode() ? fixtureTeam.mine() : real.mine()),
  addMine: (phone, name, areas) => (isFixtureMode() ? fixtureTeam.addMine(phone, name, areas) : real.addMine(phone, name, areas)),
  setAreas: (id, areas, openToo) => (isFixtureMode() ? fixtureTeam.setAreas(id, areas) : real.setAreas(id, areas, openToo)),
  places: () => (isFixtureMode() ? fixtureTeam.places() : real.places()),
  setMineActive: (id, active) => (isFixtureMode() ? fixtureTeam.setMineActive(id, active) : real.setMineActive(id, active)),
  assign: (leadId, userId) => (isFixtureMode() ? fixtureTeam.assign(leadId, userId) : real.assign(leadId, userId)),
  assignMany: (ids, userId) => (isFixtureMode() ? fixtureTeam.assignMany(ids, userId) : real.assignMany(ids, userId)),
  showNumber: (leadId, show) => (isFixtureMode() ? fixtureTeam.showNumber(leadId, show) : real.showNumber(leadId, show)),
}
