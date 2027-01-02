/**
 * Area list pages that grow from searches (docs/plan/area-intent-pages.md; backend app/modules/seo/facets.py and grow.py):
 * GET /api/v1/public/facets                     live pages (sitemap, chips on place and project pages)
 * GET /api/v1/public/facets/{place}/{rest}      one page, or { redirect_to } for its one URL
 * A list comes back empty on any failure; a page is null on a 404 and throws on an outage (never a cached 404).
 */
import { PRICE_BASIS_NOTE, PRICE_FRESH_DAYS } from '@shared/site/definitions'
import { serverApiBase, KEEP_S } from './api'
import { readableName } from './format'
import { badStatus, failed, withRetry, type Got } from './retry'
import type { BuilderLogo, PriceBand } from './register'
import { OLD_PLACE_ROOT, PUNE_ROOT, placePath, siteAddress } from './paths'
import { foldedInto } from './placeHub'
import { extensionMonths, monthsLater } from './check'
import { monthYear } from './register'

export type Intent = 'new-launches' | 'top' | 'ready-to-move' | 'all'

export interface FacetLink {
  key: string
  path: string
  place: string
  place_slug: string
  intent: Intent
  possession: number | null
  builder: string | null
  bhk?: number | null
  /** a budget list's band ("under-50-lakh"), backend seo/facets.BUDGETS */
  budget?: string | null
  label: string
  count: number
  indexable: boolean
  page_updated: string | null
}

export interface FacetRow {
  rank: number
  slug: string
  /** the page's address, as the backend sends it for every project it names (core.paths.fill_project_paths) */
  path?: string | null
  name: string
  legal_name: string
  regno: string
  promoter: string | null
  /** The name buyers know the builder by: its brand ("Godrej Properties"), else `promoter` (backend seo/facets.builder_name). */
  builder_name?: string | null
  builder_slug: string | null
  registered_on: string | null
  completion_now: string | null
  /** the latest part's filed date when the card's page stands for several registrations (backend pages.card_counts) */
  possession_to?: string | null
  registrations?: number | null
  completion_at_registration: string | null
  units_total: number | null
  units_booked: number | null
  reason: string
  source: string
  price_from?: number | null
  price_to?: number | null
  /** whether price_from as quoted includes GST, stamp duty and registration; lists rank on the all-inclusive footing (2026-11-30) */
  price_all_in?: boolean | null
  /** the price with GST, stamp duty and registration in, on a size list: what its budget filter compares */
  price_cmp?: number | null
  /** the day the price was read, on a list whose first lines lead with price (backend seo/facets.TUNED) */
  price_checked?: string | null
  /** the listed size's own area on a size list (backend seo/facets.size_area); `kind` null when the source does not say which */
  size_area?: { low: number; high: number; kind: string | null } | null
  /** Homes not booked (MahaRERA); null when the count is unknown. */
  units_open?: number | null
  /** For the card: where the project is, its cheapest published price and one picture with where it came from. */
  stage?: 'new-launch' | 'under-construction' | 'possession-soon' | 'ready'
  price?: { bhk: number; from_inr: number; to_inr: number | null } | null
  /** a budget list only: the sizes whose published starting price is in the band */
  budget_sizes?: { bhk: number; from_inr: number }[]
  /** every size's published starting price, smallest size first (backend seo/facets.size_prices) */
  sizes?: { bhk: number; from_inr: number }[]
  photo?: { url: string; alt: string; source: string } | null
  /** up to five pictures for the card's slideshow, and the stand-ins for a card with none (backend areamap.card_pictures) */
  photos?: { url: string; alt: string; source: string }[]
  location_picture?: { url: string; width: number; height: number } | null
  logo?: BuilderLogo | null
  /** MahaRERA's land filing for the card (backend areastats/landview.list_facts); `regno` set when the figures are one
   *  registration's of several */
  land?: { acres: number; open_space_pct: number | null; homes_per_acre: number | null; regno: string | null } | null
  /** what MahaRERA lists on court cases, in the project page's own words; `listed` false only when every registration was read */
  court?: { text: string; listed: boolean } | null
  /** how fast it books and its builder's record on filed dates, in the project page's words; `pace_median` is the area's middle */
  selling_pace?: string | null
  builder_record?: string | null
  pace_median?: string | null
}

/** A size or budget list in figures (backend seo/facets.glance). */
export interface FacetGlance {
  projects: number
  carpet: { low: number; high: number; projects: number } | null
  possession: { year: number; projects: number }[]
  court: { read: number; listed: number } | null
  pace_median?: string | null
}

export interface FacetChange { at: string; text: string; slug: string; path?: string | null; source: string }

/** "top" only: the list read by what a buyer needs, one project and the fact that puts it there (backend seo/facets.picks). */
export interface FacetPick { need: string; slug: string; path?: string | null; name: string; builder_name: string | null; fact: string }

export interface FacetPage {
  key: string
  path: string
  place: { key: string; slug: string; name: string }
  intent: Intent
  possession: number | null
  builder: string | null
  builder_name: string | null
  bhk?: number | null
  budget?: string | null
  /** "under 50 lakh" */
  budget_label?: string | null
  title: string
  h1: string
  /** its title and answer lead with the checked price (backend seo/facets.TUNED) */
  tuned?: boolean
  answer: string
  rows: FacetRow[]
  count: number
  /** a size or budget list: the earliest and latest completion dates filed by its projects */
  possession_range?: { from: string; to: string } | null
  glance?: FacetGlance | null
  /** "top" only: projects with fewer than 10 homes open, most booked first, listed apart and never ranked. */
  sold_out?: FacetRow[]
  sold_out_count?: number
  picks?: FacetPick[]
  changes: FacetChange[]
  month: string | null
  page_updated: string | null
  indexable: boolean
  as_of: string
  source: string
}

const SEG = /^[a-z0-9]+(?:-[a-z0-9]+){0,15}$/

/** Retried as getJson in ./api (./retry). */
function get<T>(path: string): Promise<Got<T>> {
  return withRetry(() => getOnce<T>(path))
}

async function getOnce<T>(path: string): Promise<Got<T>> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), 8000)
  try {
    const res = await fetch(serverApiBase() + path, { headers: { Accept: 'application/json' }, next: { revalidate: KEEP_S }, signal: ctrl.signal })
    if (res.status === 404) return { ok: false, notFound: true }
    if (!res.ok) return badStatus(res.status)
    return { ok: true, data: (await res.json()) as T }
  } catch (e) {
    return failed(e)
  } finally {
    clearTimeout(timer)
  }
}

export interface SizePrice { bhk: number; projects: number; low: number; high: number; cheapest: { name: string; slug: string; path?: string | null }; path: string | null }
/** usual: the rounded band per size (backend areastats/priceidea.py), published and single-site prices together */
/** One project's carpet-area rate and the sizes it is worked from (backend areastats.pagefacts.place_rate). */
export interface RateProject { name: string; slug: string | null; read_at: string | null; per_sqft: number; before_taxes: number
  sizes: { bhk: string; sqft: number; from_inr: number; per_sqft: number; before_taxes: number }[] }
/** A place's ₹ per sq ft of carpet area, all inclusive and before taxes, with its working: `per_sqft` is null under
 *  `min_projects` projects with a carpet-area price; `priced` counts projects with any price, `other_kind` those priced only on
 *  saleable or unstated area, `no_size` those with no size; `unusual` names projects past Tukey's fences. */
export interface PlaceRate {
  per_sqft: number | null; before_taxes: number | null; q1: number | null; q3: number | null; low: number | null; high: number | null
  before_q1?: number | null; before_q3?: number | null
  projects: number; priced: number; other_kind: number; no_size: number; min_projects: number
  sizes: { bhk: string; projects: number; per_sqft: number; low: number; high: number; before_taxes: number }[]
  used: RateProject[]; unusual: string[]; read_from: string | null; read_to: string | null
}
export interface PlacePrices { place: string; as_of: string; sizes: SizePrice[]; usual?: PriceBand[]; rate?: PlaceRate | null }

/** The rate when there is one to state (enough projects, a number above zero), else null. */
export const statedRate = (p: PlacePrices | null | undefined): (PlaceRate & { per_sqft: number }) | null =>
  p?.rate && typeof p.rate.per_sqft === 'number' && p.rate.per_sqft > 0 ? (p.rate as PlaceRate & { per_sqft: number }) : null

/** Flat prices by home size for a place page (published prices only); null on any failure: the page shows no prices then. */
export async function getPlacePrices(placeSlug: string): Promise<PlacePrices | null> {
  if (!SEG.test(placeSlug)) return null
  const r = await get<PlacePrices>(`/api/v1/public/place-prices/${placeSlug}`)
  return r.ok && r.data && Array.isArray(r.data.sizes)
    ? { ...r.data, sizes: r.data.sizes.map((x) => (x?.path ? { ...x, path: siteAddress(x.path) } : x)) } : null
}

// the address before siteAddress folds it (it then names the hub's section, which foldedInto no longer recognises)
const isFolded = (path: string): boolean =>
  !!foldedInto(path.startsWith(OLD_PLACE_ROOT + '/') ? PUNE_ROOT + path.slice(OLD_PLACE_ROOT.length) : path)

/** The live lists. A list folded into its place hub (lib/site/placeHub.ts) comes back out of search (`indexable: false`): it is
 *  a section of the hub now, so it leaves the sitemap, the chips and every row of lists. */
export async function getFacets(): Promise<FacetLink[]> {
  const r = await get<FacetLink[]>('/api/v1/public/facets')
  return r.ok && Array.isArray(r.data)
    ? r.data.map((f) => (f?.path ? { ...f, ...(isFolded(f.path) ? { indexable: false } : {}), path: siteAddress(f.path) } : f))
    : []
}

export async function getFacet(place: string, segments: string[]): Promise<FacetPage | { redirect_to: string } | null> {
  if (!SEG.test(place) || !segments.length || segments.length > 4 || !segments.every((s) => SEG.test(s))) return null
  const r = await get<FacetPage | { redirect_to: string }>(`/api/v1/public/facets/${place}/${segments.join('/')}`)
  if (r.ok) {
    const d = r.data
    if (d && 'redirect_to' in d) return { redirect_to: siteAddress(d.redirect_to) }
    return d && typeof d.path === 'string' ? { ...d, path: siteAddress(d.path) } : d
  }
  if (r.notFound) return null
  throw new Error('This list is temporarily unavailable')
}

/** A list for a row of cards on another page: null when it is missing, thin or unreachable, never a thrown error (a row of
 *  cards must not break the page it sits on). */
export async function getFacetQuiet(place: string, segments: string[]): Promise<FacetPage | null> {
  try {
    const got = await getFacet(place, segments)
    return got && !('redirect_to' in got) ? got : null
  } catch {
    return null
  }
}

/** The new launches the buying-from-abroad page shows (backend seo/facets.luxury_launches); empty on any failure, and the
 *  page then leaves the section out. */
export async function getLuxuryLaunches(): Promise<FacetRow[]> {
  const r = await get<FacetRow[]>('/api/v1/public/launches/luxury')
  return r.ok && Array.isArray(r.data) ? r.data.map((x) => (x?.path ? { ...x, path: siteAddress(x.path) } : x)) : []
}

/** A size page's "more projects being sold": the place's Top list less what the page already lists, and less projects whose
 *  cheapest published size is above this one (a 4 BHK only project is no answer to "2 BHK flats") or that have a published price
 *  for this size: the section says we have none for its projects. */
export function otherProjects(top: FacetPage | null, p: FacetPage): FacetRow[] {
  const listed = new Set(p.rows.map((r) => r.slug))
  return (top?.rows ?? []).filter((r) => !listed.has(r.slug) && !(p.bhk && r.price && r.price.bhk > p.bhk)
    && !(p.bhk && r.sizes?.some((s) => s.bhk === p.bhk)))
}

/** The other lists of the same place, for chips: the intents first, then possession years, then builders. */
export function siblings(all: FacetLink[], placeKey: string, except?: string): FacetLink[] {
  return all.filter((f) => f.place === placeKey && f.indexable && f.path !== except)
}

/** Questions and answers written by code from the page's own numbers; nothing a number on the page does not say. */
const COMPANY_TAIL = /\s+(?:(?:private|pvt\.?)\s+(?:limited|ltd\.?)|llp|limited|ltd\.?)$/i
const bare = (s: string) => s.replace(COMPANY_TAIL, '').replace(/[^a-z0-9]+/gi, ' ').trim().toLowerCase()

/** Who to name as the builder on a card: the brand buyers search, and the company MahaRERA files it under when that is a
 *  different name ("Godrej Properties", filed by "Oxford Realty LLP"). Both null when MahaRERA names no promoter. */
/** What a list card says under its filed possession date when that date differs from the one filed at registration, by the
 *  rule the row's reason sentence and the project page use (check.monthsLater, net of MahaRERA's 2026 extension). A card that
 *  said "moved from Dec 2030" under a reason saying "completion date not moved by the builder" read as a contradiction
 *  (Majestique Tower East Phase-8, 2026-12-11): the 4 months were MahaRERA's, so the card says so. `moved` is true only when the
 *  builder moved it later (the card's warning colour). null when the dates are the same month or either is unknown. */
export function dateMove(r: Pick<FacetRow, 'completion_now' | 'completion_at_registration' | 'registered_on'>): { text: string; moved: boolean } | null {
  const now = r.completion_now, first = r.completion_at_registration
  if (!now || !first || monthYear(now) === monthYear(first)) return null
  const later = monthsLater(now, first, r.registered_on)
  if (later == null) return null
  if (later > 0) return { text: `moved from ${monthYear(first)}`, moved: true }
  if (now > first && extensionMonths(now, r.registered_on)) {
    return { text: `${monthYear(first)} at registration; MahaRERA's 2026 extension, not moved by the builder`, moved: false }
  }
  return { text: `${monthYear(first)} at registration`, moved: false }
}

export function builderLine(r: Pick<FacetRow, 'builder_name' | 'promoter'>): { name: string | null; filedBy: string | null } {
  const name = r.builder_name || r.promoter || null
  const filedBy = name && r.promoter && bare(r.promoter) !== bare(name) && !bare(r.promoter).startsWith(bare(name)) ? r.promoter : null
  // MahaRERA files most companies in capitals: "by DNYAN VENTURES" read as shouting in Google's snippet (2026-12-01)
  return { name: name && readableName(name), filedBy: filedBy && readableName(filedBy) }
}

/** The ranked card's line of facts: why it is on the list (how fast it sells) and the date record, as one sentence. The homes
 *  open part is left out: the bar under the price says it already. */
export function cardFacts(reason: string | null | undefined): string | null {
  const parts = (reason || '').split('; ').map((x) => x.trim()).filter((x) => x && !/homes still open(, .*)?$/.test(x))
  if (!parts.length) return null
  const s = parts.join('; ')
  return `${s[0].toUpperCase()}${s.slice(1)}.`
}

const cap = (s: string) => `${s[0].toUpperCase()}${s.slice(1)}`

/** A Top list row's reason taken apart (backend seo/facets._top: "<lead>; <homes open>; <date note>; <builder note>"): the
 *  measure that ranked it, said on its own line so a buyer sees why it is where it is (audit 2026-12-11), and the rest. The
 *  homes open part is left out (the bookings line says it); so is the one-registration date note when the card shows the date
 *  status pill (`pill`), which says the same thing. */
export function rankFacts(reason: string | null | undefined, pill: boolean): { measure: string | null; rest: string | null } {
  const parts = (reason || '').split('; ').map((x) => x.trim()).filter(Boolean)
  if (!parts.length) return { measure: null, rest: null }
  const [lead, ...others] = parts
  const rest = others.filter((x) => !/homes still open(, .*)?$/.test(x) && !(pill && /^completion date (not )?moved/.test(x)))
  return { measure: /homes still open/.test(lead) ? null : cap(lead), rest: rest.length ? `${cap(rest.join('; '))}.` : null }
}

export function facetFaq(p: FacetPage): { q: string; a: string }[] {
  const out: { q: string; a: string }[] = []
  const place = p.place.name
  const names = p.rows.slice(0, 5).map((r) => r.name).join(', ')
  if (p.budget && p.budget_label) {
    out.push({ q: `Which new projects in ${place}, Pune have flats ${p.budget_label}?`, a: `${p.answer} Cheapest first: ${names}.` })
    out.push({ q: `Is the price ${p.budget_label} the full cost?`,
      a: 'It is the starting price the builder\'s own site states, two property sites agree on, or a property site\'s full price ' +
         `sheet gives, read in the last ${PRICE_FRESH_DAYS} days. ${PRICE_BASIS_NOTE}` })
  } else if (p.bhk) {
    out.push({ q: `Which new projects in ${place}, Pune have ${p.bhk} BHK flats?`, a: `${p.answer} Cheapest first: ${names}.` })
    out.push({ q: `What is the price of a ${p.bhk} BHK flat in ${place}?`,
      a: `On this list, from the price the builder's own site states or two property sites agree on, read in the last ${PRICE_FRESH_DAYS} days. ` +
         PRICE_BASIS_NOTE })
  } else if (p.intent === 'new-launches') {
    out.push({ q: `Which are the new launch projects in ${place}, Pune?`, a: `${p.answer} The newest: ${names}.` })
    out.push({ q: `Are pre-launch offers in ${place} allowed?`,
      a: 'Under RERA a builder may not advertise, market, book or sell homes in a project before it is registered with MahaRERA. ' +
         'Every project on this list is registered; check the MahaRERA number on its page before you pay anything.' })
  } else if (p.intent === 'top') {
    out.push({ q: `Which are the top projects in ${place}, Pune?`, a: `${p.answer} In order: ${names}.` })
    out.push({ q: 'How is this list ranked?',
      a: 'Only projects with 10 or more homes not booked and 40 or more homes in all are ranked, one row per project however many MahaRERA registrations it has: by homes booked in the last 90 days where two of our readings show it, else by homes booked a month since registration. MahaRERA\'s counts are the builders\' own, filed each quarter. No builder pays to be on it or to move up.' })
    if (p.sold_out_count) {
      out.push({ q: `Why is a fully booked project in ${place} not on this list?`,
        a: `The builder has fewer than 10 homes left to sell, so it is listed apart below: ${p.sold_out_count} such project${p.sold_out_count === 1 ? '' : 's'}. A resale flat or a cancelled booking can still come up there; ask us.` })
    }
  } else if (p.intent === 'ready-to-move') {
    out.push({ q: `Which projects in ${place}, Pune are ready to move?`, a: `${p.answer} The newest: ${names}.` })
    out.push({ q: 'Does a passed completion date mean I can move in?',
      a: 'Not on its own. The completion date is what the builder filed with MahaRERA. The occupancy certificate (OC) from the local authority is what says the building can be lived in: ask for it.' })
  } else {
    out.push({ q: `Which projects in ${place}, Pune${p.possession ? ` have possession in ${p.possession}` : ''}?`, a: `${p.answer} ${names}.` })
  }
  out.push({ q: 'Where do these numbers come from?',
    a: `MahaRERA's public records, read by Avasetu; this list was worked out on ${p.as_of}. Each project's page shows the date we read its record.` })
  return out
}

const CHIP_LABEL: Record<Intent, string> = { 'new-launches': 'New launches', top: 'Top projects', 'ready-to-move': 'Ready to move', all: 'All projects' }

/** The live size page (/projects/area/<place>/2-bhk) for an area, when it has enough projects to be in search. */
export function sizePage(all: FacetLink[], placeSlug: string, bhk: number): FacetLink | null {
  return all.find((f) => f.place_slug === placeSlug && f.bhk === bhk && f.intent === 'all' && !f.possession && !f.builder && f.indexable) ?? null
}

/** The live list for a price band's size among a place's lists ("2 BHK" -> its "2 BHK flats" list); null while that list is not in
 *  search, when its address is a 404. Half sizes have no list of their own: the "2 BHK" list takes in 2.5. */
export function bandList(lists: FacetLink[], bhk: string): FacetLink | null {
  const n = /^(\d) BHK$/.exec(bhk)
  return n ? lists.find((f) => f.bhk === Number(n[1]) && f.intent === 'all' && !f.possession && !f.builder && f.indexable) ?? null : null
}

/** The agents' listing pages (filters.livePages) less the size pages that now answer at /projects/area/<place>/<n>-bhk: an old
 *  /2-bhk/<area> URL redirects there once that page is in search, so one page answers "2 bhk flats in <area>". */
export function withoutMovedSizePages<T extends { path: string }>(pages: T[], all: FacetLink[]): T[] {
  return pages.filter((p) => {
    const m = /^\/(\d)-bhk\/([a-z0-9-]+)$/.exec(p.path)
    return !m || !sizePage(all, m[2], Number(m[1]))
  })
}

/** Chips for a place: its live lists, the 2 BHK and budget pages that have enough projects (from agents' listings), all
 *  projects, and the area guide for the areas we cover. `filterPages` is filters.livePages(catalog). */
export function placeChips(
  place: { key: string; slug: string },
  all: FacetLink[],
  filterPages: { path: string; title: string; area: { slug: string }; count: number }[] = [],
  guide?: string | null,
): { path: string; label: string; count?: number | null }[] {
  const mine = siblings(all, place.key)
  const label = (f: FacetLink) => (f.builder ? `${f.label} by ${f.builder.split('-').map((w) => w.charAt(0).toUpperCase() + w.slice(1)).join(' ')}` : f.intent !== 'all' && !f.possession && !f.bhk ? CHIP_LABEL[f.intent] : f.label)
  return [
    ...mine.map((f) => ({ path: f.path, label: label(f), count: f.count })),
    ...withoutMovedSizePages(filterPages, all).filter((p) => p.area.slug === place.slug).map((p) => ({ path: p.path, label: p.title.replace(/ in .*$/, ''), count: p.count })),
    { path: placePath(place.slug), label: 'All projects' },
    ...(guide ? [{ path: guide, label: 'Area guide' }] : []),
  ]
}
