/** Studio Inbox: every conversation (WhatsApp, Messenger/Instagram, website chat) in one list, one thread per person (backend /conversations). */
import { API_BASE_URL } from '@shared/config/api'
import type { BotOff } from './types'
import { ApiError, fetchOnceMore, parseErrorBody } from './api'
import { isFixtureMode } from './client'
import { authHeaders } from './chair'
import { getToken } from './session'

export type InboxChannel = 'whatsapp' | 'messenger' | 'instagram' | 'website' | 'facebook_comment' | 'instagram_comment'
/** them = the person who wrote to us; bot = our assistant; you = a person on our side (sent from the inbox). */
export type InboxFrom = 'them' | 'bot' | 'you'

export interface InboxThread {
  id: string
  channel: InboxChannel | string
  name: string | null
  /** Masked by the server, like 99******83 (WhatsApp only). */
  phone: string
  role: 'agent' | 'buyer' | string
  last_text: string
  last_from: InboxFrom | null
  last_at: string | null
  /** Their message is the last one: nobody has answered it. */
  needs_you: boolean
  /** A website visitor who left without a number or email: nobody can reach them, so it is not "Needs you" (18 Dec 2026). */
  unreachable?: boolean
  lead_id: string | null
  lead_saved: boolean
  window_open: boolean
  opted_out: boolean
  can_reply: boolean
  summary: string
  messages: number
  /** WhatsApp: when a person last sent the approved follow-up template (allowed once per 24 hours). */
  follow_up_sent_at?: string | null
  /** out = you passed this buyer to an agent; in = the owner passed this buyer to you. */
  passed: 'out' | 'in' | null
  /** The project this conversation is about: the page a website chat was on, else its lead's project. */
  project?: { name: string; url: string } | null
  passed_at: string | null
  /** Comments: the post they commented on, and why it needs you. */
  post_url?: string | null
  reason?: string | null
}

/** A card the website chat showed under a bot message: a project page or a listing, as the visitor saw it. */
export interface InboxCard {
  title: string
  url: string | null
  price: string | null
}

export interface InboxMessage {
  from: InboxFrom
  text: string
  at: string | null
  status: string | null
  error: string | null
  cards?: InboxCard[]
  /** The reply buttons this WhatsApp message carried (the day or time choices, the sizes), as the buyer saw them. */
  buttons?: string[]
  /** What a message that is not plain text was: a map pin, a document, an image or a video. */
  kind?: 'location' | 'document' | 'image' | 'video'
  /** A photo or file we sent, by its public address. */
  link?: string
  /** A photo the buyer sent: its key for inboxApi.photo. */
  file?: string
  /** They sent a photo, kept back while their number is hidden: it can show the number. */
  file_hidden?: boolean
  /** A map pin's place on Google Maps. */
  map?: string
  /** Who on our team sent a 'you' message (first and last name), when we know. */
  by_name?: string | null
}

/** A website visitor's page asks for our team's messages while it is open; this is when it last asked. */
export interface WebVisitor {
  /** Their page asked in the last two minutes: a reply shows in their chat within a minute. */
  here: boolean
  seen_at: string | null
  /** Their page has asked since our last reply, so they have it on screen. */
  since_reply: boolean
}

/** One drafted reply: the words, and where they came from ("From the project page", "Drafted by AI, checked", "Ready line"). */
export interface ReplySuggestion { text: string; why: string }
export interface ReplySuggestions { replies: ReplySuggestion[]; about: string | null; language: string }
/** Rework the reply in the box: a one-tap change, or the person's rough note turned into a full reply. */
export interface ReplySteer { draft?: string; steer?: SteerKey; note?: string }
export type SteerKey = 'shorter' | 'formal' | 'price' | 'visit' | 'call_time'
export const STEERS: { key: SteerKey; label: string }[] = [
  { key: 'shorter', label: 'Shorter' }, { key: 'formal', label: 'More formal' }, { key: 'price', label: 'Add the price' },
  { key: 'visit', label: 'Offer a site visit' }, { key: 'call_time', label: 'Say we will call' },
]

export interface InboxThreadFull extends InboxThread {
  thread: InboxMessage[]
  /** The buyer's number is hidden from you on this chat (backend tracking/numbers.py): message them here, ask for it on the lead. */
  number_hidden?: boolean
  /** A website or other chat whose lead is yours and has a WhatsApp number: Studio can message them from our WhatsApp number. */
  lead_whatsapp?: boolean
  /** Set while a person has this buyer: the bot does not answer (backend tracking/botoff.py). */
  bot_off?: BotOff | null
  /** The owner may pass this buyer to an agent. */
  can_pass?: boolean
  passed_to_name: string | null
  /** Website chats: whether the visitor is still on the site. */
  visitor?: WebVisitor
}

export interface PassAgent {
  agent_id: string
  name: string
  has_whatsapp: boolean
  /** Their site's address, so two accounts with one business name can be told apart. */
  slug?: string | null
  /** One of our own sales people, who has no site. */
  sales?: boolean
}

/** What the agent gets when a buyer is passed: every fact on the lead, as label/value lines and as the message text. */
export interface HandoverCard {
  lines: { label: string; value: string }[]
  /** Facts nobody has asked yet (budget, BHK, when, home loan): the agent asks them on the first call. */
  missing: string[]
  text: string
}

export interface PassRule { id: string; agent_id: string; kind: 'area' | 'project'; label: string }

/** Owner-only candidate evidence; missing operational data is surfaced rather than inferred. */
export interface AgentShortlistItem extends PassAgent {
  reasons: string[]
  evidence_count: number
  unknowns: string[]
}

export interface Handover {
  card: HandoverCard
  project: { slug: string; name: string; area: string | null; regno: string } | null
  /** The owner's rule that would pass this lead by itself, if one matches. */
  rule: PassRule | null
  /** The lead's areas: the project's first, then the ones they named. */
  areas: string[]
  /** Deterministic operator guidance. This never passes or messages a lead. */
  shortlist?: AgentShortlistItem[]
}

export interface PassResult {
  passed_to: string
  lead_id: string | null
  card: HandoverCard
  /** The agent template from our WhatsApp number: sent, dry_run, failed, no_mobile (null for a chat with no lead). */
  whatsapp_status: string | null
  whatsapp_error: string | null
  rule_added: { kind: 'area' | 'project'; label: string } | null
  /** wa.me link to the agent with the card, sent from the owner's own WhatsApp. Null if the agent's site has no mobile. */
  whatsapp_url: string | null
}

export interface PassedLead {
  lead_id: string
  name: string | null
  passed_at: string
  agent_id: string
  agent_name: string
  /** owner = passed by hand, auto = by a rule, site = the buyer enquired on the agent's own site (the owner watches it) */
  by: 'owner' | 'auto' | string
  rule: string | null
  whatsapp_status: string | null
  whatsapp_error: string | null
  text: string | null
  whatsapp_url: string | null
}

export interface RouteRow extends PassRule { agent_name: string; passed: number }

export type Always = 'area' | 'project' | null

/** The agent template reached them (dry run counts outside production). */
export const whatsappWent = (status: string | null) => status === 'sent' || status === 'dry_run'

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
    res = await fetchOnceMore(() => fetch(`${API_BASE_URL}/api/v1/conversations${path}`, { method: init.method ?? 'GET', headers, body }), init.method)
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

/** A buyer's photo as a local address for <img>: the server wants our sign-in, which an <img> cannot send. */
async function photoUrl(threadId: string, key: string): Promise<string> {
  const res = await fetch(`${API_BASE_URL}/api/v1/conversations/${encodeURIComponent(threadId)}/photo/${encodeURIComponent(key)}`, { headers: authHeaders(getToken()) })
  if (!res.ok) throw new ApiError(res.status, 'The photo could not be loaded')
  return URL.createObjectURL(await res.blob())
}

// a plain drawing for the demo chats, not a real plan
const FIXTURE_PHOTO = 'data:image/svg+xml,' + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 220"><rect width="320" height="220" fill="#f8fafc"/><g fill="none" stroke="#334155" stroke-width="4"><rect x="20" y="20" width="280" height="180"/><path d="M160 20v100M20 120h180M200 120v80"/></g><g font-family="sans-serif" font-size="14" fill="#334155"><text x="60" y="75">Bedroom</text><text x="205" y="75">Bedroom</text><text x="70" y="165">Living</text><text x="225" y="165">Kitchen</text></g></svg>')

// ---- fixtures (local/dev mode): a few conversations so the Inbox can be walked through without a backend ----
const minsAgo = (m: number) => new Date(Date.now() - m * 60_000).toISOString()
function fixtureThreads(): InboxThreadFull[] {
  const base = {
    phone: '', role: 'buyer', lead_id: null, lead_saved: false, window_open: false, opted_out: false, can_reply: false, summary: '',
    messages: 0, passed: null, passed_at: null, passed_to_name: null, follow_up_sent_at: null,
  }
  return [
    { ...base, id: 'fx-wa-1', channel: 'whatsapp', name: 'Rohit Deshmukh', phone: '98******45', lead_id: 'c1', lead_saved: true, window_open: true,
      can_reply: true, summary: '2 BHK in Baner, 80L-90L', needs_you: true, last_from: 'them', last_text: 'Can I visit this Sunday?', last_at: minsAgo(25),
      messages: 3, thread: [
        { from: 'them', text: 'Hi, is the 2 BHK in Baner still available?', at: minsAgo(140), status: null, error: null },
        { from: 'bot', text: 'Yes, it is available. 850 sq ft carpet, ready to move, *₹85 L*. Would you like to visit?', at: minsAgo(139), status: 'read', error: null, buttons: ['Sat 11 am', 'Sun 11 am'] },
        { from: 'bot', text: '2 BHK floor plan, 850 sq ft', at: minsAgo(138), status: 'delivered', error: null, kind: 'image', link: FIXTURE_PHOTO },
        { from: 'them', text: 'Can I visit this Sunday?', at: minsAgo(25), status: null, error: null }] },
    { ...base, id: 'fx-wa-2', channel: 'whatsapp', name: 'Sneha Kulkarni', phone: '98******56', lead_id: 'c2', lead_saved: true, summary: '3 BHK in Kharadi',
      needs_you: false, last_from: 'you', last_text: 'Sharing the details and photos here shortly.', last_at: minsAgo(60 * 49), messages: 2,
      thread: [
        { from: 'them', text: 'Is the price negotiable?', at: minsAgo(60 * 50), status: null, error: null },
        { from: 'you', text: 'Sharing the details and photos here shortly.', at: minsAgo(60 * 49), status: 'sent', error: null, by_name: 'Sonal Kale' }] },
    { ...base, id: 'fx-web-2', channel: 'website', name: 'Vikram Joshi', lead_id: 'c5', lead_saved: true, needs_you: false, can_reply: true, number_hidden: true,
      lead_whatsapp: true, visitor: { here: true, seen_at: minsAgo(1), since_reply: true }, last_from: 'bot', summary: '1 BHK in Hinjewadi', last_text: 'It is 520 sq ft carpet.',
      last_at: minsAgo(8), messages: 2, thread: [
        { from: 'them', text: 'How big is the 1 BHK?', at: minsAgo(9), status: null, error: null },
        { from: 'bot', text: 'It is 520 sq ft carpet.', at: minsAgo(8), status: 'sent', error: null }] },
    { ...base, id: 'fx-ig-1', channel: 'instagram_comment', name: 'pune.homes.hunt', needs_you: true, reason: 'they asked for the price',
      post_url: 'https://instagram.com/', last_from: 'them', last_text: 'Price please?', last_at: minsAgo(90), messages: 1,
      thread: [{ from: 'them', text: 'Price please?', at: minsAgo(90), status: null, error: null }] },
    { ...base, id: 'fx-web-1', channel: 'website', name: null, needs_you: false, can_reply: true,
      visitor: { here: false, seen_at: minsAgo(290), since_reply: false }, last_from: 'bot', summary: '1 BHK in Hinjewadi',
      last_text: 'Sure, I have noted 1 BHK in Hinjewadi under 50 L. Can I take your number so the agent can call you?', last_at: minsAgo(300), messages: 4,
      thread: [
        { from: 'them', text: 'Looking for 1 BHK in Hinjewadi', at: minsAgo(305), status: null, error: null },
        { from: 'bot', text: 'Sure, I have noted 1 BHK in Hinjewadi under 50 L. Can I take your number so the agent can call you?', at: minsAgo(300), status: 'sent', error: null }] },
  ]
}
let fxThreads: InboxThreadFull[] | null = null
const fx = () => (fxThreads ??= fixtureThreads())
const fxFind = (id: string) => {
  const t = fx().find((x) => x.id === id)
  if (!t) throw new ApiError(404, 'Conversation not found')
  return t
}
const FIXTURE_OPENING = 'Hello, this is Avasetu about your property enquiry. Is it still useful to talk? Reply here and we will help.'
const fixtureInbox = {
  opening: async (leadId: string): Promise<Opening> => {
    const open = fx().some((x) => x.lead_id === leadId && x.channel === 'whatsapp' && x.window_open)
    return { can_write: open, text: open ? null : FIXTURE_OPENING }
  },
  threads: async (): Promise<InboxThread[]> => fx().map(({ thread: _t, ...rest }) => rest),
  thread: async (id: string): Promise<InboxThreadFull> => fxFind(id),
  reply: async (id: string, text: string): Promise<InboxThreadFull> => {
    const t = fxFind(id)
    t.thread = [...t.thread, { from: 'you', text, at: new Date().toISOString(), status: 'dry_run', error: null }]
    Object.assign(t, { needs_you: false, last_from: 'you', last_text: text, last_at: new Date().toISOString() })
    return { ...t }
  },
  forLead: async (leadId: string): Promise<InboxThreadFull[]> => fx().filter((t) => t.lead_id === leadId).map((t) => ({ ...t })),
  /** Like the server: a chat inside the 24-hour window is just opened; else our approved follow-up goes out in it. */
  start: async (leadId: string): Promise<{ id: string; sent: boolean }> => {
    let t = fx().find((x) => x.lead_id === leadId && x.channel === 'whatsapp')
    if (t?.window_open) return { id: t.id, sent: false }
    const now = new Date().toISOString()
    if (!t) {
      t = { id: `fx-wa-${leadId}`, channel: 'whatsapp', name: null, phone: '', role: 'buyer', last_text: '', last_from: null, last_at: null, needs_you: false, lead_id: leadId,
        lead_saved: true, window_open: false, opted_out: false, can_reply: false, summary: '', messages: 0, passed: null, passed_at: null,
        passed_to_name: null, thread: [] }
      fx().push(t)
    }
    const text = FIXTURE_OPENING
    t.thread = [...t.thread, { from: 'you', text, at: now, status: 'dry_run', error: null }]
    Object.assign(t, { follow_up_sent_at: now, last_from: 'you', last_text: text, last_at: now, messages: t.thread.length })
    return { id: t.id, sent: true }
  },
  askNumber: async (note: string): Promise<NumberState> => ({ hidden: true, hidden_from: 'fixture-agent', buyer_asked: null,
    request: { status: 'waiting', why: 'asked', why_text: '', note, asked_at: new Date().toISOString(), asked_by: 'fixture-agent', decided_at: null, decided_by: null, decided_note: null } }),
  done: async (id: string): Promise<InboxThreadFull> => Object.assign(fxFind(id), { needs_you: false }),
  suggest: async (steer?: ReplySteer): Promise<ReplySuggestions> => ({
    replies: steer?.steer === 'shorter' ? [{ text: (steer.draft ?? '').replace(/([.?!])\s/g, '$1\n').split('\n').slice(0, 2).join(' '), why: 'Shorter' }]
      : steer?.note ? [{ text: `Hi, ${steer.note}. Does that work for you?`, why: 'From your note' }]
        : steer?.steer ? [{ text: `${steer.draft ?? ''} When is a good time to call you?`.trim(), why: 'Demo change' }]
          : QUICK_REPLIES.slice(0, 3).map((text) => ({ text, why: 'Ready line' })), about: null, language: 'en',
  }),
}

/** What our WhatsApp number would say to a lead now (backend inbox/service.py opening). */
export interface Opening {
  can_write: boolean
  text: string | null
}

/** A chat waiting for a person (backend inbox/waiting.py open_waits). */
export interface WaitingBuyer {
  id: string
  name: string | null
  lead_id: string | null
  since: string
  /** "30 Nov, 5:46 pm IST" */
  since_text: string
  what: string
  escalated: boolean
}

export const inboxApi = {
  threads: async (): Promise<InboxThread[]> => (isFixtureMode() ? fixtureInbox.threads() : (await call<{ items: InboxThread[] }>('')).items ?? []),
  thread: (id: string) => (isFixtureMode() ? fixtureInbox.thread(id) : call<InboxThreadFull>(`/${encodeURIComponent(id)}`)),
  /** Owner: an agent's latest post, its numbers, and Boost, Keep and Remove buttons on WhatsApp. */
  askPost: (id: string) =>
    (isFixtureMode() ? fixtureInbox.thread(id) : call<InboxThreadFull>(`/${encodeURIComponent(id)}/ask-post`, { method: 'POST' })),
  reply: (id: string, text: string) =>
    (isFixtureMode() ? fixtureInbox.reply(id, text) : call<InboxThreadFull>(`/${encodeURIComponent(id)}/reply`, { method: 'POST', json: { text } })),
  /** Two or three drafted replies for this chat, checked against the project's facts. Nothing is sent: a person edits one and presses Send. */
  suggest: (id: string, steer?: ReplySteer) =>
    (isFixtureMode() ? fixtureInbox.suggest(steer) : call<ReplySuggestions>(`/${encodeURIComponent(id)}/suggest`, { method: 'POST', json: steer ?? {} })),
  /** A photo the buyer sent, as an address for <img>; the caller frees it (URL.revokeObjectURL). */
  photo: photoUrl,
  /** The same help for a lead's Draft follow-up, in the language picked there; none picked keeps the message's own. Nothing is sent. */
  suggestForLead: (leadId: string, language: string | null, steer?: ReplySteer) =>
    (isFixtureMode() ? fixtureInbox.suggest(steer) : call<ReplySuggestions>(`/lead/${encodeURIComponent(leadId)}/suggest`, { method: 'POST', json: { language, ...steer } })),
  /** A comment thread was answered on Facebook/Instagram (or needs no answer). */
  done: (id: string) => (isFixtureMode() ? fixtureInbox.done(id) : call<InboxThreadFull>(`/${encodeURIComponent(id)}/done`, { method: 'POST' })),
  agents: async (): Promise<PassAgent[]> => (await call<{ items: PassAgent[] }>('/agents')).items ?? [],
  /** Buyers waiting for a person, longest first (the owner: everyone's; an agent: their own). */
  waiting: async (): Promise<WaitingBuyer[]> => (isFixtureMode() ? [] : (await call<{ items: WaitingBuyer[] }>('/waiting')).items ?? []),
  /** Every chat with this lead (WhatsApp, Messenger/Instagram, website chat), newest first. */
  forLead: async (leadId: string): Promise<InboxThreadFull[]> =>
    (isFixtureMode() ? fixtureInbox.forLead(leadId) : (await call<{ items: InboxThreadFull[] }>(`/lead/${encodeURIComponent(leadId)}`)).items ?? []),
  /** Message a lead from our WhatsApp number: the thread id; when they have not written in 24 hours, the approved follow-up goes out first. */
  numbersWaiting: async (): Promise<NumberWaiting[]> =>
    (isFixtureMode() ? [] : (await call<{ items: NumberWaiting[] }>('/numbers')).items ?? []),
  numberDetail: (leadId: string) => call<NumberDetail>(`/lead/${encodeURIComponent(leadId)}/number`),
  askNumber: (leadId: string, note: string) =>
    (isFixtureMode() ? fixtureInbox.askNumber(note) : call<NumberState>(`/lead/${encodeURIComponent(leadId)}/number/ask`, { method: 'POST', json: { note } })),
  decideNumber: (leadId: string, action: NumberAction, note: string) =>
    call<{ lead_id: string; for: string; status: string }>(`/lead/${encodeURIComponent(leadId)}/number/${action}`, { method: 'POST', json: { note } }),
  /** The words startWithLead would send now, to read first; `can_write` when they wrote in the last 24 hours and anything can go. Sends nothing. */
  opening: (leadId: string) =>
    (isFixtureMode() ? fixtureInbox.opening(leadId) : call<Opening>(`/lead/${encodeURIComponent(leadId)}/whatsapp`)),
  startWithLead: (leadId: string) =>
    (isFixtureMode() ? fixtureInbox.start(leadId) : call<{ id: string; sent: boolean }>(`/lead/${encodeURIComponent(leadId)}/whatsapp`, { method: 'POST' })),
  pass: (id: string, agentId: string, always: Always = null) =>
    call<PassResult>(`/${encodeURIComponent(id)}/pass`, { method: 'POST', json: { agent_id: agentId, always } }),
  /** Owner: the card the agent would get for this lead, and the rule that would pick the agent. */
  handover: (leadId: string) => call<Handover>(`/lead/${encodeURIComponent(leadId)}/handover`),
  passLead: (leadId: string, agentId: string, always: Always = null) =>
    call<PassResult>(`/lead/${encodeURIComponent(leadId)}/pass`, { method: 'POST', json: { agent_id: agentId, always } }),
  /** Owner: the last 14 days' passes (a passed lead leaves the owner's Leads). */
  passed: async (): Promise<PassedLead[]> => (isFixtureMode() ? [] : (await call<{ items: PassedLead[] }>('/passed')).items ?? []),
  routes: async (): Promise<RouteRow[]> => (await call<{ items: RouteRow[] }>('/routes')).items ?? [],
  addRoute: (agentId: string, kind: 'area' | 'project', label: string) =>
    call<{ id: string }>('/routes', { method: 'POST', json: { agent_id: agentId, kind, label } }),
  removeRoute: (id: string) => call<{ removed: string }>(`/routes/${encodeURIComponent(id)}`, { method: 'DELETE' }),
}

/** Who may see a hidden buyer number (backend tracking/numbers.py, docs/plan/studio-numbers.md). */
export type NumberWhy = 'buyer_call' | 'buyer_visit' | 'asked'
export interface NumberRequest {
  status: 'waiting' | 'approved' | 'declined' | 'hidden'
  why: NumberWhy | null
  why_text: string
  note: string | null
  asked_at: string | null
  asked_by: string | null
  decided_at: string | null
  decided_by: string | null
  decided_note: string | null
}
export interface NumberState {
  /** Hidden from the person reading this. */
  hidden: boolean
  /** The account it is hidden from, if anyone's. */
  hidden_from: string | null
  /** The buyer asked for a call back or a site visit. */
  buyer_asked: 'buyer_call' | 'buyer_visit' | null
  request: NumberRequest | null
}
export interface NumberLogRow {
  what: 'asked' | 'approved' | 'declined' | 'hidden' | 'shown'
  who: string
  for: string | null
  why: string | null
  note: string | null
  where: string | null
  at: string
}
/** An approver's look at one lead's number: the state, who holds the lead, and the record. */
export interface NumberDetail extends NumberState {
  holder: string | null
  holder_name: string
  names: Record<string, string>
  history: NumberLogRow[]
}
/** One hidden number waiting for a decision. */
export interface NumberWaiting {
  lead_id: string
  name: string | null
  for: string
  for_name: string
  why: NumberWhy
  why_text: string
  note: string | null
  asked_at: string | null
  asked_by: string | null
  asked_by_name: string | null
  buyer_asked: 'buyer_call' | 'buyer_visit' | null
  stage: string | null
}
export type NumberAction = 'approve' | 'decline' | 'hide'

export const CHANNEL_LABEL: Record<string, string> = {
  whatsapp: 'WhatsApp', messenger: 'Messenger', instagram: 'Instagram', website: 'Website chat',
  facebook_comment: 'Facebook comment', instagram_comment: 'Instagram comment',
}
export const isComment = (channel: string) => channel.endsWith('_comment')
export const CHANNEL_CHIP: Record<string, string> = {
  whatsapp: 'bg-green-100 text-green-800', messenger: 'bg-blue-100 text-blue-800', instagram: 'bg-purple-100 text-purple-800', website: 'bg-gray-100 text-gray-700',
  facebook_comment: 'bg-blue-50 text-blue-800 ring-1 ring-blue-200', instagram_comment: 'bg-purple-50 text-purple-800 ring-1 ring-purple-200',
}

/** Ready lines for the reply box: a tap fills the box (it is still sent by hand, and can be changed first). */
export const QUICK_REPLIES = [
  'Thank you! I will call you in a few minutes.',
  'Yes, it is available. When would you like to visit?',
  'Please share a good time to call you.',
  'Sharing the details and photos here shortly.',
]

/** A website visitor with no number: we cannot call them, so the ready lines ask for one instead of promising a call (18 Dec 2026). */
export const WEB_QUICK_REPLIES = [
  'Could you share your 10-digit mobile number? We will send the price sheet on WhatsApp.',
  'Sharing the price sheet and floor plans here shortly.',
  'When would you like to visit the site?',
]

export function quickRepliesFor(t: Pick<InboxThread, 'channel' | 'lead_saved'>): string[] {
  return t.channel === 'website' && !t.lead_saved ? WEB_QUICK_REPLIES : QUICK_REPLIES
}

/** Website visitors who left without a number in the last week: out of "Needs you", counted so the owner knows where they went. */
export function leftWithoutNumber(ts: InboxThread[], now: number = Date.now()): InboxThread[] {
  return ts.filter((t) => t.unreachable && t.last_at && now - Date.parse(t.last_at) <= EXPIRE_MS)
}


/** A week: a "Needs you" older than this with no reply from us moves to the Inbox's Expired tab (6 Dec 2026). */
export const EXPIRE_MS = 7 * 24 * 3600 * 1000

/** Waiting on us for over a week: out of "Needs you" (and its badge), into Expired. */
export function isExpired(t: Pick<InboxThread, 'needs_you' | 'last_at'>, now: number = Date.now()): boolean {
  if (!t.needs_you || !t.last_at) return false
  const at = Date.parse(t.last_at)
  return Number.isFinite(at) && now - at > EXPIRE_MS
}
