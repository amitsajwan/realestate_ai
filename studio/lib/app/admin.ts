/** Typed client, types and fixtures for the owner's Admin home (backend /admin). */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, parseErrorBody } from './api'
import { isFixtureMode } from './client'
import { createFixtureConciergeApi } from './concierge'
import type { AgentSummary, CreatedAgent } from './concierge'
import { authHeaders } from './chair'
import { getToken } from './session'

export interface WindowCounts {
  leads: number
  leads_by_source: Record<string, number>
  chat_leads: number
  whatsapp_leads: number
  interest_taps: number
  comments_answered: number
  posts_published: { facebook_page: number; instagram: number }
  news_published: number
}
export interface InviteRequest {
  id: string
  name: string
  /** Masked by the server, like 90******17. */
  mobile: string
  city: string
  message: string
  created_at: string | null
  status: string
}
/** An agent who claimed the free trial himself (TRIAL on WhatsApp): signed in or not, his page, his listings. */
export interface TrialSignup {
  id: string
  name: string
  /** Masked by the server, like 99******83. */
  mobile: string
  via: string
  claimed_at: string | null
  last_login_at: string | null
  signed_up: boolean
  slug: string | null
  listings: number
  /** His MahaRERA agent number as he typed it (not checked yet), or null. */
  rera: string | null
  /** When the number is due (7 days after his site was made) while he has not given it. */
  rera_due_at: string | null
}
export type HealthStatus = 'ok' | 'warn' | 'bad'
export interface HealthRow {
  key: string
  label: string
  status: HealthStatus
  text: string
  fix: string
  last_run_at?: string | null
  /** The rest is said by the server for every row (backend platform/components.py): where it belongs, how much it matters. */
  group?: HealthGroup
  level?: 'down' | 'degraded' | 'todo'
  /** When it last put something out: a reply sent, a post published. */
  last_output_at?: string | null
  /** The failing things this one needs: they are what to fix. */
  waits_for?: string[]
  /** On a red row, what cannot work without it. */
  stops?: string[]
  off?: boolean
  /** Per cent of the last 30 days' checks that were fine; null until there is a day of them. */
  fine_30d?: number | null
}
export type HealthGroup = 'foundations' | 'services' | 'buyers' | 'search' | 'content' | 'facts'
export type ControlFlag = 'posting_paused' | 'comments_paused' | 'news_paused' | 'whatsapp_ai_on'
export interface AdminControls {
  posting_paused: boolean
  comments_paused: boolean
  news_paused: boolean
  whatsapp_ai_on: boolean
  updated_at: string | null
  updated_by: string | null
}
export interface AdminOverview {
  generated_at: string
  counts: { today: WindowCounts; week: WindowCounts }
  waiting: { posts: number; news: number; invite_requests: number }
  invite_requests: InviteRequest[]
  agents: AgentSummary[]
  health: HealthRow[]
  controls: AdminControls
}
export type InvitedRequest = CreatedAgent & { request: InviteRequest }

/** One project the owner put in the hot projects banner (backend areastats/spotlight.py). */
export interface SpotlightPick {
  /** the project page's slug: /projects/<slug> */
  slug: string
  /** area key (backend/app/core/areas.py): shown only on that area's pages, first there; null = every page */
  area: string | null
  /** one short line shown instead of the project's MahaRERA fact */
  note: string
  /** last day shown (YYYY-MM-DD), or null */
  until: string | null
}
/** What the banner shows: the owner's note, else one MahaRERA fact (never a score). */
export interface SpotlightEntry {
  slug: string; name: string; area: string | null; area_slug: string | null; note: string | null; fact: string; source: string; picked: boolean
}
export interface SpotlightConfig {
  /** fill the banner with the hottest projects (by MahaRERA bookings, launches, news, searches) after the picks */
  auto: boolean
  items: SpotlightPick[]
  updated_at: string | null
  updated_by: string | null
  /** the banner as pages with no area show it now */
  preview: SpotlightEntry[]
}

/** A pin for an area map the daily round was not sure of (backend areastats/mappins.py): the owner says yes or no. */
export interface MapPinWaiting {
  regno: string; project: string; registered_name: string | null; promoter: string | null; area: string | null; slug: string | null
  /** the name the project is sold under that Google was asked for */
  sold_as: string | null
  google_name: string | null; address: string | null; lat: number; lon: number
  /** why it is in doubt ("shares 'majestique' with 'Majestique Towers East'") */
  why: string | null
  maps_url: string
}

export interface FloorPlanWaiting {
  regno: string; name: string; path: string; url: string; label: string; site: string | null
  source_url: string | null; source: string | null; found_at: string | null
  /** an agent's plan (source "agent"): the listing it was uploaded with */
  listing_id?: string | null
}

/** A person's note from a project's site (backend areastats/sitevisits.py), as the owner's list shows it. */
export interface SiteVisit {
  regno: string; slug: string | null; project: string | null
  /** the day of the visit, YYYY-MM-DD; the page says "Visited 19 Nov 2026 by House Deal" */
  visited_on: string; by: string; text: string
  /** when it was saved: names the visit to take off the page */
  at: string | null
  withdrawn: boolean
}

export interface SiteVisitIn { project: string; visited_on: string; by?: string; text: string }

/** One agent's MahaRERA check (backend onboarding/verification.py): only verified agents see the lead board. */
export type AgentCheckStatus = 'pending' | 'verified' | 'rejected'
export interface AgentCheck {
  agent_id: string
  slug: string | null
  name: string
  rera_agent_no: string | null
  status: AgentCheckStatus
  checked_at: string | null
  register_url: string | null
  note: string | null
  /** Checked before, but the agent has changed the number since: pending again. */
  number_changed: boolean
}

export interface AdminApi {
  overview(): Promise<AdminOverview>
  setControls(changes: Partial<Record<ControlFlag, boolean>>): Promise<AdminControls>
  inviteRequests(): Promise<InviteRequest[]>
  trialSignups(): Promise<TrialSignup[]>
  invite(id: string): Promise<InvitedRequest>
  dismiss(id: string): Promise<InviteRequest>
  spotlight(): Promise<SpotlightConfig>
  setSpotlight(body: { auto: boolean; items: SpotlightPick[] }): Promise<SpotlightConfig>
  mapPins(): Promise<MapPinWaiting[]>
  decideMapPin(regno: string, approve: boolean): Promise<MapPinWaiting[]>
  floorPlans(): Promise<FloorPlanWaiting[]>
  decideFloorPlan(body: { regno: string; path: string; approve: boolean }): Promise<FloorPlanWaiting[]>
  siteVisits(): Promise<SiteVisit[]>
  addSiteVisit(body: SiteVisitIn): Promise<SiteVisit[]>
  withdrawSiteVisit(project: string, at: string): Promise<SiteVisit[]>
  agentChecks(): Promise<AgentCheck[]>
  setAgentCheck(agentId: string, body: { status: AgentCheckStatus; register_url?: string | null; note?: string | null }): Promise<AgentCheck>
  /** The WhatsApp prepaid balance as read in Meta Billing (Meta has no API for it): the Health row warns under Rs 50. */
  setWhatsAppBalance(inr: number): Promise<{ inr: number; at: string }>
}

/**
 * What each switch does, in plain words (shown on the switch and in its confirmation). `pause` is what turning the switch on does,
 * `resume` turning it off. A switch with `words` turns something on rather than pausing it.
 */
export interface ControlText {
  label: string
  pause: string
  resume: string
  words?: { on: string; off: string; turnOn: string; turnOff: string }
}
export const CONTROL_TEXT: Record<ControlFlag, ControlText> = {
  posting_paused: {
    label: 'Pause posting',
    pause: 'Scheduled Facebook and Instagram posts stop until you resume. Nothing already posted is removed.',
    resume: 'Scheduled posts start going out again at their times.',
  },
  comments_paused: {
    label: 'Pause comment replies',
    pause: 'The assistant stops answering Facebook and Instagram comments until you resume.',
    resume: 'The assistant starts answering new comments again.',
  },
  news_paused: {
    label: 'Pause news',
    pause: 'News stops being collected, drafted and posted until you resume.',
    resume: 'News starts being collected and drafted again.',
  },
  whatsapp_ai_on: {
    label: 'AI writes WhatsApp replies',
    pause: 'The AI reads each buyer message with the chat and writes the reply from our data. Bookings, STOP and the team follow-ups work as now.',
    resume: 'Buyers get the fixed replies again.',
    words: { on: 'On', off: 'Off', turnOn: 'Yes, turn it on', turnOff: 'Yes, turn it off' },
  },
}

/** "Finish setup" hints from the concierge checklist, in the order they matter. */
const HINT: Record<string, string> = {
  logo: 'add logo', banner: 'add banner', rera_no: 'add RERA number', areas: 'add areas', photo: 'add his photo',
  first_listing: 'add first listing', three_listings: 'reach 3 listings', consent: 'record consent',
}
export function setupHints(a: Pick<AgentSummary, 'checklist'>, max = 3): string[] {
  return a.checklist.filter((c) => !c.done).map((c) => HINT[c.key] ?? c.label.toLowerCase()).slice(0, max)
}

export function createAdminApi(opts: { getToken: () => string | null; baseUrl?: string; fetchImpl?: typeof fetch }): AdminApi {
  const base = opts.baseUrl ?? API_BASE_URL
  async function request<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
    const headers: Record<string, string> = { Accept: 'application/json' }
    Object.assign(headers, authHeaders(opts.getToken()))
    let body: string | undefined
    if (init.json !== undefined) {
      headers['Content-Type'] = 'application/json'
      body = JSON.stringify(init.json)
    }
    let res: Response
    try {
      res = await (opts.fetchImpl ?? fetch)(`${base}/api/v1/admin${path}`, { method: init.method ?? 'GET', headers, body })
    } catch {
      throw new ApiError(0, 'Cannot reach the server. Check your internet.')
    }
    const text = await res.text()
    let data: unknown = null
    if (text) {
      try {
        data = JSON.parse(text)
      } catch {
        data = { detail: text.slice(0, 200) }
      }
    }
    if (!res.ok) throw parseErrorBody(data, res.status)
    return data as T
  }
  const r = (id: string) => `/invite-requests/${encodeURIComponent(id)}`
  return {
    overview: () => request<AdminOverview>('/overview'),
    setControls: (changes) => request<AdminControls>('/controls', { method: 'POST', json: changes }),
    inviteRequests: async () => (await request<{ items: InviteRequest[] }>('/invite-requests')).items ?? [],
    trialSignups: async () => (await request<{ items: TrialSignup[] }>('/trial-signups')).items ?? [],
    agentChecks: async () => (await request<{ items: AgentCheck[] }>('/agent-checks')).items ?? [],
    setAgentCheck: (agentId, body) => request<AgentCheck>(`/agent-checks/${encodeURIComponent(agentId)}`, { method: 'POST', json: body }),
    setWhatsAppBalance: (inr) => request<{ inr: number; at: string }>('/whatsapp-balance', { method: 'POST', json: { inr } }),
    invite: (id) => request<InvitedRequest>(`${r(id)}/invite`, { method: 'POST' }),
    dismiss: (id) => request<InviteRequest>(`${r(id)}/dismiss`, { method: 'POST' }),
    spotlight: () => request<SpotlightConfig>('/spotlight'),
    setSpotlight: (body) => request<SpotlightConfig>('/spotlight', { method: 'PUT', json: body }),
    mapPins: async () => (await request<{ items: MapPinWaiting[] }>('/map-pins')).items ?? [],
    decideMapPin: async (regno, approve) =>
      (await request<{ items: MapPinWaiting[] }>(`/map-pins/${encodeURIComponent(regno)}`, { method: 'POST', json: { approve } })).items ?? [],
    floorPlans: async () => (await request<{ items: FloorPlanWaiting[] }>('/floor-plans')).items ?? [],
    decideFloorPlan: async (body) =>
      (await request<{ items: FloorPlanWaiting[] }>('/floor-plans/decision', { method: 'POST', json: body })).items ?? [],
    siteVisits: async () => (await request<{ items: SiteVisit[] }>('/site-visits')).items ?? [],
    addSiteVisit: async (body) => (await request<{ items: SiteVisit[] }>('/site-visits', { method: 'POST', json: body })).items ?? [],
    withdrawSiteVisit: async (project, at) =>
      (await request<{ items: SiteVisit[] }>('/site-visits/withdraw', { method: 'POST', json: { project, at } })).items ?? [],
  }
}

// ---- fixtures (local/dev mode) ----
const counts = (k: number): WindowCounts => ({
  leads: 3 * k, leads_by_source: { chat: k, whatsapp: k, facebook_comment: k }, chat_leads: k, whatsapp_leads: k, interest_taps: 4 * k,
  comments_answered: 2 * k, posts_published: { facebook_page: k, instagram: k }, news_published: k,
})

export function fixtureOverview(): AdminOverview {
  return {
    generated_at: '2026-10-02T06:00:00Z',
    counts: { today: counts(1), week: counts(5) },
    waiting: { posts: 4, news: 2, invite_requests: 2 },
    invite_requests: [
      { id: 'fx-r1', name: 'Vikram Joshi', mobile: '98******21', city: 'Pune', message: 'I sell flats in Wakad and Hinjewadi', created_at: '2026-10-01T09:00:00Z', status: 'new' },
      { id: 'fx-r2', name: 'Sneha Deshpande', mobile: '97******08', city: 'Pune', message: '', created_at: '2026-10-01T12:30:00Z', status: 'new' },
    ],
    agents: [],
    health: [
      { key: 'facebook', group: 'services', level: 'degraded', label: 'Facebook', status: 'ok', text: 'Connected', fix: '' },
      { key: 'instagram', group: 'services', level: 'degraded', label: 'Instagram', status: 'bad', text: 'Instagram disconnected: Meta rejected our token', fix: 'Run deploy/gcp/meta_connect.ps1 to reconnect (docs/META_SETUP.md)' },
      { key: 'whatsapp', group: 'buyers', level: 'down', label: 'WhatsApp', status: 'warn', text: 'On, in practice mode: replies are worked out but not sent', fix: 'Set WHATSAPP_DRY_RUN=false on the server to send replies' },
      { key: 'ai', group: 'services', level: 'degraded', label: 'AI', status: 'ok', text: 'Answering', fix: '' },
      { key: 'posting', group: 'content', level: 'degraded', label: 'Posting', status: 'ok', text: 'Running (practice mode: nothing is sent)', fix: '', last_run_at: '2026-10-02T05:55:00Z' },
      { key: 'comments', group: 'buyers', level: 'degraded', label: 'Comments', status: 'ok', text: 'Running', fix: '', last_run_at: '2026-10-02T05:59:00Z' },
      { key: 'news', group: 'content', level: 'degraded', label: 'News', status: 'warn', text: 'Switched off on the server', fix: 'Set NEWSROOM_ENABLED=true on the server', last_run_at: null },
    ],
    controls: { posting_paused: false, comments_paused: false, news_paused: false, whatsapp_ai_on: false, updated_at: null, updated_by: null },
  }
}

export function createFixtureAdminApi(): AdminApi {
  const concierge = createFixtureConciergeApi()
  const state = fixtureOverview()
  const find = (id: string) => {
    const req = state.invite_requests.find((x) => x.id === id)
    if (!req) throw new ApiError(404, 'Invite request not found')
    return req
  }
  let spot: SpotlightConfig = {
    auto: true, items: [{ slug: 'lodha-camelot-kharadi', area: 'kharadi', note: 'New tower registered', until: null }],
    updated_at: null, updated_by: null,
    preview: [
      { slug: 'lodha-camelot-kharadi', name: 'Lodha Camelot', area: 'Kharadi', area_slug: 'kharadi', note: 'New tower registered', fact: '42 homes booked in 90 days', source: 'MahaRERA', picked: true },
      { slug: 'rohan-abhilasha-4-wagholi', name: 'Rohan Abhilasha 4', area: 'Wagholi', area_slug: 'wagholi', note: null, fact: '18 homes booked in 90 days', source: 'MahaRERA', picked: false },
    ],
  }
  let pins: MapPinWaiting[] = [{
    regno: 'PR1260002600313', project: 'Majestique Tower East Phase-8', registered_name: 'Majestique Tower East Phase-8',
    promoter: 'Sharad Shree Enterprises', area: 'Upper Kharadi', slug: 'majestique-tower-east-phase-8', sold_as: 'Majestique Towers East',
    google_name: 'Majestique Towers', address: 'Gat No. 1284B, Upper Kharadi Main Rd, Vitthal Nagar, Kharadi, Pune 412207',
    lat: 18.55882, lon: 73.95986, why: "Google Maps: Majestique Towers (shares 'majestique' with 'Majestique Towers East')",
    maps_url: 'https://www.google.com/maps/search/?api=1&query=18.55882,73.95986',
  }]
  let visits: SiteVisit[] = []
  const drop = (id: string) => {
    state.invite_requests = state.invite_requests.filter((x) => x.id !== id)
    state.waiting.invite_requests = state.invite_requests.length
  }
  return {
    overview: async () => ({ ...state, agents: await concierge.list(), invite_requests: [...state.invite_requests], waiting: { ...state.waiting } }),
    setControls: async (changes) => {
      state.controls = { ...state.controls, ...changes, updated_at: new Date().toISOString(), updated_by: 'owner' }
      for (const [flag, key] of [['posting_paused', 'posting'], ['comments_paused', 'comments'], ['news_paused', 'news']] as const) {
        const row = state.health.find((h) => h.key === key)
        if (row && flag in changes) Object.assign(row, changes[flag] ? { status: 'warn', text: 'Paused by you', fix: 'Use the switch under Controls to resume' } : { status: 'ok', text: 'Running', fix: '' })
      }
      return { ...state.controls }
    },
    inviteRequests: async () => [...state.invite_requests],
    trialSignups: async () => [],
    agentChecks: async () => checks.map((c) => ({ ...c })),
    setWhatsAppBalance: async (inr) => ({ inr, at: new Date().toISOString() }),
    setAgentCheck: async (agentId, body) => {
      if (body.status === 'verified' && !/^https:\/\/maharera\./.test(body.register_url || '')) throw new ApiError(422, "Paste the agent's page on the MahaRERA register (an https maharera address)")
      checks = checks.map((c) => (c.agent_id === agentId ? { ...c, status: body.status, register_url: body.register_url ?? null, note: body.note ?? null,
        checked_at: body.status === 'pending' ? null : new Date().toISOString(), number_changed: false } : c))
      return { ...checks.find((c) => c.agent_id === agentId)! }
    },
    invite: async (id) => {
      const req = find(id)
      const created = await concierge.create({ name: req.name, mobile: '9876500021', label: `${req.name}, website request` })
      drop(id)
      return { ...created, request: { ...req, status: 'invited' } }
    },
    dismiss: async (id) => {
      const req = find(id)
      drop(id)
      return { ...req, status: 'dismissed' }
    },
    spotlight: async () => ({ ...spot }),
    setSpotlight: async (body) => {
      spot = { ...spot, ...body, updated_at: new Date().toISOString(), updated_by: 'owner' }
      return { ...spot }
    },
    mapPins: async () => [...pins],
    decideMapPin: async (regno) => {
      pins = pins.filter((x) => x.regno !== regno)
      return [...pins]
    },
    floorPlans: async () => [],
    decideFloorPlan: async () => [],
    siteVisits: async () => [...visits],
    addSiteVisit: async (body) => {
      if (body.text.trim().split(/\s+/).length < 60) throw new ApiError(422, 'Write at least 60 words about what you saw')
      visits = [{ regno: 'PR1260002502426', slug: 'godrej-ivara-pune', project: 'Godrej Ivara', visited_on: body.visited_on,
        by: body.by?.trim() || 'House Deal', text: body.text.trim(), at: new Date().toISOString(), withdrawn: false }, ...visits]
      return [...visits]
    },
    withdrawSiteVisit: async (_project, at) => {
      visits = visits.map((v) => (v.at === at ? { ...v, withdrawn: true } : v))
      return [...visits]
    },
  }
}

let checks: AgentCheck[] = [
  { agent_id: 'fx-a1', slug: 'rahul-sharma', name: 'Rahul Sharma', rera_agent_no: 'A52100012345', status: 'pending', checked_at: null, register_url: null, note: null, number_changed: false },
  { agent_id: 'fx-a2', slug: 'house-deal', name: 'House Deal', rera_agent_no: 'A52100054321', status: 'verified', checked_at: new Date(Date.now() - 86_400_000).toISOString(),
    register_url: 'https://maharera.maharashtra.gov.in/agents/A52100054321', note: null, number_changed: false },
  { agent_id: 'fx-a3', slug: 'new-agent', name: 'New Agent', rera_agent_no: null, status: 'pending', checked_at: null, register_url: null, note: null, number_changed: false },
]

const real = createAdminApi({ getToken })
let fake: AdminApi | null = null
const impl = (): AdminApi => (isFixtureMode() ? (fake ??= createFixtureAdminApi()) : real)

/** What the screen imports: the fixture API in fixture mode, else the real one. */
export const adminApi: AdminApi = {
  overview: () => impl().overview(),
  setControls: (c) => impl().setControls(c),
  inviteRequests: () => impl().inviteRequests(),
  trialSignups: () => impl().trialSignups(),
  invite: (id) => impl().invite(id),
  dismiss: (id) => impl().dismiss(id),
  spotlight: () => impl().spotlight(),
  setSpotlight: (b) => impl().setSpotlight(b),
  mapPins: () => impl().mapPins(),
  decideMapPin: (regno, approve) => impl().decideMapPin(regno, approve),
  floorPlans: () => impl().floorPlans(),
  decideFloorPlan: (body) => impl().decideFloorPlan(body),
  siteVisits: () => impl().siteVisits(),
  addSiteVisit: (b) => impl().addSiteVisit(b),
  withdrawSiteVisit: (project, at) => impl().withdrawSiteVisit(project, at),
  agentChecks: () => impl().agentChecks(),
  setAgentCheck: (agentId, body) => impl().setAgentCheck(agentId, body),
  setWhatsAppBalance: (inr) => impl().setWhatsAppBalance(inr),
}
