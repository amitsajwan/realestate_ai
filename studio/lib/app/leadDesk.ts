/** The lead desk (backend /lead-desk, inbox/desk.py; spec of 6 Dec 2026): every lead's response clock and the one-tap actions on it.
 *  A hot lead must be reminded in 5 minutes, the owner told in 15 and the lead moved in 30, counted in working hours (9 am to
 *  9 pm IST); the clock stops only when a person calls or writes. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { authHeaders } from './chair'
import { getToken } from './session'
import { isFixtureMode } from './client'

export type Heat = 'hot' | 'warm' | 'cold'
export type Outcome = 'spoke_interested' | 'spoke_not_interested' | 'no_answer' | 'wrong_number' | 'visit_booked'

export interface DeskStep { step: string; word: string; when: string; at: string; shadow?: boolean; would?: string; to?: string; by?: string }

export interface DeskRow {
  lead_id: string
  name: string | null
  phone: string | null
  /** Passed to this agent and not claimed: no number, Call or WhatsApp until Claim. */
  phone_locked?: boolean
  project: string | null
  area: string | null
  wants: string | null
  budget: string | null
  bhk: number | null
  source: string
  signals: string[]
  /** Why it waits, in one line: enquired and nobody called, said nobody called, or a call due again. */
  why: string
  /** What the buyer last wrote in a chat, in their words; null when they wrote nothing we can show. */
  said: string | null
  /** The project's page on the site. */
  project_url: string | null
  heat: Heat
  kind: 'lead' | 'checkin' | null
  started_at: string | null
  /** Working minutes until the owner is told; negative once past it; null when no clock runs (a follow-up). */
  minutes_left: number | null
  overdue: boolean
  next_step: { step: string; at: string } | null
  claimed_at: string | null
  claimed_by: string | null
  backlog: boolean
  /** Owner only: who has it. */
  holder: string | null
  holder_id: string | null
  follow_up_due_at: string | null
  whatsapp_url: string | null
  tel: string | null
  has_project: boolean
  steps: DeskStep[]
  /** On `waiting` rows: what the buyer asked of us that nobody has done (backend inbox/promises.open_request). */
  request?: DeskRequest
  /** On `follow_ups` and `wrote` rows: its follow-up date has passed. */
  late?: boolean
  /** On `wrote` rows: the buyer's latest message, which nobody on the team has answered. */
  wrote?: { at: string; channel: string; text: string; waited: string; late: boolean }
  /** Big budget or an expensive project (backend tracking/prospect.py). */
  high_value?: boolean
}

export interface DeskRequest {
  /** floor_plans | price_sheet | brochure | visit | callback | reply | report | new_lead */
  kind: string
  label: string
  what: string
  at: string
  /** The main thing to do: Send, Book, Call or Reply */
  action: string
  /** They told our check-in nobody called: a promise we did not keep */
  broken: boolean
  /** "3 d 4 h" */
  waited: string
  /** waited more than 12 hours */
  late: boolean
  /** a team note written since they asked: Act now asks whether the request is finished */
  noted?: { at: string; text: string }
}

/** The owner's "who owes what": per person holding leads, how many of each are late. */
export interface DeskOwe {
  agent_id: string
  name: string
  first_calls: number
  waiting: number
  follow_ups: number
  total: number
}

export interface DeskQueue {
  /** Buyers whose latest message nobody has answered, newest first; absent on older backends. */
  wrote?: DeskRow[]
  items: DeskRow[]
  /** Leads waiting on us for something we said or they asked; absent on older backends. */
  waiting?: DeskRow[]
  follow_ups: DeskRow[]
  /** Owner only. */
  owes?: DeskOwe[]
  available: boolean
  owner: boolean
  /** off | shadow (the clock only writes down what it would do) | on */
  mode: 'off' | 'shadow' | 'on'
  in_hours: boolean
}

export interface AgentStat {
  agent_id: string
  name: string
  leads: number
  contacted: number
  within: number
  late_open: number
  reassigned: number
  median_minutes: number | null
  within_pct: number | null
}

export interface DeskOverview {
  /** "3 leads overdue: 1 hot (32 min), 2 warm"; null when none. */
  strip: string | null
  overdue: { lead_id: string; heat: Heat; minutes: number; waited: string; backlog: boolean; agent_id: string | null }[]
  overdue_count: number
  untouched: number
  by_heat: Record<Heat, number>
  agents: AgentStat[]
  days: number
  mode: 'off' | 'shadow' | 'on'
}

/** Demo mode's brochure and floor plan, so the sheet can be walked through without a server. */
const SAMPLE_MATERIALS: Materials = {
  project: 'Baner Heights', can_send: true, why_not: null, files: [
    { kind: 'floor_plan', label: '2 BHK floor plan', url: 'https://example.test/plan.svg', caption: 'Baner Heights: 2 BHK floor plan', sent_before: false },
    { kind: 'brochure', label: 'Brochure', url: 'https://example.test/brochure.pdf', caption: 'Baner Heights brochure', sent_before: false }],
}

const EMPTY: DeskQueue = { items: [], waiting: [], follow_ups: [], available: true, owner: false, mode: 'shadow', in_hours: true }

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  if (isFixtureMode()) {
    if (path === '/queue') return EMPTY as T
    if (path.startsWith('/overview')) return { strip: null, overdue: [], overdue_count: 0, untouched: 0, by_heat: { hot: 0, warm: 0, cold: 0 }, agents: [], days: 7, mode: 'shadow' } as T
    if (path.endsWith('/materials') && !init.method) return SAMPLE_MATERIALS as T
    if (path.endsWith('/send-materials')) return { ok: true, sent: (init.json as { files: string[] }).files.length, failed: 0 } as T
    return { ok: true } as T
  }
  const headers: Record<string, string> = { Accept: 'application/json' }
  Object.assign(headers, authHeaders(getToken()))
  let body: string | undefined
  if (init.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  let res: Response
  try {
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1/lead-desk${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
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

/** One file we hold for the project a buyer asked about, with the words they would read under it. */
export interface MaterialFile {
  kind: 'floor_plan' | 'brochure' | 'sheet'
  label: string
  url: string
  caption: string
  /** This chat already has it. */
  sent_before: boolean
}

export interface Materials {
  project: string | null
  files: MaterialFile[]
  can_send: boolean
  why_not: string | null
}

const id = (x: string) => encodeURIComponent(x)

export const deskApi = {
  queue: () => call<DeskQueue>('/queue'),
  overview: (days = 7) => call<DeskOverview>(`/overview?days=${days}`),
  claim: (leadId: string) => call<{ ok: boolean; phone?: string | null }>(`/${id(leadId)}/claim`, { method: 'POST' }),
  outcome: (leadId: string, outcome: Outcome, note = '', visitAt?: string) =>
    call<{ ok: boolean; next: string | null; cold: boolean }>(`/${id(leadId)}/outcome`, { method: 'POST', json: { outcome, note, visit_at: visitAt ?? null } }),
  pass: (leadId: string, note = '') => call<{ ok: boolean; to: string }>(`/${id(leadId)}/pass`, { method: 'POST', json: { note } }),
  /** The project's brochure and floor plans, to look at, and why they can't be sent now. Sends nothing. */
  materials: (leadId: string) => call<Materials>(`/${id(leadId)}/materials`),
  /** Only the files picked from that list, by their addresses, into the buyer's open WhatsApp chat. */
  sendMaterials: (leadId: string, files: string[]) =>
    call<{ ok: boolean; sent: number; failed: number }>(`/${id(leadId)}/send-materials`, { method: 'POST', json: { files } }),
  /** What this buyer still waits for, or null (the lead page asks after a team note). */
  request: (leadId: string) => call<{ request: Pick<DeskRequest, 'kind' | 'label' | 'at'> | null }>(`/${id(leadId)}/request`),
  /** What the buyer waited for is done, and how (the lead's holder or the owner). */
  done: (leadId: string, note: string) => call<{ ok: boolean }>(`/${id(leadId)}/done`, { method: 'POST', json: { note } }),
  takeOver: (leadId: string) => call<{ ok: boolean }>(`/${id(leadId)}/take-over`, { method: 'POST' }),
  reassign: (leadIds: string[], to: string) => call<{ moved: string[]; failed: { lead_id: string; why: string }[] }>('/reassign', { method: 'POST', json: { lead_ids: leadIds, to } }),
  setAvailable: (available: boolean) => call<{ available: boolean }>('/availability', { method: 'PUT', json: { available } }),
}

/** Everything on Act now that needs the person: first calls, what buyers wait for, follow-ups due (the tab's count). */
export function owedCount(q: Pick<DeskQueue, 'wrote' | 'items' | 'waiting' | 'follow_ups'> | null | undefined): number {
  return (q?.wrote?.length ?? 0) + (q?.items?.length ?? 0) + (q?.waiting?.length ?? 0) + (q?.follow_ups?.length ?? 0)
}

export const OUTCOMES: { key: Outcome; label: string }[] = [
  { key: 'spoke_interested', label: 'Spoke, interested' },
  { key: 'visit_booked', label: 'Visit booked' },
  { key: 'no_answer', label: 'No answer' },
  { key: 'spoke_not_interested', label: 'Spoke, not interested' },
  { key: 'wrong_number', label: 'Wrong number' },
]

/**
 * "12 min left", "Overdue 8 min", "1 h 5 min left", "Overdue 1 day 19 h", "Overdue 6 days": what the card's countdown says. Past
 * a day it counts days (owner review, 18 Dec 2026: "Overdue 163 h 15 min" had to be worked out), with hours only under 3 days.
 */
export function leftText(minutes: number | null): string {
  if (minutes === null) return ''
  const m = Math.abs(Math.round(minutes))
  const days = Math.floor(m / 1440)
  const hours = Math.floor((m % 1440) / 60)
  const words = m < 60 ? `${m} min`
    : days === 0 ? `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
    : days < 3 ? `${days} day${days > 1 ? 's' : ''}${hours ? ` ${hours} h` : ''}`
    : `${days} days`
  return minutes < 0 ? `Overdue ${words}` : `${words} left`
}

/** The countdown's colour: red when overdue or under 5 minutes, amber under 15, else grey. */
export function leftTone(minutes: number | null): 'red' | 'amber' | 'grey' {
  if (minutes === null) return 'grey'
  if (minutes < 5) return 'red'
  return minutes < 15 ? 'amber' : 'grey'
}
