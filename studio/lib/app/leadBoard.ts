/** Lead board (backend /lead-board, inbox/board.py): the owner's open buyer leads without name or number, for MahaRERA-verified
 *  agents across Pune to ask for, free. Offers are off (2026-11-27): no screen asks for or shows one. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import type { PassResult } from './inbox'
import { authHeaders } from './chair'
import { getToken } from './session'
import { isFixtureMode } from './client'
import type { ContactStatus, Stage } from './types'
import type { ProjectLink, ProjectPrice } from './projectLink'
import { boardFixture } from './fixtures-owner'

export interface BoardAsk {
  note: string | null
  at: string
}

export interface OwnerAsk extends BoardAsk { agent_id: string; agent_name: string }

export interface BoardActivity {
  /** Pages in the order first opened, with minutes read (0 = under half a minute). */
  pages: { label: string; minutes: number }[]
  more_pages: number
  page_count: number
  projects_seen: number
  visits: number
  days: number
  read_min: number
  device: 'Phone' | 'Tablet' | 'Computer' | null
  city: string | null
  taps: string[]
  enquiries: number
}

/** "2 visits on 2 days · 9 min reading · Phone · Wagholi" */
export function activityLine(a: BoardActivity): string {
  const parts = [
    a.visits ? `${a.visits} visit${a.visits === 1 ? '' : 's'}${a.days > 1 ? ` on ${a.days} days` : ''}` : null,
    a.read_min ? `${a.read_min} min reading` : null,
    a.device,
    a.city,
  ]
  return parts.filter(Boolean).join(' · ')
}

export interface BoardCard {
  ref: string
  project: string | null
  areas: string[]
  bhk: string | null
  budget: string | null
  when: string | null
  paying: string | null
  wants: string | null
  came_from: string
  abroad?: import('./types').Abroad | null
  /** "Came in 2 days ago" */
  age: string
  created_at: string
  last_active_at: string
  temperature: 'hot' | 'warm' | 'cold'
  /** talked = they wrote back or picked up our call; number = they left a mobile number, nothing more yet; no_number = they said what
   *  they want but left no number. */
  genuine: 'called' | 'replied' | 'number' | 'no_number'
  signals: string[]
  /** What they did on the site (no names or numbers). */
  activity: BoardActivity
  /** A reason to look twice, e.g. they also opened our pages for agents. */
  caution: string | null
  /** Nothing known of what they want (no project, area, size, budget or date): a number to call, listed below real buyers. */
  contact_only?: boolean
  /** "Waiting since 30 Nov, 5:46 pm" while nobody on our side has reached them or their last message is unanswered. */
  waiting?: string | null
  /** Why this buyer fits the viewer ("You have a listing in this project", "You cover Wagholi"); empty = nothing we know says so. */
  fit: string[]
  /** How many agents asked. */
  asked: number
  mine: BoardAsk | null
  /** "Given to an agent 2 hours after it came in": another agent has it, so it cannot be asked for. */
  given: string | null
  /** Owner only. */
  lead_id?: string
  asks?: OwnerAsk[]
  /** Owner only: the oldest thing they asked of us that nobody has done (backend inbox/promises.py). */
  request?: OwnerRequest | null
  /** Owner only: the agent who has the lead; null while it is ours. */
  holder?: string | null
  /** Owner only: which tab it is on. */
  stage?: LeadStage
  new_today?: boolean
  /** Owner only: "30 Nov, 4:48 pm" (India time). */
  came_in?: string
  /** Owner only: 'wrong_number' | 'not_interested' when the bot ended the chat. */
  not_a_lead?: string | null
  /** Owner only: what happened, oldest first. */
  history?: HistoryStep[]
  /** Owner only: the lead's stage (new, contacted, site_visit, negotiating, lost). */
  status?: Stage
  /** Owner only: who is waiting for whom, as Studio's Leads list says it. */
  contact?: ContactStatus
  /** Owner only: who it was passed to, when, and how (by hand, a rule, the board). */
  passed?: { to: string; at: string | null; by: string | null } | null
  /** Owner only: the project page it is about: full address, name, and the page's price range (areastats/leadlinks). */
  project_url?: string | null
  project_name?: string | null
  project_price?: ProjectPrice | null
  /** Owner only: whether a PERSON reached them: a call they picked up or a message a person wrote. tried = calls, none picked
   * up (a try, not reached); auto = only automatic messages. */
  reached?: { by: 'call' | 'message' | 'tried' | 'auto' | null; at: string | null }
}

export type LeadStage = 'act' | 'contact' | 'agent' | 'open' | 'closed'
export type RequestKind = 'floor_plans' | 'price_sheet' | 'brochure' | 'visit' | 'callback' | 'reply' | 'report' | 'new_lead'

export interface OwnerRequest {
  kind: RequestKind
  /** "Floor plans and price sheet", "Call back" */
  label: string
  /** The question or promise in a few words. */
  what: string
  /** When they asked: the wait runs from here. */
  at: string
  action: 'Send' | 'Call' | 'Book' | 'Reply'
  /** They told our check-in nobody called: a promise we did not keep. */
  broken: boolean
}

export interface HistoryStep {
  at: string
  when: string
  who: 'buyer' | 'bot' | 'team' | 'auto' | 'site' | 'call'
  who_word: string
  what: string
  /** A logged call: the owner can remove it when it was logged by mistake (its `at` names it). */
  call?: boolean
}

export interface BoardTotals {
  days: number
  waiting: { count: number; oldest_at: string | null; oldest: string | null }
  callbacks: { count: number; assigned: number }
  promises_broken: number
  new: { count: number; need: number; contact_only: number; wrong_number: number
    per_day: { date: string; label: string; need: number; contact_only: number; wrong_number: number }[] }
}

/** Owner: an agent to send the board to from the owner's own WhatsApp. */
export interface BoardAgent { agent_id: string; name: string; first_name: string; whatsapp: string; listings: number; asked: number }

/** What buyers did on our pages in the last `days` (robots and our own browsers left out): real activity, never made up. */
export interface BoardDemand {
  days: number
  /** People who read our pages. */
  visitors: number
  enquiries: number
  /** Leads on the board that came in within `days`. */
  new_leads: number
  /** Most-read areas: people who read the area's pages, and enquiries made on them. */
  areas: { area: string; readers: number; enquiries: number }[]
}

/** An agent whose MahaRERA agent number is not verified yet sees why, and no cards. */
export interface BoardLock { status: 'pending' | 'rejected'; reason: string }

export interface Board {
  items: BoardCard[]
  owner: boolean
  /** "View as an agent": read only. */
  preview?: boolean
  demand?: BoardDemand
  locked?: BoardLock
  /** Owner only: the four numbers across the top. */
  totals?: BoardTotals
}

/** The link the owner sends to agents. */
export const BOARD_PATH = '/studio/lead-board'

/** Demo mode as an agent (localStorage app_fixture_agent=1) sees the board as agents do. */
function fixtureAsAgent(): boolean {
  try { return window.localStorage.getItem('app_fixture_agent') === '1' } catch { return false }
}

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  if (isFixtureMode()) return boardFixture(path, init.method, !fixtureAsAgent()) as T
  const headers: Record<string, string> = { Accept: 'application/json' }
  Object.assign(headers, authHeaders(getToken()))
  let body: string | undefined
  if (init.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  let res: Response
  try {
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1/lead-board${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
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

export const boardApi = {
  /** asAgent: the board as any other agent sees it. */
  get: (asAgent = false) => call<Board>(asAgent ? '?as_agent=true' : ''),
  ask: (ref: string, note: string) => call<BoardAsk>(`/${encodeURIComponent(ref)}/ask`, { method: 'POST', json: { note: note || null } }),
  withdraw: (ref: string) => call<{ ok: boolean }>(`/${encodeURIComponent(ref)}/ask`, { method: 'DELETE' }),
  /** Owner: take a lead off the board. */
  remove: (ref: string) => call<{ ok: boolean }>(`/${encodeURIComponent(ref)}/remove`, { method: 'POST' }),
  /** Owner: the agents to send the board to. */
  agents: async (): Promise<BoardAgent[]> => (await call<{ items: BoardAgent[] }>('/agents')).items ?? [],
  /** Owner: what the buyer waited for is done; off Act now until they ask again. */
  /** What was done, in a note (required). */
  done: (ref: string, note: string) => call<{ ok: boolean }>(`/${encodeURIComponent(ref)}/done`, { method: 'POST', json: { note } }),
  /** The owner takes out a call logged by mistake; a lead it made Contacted goes back. */
  removeCall: (ref: string, at: string, note: string) =>
    call<{ ok: boolean; stage: Stage }>(`/${encodeURIComponent(ref)}/remove-call`, { method: 'POST', json: { at, note } }),
  give: (ref: string, agentId: string) => call<PassResult>(`/${encodeURIComponent(ref)}/give`, { method: 'POST', json: { agent_id: agentId } }),
  /** Owner: say no to one agent's ask; the lead stays on the board and the agent is told. */
  decline: (ref: string, agentId: string) => call<{ ok: boolean }>(`/${encodeURIComponent(ref)}/decline`, { method: 'POST', json: { agent_id: agentId } }),
}

/** Leads per area, busiest first (ties by name): the counts on the area chips. A lead in two areas counts in both. */
export function areaCounts(items: Pick<BoardCard, 'areas'>[]): { area: string; count: number }[] {
  const n = new Map<string, number>()
  for (const c of items) for (const a of new Set(c.areas)) n.set(a, (n.get(a) ?? 0) + 1)
  return Array.from(n, ([area, count]) => ({ area, count })).sort((x, y) => y.count - x.count || x.area.localeCompare(y.area))
}

/** BHKs on the board in order ("1 BHK", "2 BHK", ...): the BHK chips. */
export function bhkOptions(items: Pick<BoardCard, 'bhk'>[]): string[] {
  return Array.from(new Set(items.map((c) => c.bhk).filter(Boolean) as string[])).sort((a, b) => parseFloat(a) - parseFloat(b) || a.localeCompare(b))
}

export type BoardScope = 'fits' | 'all'

/** The cards a filter keeps: "Fits you" (a reason it fits) or "All Pune", then an area and a BHK if picked. */
export function filterCards<T extends Pick<BoardCard, 'fit' | 'areas' | 'bhk'>>(items: T[], scope: BoardScope, area: string | null, bhk: string | null): T[] {
  return items.filter((c) => (scope === 'all' || c.fit.length > 0) && (!area || c.areas.includes(area)) && (!bhk || c.bhk === bhk))
}

/** The card's headline: the project they asked about, else what and where. */
export function boardTitle(c: Pick<BoardCard, 'project' | 'bhk' | 'areas'>): string {
  if (c.project) return c.project
  const where = c.areas.slice(0, 2).join(', ')
  return `${c.bhk ?? 'A home'}${where ? ` in ${where}` : ' in Pune'}`
}

/** The WhatsApp text the owner sends agents with the link: how many buyers, and where. */
export function shareText(items: BoardCard[], url: string, firstName?: string): string {
  const areas = Array.from(new Set(items.flatMap((c) => c.areas))).slice(0, 4)
  const replied = items.filter((c) => c.genuine === 'called' || c.genuine === 'replied').length
  return [
    ...(firstName ? [`Namaste ${firstName} ji, Avasetu team here.`] : []),
    `${items.length} buyer lead${items.length === 1 ? '' : 's'} on Avasetu${areas.length ? ` (${areas.join(', ')})` : ''}${replied ? `, ${replied} already replied to us` : ''}.`,
    'See what each buyer wants and ask for the ones you can serve. Name and number come to you when the lead is given to you.',
    url,
    'Avasetu team',
  ].join('\n\n')
}

// ---- the owner's board: who is waiting on us, and what we promised (owner's design, 5 Dec 2026) --------------------------------

/** A wait past this shows in red. */
export const LATE_MS = 12 * 3600_000

function ms(iso: string): number {
  return Date.parse(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)
}

/** How long since `iso`: '35 min', '23 h', '4 d 20 h'. */
export function waitedText(iso: string, now: number = Date.now()): string {
  const mins = Math.max(0, Math.floor((now - ms(iso)) / 60_000))
  if (mins < 60) return `${mins} min`
  const hours = Math.floor(mins / 60)
  return hours < 24 ? `${hours} h` : `${Math.floor(hours / 24)} d ${hours % 24} h`
}

export function isLate(iso: string, now: number = Date.now()): boolean {
  return now - ms(iso) > LATE_MS
}

export type OwnerTab = 'act' | 'asks' | 'today' | 'agent' | 'contact' | 'closed' | 'all'

export const OWNER_TABS: { key: OwnerTab; label: string }[] = [
  { key: 'act', label: 'Act now' }, { key: 'asks', label: 'Agents asked' }, { key: 'today', label: 'New today' }, { key: 'agent', label: 'With an agent' },
  { key: 'contact', label: 'Contact only' }, { key: 'closed', label: 'Closed' }, { key: 'all', label: 'All' },
]

/** Whether a card belongs on a tab. "With an agent": an agent has it and it is not closed. */
export function onTab(c: BoardCard, tab: OwnerTab): boolean {
  switch (tab) {
    case 'act': return c.stage === 'act'
    case 'asks': return (c.asks?.length ?? 0) > 0 && c.stage !== 'closed'
    case 'today': return !!c.new_today
    case 'agent': return !!c.holder && c.stage !== 'closed'
    case 'contact': return c.stage === 'contact'
    case 'closed': return c.stage === 'closed'
    default: return true
  }
}

/** Longest waiting first; leads waiting on nothing after them, newest first. */
export function byWaiting<T extends Pick<BoardCard, 'request' | 'created_at'>>(items: T[]): T[] {
  return [...items].sort((a, b) => {
    if (a.request && b.request) return ms(a.request.at) - ms(b.request.at)
    if (a.request || b.request) return a.request ? -1 : 1
    return ms(b.created_at) - ms(a.created_at)
  })
}

/** Search the owner's list by area, project, BHK or what they asked for. */
export function matchesSearch(c: BoardCard, q: string): boolean {
  const words = q.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const hay = [c.project, ...c.areas, c.bhk, c.budget, c.request?.label, c.came_from].filter(Boolean).join(' ').toLowerCase()
  return words.every((w) => hay.includes(w))
}

/** Days back; 0 = all time. */
export type Range = 1 | 7 | 30 | 0

export const RANGES: { days: Range; label: string }[] = [{ days: 1, label: 'Today' }, { days: 7, label: '7 days' }, { days: 30, label: '30 days' }, { days: 0, label: 'All time' }]

/** Came in within the range, on every tab, Act now too (2026-12-05: the owner picked 7 days and saw a lead from 24 Oct still
 *  waiting for floor plans; older unkept promises are under All time). */
export function inRange(c: Pick<BoardCard, 'created_at'>, days: Range, now: number = Date.now()): boolean {
  return days === 0 || now - ms(c.created_at) <= days * 86_400_000
}

/** "Waiting on us" for the leads shown: how many, and the one waiting longest with its place and what it wants. */
export function waitingOf(items: BoardCard[]): { count: number; oldest: BoardCard | null } {
  const w = byWaiting(items.filter((c) => c.request))
  return { count: w.length, oldest: w[0] ?? null }
}

/** The buyer's need in a line: "Ravet · 2 BHK", the project with its area, else what we know nothing of. */
export function needLine(c: Pick<BoardCard, 'project' | 'areas' | 'bhk'> & { project_name?: string | null }): string {
  const project = c.project_name || c.project
  const where = project ? [project, c.areas[0]].filter(Boolean).join(', ') : c.areas[0]
  return [where, c.bhk].filter(Boolean).join(' · ') || 'Need not known yet'
}

/** The row's project as the shared project line takes it; null without a project page. */
export function projectOf(c: Pick<BoardCard, 'project_url' | 'project_name' | 'project_price' | 'project'>): ProjectLink | null {
  return c.project_url ? { name: c.project_name || c.project || null, url: c.project_url, price: c.project_price ?? null } : null
}

export type SortKey = 'wait' | 'newest' | 'oldest' | 'hot'

export const SORTS: { key: SortKey; label: string }[] = [
  { key: 'newest', label: 'Newest first' }, { key: 'oldest', label: 'Oldest first' }, { key: 'wait', label: 'Longest waiting' },
  { key: 'hot', label: 'Hottest first' },
]

const HEAT = { hot: 0, warm: 1, cold: 2 } as const

/** The list in the order picked: when it came in (newest first is the default), who waited longest, or how hot, then longest waiting. */
export function sortCards<T extends Pick<BoardCard, 'request' | 'created_at' | 'temperature'>>(items: T[], key: SortKey): T[] {
  if (key === 'wait') return byWaiting(items)
  if (key === 'hot') return [...byWaiting(items)].sort((a, b) => HEAT[a.temperature] - HEAT[b.temperature])
  const dir = key === 'newest' ? -1 : 1
  return [...items].sort((a, b) => dir * (ms(a.created_at) - ms(b.created_at)))
}

/** Whether anyone on our side reached the buyer, in a line: only a call or a person's message counts. */
export function reachedLine(r: BoardCard['reached'], now: number = Date.now()): { text: string; tone: 'ok' | 'bad' } | null {
  if (!r) return null
  if (r.by === 'call') return { text: `A person called ${waitedText(r.at!, now)} ago`, tone: 'ok' }
  if (r.by === 'message') return { text: `A person messaged ${waitedText(r.at!, now)} ago`, tone: 'ok' }
  if (r.by === 'tried') return { text: `Tried calling ${waitedText(r.at!, now)} ago, nobody picked up`, tone: 'bad' }
  if (r.by === 'auto') return { text: 'Only automatic messages so far, no person yet', tone: 'bad' }
  return { text: 'Nobody has reached them yet', tone: 'bad' }
}

/** The reached line in a few words, for a table cell: "Person called 2 h ago", "Only automatic so far", "Nobody yet". */
export function reachedShort(r: BoardCard['reached'], now: number = Date.now()): { text: string; tone: 'ok' | 'bad' } | null {
  if (!r) return null
  if (r.by === 'call') return { text: `Person called ${waitedText(r.at!, now)} ago`, tone: 'ok' }
  if (r.by === 'message') return { text: `Person wrote ${waitedText(r.at!, now)} ago`, tone: 'ok' }
  if (r.by === 'tried') return { text: `Tried calling ${waitedText(r.at!, now)} ago, no answer`, tone: 'bad' }
  return { text: r.by === 'auto' ? 'Only automatic so far' : 'Nobody yet', tone: 'bad' }
}

// ---- agents asked: who wants which lead, and how long they have waited for our answer (owner, 6 Dec 2026) --------------------

/** An agent's ask unanswered past this shows in red: agents should hear back within working hours. */
export const ASK_LATE_MS = 2 * 3600_000

export function askLate(iso: string, now: number = Date.now()): boolean {
  return now - ms(iso) > ASK_LATE_MS
}

/** Leads with open asks, the one whose oldest ask has waited longest first; each lead's asks oldest first. */
export function byOldestAsk<T extends Pick<BoardCard, 'asks'>>(items: T[]): T[] {
  const first = (c: T) => Math.min(...(c.asks ?? []).map((a) => ms(a.at)))
  return items.filter((c) => (c.asks?.length ?? 0) > 0).sort((a, b) => first(a) - first(b))
}

/** Every agent with an open ask, most asks first: the agent chips. */
export function askAgents(items: Pick<BoardCard, 'asks'>[]): { agent_id: string; name: string; count: number }[] {
  const n = new Map<string, { agent_id: string; name: string; count: number }>()
  for (const c of items) for (const a of c.asks ?? []) {
    const row = n.get(a.agent_id) ?? { agent_id: a.agent_id, name: a.agent_name, count: 0 }
    row.count += 1
    n.set(a.agent_id, row)
  }
  return Array.from(n.values()).sort((x, y) => y.count - x.count || x.name.localeCompare(y.name))
}

/** How many asks are open, and the oldest one. */
export function askTotals(items: Pick<BoardCard, 'asks'>[]): { open: number; leads: number; oldest: string | null } {
  const all = items.flatMap((c) => c.asks ?? [])
  const oldest = all.reduce<string | null>((o, a) => (!o || ms(a.at) < ms(o) ? a.at : o), null)
  return { open: all.length, leads: items.filter((c) => (c.asks?.length ?? 0) > 0).length, oldest }
}

/** Leads given out from the board, newest hand-over first: who has them and whether a person reached the buyer since. */
export function givenFromBoard<T extends Pick<BoardCard, 'passed' | 'created_at'>>(items: T[]): T[] {
  const at = (c: T) => (c.passed?.at ? ms(c.passed.at) : ms(c.created_at))
  return items.filter((c) => c.passed?.by === 'board').sort((a, b) => at(b) - at(a))
}
