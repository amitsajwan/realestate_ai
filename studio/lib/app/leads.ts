import { clockTime, formatInr, timeAgo, waDigits } from './format'
import { whatsappChatUrl } from './share'
import { t } from '@shared/strings'
import type { BuyerSeen, ContactStatus, Financing, Lead, LeadChannel, LeadDetail, LeadEvent, NextActionType, Requirement, Stage, Timeline } from './types'

/** Won and lost: nothing is due on these any more. */
export const STAGES_CLOSED: Stage[] = ['won', 'lost']

const VERBS: Record<string, string> = {
  page_view: 'Visited your website',
  listing_view: 'Viewed',
  share: 'Shared',
  call_click: 'Tapped Call on',
  whatsapp_click: 'Tapped WhatsApp on',
  inquiry: 'Sent an enquiry about',
  chat_open: 'Opened the chat on',
  satellite_open: 'Opened the satellite view on',
  streetview_open: 'Opened Street View on',
  call_answered: 'You called: answered',
  call_no_answer: 'You called: no answer',
}

const SOURCES: Record<string, string> = {
  whatsapp: 'WhatsApp', instagram: 'Instagram', facebook: 'Facebook', direct: 'Direct', fbgroup: 'Facebook group', facebook_comment: 'Facebook comment',
  instagram_comment: 'Instagram comment', chat: 'Website chat', google: 'Google', bing: 'Bing', youtube: 'YouTube', chatgpt: 'ChatGPT',
  twitter: 'X (Twitter)', linkedin: 'LinkedIn', reddit: 'Reddit', perplexity: 'Perplexity', unknown: 'Not recorded',
  // the other AI assistants (backend tracking/origin.AI_REFERRERS)
  copilot: 'Copilot', gemini: 'Gemini', claude: 'Claude', you: 'You.com', phind: 'Phind', meta_ai: 'Meta AI', grok: 'Grok', deepseek: 'DeepSeek',
  // paid clicks (backend tracking/origin.PAID_NAMES): an ad's click id or utm_medium=cpc
  google_ads: 'Google Ads', meta_ads: 'Facebook / Instagram ads', bing_ads: 'Microsoft Ads', paid_ads: 'A paid ad',
  qr: 'QR code', answer: 'Reddit or Quora answer', bio: 'Your Instagram or WhatsApp bio',
  // added by hand in Studio (backend tracking/schemas.HandSource)
  walk_in: 'Walk-in', phone_call: 'Phone call', referral: 'Referral', old_client: 'Past client', site_board: 'Site board or banner', other: 'Other',
}

const TAG_PREFIX: Record<string, string> = { fb: 'Facebook', ig: 'Instagram', wa: 'WhatsApp', yt: 'YouTube' }

/** "google" -> "Google"; a post/ad tag "fb_room2_brand-ad" -> "Facebook · room2 brand (ad)". */
export function sourceLabel(source?: string | null): string {
  if (!source) return ''
  const known = SOURCES[source.toLowerCase()]
  if (known) return known
  const m = /^(fb|ig|wa|yt)_(.+?)(-ad)?$/i.exec(source)
  if (m) return `${TAG_PREFIX[m[1].toLowerCase()]} · ${m[2].replace(/[_-]+/g, ' ')}${m[3] ? ' (ad)' : ''}`
  return source.charAt(0).toUpperCase() + source.slice(1)
}

const CHANNELS: Record<LeadChannel, string> = {
  form: 'Enquiry form', chat: 'Website chat', whatsapp: 'WhatsApp message', dm: 'Direct message', comment: 'Comment on a post', post_link: 'Post link', studio: 'Added by hand',
}

/** How they reached us: "Enquiry form", "Website chat", ... */
export function channelLabel(channel?: LeadChannel | null): string {
  return channel ? CHANNELS[channel] ?? channel : ''
}

/** A chat that never gave a number or what they want: it stays in the Inbox, not on Leads or the pipeline board. */
export const isConversationOnly = (l: Pick<Lead, 'phone' | 'phone_locked' | 'requirement_line' | 'stage'>) =>
  !l.phone && !l.phone_locked && !l.requirement_line && (l.stage ?? 'new') === 'new'

/** Where they came from, one key per lead: the source (tag or referring site), 'direct' when tracked but no referrer, else 'unknown'. */
export function originKey(lead: Pick<Lead, 'source' | 'first_touch'>): string {
  const s = lead.source && lead.source !== 'chat' ? lead.source.toLowerCase() : ''
  return s || (lead.first_touch ? 'direct' : 'unknown')
}

/** "Viewed 2 BHK in Baner - Instagram - 2h ago" */
export function eventLabel(ev: LeadEvent, listingTitle?: string | null, now?: Date): string {
  if (ev.type.startsWith('call_')) return [VERBS[ev.type] ?? 'You called', timeAgo(ev.ts, now)].join(' - ')
  const verb = ev.type === 'page_view' && ev.path ? 'Opened' : VERBS[ev.type] ?? ev.type.replace(/_/g, ' ')
  const what = ev.type === 'page_view' ? (ev.path ? ` ${ev.path}` : '') : ` ${listingTitle || (ev.listing_id ? 'a listing' : ev.path || 'your site')}`
  return [`${verb}${what}`, sourceLabel(ev.source), timeAgo(ev.ts, now)].filter(Boolean).join(' - ')
}

/** "https://www.google.com/" -> "www.google.com"; anything unparsable comes back as given. */
function referrerHost(url: string): string {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}

/** "Enquiry form · Came from Google (www.google.com) · landed on /projects/x · enquired on /agent/avasetu"; one page: "enquired on /projects/x (their first page)". */
export function cameFromLine(lead: Pick<Lead, 'source' | 'first_touch' | 'channel'>): string {
  const ft = lead.first_touch
  const key = originKey(lead)
  let from: string
  if (ft?.referrer) from = `Came from ${key !== 'direct' ? sourceLabel(key) : referrerHost(ft.referrer)} (${referrerHost(ft.referrer)})`
  else if (ft?.app) from = `Came from ${sourceLabel(ft.app)} (opened inside the ${sourceLabel(ft.app)} app)`
  else if (key === 'direct') from = 'Came directly (no referring site: typed, saved, or an app that hides it)'
  else if (key === 'unknown') from = 'Where they came from was not recorded (before 17 Oct)'
  else from = `Came from ${sourceLabel(key)}`
  // the enquiry page is always named: when it was also the first page, "landed on" alone read as "page unknown" (owner, 2026-10-23)
  const landed = ft?.landing && ft.landing !== ft.enquiry_page ? `landed on ${ft.landing}` : ''
  const enquired = ft?.enquiry_page ? `enquired on ${ft.enquiry_page}${ft.enquiry_page === ft.landing ? ' (their first page)' : ''}` : ''
  return [channelLabel(lead.channel), from, landed, enquired].filter(Boolean).join(' · ')
}

/** "Read: Godrej Ivara → Lodha Camelot → Kharadi top list": the pages of the visit that ended in a chat lead; '' when none. */
export function pagesReadLine(lead: Pick<LeadDetail, 'pages_read'>): string {
  const labels = (lead.pages_read || []).map((p) => p.label).filter(Boolean)
  return labels.length ? `Read: ${labels.join(' → ')}` : ''
}

/** Most recent activity first (owner, 2026-10-17: 'not sorted by time'); hotter first only when the time is the same. Hot is a filter. */
export function sortLeads(leads: Lead[]): Lead[] {
  return [...leads].sort((a, b) => b.last_activity_at.localeCompare(a.last_activity_at) || b.score - a.score)
}

/** The backend sends naive UTC datetimes; a missing zone is UTC, like timeAgo. NaN when unparsable. */
export function utcMs(iso: string | null | undefined): number {
  if (!iso) return NaN
  return Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')
}

export const RECENT_DAYS = 7

/**
 * Leads that came in during the last `days`, newest enquiry first. The other lists go by last activity, which moves with
 * every page view and bot message, so a lead from this morning could sit under one from last month (2026-11-01).
 */
export function recentLeads(leads: Lead[], now: Date = new Date(), days: number = RECENT_DAYS): Lead[] {
  const since = now.getTime() - days * 24 * 3600 * 1000
  return leads
    .filter((l) => utcMs(l.created_at) >= since)
    .sort((a, b) => utcMs(b.created_at) - utcMs(a.created_at))
}

/** "Came in 3d ago · active 2h ago", or "Came in 2h ago" when nothing new has happened since (within the hour). */
export function arrivalLine(lead: Pick<Lead, 'created_at' | 'last_activity_at'>, now: Date = new Date()): string {
  const came = lead.created_at ? timeAgo(lead.created_at, now) : ''
  const active = lead.last_activity_at ? timeAgo(lead.last_activity_at, now) : ''
  if (!came) return active ? `Active ${active}` : ''
  const later = utcMs(lead.last_activity_at) - utcMs(lead.created_at) > 3600 * 1000
  return later && active ? `Came in ${came} · active ${active}` : `Came in ${came}`
}

/** "₹80 L - ₹90 L", "Under ₹50 L", "₹2 Cr+", or '' when there is no budget. Money is integer rupees. */
export function budgetRange(min?: number | null, max?: number | null): string {
  const lo = min != null && min > 0 ? min : null
  const hi = max != null && max > 0 ? max : null
  if (lo && hi) return `₹${formatInr(lo)} - ₹${formatInr(hi)}`
  if (hi) return `Under ₹${formatInr(hi)}`
  if (lo) return `₹${formatInr(lo)}+`
  return ''
}

const TIMELINE_KEY: Record<Timeline, Parameters<typeof t>[0]> = {
  now: 'timelineNow',
  '1_3_months': 'timeline1_3',
  '3_6_months': 'timeline3_6',
  exploring: 'timelineExploring',
}
const FINANCING_KEY: Record<Financing, Parameters<typeof t>[0]> = {
  home_loan: 'finHomeLoan',
  own_funds: 'finOwnFunds',
  undecided: 'finUndecided',
}

/** Chips for the "What they want" row: BHK, budget, localities, timeline, financing (only what is known). */
export function requirementChips(req?: Requirement | null): string[] {
  if (!req) return []
  const chips: string[] = []
  if (req.bhk) chips.push(`${req.bhk} BHK`)
  const budget = budgetRange(req.budget_min_inr, req.budget_max_inr)
  if (budget) chips.push(budget)
  chips.push(...(req.localities ?? []))
  if (req.timeline) chips.push(t(TIMELINE_KEY[req.timeline]))
  if (req.financing) chips.push(t(FINANCING_KEY[req.financing]))
  return chips
}

export function requirementSourceNote(req?: Requirement | null): string {
  if (!req) return ''
  return req.source === 'stated' ? t('reqStated') : req.source === 'inferred' ? t('reqInferred') : t('reqMixed')
}

/** wa.me link to a lead's number with the (possibly edited) message, URL-encoded. */
export function buildWhatsappUrl(phone: string, text: string): string {
  return whatsappChatUrl(waDigits(phone), text.trim() ? text : undefined)
}

/** ISO timestamp for `days` from now at 10:00 local time (used by the follow-up quick buttons). */
export function followUpAt(days: number, now: Date = new Date()): string {
  const d = new Date(now)
  d.setDate(d.getDate() + days)
  d.setHours(10, 0, 0, 0)
  return d.toISOString()
}

/** "Overdue", "Due today", or "Due 3 Oct". */
export function dueLabel(dueAt: string | null | undefined, overdue: boolean, now: Date = new Date()): string {
  if (!dueAt) return ''
  const due = new Date(dueAt)
  if (isNaN(due.getTime())) return ''
  if (overdue) return `${t('overdue')} (${due.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })})`
  if (due.toDateString() === now.toDateString()) return t('dueToday')
  return `${t('dueOn')} ${due.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}`
}

export const NEXT_ACTION_LABEL: Record<NextActionType, Parameters<typeof t>[0]> = {
  call: 'actCall',
  whatsapp: 'actWhatsapp',
  schedule_visit: 'actScheduleVisit',
  follow_up: 'actFollowUp',
}

const VIA: Record<string, string> = { whatsapp: 'WhatsApp', messenger: 'Messenger', instagram: 'Instagram', website: 'website chat', call: 'phone' }
const HOURS_BEFORE_LATE = 2
/** Colours for contactLine's tone (like CHANNEL_CHIP in inbox.ts). */
export const CONTACT_TONE = { bad: 'bg-red-50 text-red-700', action: 'bg-[#f0b440] text-[#0f2340]', wait: 'bg-blue-50 text-blue-800', ok: 'bg-green-50 text-green-800' }

/**
 * One line for "who is waiting for whom", and how loud to show it: bad = someone is waiting on us (a new lead nobody reached in
 * 2 hours, or their message unanswered), action = waiting on us but fresh, wait = we are waiting on them, ok = talking.
 * Times are India clock times (owner, 2026-12-19: "1h ago" read the same for a message 61 minutes and 1 h 59 min old), and a line
 * where the last word is ours says the next move is the buyer's.
 */
export function contactLine(c: ContactStatus | null | undefined, now: Date = new Date()): { text: string; tone: 'bad' | 'action' | 'wait' | 'ok' } | null {
  if (!c || c.state === 'closed') return null
  const at = c.at ? clockTime(c.at, now) : ''
  // naive UTC from the server, like timeAgo
  const late = !!c.at && now.getTime() - Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(c.at) ? c.at : c.at + 'Z') > HOURS_BEFORE_LATE * 3600 * 1000
  const via = c.channel ? VIA[c.channel] ?? c.channel : ''
  switch (c.state) {
    case 'not_contacted':
      return { text: `Not contacted yet · came in ${at}`, tone: late ? 'bad' : 'action' }
    case 'waiting_you':
      return { text: `They wrote on ${via} ${at} · your move`, tone: late ? 'bad' : 'action' }
    case 'no_reply':
      return { text: `${c.by === 'bot' ? 'Bot' : 'You'} messaged on ${via} ${at} · no reply yet, their move`, tone: 'wait' }
    case 'no_answer':
      return { text: `Called ${at} · no answer`, tone: 'wait' }
    case 'not_delivered':
      return { text: `${via || 'WhatsApp'} did not reach them ${at}${c.error ? ` (${c.error.split(':')[0]})` : ''} · call instead`, tone: 'bad' }
    case 'in_touch':
      return { text: c.channel === 'call' ? `Spoke on the phone ${at}` : `In touch on ${via} · last word from ${c.by === 'bot' ? 'the bot' : 'you'} ${at} · their move`, tone: 'ok' }
    default:
      return { text: 'Contacted', tone: 'ok' }
  }
}

/**
 * What the buyer themselves last did, with its India clock time (owner, 2026-12-19: "Last seen ... show correct time, and may be
 * active"): "Active now · on Alapshree Kothrud", or "Buyer last active 7:42 PM yesterday · on Elitas Kothrud". With `both`
 * (the lead page) the other of their last message and their last visit follows: "· wrote on WhatsApp 7:28 PM yesterday".
 * WhatsApp gives businesses no "last seen", so this is only what Avasetu saw. null when we never saw them write or read.
 */
export function buyerLine(b: BuyerSeen | null | undefined, now: Date = new Date(), both = false): { text: string; live: boolean } | null {
  if (!b || (!b.wrote_at && !b.viewed_at)) return null
  const on = b.page ? ` · on ${b.page}` : ' · on the site'
  const via = b.wrote_on ? VIA[b.wrote_on] ?? b.wrote_on : ''
  const wrote = b.wrote_at ? `wrote${via ? ` on ${via}` : ''} ${clockTime(b.wrote_at, now)}` : ''
  const visit = b.viewed_at ? `visited the site ${clockTime(b.viewed_at, now)}` : ''
  if (b.active_now) return { text: `Active now${on}${both && wrote ? ` · ${wrote}` : ''}`, live: true }
  const viewedLast = !!b.viewed_at && (!b.wrote_at || utcMs(b.viewed_at) >= utcMs(b.wrote_at))
  const first = viewedLast ? `Buyer last active ${clockTime(b.viewed_at, now)}${on}` : `Buyer last active ${clockTime(b.wrote_at, now)} · wrote${via ? ` on ${via}` : ''}`
  const other = viewedLast ? wrote : visit
  return { text: both && other ? `${first} · ${other}` : first, live: false }
}

/** contactLine in the few words a card has room for: the colour and the buttons say whose move it is, the chat says the rest. */
export function shortContact(c: ContactStatus | null | undefined, now: Date = new Date()): string {
  if (!c || c.state === 'closed') return ''
  const at = c.at ? clockTime(c.at, now) : ''
  const via = c.channel ? VIA[c.channel] ?? c.channel : ''
  const we = c.by === 'bot' ? 'Bot wrote' : 'We wrote'
  switch (c.state) {
    case 'not_contacted': return `Not contacted · came ${at}`.trim()
    case 'waiting_you': return `They wrote ${at}${via ? ` · ${via}` : ''}`
    case 'no_reply': return `${we} ${at} · no reply`
    case 'no_answer': return `Called ${at} · no answer`
    case 'not_delivered': return `${via || 'WhatsApp'} did not reach them`
    case 'in_touch': return c.channel === 'call' ? `Spoke ${at}` : `${we} ${at}`
    default: return 'Contacted'
  }
}

/** buyerLine for a card: "Active now · on Elitas Kothrud", "Buyer wrote 2 Dec, 4:22 PM", "Buyer visited 2 Dec, 4:22 PM". */
export function shortBuyer(b: BuyerSeen | null | undefined, now: Date = new Date()): { text: string; live: boolean; wrote: boolean } | null {
  if (!b || (!b.wrote_at && !b.viewed_at)) return null
  if (b.active_now) return { text: `Active now · on ${b.page ?? 'the site'}`, live: true, wrote: false }
  const viewed = !!b.viewed_at && (!b.wrote_at || utcMs(b.viewed_at) >= utcMs(b.wrote_at))
  return { text: viewed ? `Buyer visited ${clockTime(b.viewed_at, now)}` : `Buyer wrote ${clockTime(b.wrote_at, now)}`, live: false, wrote: !viewed }
}

/** Someone on our side has to act: nobody reached them, their message waits, or our WhatsApp did not reach them (18 Dec 2026). */
export function needsYou(c: ContactStatus | null | undefined): boolean {
  return c?.state === 'not_contacted' || c?.state === 'waiting_you' || c?.state === 'not_delivered'
}

/** Search by name, phone digits, what they want or what they wrote: "kharadi", "9822", "3 bhk". */
export function matchesSearch(l: Lead, q: string): boolean {
  const words = q.toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const hay = [l.name, l.requirement_line, l.message].filter(Boolean).join(' ').toLowerCase()
  const digits = (l.phone ?? '').replace(/\D/g, '')
  return words.every((w) => hay.includes(w) || (/^\d{3,}$/.test(w) && digits.includes(w)))
}
