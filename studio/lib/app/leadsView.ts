/**
 * What Leads is showing: the filters, the sort and the tab, one model for Pipeline, List, the ← → on an open lead, the Dashboard's
 * numbers and Home's groups. All of them ask `leadsIn(leads, view)`, so a number tapped on the Dashboard is always the number of
 * leads that open (owner's team, 24 Dec 2026: "tracking was complicated").
 */
import { byUrgency, nextStep, type StepKind } from './leadCard'
import { nextFollowUp } from './followUp'
import { originKey, RECENT_DAYS, utcMs } from './leads'
import { areaOf, cardValue, NOT_GIVEN, onBoard, waitingOnUs, workerOf, type Setup } from './pipeline'
import { bhkOfLine } from './projectLink'
import { ALL_STAGES, isClosed, type Stage } from './stages'
import type { Lead, Temperature } from './types'

// ---- what a lead needs from us -----------------------------------------------------------------------------------------------------
/** Home's four groups. A lead is in one at most. New lead is the New column, whatever else is true of it, so the two always count the same
 *  (owner, 27 Dec 2026); for the rest the first thing the card says (leadCard.nextStep) decides. */
export type NeedGroup = 'new' | 'attention' | 'overdue' | 'today'
export const NEED_GROUPS: Array<{ key: NeedGroup; label: string; about: string }> = [
  { key: 'new', label: 'New lead', about: 'Nobody has called or written yet' },
  { key: 'attention', label: 'Need attention', about: 'They wrote last, or wait for something' },
  { key: 'overdue', label: 'Overdue', about: 'The follow-up date has passed' },
  { key: 'today', label: 'Scheduled today', about: 'Calls and visits for today' },
]
const GROUP_OF: Partial<Record<StepKind, NeedGroup>> = { wrote: 'attention', not_delivered: 'attention', visited: 'attention', overdue: 'overdue', today: 'today' }

export function needGroup(l: Lead, now: Date): NeedGroup | null {
  if (l.stage === 'new') return 'new'
  const kind = nextStep(l, now)?.kind
  return (kind && GROUP_OF[kind]) || null
}

/** Those groups, and the wider questions the tabs, More filters and the Dashboard ask. */
export type Need = NeedGroup | 'waiting' | 'due' | 'recent' | 'idle' | 'no_visit' | 'interest' | 'nri'
const hasNeed: Record<Need, (l: Lead, now: Date) => boolean> = {
  new: (l, now) => needGroup(l, now) === 'new',
  attention: (l, now) => needGroup(l, now) === 'attention',
  overdue: (l, now) => needGroup(l, now) === 'overdue',
  today: (l, now) => needGroup(l, now) === 'today',
  waiting: (l) => waitingOnUs(l),
  due: (l, now) => { const f = nextFollowUp(l, now); return !!f && (f.overdue || new Date(utcMs(f.iso)).toDateString() === now.toDateString()) },
  recent: (l, now) => utcMs(l.created_at) >= now.getTime() - RECENT_DAYS * 86_400_000,
  idle: (l, now) => nextStep(l, now)?.kind === 'idle',
  no_visit: (l) => !!l.no_visit,
  interest: (l) => !!l.eoi?.length,
  // a number from outside India, or they or the team said so; a guess from where they read the site keeps its tag only
  nri: (l) => !!l.abroad?.sure,
}
export const NEED_LABEL: Record<Need, string> = {
  ...(Object.fromEntries(NEED_GROUPS.map((g) => [g.key, g.label])) as Record<NeedGroup, string>),
  waiting: 'Waiting on us', due: 'Follow-up late or due', recent: 'New this week', idle: 'No next step', no_visit: 'No visit booked', interest: 'Expressed interest', nri: 'NRI',
}

// ---- the view ----------------------------------------------------------------------------------------------------------------------
export const SORTS = {
  buyer: 'Latest from buyer', newest: 'Newest first', best: 'Best buyers first', oldest: 'Oldest first', needs: 'Needs us first', waiting: 'Longest waiting', followup: 'Next follow-up', hottest: 'Hottest first',
  value: 'Highest value', activity: 'Last activity', name: 'Buyer name', stage: 'State', agent: 'Agent',
} as const
export type Sort = keyof typeof SORTS

export const BUDGETS: Array<{ key: string; label: string; from: number; to: number }> = [
  { key: 'u50', label: 'Under ₹50 L', from: 0, to: 5_000_000 },
  { key: '50-75', label: '₹50–75 L', from: 5_000_000, to: 7_500_000 },
  { key: '75-100', label: '₹75 L–1 Cr', from: 7_500_000, to: 10_000_000 },
  { key: '100-150', label: '₹1–1.5 Cr', from: 10_000_000, to: 15_000_000 },
  { key: 'o150', label: 'Over ₹1.5 Cr', from: 15_000_000, to: Infinity },
]

/** Empty means all, in every list. */
export interface LeadsView {
  /** worker ids (pipeline.workerOf) and NOT_GIVEN */
  who: string[]
  /** area keys (pipeline.areaOf) */
  area: string[]
  stage: Stage[]
  /** source keys (leads.originKey) */
  from: string[]
  heat: Temperature[]
  bhk: string[]
  budget: string[]
  project: string[]
  need: Need | ''
  q: string
  sort: Sort
  /** The same order backwards: a second tap on a column's heading. */
  back: boolean
}
/** Everything open, whoever the buyer heard from last on top: a new enquiry or a new message (owner, 1 Jan 2027; it was the newest
 *  lead from 27 Dec 2026). */
export const ALL_OPEN: LeadsView = { who: [], area: [], stage: [], from: [], heat: [], bhk: [], budget: [], project: [], need: '', q: '', sort: 'buyer', back: false }
const LISTS = ['who', 'area', 'stage', 'from', 'heat', 'bhk', 'budget', 'project'] as const
export type ListFilter = (typeof LISTS)[number]

const fold = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')

/** Every word, over the name, phone digits, project, area, what they want and wrote: "kharadi", "9822", "3 bhk". */
export function matchesSearch(l: Lead, q: string): boolean {
  const words = fold(q).split(/\s+/).filter(Boolean)
  if (!words.length) return true
  const hay = fold([l.name, l.project?.name, l.area, l.requirement_line, l.message].filter(Boolean).join(' '))
  const digits = (l.phone ?? '').replace(/\D/g, '')
  return words.every((w) => hay.includes(w) || (/^\d{3,}$/.test(w) && digits.includes(w)))
}

/** What each list filter reads off a lead. */
const READ: Record<ListFilter, (l: Lead, setup: Setup) => string | null> = {
  who: (l) => workerOf(l)?.id ?? NOT_GIVEN,
  area: (l, setup) => areaOf(l, setup).key,
  stage: (l) => l.stage,
  from: (l) => originKey(l),
  heat: (l) => l.temperature,
  bhk: (l) => bhkOfLine(l.requirement_line),
  budget: (l) => (l.budget_inr ? BUDGETS.find((b) => l.budget_inr! > b.from && l.budget_inr! <= b.to)?.key ?? null : null),
  project: (l) => l.project?.name ?? null,
}

/** The leads the view's filters keep. Closed ones stay for 30 days, as on the board; a search finds every one. */
export function filterLeads(leads: Lead[], v: LeadsView, setup: Setup = {}, now: Date = new Date()): Lead[] {
  return leads.filter((l) =>
    (v.q.trim() ? matchesSearch(l, v.q) : onBoard(l, now)) &&
    LISTS.every((k) => { const has = v[k] as string[]; if (!has.length) return true; const x = READ[k](l, setup); return x !== null && has.includes(x) }) &&
    (!v.need || hasNeed[v.need](l, now)))
}

/** A list shows open leads, unless a closed state is asked for or someone is searched for. */
const inList = (v: LeadsView) => (l: Lead) => !isClosed(l.stage) || !!v.q.trim() || v.stage.includes(l.stage)

/** A number that has nothing to go by goes last, whichever way the order runs. */
type Order = (now: Date, flip: 1 | -1) => (a: Lead, b: Lead) => number
const num = (read: (l: Lead, now: Date) => number | null | undefined, sign: 1 | -1): Order => (now, flip) => (a, b) => {
  const [x, y] = [a, b].map((l) => { const n = read(l, now); return n == null || isNaN(n) ? Infinity : n * sign * flip })
  return x === y ? byUrgency(now)(a, b) : x - y
}
const text = (read: (l: Lead) => string): Order => (_now, flip) => (a, b) =>
  Number(!read(a)) - Number(!read(b)) || flip * read(a).localeCompare(read(b))
const HEAT = ['hot', 'warm', 'cold']
const ORDER: Record<Sort, Order> = {
  needs: (now, flip) => (a, b) => flip * byUrgency(now)(a, b),
  // an older backend sends no buyer_at: the day they came in
  buyer: num((l) => utcMs(l.buyer_at ?? l.created_at), -1),
  newest: num((l) => utcMs(l.created_at), -1),
  // what they can spend, then how hot: a home of 1 crore and up, everyone else, a budget under 20 lakh (backend tracking/prospect.py)
  best: num((l) => (l.rank ?? 1) * 10_000 - l.score, 1),
  oldest: num((l) => utcMs(l.created_at), 1),
  waiting: num((l) => (waitingOnUs(l) ? utcMs(l.contact?.at) : null), 1),
  followup: num((l, now) => utcMs(nextFollowUp(l, now)?.iso), 1),
  // Hot, then Warm, then Cold, as the label beside the name says: a small budget is never hot, however many points it has
  hottest: num((l) => HEAT.indexOf(l.temperature) * 10_000 - l.score, 1),
  // the deal's value once someone typed it, else what the home they want costs; not known goes last
  value: num((l) => cardValue(l) ?? l.worth_inr, -1),
  activity: num((l) => utcMs(l.last_activity_at), -1),
  name: text((l) => l.name),
  stage: num((l) => ALL_STAGES.indexOf(l.stage), 1),
  agent: text((l) => workerOf(l)?.name ?? ''),
}
export function sortLeads(leads: Lead[], v: Pick<LeadsView, 'sort' | 'back'>, now: Date): Lead[] {
  return [...leads].sort(ORDER[v.sort](now, v.back ? -1 : 1))
}

/** The rows of the List, in order. */
export const leadsIn = (leads: Lead[], v: LeadsView, setup: Setup = {}, now: Date = new Date()): Lead[] =>
  sortLeads(filterLeads(leads, v, setup, now).filter(inList(v)), v, now)

/** How many filters are on besides the tab (need) and the sort. */
export const filterCount = (v: LeadsView, keys: readonly ListFilter[] = LISTS): number => keys.filter((k) => v[k].length).length

// ---- tabs --------------------------------------------------------------------------------------------------------------------------
export interface SavedView { name: string; view: LeadsView }
/** The tabs everyone has. They change only `need`, so the Agent or Area picked beside them stays. */
export const TABS: Array<{ need: Need | ''; label: string }> = [{ need: '', label: 'All open' }, ...(['waiting', 'recent', 'nri'] as Need[]).map((need) => ({ need, label: NEED_LABEL[need] }))]

const same = (a: LeadsView, b: LeadsView) => a.need === b.need && a.q.trim() === b.q.trim() && LISTS.every((k) => [...a[k]].sort().join('|') === [...b[k]].sort().join('|'))
/** The saved filter in use, if the view is still exactly it. */
export const savedNow = (v: LeadsView, saved: SavedView[]): SavedView | null => saved.find((s) => same(s.view, v)) ?? null
export const nothingPicked = (v: LeadsView) => same({ ...v, need: '' }, ALL_OPEN)

// ---- addresses and memory ------------------------------------------------------------------------------------------------------------
/** Links from Home and the Dashboard: /studio/pipeline?who=AG2&need=waiting&back=dashboard. A list is its name
 *  repeated, never joined: an area can be as someone wrote it, commas and all. */
export function leadsHref(path: 'leads' | 'pipeline', v: Partial<LeadsView>, back?: 'dashboard'): string {
  const q = new URLSearchParams()
  for (const k of LISTS) for (const x of v[k] ?? []) q.append(k, x)
  if (v.need) q.set('need', v.need)
  if (v.sort && v.sort !== ALL_OPEN.sort) q.set('sort', v.sort)
  if (back) q.set('back', back)
  // an address that names nothing would open on the last view; `all` says "everything open"
  if (![...q.keys()].some((k) => k !== 'back')) q.set('need', 'all')
  return `/studio/${path}?${q}`
}

/** Names older links and phone shortcuts used (?tab=, ?filter=, ?hot=1), so they still land right. */
const OLD_TAB: Record<string, Partial<LeadsView>> = {
  needs: { need: 'waiting' }, recent: { need: 'recent', sort: 'newest' }, today: { need: 'due' }, followups: { need: 'due' }, all: {}, hot: { heat: ['hot'] },
}

/** Until 24 Dec 2026 an area set up in Coverage was saved as `a:wagholi`; it is `wagholi` now, as every other one was. */
const areaKey = (key: string) => key.replace(/^a:/, '')

/** The view an address asks for, or null when it asks for none (then the last one is kept). */
export function viewFrom(search: string): LeadsView | null {
  const q = new URLSearchParams(search)
  const old = q.get('tab') ?? q.get('filter')
  const known = [...LISTS, 'need', 'sort', 'hot'].some((k) => q.has(k)) || !!old
  if (!known) return null
  const v: LeadsView = { ...ALL_OPEN, ...(old ? OLD_TAB[old] ?? ((ALL_STAGES as string[]).includes(old) ? { stage: [old as Stage] } : {}) : {}) }
  for (const k of LISTS) if (q.has(k)) (v[k] as string[]) = q.getAll(k).filter(Boolean)
  v.area = v.area.map(areaKey)
  if (q.get('hot') === '1') v.heat = ['hot']
  const need = q.get('need')
  if (need && need in hasNeed) v.need = need as Need
  const sort = q.get('sort')
  if (sort && sort in SORTS) v.sort = sort as Sort
  return v
}

/** Something stored earlier, or null when it is not a view this version understands. */
export function readView(raw: unknown): LeadsView | null {
  const v = raw as LeadsView | null
  if (!v || typeof v !== 'object' || !LISTS.every((k) => Array.isArray(v[k])) || !(v.sort in SORTS) || typeof v.q !== 'string' || !(v.need === '' || v.need in hasNeed)) return null
  return { ...v, area: v.area.map(areaKey) }
}
