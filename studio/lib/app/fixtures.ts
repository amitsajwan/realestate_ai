/**
 * Fixture mode: an in-memory (+ localStorage) fake implementing AppApi, so the whole flow works with no backend.
 * Enabled by NEXT_PUBLIC_APP_FIXTURES=1, by localStorage app_fixtures=1, or automatically in development
 * when the API is unreachable (see client.ts).
 */
import { ApiError } from './api'
import { formatInr, parseInr } from './format'
import { budgetRange, buildWhatsappUrl } from './leads'
import { activityFor } from './fixtures-activity'
import { computeFreshness } from './freshness'
import { actionsFor, performanceFor } from './fixtures-marketing'
import { nextOutcome, resultsFor } from './fixtures-outcomes'
import { withTeam } from './fixtures-team'
import { outcomePatchError } from './outcomes'
import { DEFAULT_COLUMNS, pipelineTotals } from './pipeline'
import { isClosed } from './stages'
import { reachSample } from './fixtures-reach'
import type {
  AIDraft,
  AIDraftRequest,
  AboutSuggestRequest,
  AboutSuggestion,
  AppApi,
  BusinessToday,
  DraftLanguage,
  FollowupDraft,
  Duplicates,
  Lead,
  LeadDetail,
  LeadMatch,
  LeadPatch,
  Nearby,
  NearbyKm,
  PipelineColumn,
  NearbyProject,
  Listing,
  ListingActivity,
  ListingInput,
  ListingStatus,
  NextAction,
  Requirement,
  SiteCreateInput,
  Stage,
} from './types'

export interface FixtureStorage {
  getItem(k: string): string | null
  setItem(k: string, v: string): void
}

interface State {
  listings: Listing[]
  leads: LeadDetail[]
  site: { slug: string; name: string } | null
  columns?: PipelineColumn[]
  seq: number
}

export const FIXTURE_STATE_KEY = 'app_fixture_state_v6'
const KEY = FIXTURE_STATE_KEY
const FIXTURE_OTP = '123456'
export const FIXTURE_TOKEN = 'fixture-token'

const REQUIRED = ['title', 'transaction', 'property_type', 'price_inr', 'city', 'locality', 'description.en']
const LOCALITIES: Record<string, string> = {
  baner: 'Pune', wakad: 'Pune', hinjewadi: 'Pune', kothrud: 'Pune', aundh: 'Pune', kharadi: 'Pune',
  hadapsar: 'Pune', 'viman nagar': 'Pune', andheri: 'Mumbai', powai: 'Mumbai', bandra: 'Mumbai', thane: 'Mumbai',
  whitefield: 'Bengaluru', koramangala: 'Bengaluru', gachibowli: 'Hyderabad', dwarka: 'Delhi',
}

const svgPlaceholder = (label: string) =>
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="480"><rect width="640" height="480" fill="#dbeafe"/><text x="320" y="250" font-size="36" text-anchor="middle" fill="#1e3a8a" font-family="sans-serif">${label}</text></svg>`,
  )

function ago(hours: number): string {
  return new Date(Date.now() - hours * 3_600_000).toISOString()
}
const ahead = (hours: number) => ago(-hours)

const TIMELINE_TEXT: Record<string, string> = { now: 'right away', '1_3_months': 'within 1-3 months', '3_6_months': 'within 3-6 months', exploring: 'just exploring' }
const FIN_TEXT: Record<string, string> = { home_loan: 'on a home loan', own_funds: 'with own funds', undecided: '' }
const TIMELINE_SHORT: Record<string, string> = { now: 'Now', '1_3_months': '1-3 months', '3_6_months': '3-6 months', exploring: 'Just looking' }

const req = (over: Partial<Requirement>): Requirement => ({
  bhk: null, budget_min_inr: null, budget_max_inr: null, timeline: null, financing: null, localities: [], source: 'stated', ...over,
})

export function requirementLine(r?: Requirement | null): string | null {
  if (!r) return null
  const parts = [
    r.bhk ? `${r.bhk} BHK` : '',
    budgetRange(r.budget_min_inr, r.budget_max_inr).replace(/₹| /g, ''),
    r.localities.join(', '),
    r.timeline ? TIMELINE_SHORT[r.timeline] : '',
  ].filter(Boolean)
  return parts.length ? parts.join(' · ') : null
}

/** Transparent rule score (same idea as the backend): type 10, BHK 25, budget 40 (+10% = half), locality 25. */
export function scoreMatch(r: Requirement, l: Listing): LeadMatch {
  let pct = 10
  const reasons: string[] = ['Property type fits']
  if (r.bhk && l.bhk === r.bhk) { pct += 25; reasons.push(`${l.bhk} BHK as wanted`) }
  else if (!r.bhk) pct += 12
  const lo = r.budget_min_inr ?? 0
  const hi = r.budget_max_inr
  if (hi == null && !lo) pct += 20
  else if (l.price_inr >= lo && (hi == null || l.price_inr <= hi)) { pct += 40; reasons.push('Inside budget') }
  else if (hi != null && l.price_inr <= hi * 1.1) { pct += 20; reasons.push('Slightly above budget') }
  if (r.localities.length === 0) pct += 10
  else if (r.localities.some((x) => x.toLowerCase() === l.locality.toLowerCase())) { pct += 25; reasons.push(`In ${l.locality}`) }
  return { listing_id: l.id, title: l.title, price_inr: l.price_inr, locality: l.locality, match_pct: Math.min(100, pct), reasons }
}

function isOpen(l: LeadDetail) { return !isClosed(l.stage) }
function endOfToday() { const d = new Date(); d.setHours(23, 59, 59, 999); return d.getTime() }

function computeMatches(l: LeadDetail, listings: Listing[]): LeadMatch[] {
  if (!l.requirement) return []
  return listings
    .filter((x) => x.status === 'live')
    .map((x) => scoreMatch(l.requirement!, x))
    .filter((m) => m.match_pct >= 50)
    .sort((a, b) => b.match_pct - a.match_pct)
    .slice(0, 3)
}

function computeNextAction(l: LeadDetail): NextAction {
  const ageH = (Date.now() - new Date(l.created_at).getTime()) / 3_600_000
  if (l.stage === 'site_visit') return { type: 'follow_up', reason: 'Confirm the visit' }
  if (l.temperature === 'hot') return { type: 'schedule_visit', reason: 'Very interested, book a site visit' }
  if (l.stage === 'new' && l.phone && ageH > 24) return { type: 'call', reason: 'Respond within a day' }
  if (l.requirement?.timeline === 'now' || l.requirement?.timeline === '1_3_months') return { type: 'whatsapp', reason: 'Wants to buy soon' }
  return { type: 'follow_up', reason: 'Keep in touch' }
}

function computeSummary(l: LeadDetail, m: LeadMatch[]): string {
  const r = l.requirement
  const parts: string[] = []
  if (r) {
    const budget = budgetRange(r.budget_min_inr, r.budget_max_inr)
    const want = [r.bhk ? `a ${r.bhk} BHK` : 'a property', budget && `around ${budget}`, r.localities.length ? `in ${r.localities.join(', ')}` : '', r.timeline ? TIMELINE_TEXT[r.timeline] : '', r.financing ? FIN_TEXT[r.financing] : ''].filter(Boolean)
    parts.push(`Wants ${want.join(' ')}.`)
  } else {
    parts.push('Has not said what they want yet.')
  }
  const views = l.timeline.filter((e) => e.type === 'listing_view').length
  if (views) parts.push(`Viewed your listings ${views} time${views > 1 ? 's' : ''}.`)
  if (l.timeline.some((e) => e.type === 'whatsapp_click')) parts.push('Tapped WhatsApp.')
  if (m[0]) parts.push(`${m[0].title} is a ${m[0].match_pct}% match.`)
  return parts.join(' ')
}

/** Made-up projects around the lead's project, else the area they want; nothing for a lead with neither. */
function nearbyFor(l: LeadDetail, km: NearbyKm): Nearby {
  const area = l.project?.area ?? l.requirement?.localities?.[0] ?? null
  if (!area) return { km, from: null, items: [], same_area: [], total: 0 }
  const p = (name: string, far: number | null, over: Partial<NearbyProject> = {}): NearbyProject => {
    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, '-')
    return { slug, name, url: `/pune/${area.toLowerCase()}/${slug}`, area, km: far, bhk: '2, 3 BHK', price_label: '₹85 L to ₹1.3 Cr', possession: 'Dec 2028', sold_out: false, ...over }
  }
  const all = [p('Green Courtyard', 0.4), p('Lakeview Residences', 1.3, { bhk: '2 BHK', price_label: 'From ₹78 L', possession: 'Ready to move' }),
    p('Orchid Towers', 3.2, { bhk: '3, 4 BHK', price_label: '₹1.6 Cr to ₹2.4 Cr' }), p('Skyline One', 4.6, { price_label: null }), p('Palm Enclave', 1.1, { sold_out: true })]
  const items = all.filter((x) => x.km! <= km)
  const same_area = [p('Sunrise Homes', null, { price_label: 'From ₹72 L' })]
  return { km, from: l.project?.name ? { kind: 'project', name: l.project.name } : { kind: 'area', name: area }, items, same_area, total: items.length + same_area.length }
}

function enrich(l: LeadDetail, listings: Listing[]): LeadDetail {
  const matches = computeMatches(l, listings)
  const due = l.follow_up?.due_at ?? null
  return {
    ...l,
    requirement_line: requirementLine(l.requirement),
    ai_summary: computeSummary(l, matches),
    next_action: computeNextAction(l),
    matches,
    follow_up: { due_at: due, overdue: !!due && new Date(due).getTime() < Date.now() && isOpen(l) },
  }
}

const firstName = (n: string) => n.split(' ')[0]

/** Deterministic follow-up text. Hindi has a small template; Marathi falls back to English (as the contract allows). */
export function draftFor(l: LeadDetail, matches: LeadMatch[], language: DraftLanguage, listingTitle?: string): FollowupDraft {
  const based: string[] = []
  const days = Math.floor((Date.now() - new Date(l.last_activity_at).getTime()) / 86_400_000)
  if (days >= 1) based.push(`No reply for ${days} day${days > 1 ? 's' : ''}`)
  const budget = budgetRange(l.requirement?.budget_min_inr, l.requirement?.budget_max_inr)
  if (budget) based.push(`Budget ${budget.replace(/₹| /g, '')}`)
  const top = matches[0]
  if (top) based.push(`${top.title} matches ${top.match_pct}%`)
  if (listingTitle) based.push(`They enquired about ${listingTitle}`)
  if (based.length === 0) based.push('They enquired recently')
  const name = firstName(l.name)
  const useHi = language === 'hi'
  const message = useHi
    ? `नमस्ते ${name} जी, आपने ${listingTitle ?? 'हमारी प्रॉपर्टी'} के बारे में पूछा था.${top ? ` ${top.title} (₹${formatInr(top.price_inr)}) भी आपके बजट में है.` : ''} क्या आप इस हफ्ते साइट विज़िट के लिए आ सकते हैं?`
    : `Hi ${name}, thank you for your interest${listingTitle ? ` in ${listingTitle}` : ''}.${budget ? ` I have kept your budget of ${budget} in mind.` : ''}${top ? ` ${top.title} at ₹${formatInr(top.price_inr)} in ${top.locality} could suit you well.` : ''} Would you like to visit this week?`
  return { message, whatsapp_url: buildWhatsappUrl(l.phone, message), language: useHi ? 'hi' : 'en', based_on: based }
}

function seed(): State {
  const base = { agent_id: 'fixture-agent', visibility: 'network' as const, amenities: ['Parking', 'Lift'] }
  const updated = ago(48)   // one reading of the clock: the list is sorted by it, and a tick between two listings changed their order
  const listing = (id: string, over: Partial<Listing>): Listing => ({
    ...base, id, status: 'live', transaction: 'sale', property_type: 'apartment', title: '', price_inr: 0,
    city: 'Pune', locality: '', description: { en: '' }, media: [{ url: svgPlaceholder('Photo'), kind: 'image', order: 0 }],
    created_at: ago(72), updated_at: updated, published_at: ago(48), ...over,
  })
  const lead = (id: string, over: Partial<LeadDetail>): LeadDetail => ({
    id, name: '', phone: '+919800000000', stage: 'new', source: 'whatsapp', message: null, score: 10, temperature: 'cold',
    first_listing_id: 'l1', outcome: null, created_at: ago(30), last_activity_at: ago(2), notes: [], timeline: [],
    requirement: null, follow_up: { due_at: null, overdue: false }, ...over,
  })
  return {
    site: null,
    seq: 100,
    listings: [
      listing('l1', { title: '2 BHK in Baner', locality: 'Baner', bhk: 2, price_inr: 8_500_000, carpet_sqft: 850,
        possession: 'ready', created_at: ago(20), published_at: ago(20), freshness_confirmed_at: ago(24 * 4),
        description: { en: 'Bright 2 BHK, ready possession, near Balewadi High Street.' } }),
      listing('l2', { title: '3 BHK in Wakad', locality: 'Wakad', bhk: 3, price_inr: 12_500_000, status: 'draft', published_at: null,
        description: { en: 'Spacious 3 BHK.' } }),
      listing('l3', { title: '2 BHK near Baner Road', locality: 'Baner', bhk: 2, price_inr: 9_200_000, carpet_sqft: 910,
        published_at: ago(24 * 30), freshness_confirmed_at: ago(24 * 30), // 30 days: the app asks "still available?"
        description: { en: '2 BHK with a large balcony.' } }),
      listing('l4', { title: '3 BHK in Kharadi', locality: 'Kharadi', bhk: 3, price_inr: 14_000_000, carpet_sqft: 1150,
        published_at: ago(24 * 52), freshness_confirmed_at: ago(24 * 52), // 52 days: hidden from buyers until confirmed
        description: { en: 'Premium 3 BHK near the IT park.' } }),
      listing('l5', { title: '1 BHK in Hinjewadi', locality: 'Hinjewadi', bhk: 1, price_inr: 4_200_000, carpet_sqft: 520,
        description: { en: 'Compact 1 BHK for first-time buyers.' } }),
    ],
    leads: [
      lead('c1', { name: 'Rohit Deshmukh', phone: '+919822012345', score: 78, temperature: 'hot', message: 'Can I visit this Sunday?',
        source: 'instagram', last_activity_at: ago(2), created_at: ago(2),
        project: { name: 'Baner Heights', url: 'https://avasetu.in/pune/baner/baner-heights', area: 'Baner',
          price: { kind: 'checked', low: 8_200_000, high: 14_500_000, rows: [{ bhk: '2 BHK', low: 8_200_000, high: 9_400_000 }] } },
        requirement: req({ bhk: 2, budget_min_inr: 8_000_000, budget_max_inr: 9_000_000, localities: ['Baner'], timeline: '1_3_months', financing: 'home_loan' }),
        timeline: [
          { type: 'page_view', source: 'instagram', ts: ago(30) },
          { type: 'listing_view', listing_id: 'l1', source: 'instagram', ts: ago(29) },
          { type: 'whatsapp_click', listing_id: 'l1', source: 'instagram', ts: ago(3) },
          { type: 'inquiry', listing_id: 'l1', source: 'instagram', ts: ago(2) }] }),
      lead('c2', { name: 'Sneha Kulkarni', phone: '+919890123456', score: 40, temperature: 'warm', stage: 'contacted',
        message: 'Is the price negotiable?', last_activity_at: ago(50), first_listing_id: 'l4',
        requirement: req({ bhk: 3, budget_min_inr: 12_000_000, budget_max_inr: 20_000_000, localities: ['Kharadi'], timeline: '3_6_months', financing: 'undecided', source: 'mixed' }),
        follow_up: { due_at: ago(20), overdue: true }, assigned: { id: 'fxsonal', name: 'Sonal Kale', at: ago(48) },
        project: { name: 'Riverside Kharadi', url: 'https://avasetu.in/pune/kharadi/riverside-kharadi', area: 'Kharadi', price: null },
        notes: [{ text: 'Spoke for 5 min. Wants a higher floor, wife will join the visit.', ts: ago(48), by_name: 'Sonal Kale' }],
        timeline: [
          { type: 'listing_view', listing_id: 'l4', source: 'whatsapp', ts: ago(52) },
          { type: 'inquiry', listing_id: 'l4', source: 'whatsapp', ts: ago(50) }] }),
      lead('c3', { name: 'Imran Shaikh', phone: '+919767654321', score: 12, temperature: 'cold', source: 'facebook',
        created_at: ago(200), last_activity_at: ago(200), timeline: [{ type: 'page_view', source: 'facebook', ts: ago(200) }] }),
      lead('c4', { name: 'Priya Nair', phone: '+919811223344', score: 85, temperature: 'hot', stage: 'site_visit', source: 'whatsapp',
        message: '2bhk in baner under 95 lakh, need it soon, own funds', last_activity_at: ago(6), created_at: ago(100),
        requirement: req({ bhk: 2, budget_min_inr: 7_000_000, budget_max_inr: 9_500_000, localities: ['Baner'], timeline: 'now', financing: 'own_funds', source: 'inferred' }),
        follow_up: { due_at: ahead(3), overdue: false }, reminder_at: ahead(3), assigned: { id: 'fxrahul', name: 'Rahul Patil', at: ago(20) },
        timeline: [
          { type: 'listing_view', listing_id: 'l1', source: 'whatsapp', ts: ago(90) },
          { type: 'listing_view', listing_id: 'l3', source: 'whatsapp', ts: ago(80) },
          { type: 'whatsapp_click', listing_id: 'l3', source: 'whatsapp', ts: ago(70) },
          { type: 'inquiry', listing_id: 'l3', source: 'whatsapp', ts: ago(6) }] }),
      lead('c5', { name: 'Vikram Joshi', phone: '', phone_locked: true, can_whatsapp: true,
        number: { hidden: true, hidden_from: 'fixture-agent', buyer_asked: 'buyer_call', request: null }, score: 33, temperature: 'warm', stage: 'contacted', source: 'direct',
        first_listing_id: 'l5', last_activity_at: ago(30), created_at: ago(120),
        requirement: req({ bhk: 1, budget_max_inr: 5_000_000, localities: ['Hinjewadi'], timeline: 'exploring', financing: 'home_loan' }),
        follow_up: { due_at: ahead(72), overdue: false },
        timeline: [{ type: 'listing_view', listing_id: 'l5', source: 'direct', ts: ago(30) }] }),
    ],
  }
}

function fixtureError(status: number, detail: string, missing: string[] = []) {
  const fields: Record<string, string> = {}
  missing.forEach((m) => (fields[m] = 'Required'))
  return new ApiError(status, detail, fields, missing)
}

/** Downscale a photo to a small data URL so it fits localStorage; falls back to a plain FileReader. */
export function fileToDataUrl(file: File): Promise<string> {
  return new Promise((resolve) => {
    const fallback = (): string => {
      const p = svgPlaceholder(file.name.slice(0, 18) || 'Photo')
      resolve(p)
      return p
    }
    try {
      const reader = new FileReader()
      reader.onerror = fallback
      reader.onload = () => {
        const src = String(reader.result)
        if (typeof document === 'undefined') {
          resolve(src)
          return
        }
        const img = new Image()
        img.onerror = () => resolve(src.length < 200_000 ? src : fallback())
        img.onload = () => {
          try {
            const scale = Math.min(1, 640 / Math.max(img.width, img.height))
            const c = document.createElement('canvas')
            c.width = Math.max(1, Math.round(img.width * scale))
            c.height = Math.max(1, Math.round(img.height * scale))
            c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height)
            resolve(c.toDataURL('image/jpeg', 0.6))
          } catch {
            resolve(fallback())
          }
        }
        img.src = src
      }
      reader.readAsDataURL(file)
    } catch {
      fallback()
    }
  })
}

/** Heuristic stand-in for the AI listing draft: enough to exercise every review-screen state. */
const AREA_GUIDE: Record<string, { name: string; connectivity: string[]; offices: string[] }> = {
  kharadi: { name: 'Kharadi', connectivity: ["On Pune's eastern IT corridor, close to large office campuses.", 'Metro Line 4 (Kharadi to Khadakwasla) is approved, not running yet. Check the latest status with Maha-Metro.'], offices: ['EON Free Zone', 'World Trade Center Pune'] },
  'upper kharadi': { name: 'Upper Kharadi', connectivity: ['On the same eastern corridor as Kharadi and Wagholi.', 'Metro Line 4 (Kharadi to Khadakwasla) is approved, not running yet. Check the latest status with Maha-Metro.', 'Metro Corridor 2B (Ramwadi to Wagholi) is approved, not running yet. Check the latest status with Maha-Metro.'], offices: [] },
  wagholi: { name: 'Wagholi', connectivity: ['On the eastern corridor of Pune, further out than Kharadi.', 'Metro Corridor 2B (Ramwadi to Wagholi) is approved, not running yet. Check the latest status with Maha-Metro.'], offices: [] },
}

/** Mirrors POST /listings/ai/about-suggest: keyword matches from the agent's words, area lines only from the guide. */
export function fakeAboutSuggestion(req: AboutSuggestRequest): AboutSuggestion {
  const s = (req.description || '').toLowerCase()
  const agent = 'agent' as const
  const out: AboutSuggestion = { highlights: [], amenities: [], nearby: [], connectivity: [], fields: {}, project_name: req.project_name ?? null, area_known: false, area_name: null }
  for (const [label, rx] of [['Parking', /parking/], ['Lift', /\blift/], ['Gym', /\bgym/], ['Swimming pool', /pool/], ['Security', /security|cctv|guard/], ['Power backup', /power backup|generator/], ['Garden', /garden/], ['Clubhouse', /club ?house/]] as Array<[string, RegExp]>) {
    if (rx.test(s)) out.amenities.push({ text: label, source: agent })
  }
  for (const [label, rx] of [['East facing', /east[\s-]*facing/], ['Corner flat', /corner flat/], ['Ready to move', /ready[\s-]*to[\s-]*move/]] as Array<[string, RegExp]>) {
    if (rx.test(s)) out.highlights.push({ text: label, source: agent })
  }
  if (/school (nearby|close)|near .*school/.test(s)) out.nearby.push({ type: 'school', name: 'School nearby', source: agent })
  const park = s.match(/(\d|one|two)\s*(covered|open|car)?\s*parking/)
  if (park) out.fields.parking = { text: `${park[1]}${park[2] ? ' ' + park[2] : ''} parking`.replace(/^./, (c) => c.toUpperCase()), source: agent }
  if (/24\s*x\s*7 water/.test(s)) out.fields.water = { text: '24x7 water supply', source: agent }
  const maint = s.match(/maintenance\s*(?:rs\.?|₹)?\s*(\d[\d,]*)/)
  if (maint) out.fields.maintenance = { text: `₹${maint[1]} per month`, source: agent }
  const guide = AREA_GUIDE[(req.locality || '').toLowerCase().replace(/-/g, ' ').trim()]
  if (guide) {
    out.area_known = true
    out.area_name = guide.name
    out.connectivity = guide.connectivity.map((text) => ({ text, source: 'area_guide' as const }))
    out.nearby.push(...guide.offices.map((name) => ({ type: 'office' as const, name, source: 'area_guide' as const })))
  }
  return out
}

export function fakeDraft(text: string, imageCount: number, hasAudio: boolean): AIDraft {
  const raw = hasAudio && !text.trim() ? '2 BHK flat in Baner Pune, 85 lakh, ready possession' : text
  const s = raw.toLowerCase()
  const draft: ListingInput = { amenities: [], media: [] }
  const confidence: Record<string, number> = {}
  const warnings: string[] = []

  const bhk = s.match(/(\d(?:\.\d)?)\s*bhk/)
  if (bhk) { draft.bhk = parseFloat(bhk[1]); confidence.bhk = 0.95 }
  const price = s.match(/(\d+(?:\.\d+)?)\s*(cr|crore|lakh|lac|lacs|l|k)\b/) || s.match(/(?:rs\.?|₹)\s*([\d,]+)/)
  if (price) {
    const p = parseInr(price[2] ? `${price[1]} ${price[2]}` : price[1])
    if (p) { draft.price_inr = p; confidence.price_inr = 0.9 }
  }
  draft.transaction = /\brent|per month|\/month|pm\b/.test(s) ? 'rent' : 'sale'
  confidence.transaction = /\brent|\bsale|buy/.test(s) ? 0.95 : 0.6
  draft.property_type = /villa/.test(s) ? 'villa' : /plot|land/.test(s) ? 'plot' : /shop/.test(s) ? 'shop' : /office/.test(s) ? 'office' : 'apartment'
  confidence.property_type = /flat|apartment|bhk|villa|plot|shop|office/.test(s) ? 0.9 : 0.55
  const loc = Object.keys(LOCALITIES).find((l) => s.includes(l))
  if (loc) {
    draft.locality = loc.replace(/\b\w/g, (c) => c.toUpperCase())
    draft.city = LOCALITIES[loc]
    confidence.locality = 0.9
    confidence.city = 0.65
  }
  if (/ready/.test(s)) { draft.possession = 'ready'; confidence.possession = 0.55 }
  const sqft = s.match(/(\d{3,4})\s*(?:sq\.?\s*ft|sqft)/)
  if (sqft) { draft.carpet_sqft = parseInt(sqft[1], 10); confidence.carpet_sqft = 0.8 }
  if (draft.bhk || draft.locality) {
    draft.title = `${draft.bhk ? `${draft.bhk} BHK ` : ''}${draft.property_type === 'apartment' ? 'Apartment' : draft.property_type} in ${draft.locality ?? draft.city ?? 'your area'}`
    confidence.title = 0.7
  }
  if (raw.trim()) {
    draft.description = { en: raw.trim().charAt(0).toUpperCase() + raw.trim().slice(1) + '.' }
    confidence['description.en'] = 0.8
  }
  if (draft.price_inr && draft.price_inr < 1_000_000 && draft.transaction === 'sale') warnings.push('Price looks low for a sale. Please check it.')

  const missing = REQUIRED.filter((f) => {
    if (f === 'description.en') return !draft.description?.en
    return !(draft as Record<string, unknown>)[f]
  })
  return { draft, confidence, missing, transcript: hasAudio ? raw : null, warnings }
}

const withoutClaims = ({ file_claims: _c, ...rest }: ListingInput) => rest

export function createFixtureApi(storage?: FixtureStorage | null): AppApi {
  const store: FixtureStorage | null =
    storage !== undefined ? storage : typeof window !== 'undefined' ? safeLocal() : null
  let memory: State | null = null

  function load(): State {
    if (memory) return memory
    try {
      const raw = store?.getItem(KEY)
      if (raw) return (memory = JSON.parse(raw) as State)
    } catch { /* corrupt or blocked */ }
    return (memory = seed())
  }
  function save() {
    try { store?.setItem(KEY, JSON.stringify(memory)) } catch { /* quota: memory only */ }
  }
  const nextId = (p: string) => `${p}${++load().seq}`
  const find = (id: string) => {
    const l = load().listings.find((x) => x.id === id)
    if (!l) throw fixtureError(404, 'Listing not found')
    return l
  }
  /** What the API returns: the stored listing plus the computed freshness / days_since_confirmed. */
  const view = (l: Listing): Listing => ({ ...l, ...computeFreshness(l) })
  const stamp = <T extends Listing>(l: T): T => ({ ...l, updated_at: new Date().toISOString() })
  const shareUrlFor = (id: string) => `https://example.test/agent/${load().site?.slug ?? 'demo'}/listings/${id}?src=whatsapp`

  return {
    async requestOtp() { return { sent: true, dev_code: FIXTURE_OTP } },
    async updateSite() { return {} },
    async getChatConversations() { return [] },
    async getFacebookStatus() { return { ok: true, reconnect: false, checked_at: null } },
    async getWeeklyReport() {
      return { period_days: 7, numbers: { visitors: 0, listing_views: 0, new_enquiries: 0, qualified_enquiries: 0, site_visits: 0, facebook_interest: 0, chats: 0, chat_leads: 0, live_listings: 0 }, top_listing: null, todo: [], share_text: '' }
    },
    async verifyOtp(phone, code) {
      if (code !== FIXTURE_OTP) throw fixtureError(400, 'Incorrect OTP')
      const site = load().site
      return { access_token: FIXTURE_TOKEN, token_type: 'bearer', is_new_user: !site, has_site: !!site,
        site_url: site ? `https://example.test/agent/${site.slug}` : null }
    },
    async createSite(input: SiteCreateInput) {
      const s = load()
      const slug = (input.preferred_slug || input.name).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
      const created = !s.site
      s.site = s.site ?? { slug, name: input.name }
      save()
      return { slug: s.site.slug, site_url: `https://example.test/agent/${s.site.slug}`, agent_name: s.site.name,
        tagline: `Trusted property advisor in ${input.city}`, created }
    },

    async listingAccounts() {
      return { house: 'fixture-agent', items: [{ agent_id: 'fixture-agent', name: 'Avasetu', listings: load().listings.length }] }
    },
    async listListings(status, agent) {
      const items = load().listings.filter((l) => (!status || l.status === status) && (!agent || l.agent_id === agent))
      return [...items].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).map(view)
    },
    async getListing(id) { return view(find(id)) },
    async createListing(input, agent) {
      const now = new Date().toISOString()
      const l: Listing = {
        id: nextId('l'), agent_id: agent || 'fixture-agent', status: 'draft', visibility: 'network', transaction: 'sale',
        property_type: 'apartment', title: '', description: { en: '' }, price_inr: 0, city: '', locality: '',
        amenities: [], media: [], created_at: now, updated_at: now, ...withoutClaims(input),
      } as Listing
      load().listings.unshift(l)
      save()
      return view(l)
    },
    async updateListing(id, patch) {
      const l = find(id)
      // Computed fields are never stored (the real API ignores them too).
      const { freshness: _f, days_since_confirmed: _d, file_claims: _c, ...clean } = patch as ListingInput & { freshness?: unknown; days_since_confirmed?: unknown }
      Object.assign(l, clean)
      Object.assign(l, stamp(l))
      save()
      return view(l)
    },
    async publishListing(id) {
      const l = find(id)
      const missing = REQUIRED.filter((f) => {
        if (f === 'description.en') return !l.description?.en
        return !(l as unknown as Record<string, unknown>)[f]
      })
      if (missing.length) throw fixtureError(422, `Missing: ${missing.join(', ')}`, missing)
      l.status = 'live'
      l.published_at = new Date().toISOString()
      l.freshness_confirmed_at = l.published_at
      Object.assign(l, stamp(l))
      save()
      return view(l)
    },
    async deleteListing(id) {
      find(id)
      load().listings = load().listings.filter((x) => x.id !== id)
      save()
    },
    async mahareraCheck() {
      return []
    },
    async askAiPrompts(id) {
      const l = find(id)
      // the same three steps the real prompts return (backend listings/askai.py), in demo words
      return [
        { id: 'plan', title: 'Marketing plan', use: 'The full plan: who buys, 5 pictures for your team, captions and a reel.',
          best: 'ChatGPT', best_note: 'thinking on', paste: 'the whole answer, with its headings',
          after: 'Studio reads it in parts: the pictures become your picture plan, and every number is checked against this listing.',
          text: `Make a marketing plan for ${l.title}.` },
        { id: 'facts', title: 'Find project facts', use: 'Web research, one fact per line with its source.',
          best: 'Gemini', best_note: 'web search on', paste: 'the whole list of facts',
          after: 'Every number is looked up in our records; only the ones it finds can be kept as highlights.',
          text: `Find the facts of ${l.title} on the web, one per line with its source.` },
        { id: 'faq', title: 'Buyer questions', use: 'Six questions buyers ask before a site visit, answered from the facts.',
          best: 'ChatGPT', best_note: '', paste: 'the whole list of questions and answers',
          after: 'Copy the answers you like into the listing description or the WhatsApp chat.',
          text: `List six questions buyers ask about ${l.title}, each answered in two sentences.` },
      ]
    },
    async askAiCheck(id, text) {
      find(id)
      const lines = text.split('\n').map((x) => x.trim()).filter(Boolean)
        .map((x) => ({ text: x, source: '', status: 'words' as const, missing: [], keep: x }))
      return { lines, headline: null, captions: [], pictures: [], reel: [], missing: [] }
    },
    async setListingStatus(id, status: ListingStatus) {
      const l = find(id)
      const reactivated = status === 'live' && (l.status === 'paused' || l.status === 'expired')
      l.status = status
      if (reactivated) l.freshness_confirmed_at = new Date().toISOString() // contract: reactivation re-stamps freshness
      Object.assign(l, stamp(l))
      save()
      return view(l)
    },
    async confirmAvailable(id) {
      const l = find(id)
      if (l.status !== 'live' && l.status !== 'under_offer') throw fixtureError(409, 'Only live listings can be confirmed')
      l.freshness_confirmed_at = new Date().toISOString()
      Object.assign(l, stamp(l))
      save()
      return view(l)
    },
    async searchProjects(q: string) {
      return /godrej|ivara/i.test(q) ? [{ regno: 'PR1260002502426', slug: 'godrej-ivara-pune', marketed_name: 'Godrej Ivara', place_name: 'Upper Kharadi', promoter: 'Godrej Properties' }] : []
    },
    async aiDraftProject(regno: string) {
      const d = await this.aiDraft({ text: `MahaRERA ${regno}`, image_count: 0 })
      const homes = [{ bhk: 2, price_inr: 12900000 }, { bhk: 3, price_inr: 16300000 }, { bhk: 4, price_inr: 31900000 }]
      return {
        ...d,
        draft: { ...d.draft, title: 'Godrej Ivara, Upper Kharadi: 2 BHK and up from ₹1.29 Cr', project_name: 'Godrej Ivara', locality: 'Upper Kharadi', city: 'Pune',
          transaction: 'sale' as const, property_type: 'apartment' as const, listing_scope: 'layout' as const, rera_no: regno, bhk: 2, price_inr: 12900000, configurations: homes },
        warnings: ['These prices are what is published online. Change them to the prices you are selling at today.'],
        missing: [],
        confidence: { price_inr: 0.6 },
        sources: { price_inr: 'agent' as const },
        maharera: { regno, name: 'GODREJ IVARA', locality: 'Upper Kharadi', locality_verified: true, promoter: 'Godrej Properties Limited', completion_at_registration: '2031-12-31', towers: 6, max_floors: 32, units_total: 2400 },
        page: { slug: 'godrej-ivara-pune', name: 'Godrej Ivara', mine: null, others: 0,
          photos: [{ url: '/uploads/fx-1.jpg', alt: 'Tower' }, { url: '/uploads/fx-2.jpg', alt: 'Lobby' }, { url: '/uploads/fx-3.jpg', alt: 'Garden' }] },
      }
    },
    async aiDraft(req: AIDraftRequest) {
      await new Promise((r) => setTimeout(r, 600))
      if (!req.text?.trim() && !req.audio && req.image_count < 1) throw fixtureError(400, 'Send text, audio or photos')
      return fakeDraft(req.text ?? '', req.image_count, !!req.audio)
    },
    async suggestAbout(req: AboutSuggestRequest) {
      await new Promise((r) => setTimeout(r, 300))
      return fakeAboutSuggestion(req)
    },
    async uploadImages(files: File[]) {
      return Promise.all(files.map(async (f, i) => ({ id: `img${Date.now()}${i}`, url: await fileToDataUrl(f), original_name: f.name })))
    },

    async listLeads(stage?: Stage) {
      const st = load()
      const leads: Lead[] = st.leads
        .filter((l) => !stage || l.stage === stage)
        .map((l) => {
          const { notes, timeline, requirement, follow_up, ...lead } = l
          const due = follow_up?.due_at ?? null
          const last = notes[notes.length - 1]
          // like the server: nobody has reached a lead that is still New
          const contact = lead.contact ?? (l.stage === 'new' ? { state: 'not_contacted' as const, at: l.created_at, by: null, channel: null, person: false } : null)
          return withTeam({ ...lead, contact, requirement_line: requirementLine(requirement), area: requirement?.localities?.[0] ?? lead.project?.area ?? null, holder: lead.holder ?? null, budget_inr: requirement?.budget_max_inr ?? requirement?.budget_min_inr ?? null,
            follow_up: { due_at: due, overdue: !!due && Date.parse(due) < Date.now() && isOpen(l) }, last_note: last ? { text: last.text, ts: last.ts, by_name: last.by_name ?? null } : null })
        })
      return leads.sort((a, b) => b.score - a.score)
    },
    async getLead(id) {
      const l = load().leads.find((x) => x.id === id)
      if (!l) throw fixtureError(404, 'Lead not found')
      return withTeam(enrich(l, load().listings))
    },
    async getNearby(id, km) {
      const l = load().leads.find((x) => x.id === id)
      if (!l) throw fixtureError(404, 'Lead not found')
      return nearbyFor(l, km)
    },
    async getPipeline() {
      return pipelineTotals(load().leads, new Date())
    },
    async getColumns() {
      return load().columns ?? DEFAULT_COLUMNS
    },
    async saveColumns(columns) {
      const st = load()
      st.columns = columns.map((c, i) => ({ ...c, id: c.id ?? `new_${st.seq + i}` }))
      st.seq += columns.length
      save()
      return st.columns
    },
    async getReach(days) {
      return reachSample(days)
    },
    async addLead(n) {
      const st = load()
      const phone = `+91${n.phone.replace(/\D/g, '').slice(-10)}`
      if (!n.consent) throw fixtureError(422, 'Tick that the buyer agreed to be contacted')
      const now = new Date().toISOString()
      const same = st.leads.find((l) => l.phone === phone)
      if (same) {
        if (n.note) same.notes = [...same.notes, { text: n.note, ts: now, stage: same.stage }]
        same.last_activity_at = now
        save()
        return { id: same.id, created: false }
      }
      const id = nextId('c')
      const stated = n.bhk || n.budget_min_inr || n.budget_max_inr || n.timeline || n.financing || n.locality
      st.leads.push({
        id, name: n.name.trim(), phone, stage: 'new', source: n.source, channel: 'studio', message: null, score: 25, temperature: 'warm',
        first_listing_id: null, outcome: null, created_at: now, last_activity_at: now, timeline: [],
        notes: n.note ? [{ text: n.note, ts: now, stage: 'new' }] : [],
        requirement: stated ? req({ bhk: n.bhk ?? null, budget_min_inr: n.budget_min_inr ?? null, budget_max_inr: n.budget_max_inr ?? null,
          timeline: n.timeline ?? null, financing: n.financing ?? null, localities: n.locality ? [n.locality] : [] }) : null,
        follow_up: { due_at: null, overdue: false },
      })
      save()
      return { id, created: true }
    },
    async importLeads(r) {
      const st = load()
      if (r.save && !r.consent) throw fixtureError(422, 'Tick that these buyers agreed to hear from you')
      const seen = new Map<string, number>()
      const now = new Date().toISOString()
      const rows = r.rows.map((x, i) => {
        const name = x.name.trim().replace(/\s+/g, ' ')
        const d = x.phone.replace(/\D/g, '').replace(/^(91|0)(?=\d{10}$)/, '')
        const phone = /^[6-9]\d{9}$/.test(d) ? `+91${d}` : null
        const line = i + 1
        if (name.length < 2) return { line, name, phone: x.phone, status: 'invalid' as const, reason: 'No name' }
        if (!phone) return { line, name, phone: x.phone, status: 'invalid' as const, reason: x.phone.trim() ? 'Not a 10-digit Indian mobile' : 'No number' }
        const same = st.leads.find((l) => l.phone === phone)
        if (same) return { line, name, phone, status: 'exists' as const, reason: 'Already in your leads', lead_id: same.id, lead_name: same.name }
        if (seen.has(phone)) return { line, name, phone, status: 'repeat' as const, reason: `Same number as row ${seen.get(phone)}` }
        seen.set(phone, line)
        return { line, name, phone, status: 'add' as const }
      })
      const counts = { add: 0, exists: 0, repeat: 0, invalid: 0 }
      rows.forEach((x) => { counts[x.status] += 1 })
      let added = 0
      if (r.save) {
        rows.forEach((x, i) => {
          if (x.status !== 'add') return
          const src = r.rows[i]
          const id = nextId('c')
          Object.assign(x, { lead_id: id })
          st.leads.push({
            id, name: x.name, phone: x.phone, stage: r.stage, source: r.source, channel: 'studio', message: null, score: 25, temperature: 'warm',
            first_listing_id: null, outcome: null, created_at: now, last_activity_at: now, timeline: [],
            notes: src.note ? [{ text: src.note, ts: now, stage: r.stage }] : [],
            requirement: src.bhk || src.budget_max_inr || src.locality ? req({ bhk: src.bhk ?? null, budget_min_inr: null,
              budget_max_inr: src.budget_max_inr ?? null, timeline: null, financing: null, localities: src.locality ? [src.locality] : [] }) : null,
            follow_up: { due_at: null, overdue: false },
          })
          added += 1
        })
        save()
      }
      return { rows, counts, saved: r.save, added }
    },
    async editLead(id, e) {
      const st = load()
      const l = st.leads.find((x) => x.id === id)
      if (!l) throw fixtureError(404, 'Lead not found')
      const norm = (p: string) => `+91${p.replace(/\D/g, '').slice(-10)}`
      if (e.phone !== undefined && norm(e.phone) !== l.phone) {
        const same = st.leads.find((x) => x.id !== id && x.phone === norm(e.phone!))
        if (same) return { saved: false, same_number: { id: same.id, name: same.name } }
        l.other_phones = [l.phone, ...(l.other_phones ?? [])].slice(0, 5)
        l.phone = norm(e.phone)
      }
      if (e.name !== undefined) l.name = e.name.trim()
      if (e.other_phones !== undefined) l.other_phones = e.other_phones.map(norm).filter((p) => p !== l.phone)
      const keys = ['bhk', 'budget_min_inr', 'budget_max_inr', 'timeline', 'localities'] as const
      if (keys.some((k) => k in e)) {
        const r = l.requirement ?? req({ bhk: null, budget_min_inr: null, budget_max_inr: null, timeline: null, financing: null, localities: [] })
        l.requirement = { ...r, ...Object.fromEntries(keys.filter((k) => k in e).map((k) => [k, k === 'localities' ? (e[k] ?? []) : (e[k] ?? null)])), source: 'stated' }
      }
      save()
      return { saved: true, same_number: null }
    },
    async mergeLeads(keepId, otherId) {
      const st = load()
      const keep = st.leads.find((x) => x.id === keepId)
      const other = st.leads.find((x) => x.id === otherId)
      if (!keep || !other) throw fixtureError(404, 'Lead not found')
      if (keepId === otherId) throw fixtureError(422, 'Pick a different lead to merge')
      const now = new Date().toISOString()
      keep.notes = [...keep.notes, ...other.notes].sort((a, b) => a.ts.localeCompare(b.ts))
        .concat([{ text: `Merged with ${other.name} (${other.phone}): same buyer.`, ts: now, stage: keep.stage }])
      keep.other_phones = Array.from(new Set([...(keep.other_phones ?? []), other.phone])).filter((p) => p !== keep.phone)
      if (other.created_at < keep.created_at) keep.created_at = other.created_at
      st.leads = st.leads.filter((x) => x.id !== otherId)
      save()
      return { id: keepId, merged: otherId }
    },
    async duplicates() {
      const groups = new Map<string, Lead[]>()
      for (const l of load().leads) {
        const key = l.phone.replace(/\D/g, '').slice(-10)
        if (key) groups.set(key, [...(groups.get(key) ?? []), l])
      }
      return {
        groups: Array.from(groups.values()).filter((g) => g.length > 1).map((g) => ({
          keep_id: g[0].id, two_people: false,
          leads: g.map((l) => ({ id: l.id, name: l.name, phone: l.phone, stage: l.stage, holder: null, created_at: l.created_at, source: l.source ?? null, notes: 0, calls: 0 })),
        })),
        merged: [],
      }
    },
    async mergeDuplicates(keepId, otherIds) {
      for (const other of otherIds) await this.mergeLeads(keepId, other)
      return { id: keepId, merged: otherIds }
    },
    async undoMerge() {
      throw fixtureError(404, 'That merge cannot be undone')
    },
    async updateLead(id, stageOrPatch, note) {
      const l = load().leads.find((x) => x.id === id)
      if (!l) throw fixtureError(404, 'Lead not found')
      const patch: LeadPatch = typeof stageOrPatch === 'string' ? { stage: stageOrPatch, note } : stageOrPatch
      const bad = outcomePatchError(patch)
      if (bad) throw fixtureError(422, bad)
      if (patch.reminder_at && Date.parse(patch.reminder_at) <= Date.now()) throw fixtureError(422, 'Pick a time that is still ahead.')
      const picked = patch.outcome?.listing_id
      if (picked && !load().listings.some((x) => x.id === picked)) throw fixtureError(422, 'That property is not one of your listings.')
      const now = new Date().toISOString()
      const outcome = nextOutcome(l, patch, load().listings, now)
      if (outcome !== undefined) l.outcome = outcome
      if (patch.stage && patch.stage !== l.stage) {
        l.stage = patch.stage
        l.column = null
        // Contract: moving to contacted schedules a follow-up in 2 days unless one is supplied.
        if (patch.stage === 'contacted' && !patch.follow_up_at) l.follow_up = { due_at: ahead(48), overdue: false }
      }
      if (patch.call) {
        // like the server: a logged call is contact; no answer tries again tomorrow; answered moves an overdue follow-up on
        if (!patch.stage && l.stage === 'new') { l.stage = 'contacted'; l.follow_up = { due_at: ahead(48), overdue: false } }
        if (patch.call === 'no_answer' && !patch.follow_up_at) l.follow_up = { due_at: ahead(24), overdue: false }
        if (patch.call === 'answered' && !patch.follow_up_at && l.follow_up?.overdue) l.follow_up = { due_at: ahead(48), overdue: false }
      }
      if (patch.follow_up_at) l.follow_up = { due_at: patch.follow_up_at, overdue: false }
      if (patch.reminder_at !== undefined) {
        // like the server: a reminder sets the follow-up too, null removes both
        l.reminder_at = patch.reminder_at
        l.follow_up = { due_at: patch.reminder_at, overdue: false }
      }
      if (patch.stage && isClosed(patch.stage)) l.reminder_at = null
      if (patch.column) l.column = patch.column
      if (patch.visit_at) l.visit_at = patch.visit_at
      if (patch.visit) l.visit = { result: patch.visit.result, stopping: patch.visit.stopping ?? null, at: now }
      if (patch.deal_value_inr !== undefined) l.deal_value_inr = patch.deal_value_inr || null
      l.last_activity_at = now
      if (patch.note) l.notes = [...l.notes, { text: patch.note, ts: now, stage: l.stage }]
      // like the server: a note gives the buyer to a person until someone turns the bot back on
      if (patch.note) l.bot_off = { why: 'note', at: now }
      if (patch.bot === 'on') l.bot_off = null
      save()
      const out = enrich(l, load().listings)
      // Contract: marking won with a listing suggests updating that listing (the app asks; nothing changes here).
      const deal = patch.stage === 'won' && l.outcome?.listing_id ? load().listings.find((x) => x.id === l.outcome!.listing_id) : undefined
      if (deal) out.suggest_listing_status = { listing_id: deal.id, status: deal.transaction === 'rent' ? 'rented' : 'sold' }
      return out
    },
    async getToday(): Promise<BusinessToday> {
      const st = load()
      const leads = st.leads.map((l) => enrich(l, st.listings))
      const open = leads.filter(isOpen)
      const dueBy = endOfToday()
      const due = open.filter((l) => l.follow_up?.due_at && new Date(l.follow_up.due_at).getTime() <= dueBy)
      const counts = {
        new_enquiries_24h: leads.filter((l) => Date.now() - new Date(l.created_at).getTime() < 86_400_000).length,
        hot: open.filter((l) => l.temperature === 'hot').length,
        site_visits: leads.filter((l) => l.stage === 'site_visit').length,
        follow_ups_due: due.length,
        uncontacted: leads.filter((l) => l.stage === 'new').length,
      }
      const headline = counts.uncontacted > 0
        ? `${counts.uncontacted} buyer${counts.uncontacted > 1 ? 's' : ''} ${counts.uncontacted > 1 ? "haven't" : "hasn't"} been contacted today.`
        : counts.follow_ups_due > 0
          ? `${counts.follow_ups_due} follow-up${counts.follow_ups_due > 1 ? 's are' : ' is'} due today.`
          : "You're all caught up."
      return {
        counts,
        headline,
        results: resultsFor(st.leads),
        actions: actionsFor(st.listings, leads),
        hot_buyers: open
          .filter((l) => l.temperature === 'hot')
          .sort((a, b) => b.score - a.score)
          .slice(0, 5)
          .map((l) => ({
            id: l.id, name: l.name, phone: l.phone, score: l.score, temperature: l.temperature,
            requirement_line: l.requirement_line ?? null,
            top_match: l.matches?.[0] ? { title: l.matches[0].title, match_pct: l.matches[0].match_pct } : null,
          })),
        follow_ups: due
          .sort((a, b) => a.follow_up!.due_at!.localeCompare(b.follow_up!.due_at!))
          .slice(0, 10)
          .map((l) => ({
            id: l.id, name: l.name, phone: l.phone, due_at: l.follow_up!.due_at!, overdue: l.follow_up!.overdue,
            reason: l.next_action?.reason ?? 'Follow up',
          })),
      }
    },
    async createFollowupDraft(id, language = 'en') {
      const st = load()
      const l = st.leads.find((x) => x.id === id)
      if (!l) throw fixtureError(404, 'Lead not found')
      const e = enrich(l, st.listings)
      const listingTitle = st.listings.find((x) => x.id === l.first_listing_id)?.title
      return draftFor(e, e.matches ?? [], language, listingTitle)
    },

    async startMarketingRun(listingId, _again, language) {
      const l = find(listingId)
      if (l.status !== 'live' && l.status !== 'under_offer') throw fixtureError(409, 'Only live listings can be marketed')
      const now = new Date().toISOString()
      return {
        id: 'run-' + listingId, listing_id: listingId, status: 'done', step: 'posts', language: language ?? 'en', page_url: shareUrlFor(listingId),
        facts: { usable: 0, held: 0, maharera: null, how: 'Demo mode: no live facts', nearby: 0, notes: [] },
        posts: [], dropped: {}, error: '', created_at: now, facts_done_at: now, finished_at: now,
      }
    },
    async editRunPost() {
      throw fixtureError(409, 'Demo mode: no campaign to edit')
    },
    async redoRunPost() {
      throw fixtureError(409, 'Demo mode: no campaign to improve')
    },
    async sendRunToCalendar() {
      throw fixtureError(409, 'Demo mode: nothing to send to the calendar')
    },
    async answerRunQuestion() {
      throw fixtureError(409, 'Demo mode: no question waiting')
    },
    async getMarketingRun(listingId) {
      find(listingId)
      return null
    },
    async getCampaignResults(listingId) {
      find(listingId)
      return []
    },
    async getCampaignReport(listingId) {
      find(listingId)
      return { items: [] }
    },
    async markBoosted() {
      throw fixtureError(409, 'Demo mode: nothing to boost')
    },
    async remakeBoost() {
      throw fixtureError(409, 'Demo mode: nothing to boost')
    },
    async remakeReels() {
      throw fixtureError(409, 'Demo mode: no reels to make')
    },
    async voiceReel() {
      throw fixtureError(409, 'Demo mode: no voice-overs')
    },
    async getPerformance() {
      const st = load()
      return performanceFor(st.listings, st.leads)
    },
    async getListingActivity(id, limit = 50): Promise<ListingActivity> {
      const st = load()
      const l = find(id)
      const perf = performanceFor(st.listings, st.leads).find((p) => p.listing_id === id)
      return activityFor(l, st.leads, perf, new Date(), limit)
    },
  }
}

function safeLocal(): FixtureStorage | null {
  try { return window.localStorage } catch { return null }
}
