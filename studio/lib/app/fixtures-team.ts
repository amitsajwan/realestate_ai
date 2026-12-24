/** Demo mode for agent teams (docs/plan/agent-teams.md). localStorage `app_fixture_seat` picks who is signed in:
 *    team_agent   an agent with two sales people (one switched off) and one lead given out
 *    new_agent    an agent with nobody in the team yet
 *    team_sales   an agent's sales person, with no desk of their own
 *    two_chairs   our pre-sales person who is also sales in an agent's team: the header has the switch
 *  Without it, `app_fixture_role` (admin | presales | sales | agent) still says the role, one chair each. */
import { chosenTeam, OWN, validTeam } from './chair'
import { api } from './client'
import type { ChairOption, LeadTeam, Me, MemberAccess, Role, TeamPerson, TeamPlace } from './team'

export const SEAT_KEY = 'app_fixture_seat'
const HOUSE_DEAL = 'fxhousedeal'
type SeatName = 'team_agent' | 'new_agent' | 'team_sales' | 'two_chairs'

function seatName(): SeatName | null {
  try {
    const v = window.localStorage.getItem(SEAT_KEY)
    return v === 'team_agent' || v === 'new_agent' || v === 'team_sales' || v === 'two_chairs' ? v : null
  } catch {
    return null
  }
}

/** The chair picked in the switch, when this demo person has it; else their first. */
function sittingIn(chairs: ChairOption[]): ChairOption {
  const wanted = chosenTeam()
  return chairs.find((c) => validTeam(wanted) && c.team === wanted) ?? chairs[0]
}

/** What GET /team/me answers in demo mode; `role` is the one from app_fixture_role. */
export function fixtureMe(role: Role): Me {
  const seat = seatName()
  const own = (r: Role, name: string): ChairOption => ({ team: OWN, name, role: r })
  const sales: ChairOption = { team: HOUSE_DEAL, name: 'House Deal', role: 'sales' }
  const chairs = seat === 'team_sales' ? [sales]
    : seat === 'two_chairs' ? [own('presales', 'Avasetu'), sales]
      : seat ? [own('agent', 'House Deal')]
        : [own(role, role === 'agent' ? 'House Deal' : 'Avasetu')]
  const now = sittingIn(chairs)
  return { role: now.role, can: {}, owner: now.role === 'admin', team: now.team, sales_chair: now.team !== OWN,
    runs_team: now.team === OWN && now.role === 'agent', chairs }
}

let people: TeamPerson[] | null = null
function team(): TeamPerson[] {
  return (people ??= seatName() === 'team_agent' ? [
    { user_id: 'fxrahul', name: 'Rahul Patil', phone: '+919822011223', active: true, added_at: '2026-12-10T06:00:00Z', open_leads: 3, areas: ['kharadi', 'wagholi'] },
    { user_id: 'fxsonal', name: 'Sonal Kale', phone: '+919822044556', active: true, added_at: '2026-12-18T06:00:00Z', open_leads: 1 },
    { user_id: 'fxvikas', name: 'Vikas More', phone: '+919822077889', active: false, added_at: '2026-11-02T06:00:00Z', open_leads: 0 },
  ] : [])
}
const given = new Map<string, LeadTeam>()

/** A demo lead or row as the server sends it with teams: who has it, and whether they see the number (fixtures.ts). */
export function withTeam<T extends { id: string }>(lead: T): T & LeadTeam {
  const seat = seatName()
  if (!seat) return lead
  const nobody: LeadTeam = { assigned: null, number_shown_to_assigned: false }
  // the demo leads come with a person of the demo team on some of them; a sales person only gets the ones that are theirs
  const before: LeadTeam = seat === 'team_agent' && team().some((p) => p.active && p.user_id === (lead as LeadTeam).assigned?.id) ? { ...nobody, ...(lead as LeadTeam) }
    : seat === 'team_sales' ? { assigned: { id: 'fxrahul', name: 'Rahul Patil', at: null }, number_shown_to_assigned: true } : nobody
  // a lead that is with a colleague: they look at it, without the number (backend tracking/due.read_only)
  const theirs = seat === 'team_sales' ? (lead as LeadTeam).assigned : null
  if (theirs && theirs.id !== 'fxrahul') return { ...lead, assigned: theirs, number_shown_to_assigned: false, read_only: true, phone: '', phone_locked: true }
  const { assigned, number_shown_to_assigned } = given.get(lead.id) ?? before
  return { ...lead, assigned, number_shown_to_assigned }
}

const DEMO_PLACES: TeamPlace[] = [
  { key: 'kharadi', name: 'Kharadi', zone: 'East Pune', own: true }, { key: 'wagholi', name: 'Wagholi', zone: 'East Pune', own: true },
  { key: 'hadapsar', name: 'Hadapsar', zone: 'East Pune' },
  { key: 'baner', name: 'Baner', zone: 'West Pune', own: true }, { key: 'hinjewadi', name: 'Hinjewadi', zone: 'West Pune' },
]

export const fixtureTeam = {
  me: async (): Promise<Me> => {
    const role = (() => { try { return window.localStorage.getItem('app_fixture_role') } catch { return null } })()
    return fixtureMe(role === 'presales' || role === 'sales' || role === 'agent' ? role : 'admin')
  },
  mine: async (): Promise<TeamPerson[]> => team().map((p) => ({ ...p })),
  places: async () => DEMO_PLACES,
  setAreas: async (id: string, areas: string[]): Promise<TeamPerson> => {
    const p = team().find((x) => x.user_id === id)!
    p.areas = areas
    return { ...p }
  },
  addMine: async (phone: string, name: string, areas?: string[]): Promise<MemberAccess> => {
    const number = `+91${phone.replace(/\D/g, '').slice(-10)}`
    let p = team().find((x) => x.phone === number)
    if (p) p.active = true
    else {
      p = { user_id: `fx${number.slice(-6)}`, name, phone: number, active: true, added_at: new Date().toISOString(), open_leads: 0, areas }
      team().push(p)
    }
    const message = `Hi ${p.name.split(' ')[0]}, House Deal added you to their team on Avasetu Studio.\nOpen avasetu.in/join, enter your mobile number and this code: 482913`
    return { user_id: p.user_id, phone: number, name: p.name, owner: false, role: 'sales', active: true, role_set_at: null, created: true,
      code: '482913', whatsapp_message: message, whatsapp_url: `https://wa.me/${number.slice(1)}?text=${encodeURIComponent(message)}` }
  },
  setMineActive: async (id: string, active: boolean): Promise<null> => {
    const p = team().find((x) => x.user_id === id)
    if (p) Object.assign(p, active ? { active } : { active, open_leads: 0 })
    if (!active) for (const [k, v] of given) if (v.assigned?.id === id) given.delete(k)
    return null
  },
  assign: async (leadId: string, userId: string | null) => {
    const before = team().find((x) => x.user_id === given.get(leadId)?.assigned?.id)
    if (before) before.open_leads -= 1
    const p = team().find((x) => x.user_id === userId)
    if (p) p.open_leads += 1
    given.set(leadId, { assigned: p ? { id: p.user_id, name: p.name, at: new Date().toISOString() } : null, number_shown_to_assigned: false })
    return api.getLead(leadId)
  },
  showNumber: async (leadId: string, show: boolean) => {
    given.set(leadId, { ...given.get(leadId), number_shown_to_assigned: show })
    return api.getLead(leadId)
  },
}
