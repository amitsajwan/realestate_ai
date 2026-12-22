/** Area partner invitations (backend /lead-board/partners, inbox/partners.py): agents we invite, from our WhatsApp number, to be
 *  our one partner agent for an area, with the area's buyers as proof (no buyer's name or number). Owner only. */
import { API_BASE_URL } from '@shared/config/api'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { authHeaders } from './chair'
import { getToken } from './session'
import { isFixtureMode } from './client'

export type PartnerStatus = 'new' | 'invited' | 'thinking' | 'joining' | 'applied' | 'wants_call'
  | 'declined' | 'stopped' | 'silent' | 'do_not_contact' | 'partner'

export interface PartnerProspect {
  id: string
  phone: string
  name: string
  areas: string[]
  status: PartnerStatus
  invited_at: string | null
  last_sent_at: string | null
  sent: number
  unanswered: number
  rera_no: string | null
  last_answer: { at: string; answer: string; text: string } | null
}

export interface PartnerArea { area: string; buyers_14d: number; buyers_30d: number; taken: boolean; url: string }
export interface PartnerNext { id: string; name: string; kind: 'invite' | 'buyer'; area: string; text: string }

export interface PartnersOverview {
  switch: 'on' | 'off'
  invites_per_day: number
  taken: string[]
  areas: PartnerArea[]
  prospects: PartnerProspect[]
  next: PartnerNext[]
}

export const STATUS_LABEL: Record<PartnerStatus, string> = {
  new: 'Not asked yet', invited: 'Invited', thinking: 'Thinking', joining: 'Tapped Join, MahaRERA number asked',
  applied: 'Sent MahaRERA number: check and call', wants_call: 'Asked for a call', declined: 'Not interested',
  stopped: 'Sent STOP', silent: 'No answer to 3 messages', do_not_contact: 'Do not contact', partner: 'Partner',
}

/** Statuses that need the owner to do something now. */
export const NEEDS_YOU: PartnerStatus[] = ['applied', 'wants_call', 'joining']

const FIXTURE: PartnersOverview = {
  switch: 'off', invites_per_day: 15, taken: ['Kharadi'],
  areas: [{ area: 'Wagholi', buyers_14d: 6, buyers_30d: 9, taken: false, url: 'https://avasetu.in/pune/wagholi' }],
  prospects: [{ id: '919822012345', phone: '+919822012345', name: 'Sharad Patil', areas: ['Wagholi'], status: 'new', invited_at: null,
    last_sent_at: null, sent: 0, unanswered: 0, rera_no: null, last_answer: null }],
  next: [{ id: '919822012345', name: 'Sharad Patil', kind: 'invite', area: 'Wagholi',
    text: 'Namaste Sharad Patil, this is the Avasetu team (avasetu.in). ...' }],
}

async function call<T>(path: string, init: { method?: string; json?: unknown } = {}): Promise<T> {
  if (isFixtureMode()) return (path === '' ? FIXTURE : { added: 0, updated: 0, skipped: [] }) as T
  const headers: Record<string, string> = { Accept: 'application/json' }
  Object.assign(headers, authHeaders(getToken()))
  let body: string | undefined
  if (init.json !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(init.json)
  }
  let res: Response
  try {
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1/lead-board/partners${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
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

export const partnersApi = {
  get: () => call<PartnersOverview>(''),
  /** One agent a line: "Name, mobile, area; area". */
  add: (rows: string) => call<{ added: number; updated: number; skipped: { line: string; error: string }[] }>('', { method: 'POST', json: { rows } }),
  setStatus: (id: string, status: 'new' | 'partner' | 'do_not_contact') =>
    call<PartnerProspect>(`/${encodeURIComponent(id)}/status`, { method: 'POST', json: { status } }),
}
