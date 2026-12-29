/**
 * What search engines read about a register project page (/projects/<slug> with no agent listing): the title, the description
 * and the structured data (docs/plan/project-page-v2.md, "SEO"). The visible page lives in components/site/RegisterProjectPage.
 *
 * Rules kept from docs/plan/seo-system.md and rank-loop.md: the name buyers search for (search_name) leads, MahaRERA's legal name
 * stays in the body and JSON-LD, the page doctor's search_description wins when it has one, and whole parts are dropped to fit,
 * never half a word. Every fact here is one the page shows; an empty one is left out rather than written as null.
 */
import { BRAND_NAME } from '@/lib/brand'
import { breadcrumbJsonLd } from '@/lib/marketing/seo'
import { clipWords, fitDescription, formatPrice, readableName } from './format'
import { areaName, askedPrices, displayName, homesOf, landOf, monthYear, offerPrice, otherNames, pagePrice, placePath, possessionLabel, possessionStatus, pricesBesideOffer, soldOutOf, isShops, unitsSaid, wholeProject } from './register'
import type { Faq, Offer, ProjectPrices, RegisterProject } from './register'
import type { ProfilePicture } from './profile'
import { isPlan, showsPlans } from './floorPlans'
import { homeLine, sizeText } from '@/lib/site/homeLine'
import { projectParent, projectPath } from '@/lib/site/paths'

/** Titles longer than this get cut in Google's results on phones; the first option that fits is used. */
export const PROJECT_TITLE_MAX = 65

/** The price a page quotes: the agent's live sheet (offerPrice) when there is one, else the asked prices we publish. */
export type QuotedPrice = { from: string; bhks: string; inr?: number } | null | undefined

/** "3 & 4 BHK" from the asked price rows; rows that are not a BHK size ("All homes", "Shop") say nothing about sizes. */
export function priceRowBhks(p: Pick<RegisterProject, 'prices'>): string {
  const nums: string[] = []
  for (const r of p.prices?.rows ?? []) {
    const m = /^\s*(\d+(?:\.\d+)?)\s*BHK\s*$/i.exec(r.bhk || '')
    if (m && r.from_inr > 0 && !nums.includes(m[1])) nums.push(m[1])
  }
  nums.sort((a, b) => Number(a) - Number(b))
  if (!nums.length) return ''
  return (nums.length > 1 ? `${nums.slice(0, -1).join(', ')} & ${nums[nums.length - 1]}` : nums[0]) + ' BHK'
}

/** The page's price in words: the offer as given, else the lowest asked price with the BHK sizes that have a row of their own. */
function quoted(p: RegisterProject, price: QuotedPrice): { from: string; bhks: string } | null {
  if (price) return { from: price.inr ? formatPrice(price.inr) : price.from, bhks: price.bhks }
  const asked = askedPrices(p)
  return asked ? { from: asked.from, bhks: priceRowBhks(p) } : null
}

/** "Park Eden Kharadi": the searched name with the area after it, unless the name already says the area. A project the sites sell
 *  under another place than its MahaRERA pincode's names both, theirs with the name as buyers search it and ours after it ("VTP
 *  Altamira Kharadi, Wagholi"); `sold` is that title, tried first. */
function nameAt(p: RegisterProject): { shown: string; at: string; sold: string | null } {
  const shown = displayName(p)
  const area = areaName(p)
  const has = (x: string) => shown.toLowerCase().includes(x.toLowerCase())
  const at = area && !has(area) ? `${shown} ${area}` : shown
  const market = (p.market_place || '').trim()
  const sold = market && area && !has(market) && market.toLowerCase() !== area.toLowerCase() ? `${shown} ${market}, ${area}` : null
  return { shown, at, sold }
}

/** The page's one line on where the project is sold as, when the sites printing its MahaRERA number put it in another place than
 *  ours: "Sold as Kharadi by 6 property sites; we list it under Wagholi (pincode 412207)." Both are true, so the page says which is which
 *  instead of choosing; null when the sites agree with us. */
export function soldAsLine(p: RegisterProject): string | null {
  const area = areaName(p)
  const market = (p.market_place || '').trim()
  if (!market || !area || market.toLowerCase() === area.toLowerCase()) return null
  const by = p.market_sites && p.market_sites > 1 ? ` by ${p.market_sites} property sites` : ''
  return `Sold as ${market}${by}; we list it under ${area}${p.pincode ? ` (pincode ${p.pincode})` : ''}.`
}

/** A name MahaRERA shouts ("MANSHA PHASE-II") as people write it ("Mansha Phase-II"), keeping a builder's initials ("VTP", "SSP":
 *  no vowel) in capitals. A name with small letters is left as written. */
function titleName(s: string): string {
  if (!/[A-Z]/.test(s) || /[a-z]/.test(s)) return s
  return s.replace(/[A-Z0-9][A-Z0-9'&.]*/g, (w) => (/[AEIOU]/.test(w) ? readableName(w) : w))
}

/** "Phase 1 & 2" for a page that stands for registrations MahaRERA names as phases, when the name does not already say a phase:
 *  searches with a phase in them were 10% of project page impressions (Search Console, 90 days to 2026-11-18). Up to three. */
function phasesOf(p: RegisterProject, shown: string): string {
  const towers = p.towers ?? []
  if (towers.length < 2 || /\bphase\b/i.test(shown)) return ''
  const ids: string[] = []
  for (const t of towers) {
    const m = /\bphase[\s-]*(\d+|[IVX]+)\b/i.exec(t.name || '')
    if (!m) return ''
    const id = m[1].toUpperCase()
    if (!ids.includes(id)) ids.push(id)
  }
  if (ids.length < 2 || ids.length > 3) return ''
  ids.sort((a, b) => (Number(a) || 0) - (Number(b) || 0))
  return `Phase ${ids.slice(0, -1).join(', ')} & ${ids[ids.length - 1]}`
}

/** "45% booked" for the whole project, rounded down so it never says 100% before every home is booked; '' when none is
 *  booked yet, or when the page stands for several registrations and not all of them report bookings. */
function bookedShare(p: RegisterProject): string {
  const w = wholeProject(p)
  if (w && w.booked_counted !== w.registrations) return ''
  const h = homesOf(p)
  if (h.booked == null || !h.of || h.booked <= 0 || h.booked > h.of) return ''
  return `${Math.floor((100 * h.booked) / h.of)}% booked`
}

/** Search result title: "<name> <area>, Pune: 3 & 4 BHK from ₹1.99 Cr, possession Feb 2031, 45% booked".
 *
 *  Measured 2026-11-20 (seo-system.md section 11): 78% of our project pages' impressions are searches for the bare name, so the
 *  name buyers type leads; the share booked is the fact no portal title shows; a MahaRERA number is almost never searched, so it
 *  is said only when there is nothing else to say. Parts are kept in this order while the title fits PROJECT_TITLE_MAX: the price,
 *  the place (where the sites sell it, then ours), the possession, the share booked, the BHK sizes, the phases, ", Pune".
 *  `price`: offerPrice of the agent's sheet, so the title quotes the price the page shows. */
export function registerTitle(p: RegisterProject, price?: QuotedPrice): string {
  const shown = titleName(displayName(p))
  const area = areaName(p)
  const has = (x: string) => shown.toLowerCase().includes(x.toLowerCase())
  const market = (p.market_place || '').trim()
  // 2: both places, theirs first ("Kharadi, Wagholi"); 1: ours; 0: none (the name already says it, or no room)
  const places = [
    '',
    area && !has(area) ? area : '',
    market && area && !has(market) && !has(area) && market.toLowerCase() !== area.toLowerCase() ? `${market}, ${area}` : '',
  ]
  const ph = phasesOf(p, shown)
  const pune = !has('pune') && (area || '').toLowerCase() !== 'pune'
  // the project's possession: for one in several registrations the earliest of theirs ("from Aug 2030"), never the main one's alone
  const when = possessionLabel(p)
  const q = quoted(p, price)
  const booked = bookedShare(p)

  const options: string[] = []
  for (const withPrice of q ? [1, 0] : [0])
    for (const place of [2, 1, 0]) {
      if (place && !places[place]) continue
      for (const withWhen of when ? [1, 0] : [0])
        for (const withBooked of booked ? [1, 0] : [0])
          for (const withSizes of withPrice && q?.bhks ? [1, 0] : [0])
            for (const withPhase of ph ? [1, 0] : [0])
              for (const withPune of pune ? [1, 0] : [0]) {
                const name = withPhase ? `${shown} ${ph}${places[place] ? ',' : ''}` : shown
                const head = [name, places[place]].filter(Boolean).join(' ') + (withPune ? ', Pune' : '')
                const facts = [
                  withPrice ? `${withSizes ? `${q!.bhks} ` : ''}from ${q!.from}` : '',
                  withWhen ? `possession ${when}` : '',
                  withBooked ? booked : '',
                ].filter(Boolean)
                // nothing else to say: the MahaRERA number tells a buyer the page is the registered project
                if (!q && !when && !booked) facts.push(`MahaRERA ${p.regno}`)
                options.push(facts.length ? `${head}: ${facts.join(', ')}` : head)
              }
    }
  // the loops run most-wanted first (each part kept before the ones after it), so the first that fits wins
  return options.find((t) => t.length <= PROJECT_TITLE_MAX) ?? shown
}

/** The title hold (backend core/seo_hold.HOLD_UNTIL): the templates below go live on their own the day it ends, so the page
 *  doctor's running test is not disturbed (project-page-leads change 5, 2026-12-05). Brought forward to 14 Dec with the backend's. */
export const TITLE_HOLD_UNTIL = Date.UTC(2026, 11, 14)
/** The templates' limit: Google cut the 65-character titles (Dream Velmore's) on phones. */
export const TEMPLATE_TITLE_MAX = 60
export const TEMPLATE_DESCRIPTION_MAX = 155

// a word's consonants: "Lohgaon" and "Lohegaon" are one place spelt two ways
const skeleton = (s: string) => s.toLowerCase().replace(/[^a-z]/g, '').replace(/[aeiou]/g, '')

/** Whether the name already says the area, in any spelling: a run of its words with the area's consonants. */
function saysArea(name: string, area: string): boolean {
  const words = name.split(/\s+/)
  const n = area.trim().split(/\s+/).length
  const want = skeleton(area)
  return !!want && words.some((_, i) => i + n <= words.length && skeleton(words.slice(i, i + n).join('')) === want)
}

/** The name without the area it ends with ("Maitri Meadows Lohgaon" in Lohegaon is "Maitri Meadows"), so the title can say the
 *  area once, after a comma; a name that is only the area keeps it. */
export function nameWithoutArea(name: string, area: string | null): string {
  if (!area) return name
  const words = name.trim().split(/\s+/)
  const n = area.trim().split(/\s+/).length
  return words.length > n && skeleton(words.slice(-n).join('')) === skeleton(area) ? words.slice(0, -n).join(' ') : name
}

/** 90% or more of the whole project booked, or sold out: the page leads with similar projects (change 1). */
function nearlySold(p: RegisterProject): boolean {
  if (p.alternatives) return true
  const h = homesOf(p)
  return soldOutOf(p) || (h.booked != null && !!h.of && h.booked >= 0.9 * h.of)
}

/** The name in the case people write it: search_name comes in a search's own small letters ("Vj Indilife Wakad"), the marketed name
 *  as the builder writes it ("VJ IndiLife Wakad"). Only the case is taken, never other words. */
function casedName(p: RegisterProject): string {
  const shown = titleName(displayName(p))
  const written = [p.marketed_name, p.name].find((x) => x && x.toLowerCase().startsWith(shown.toLowerCase()) && /[a-z]/.test(x) && !/\w/.test(x[shown.length] ?? ''))
  return written ? written.slice(0, shown.length) : shown
}

/** What a page with no price of its own has to say first: its home types and sizes ("studios 232-485 sq ft"), else how many homes
 *  it has; '' when neither is known. */
function ownHomes(p: RegisterProject): { full: string; types: string } {
  if (p.plotted) return { full: 'plots', types: 'plots' }
  const h = p.homes === false ? null : homeLine(p)
  // "Studio" alone is a kind of home, said in the plural as people search it; "2 & 3 BHK" stays as it is
  const types = (h?.types ?? '').replace(/^Studio(?=$|,)/, 'studios')
  const full = h ? [types, sizeText(h)].filter(Boolean).join(' ') : ''
  const total = homesOf(p).total
  return full ? { full, types: types || full } : total ? { full: `${total.toLocaleString('en-IN')} ${unitsSaid(p)}`, types: '' } : { full: '', types: '' }
}

/** The search title from a template by the page's case, at most TEMPLATE_TITLE_MAX, the least important part dropped first.
 *  With a price of its own: nearly sold "<Project>, <Area>: availability, price & similar projects"; possession date passed
 *  "<Project>, <Area>: possession status & price"; else "<Project>, <Area>: 2 BHK from ₹43 L · Price list & plans",
 *  the plans only when the page shows one (floorPlans.showsPlans; every page said it, most with none, until 2026-12-25).
 *  With none, "price" is never said (2026-12-24: "availability, price & similar projects" on VJ Indilife, a page with no price,
 *  took 3 clicks from 1,958 views): the title answers with what the page has, its homes and its date, "VJ IndiLife, Wakad: studios
 *  232-485 sq ft, ready Jun 2027". The area is said once whatever the name holds. */
export function templateTitle(p: RegisterProject, price?: QuotedPrice): string {
  const area = areaName(p)
  const name = nameWithoutArea(casedName(p), area)
  const head = area && !saysArea(name, area) ? `${name}, ${area}` : name
  const q = quoted(p, price)
  // the exact price the hero, the FAQ and the structured data say: a rounded "from" price read higher than the page's own
  // (₹1.25 Cr was ₹1.3 Cr in the title, 2026-12-17), so the title quotes the page's string
  const from = q ? `from ${q.from}` : ''
  const plans = showsPlans(p)
  const tails = !q ? unpricedTails(p)
    : nearlySold(p) ? ['availability, price & similar projects', 'availability & similar projects', 'availability & price', 'availability']
    : possessionStatus(p) ? ['possession status & price', 'possession status']
    : [...(q.bhks ? [...(plans ? [`${q.bhks} ${from} · Price list & plans`] : []), `${q.bhks} ${from} · Price list`, `${q.bhks} ${from}`] : []),
      ...(plans ? [`${from} · Price list & plans`] : []), `${from} · Price list`, from]
  for (const t of tails) if (`${head}: ${t}`.length <= TEMPLATE_TITLE_MAX) return `${head}: ${t}`
  return head.length <= TEMPLATE_TITLE_MAX ? head : name
}

function unpricedTails(p: RegisterProject): string[] {
  const { full, types } = ownHomes(p)
  const late = possessionStatus(p)
  const when = possessionLabel(p)
  // a date already behind us is never "ready": it is what was filed, and the page says what to ask
  const dates = late ? [`possession was due ${monthYear(late.due)}`, 'possession status'] : when ? [`ready ${when}`] : []
  const out = [full, types].filter((x, i, a) => x && a.indexOf(x) === i)
  const status = late ? [`possession status, due ${monthYear(late.due)}`, 'possession status'] : []
  return [
    // a late project with no home types known: its date is the question, a bare home count is not an answer to it
    ...(types ? [] : status),
    ...out.flatMap((x) => dates.map((d) => `${x}, ${d}`)),
    ...out,
    ...(late ? status : when ? [`possession ${when}, MahaRERA record`, `possession ${when}`] : []),
    ...(showsPlans(p) ? ['MahaRERA record & floor plans'] : []), 'MahaRERA record',
  ]
}

/** The search description from the template: "<BHK> in <Area>, Pune from ₹X. Possession <date>. MahaRERA <no.>, checked by
 *  Avasetu. Get the price sheet and floor plans on WhatsApp.", the plans only when the page shows one, parts dropped from the end to fit. A stored description (the page
 *  doctor's, else the page's summary) comes first only when it says what homes there are: the backend sends no other
 *  (areastats.pages.search_description). */
export function templateDescription(p: RegisterProject, price?: QuotedPrice): string {
  const doctor = (p.search_description || '').trim()
  if (doctor) return clipWords(doctor, TEMPLATE_DESCRIPTION_MAX)
  const q = quoted(p, price)
  const area = areaName(p)
  const late = possessionStatus(p)
  const when = possessionLabel(p)
  // with no price the homes themselves lead: "Studios 232-485 sq ft in Wakad, Pune."
  const own = q ? '' : ownHomes(p).full
  // never "Homes" for shops and offices, nor where MahaRERA's filing does not say
  const kind = isShops(p) ? 'Shops and offices' : p.use === 'unknown' ? 'MahaRERA project' : 'Homes'
  const what = `${q?.bhks || (own && own[0].toUpperCase() + own.slice(1)) || kind} in ${area ? `${area}, ` : ''}Pune${q ? ` from ${q.from}` : ''}.`
  const possession = late ? `Possession was due ${monthYear(late.due)}.` : when ? `Possession ${when}.` : ''
  const ask = nearlySold(p) ? `Ask on WhatsApp for similar projects with ${isShops(p) ? 'units' : 'homes'} left.` : `Get the price sheet${showsPlans(p) ? ' and floor plans' : ''} on WhatsApp.`
  // "<project> pin code" is searched ("gera planet of joy pin code" on page one, unclicked, 2026-12-14): said first, dropped first
  const pin = p.pincode ? `Pincode ${p.pincode}.` : ''
  const tries = [
    ...(pin ? [[what, possession, pin, `MahaRERA ${p.regno}, checked by ${BRAND_NAME}.`, ask], [what, possession, pin, `MahaRERA ${p.regno}.`, ask]] : []),
    [what, possession, `MahaRERA ${p.regno}, checked by ${BRAND_NAME}.`, ask],
    [what, possession, `MahaRERA ${p.regno}.`, ask],
    [what, possession, `MahaRERA ${p.regno}, checked by ${BRAND_NAME}.`],
    [what, possession, `MahaRERA ${p.regno}.`],
  ]
  for (const t of tries) {
    const d = t.filter(Boolean).join(' ')
    if (d.length <= TEMPLATE_DESCRIPTION_MAX) return d
  }
  return clipWords(tries[3].filter(Boolean).join(' '), TEMPLATE_DESCRIPTION_MAX)
}

/** The page's title and description: today's builders (registerTitle, registerDescription) while the title hold lasts, the
 *  templates from its end. `now` is for tests. */
export function searchTitle(p: RegisterProject, price?: QuotedPrice, now: number = Date.now()): string {
  return now >= TITLE_HOLD_UNTIL ? templateTitle(p, price) : registerTitle(p, price)
}

export function searchDescription(p: RegisterProject, price?: QuotedPrice, now: number = Date.now()): string {
  return now >= TITLE_HOLD_UNTIL ? templateDescription(p, price) : registerDescription(p, price)
}

/** "1,310–1,720 sq ft" from the rows' sizes (each row's size is the one its lowest price is for); "" without any. */
function sqftRange(p: RegisterProject): string {
  const s = (p.prices?.rows ?? []).map((r) => r.sqft ?? 0).filter((x) => x > 0)
  if (!s.length) return ''
  const lo = Math.min(...s)
  const hi = Math.max(...s)
  const n = (x: number) => x.toLocaleString('en-IN')
  return lo === hi ? `${n(lo)} sq ft` : `${n(lo)}–${n(hi)} sq ft`
}

/** Search result description. The page doctor's search_description when it has one, unless the page quotes a price that text
 *  leaves out (an agent's sheet, or asked prices it does not mention): then the facts, "<name>, <area>, Pune: 3 & 4 BHK,
 *  1,310–1,720 sq ft, from ₹1.99 Cr. Possession Feb 2031, 27 of 249 homes booked. MahaRERA P521..., checked by Avasetu."
 *  Over 160 characters the legal name goes first, then the builder, the sizes in sq ft, "checked by", the bookings; the price,
 *  possession and MahaRERA number always stay. */
export function registerDescription(p: RegisterProject, price?: QuotedPrice): string {
  const q = quoted(p, price)
  const doctor = (p.search_description || '').trim()
  if (doctor && !price && (!q || doctor.includes('₹'))) return clipWords(doctor)
  const { shown } = nameAt(p)
  // MahaRERA's capitals in normal case ("by KRISNA NIRMAAN SKYSCRAPER LLP" in about 1 in 7 results, 2026-12-01), and no legal
  // name the shown one already holds ("Apex Business Bay Chinchwad (APEX BUSINESS BAY)")
  const legal = shown.toLowerCase().includes(p.name.toLowerCase()) ? '' : ` (${readableName(p.name)})`
  const area = areaName(p)
  const by = readableName(p.builder?.name || p.promoter) || null
  // the agent's sheet has its own sizes: the portals' square feet are not quoted beside its price
  const sqft = price ? '' : sqftRange(p)
  // the project's possession: for one in several registrations the earliest of theirs ("from Aug 2030"), never the main one's alone
  const when = possessionLabel(p)
  return fitDescription((has) => {
    const market = p.market_place && area && p.market_place.toLowerCase() !== area.toLowerCase() ? ` (sold as ${p.market_place})` : ''
    const head = `${shown}${has(1) ? legal : ''}${by && has(2) ? ` by ${by}` : ''}${area ? `, ${area}${market}` : ''}, Pune`
    const sizes = [q?.bhks, has(3) ? sqft : ''].filter(Boolean)
    // "3 & 4 BHK from ₹1.99 Cr", or with the sizes "3 & 4 BHK, 1,310–1,720 sq ft, from ₹1.99 Cr"
    const offer = q ? `${sizes.join(', ')}${sizes.length > 1 || (sizes.length && !q.bhks) ? ',' : ''} from ${q.from}`.trim() : ''
    // the whole project's homes (homesOf), never one registration's
    const h = homesOf(p)
    const homes = h.booked != null ? `${h.booked} of ${h.of} ${unitsSaid(p)} booked` : h.total ? `${h.total} ${unitsSaid(p)}` : ''
    const record = [when ? `Possession ${when}` : '', has(5) ? homes : ''].filter(Boolean).join(', ')
    const check = `MahaRERA ${p.regno}${has(4) ? `, checked by ${BRAND_NAME}` : ''}`
    return [`${head}${offer ? `: ${offer}` : ''}.`, record ? `${record}.` : '', `${check}.`].filter(Boolean).join(' ')
  })
}

export interface RegisterJsonLdInput {
  p: RegisterProject
  siteUrl: string
  /** the questions the page shows (projectFaq): FAQPage carries the same words */
  faq?: Faq[]
  /** the builder's pictures the page shows, best first (site-relative or absolute) */
  photos?: { url: string; photo_kind?: ProfilePicture['photo_kind'] }[]
  /** the agent's offer from the property's fact sheet: when it has a sale price the page quotes it instead of the asked prices */
  offer?: Offer | null
  /** the page's last change (projectUpdated) */
  updated?: string | null
}

type Ld = Record<string, unknown>

/** Drops undefined, null, "" and empty lists so the data never states an empty fact. */
function clean<T extends Ld>(o: T): T {
  return Object.fromEntries(Object.entries(o).filter(([, v]) => v != null && v !== '' && !(Array.isArray(v) && !v.length))) as T
}

const floorSize = (sqft: number | null | undefined): Ld | undefined =>
  sqft && sqft > 0 ? { '@type': 'QuantitativeValue', value: sqft, unitCode: 'FTK' } : undefined

/** One Offer per home size the page prices: the agent's sheet when it has one, else the asked price rows. A row priced as a range
 *  is an AggregateOffer. The home is the itemOffered, so its floor size has a place to sit. */
function offers(p: RegisterProject, name: string, offer: Offer | null | undefined): Ld[] {
  const at = (label: string) => (/^\d+(\.\d+)?$/.test(label) ? `${label} BHK` : label) + ` at ${name}`
  const home = (label: string, sqft?: number | null): Ld => clean({ '@type': 'Apartment', name: at(label), floorSize: floorSize(sqft) })
  const asked = (prices: ProjectPrices | null | undefined): Ld[] => (prices?.rows ?? []).filter((r) => r.from_inr > 0).map((r) => {
    const label = /^all\b/i.test(r.bhk) ? 'Homes' : r.bhk
    const range = r.to_inr && r.to_inr > r.from_inr
    return clean({
      '@type': range ? 'AggregateOffer' : 'Offer', name: at(label),
      ...(range ? { lowPrice: r.from_inr, highPrice: r.to_inr } : { price: r.from_inr }),
      priceCurrency: 'INR',
      validFrom: prices?.read_at || undefined,
      itemOffered: home(label, r.sqft),
    })
  })
  if (offerPrice(offer)) {
    // the sizes the agent does not sell are priced on the page beside the sheet, so they are here too
    const beside = asked(pricesBesideOffer(p.prices, offer))
    const o = offer as Offer
    const sheet = o.homes && o.homes.length > 1 ? o.homes.filter((h) => h.price_inr && h.price_inr > 0) : null
    if (sheet?.length) {
      return [...sheet.map((h) => ({ '@type': 'Offer', name: at(h.label), price: h.price_inr, priceCurrency: 'INR', itemOffered: home(h.label, h.carpet_sqft) })), ...beside]
    }
    const label = o.bhk ? `${o.bhk} BHK` : /plot/i.test(o.property_type || '') ? 'Plot' : 'Homes'
    return [{ '@type': 'Offer', name: at(label), price: o.price_inr, priceCurrency: 'INR', itemOffered: home(label, o.carpet_sqft) }, ...beside]
  }
  return asked(p.prices)
}

/** The structured data for a register project page, in render order: ApartmentComplex (with its offers and builder),
 *  BreadcrumbList (the trail the page shows), FAQPage when there are questions, WebPage when the page has a dated change. */
/** The land sheet's filed figures as schema.org PropertyValues: raw figures with their units, never a comparison or a mark (no
 *  Rating or Review markup: Google treats a site's marks on what it sells as self-serving reviews). Only when they are the whole
 *  project's (or the page is one registration), since the complex is the whole project. */
export function landProperties(p: RegisterProject): Ld[] {
  const l = landOf(p)
  if (!l || (l.scope !== 'project' && wholeProject(p))) return []
  const pv = (name: string, value: number | string | null | undefined, unit?: Ld): Ld | null =>
    value == null || value === '' ? null : { '@type': 'PropertyValue', name, value, ...unit }
  const m2 = { unitCode: 'MTK' }
  return [
    pv('Land area (MahaRERA)', l.land_sqm, m2),
    pv('Recreational open space (MahaRERA)', l.open_space_sqm, m2),
    pv('Recreational open space a home', l.open_space_per_home_sqm, m2),
    pv('Homes an acre', l.homes_per_acre, { unitText: 'homes per acre' }),
    pv('Sanctioned built-up area (MahaRERA)', l.built_up_sqm, m2),
    pv('Planning authority', l.authority),
  ].filter((x): x is Ld => !!x)
}

export function registerProjectJsonLd({ p, siteUrl, faq = [], photos = [], offer = null, updated = null }: RegisterJsonLdInput): Ld[] {
  const url = `${siteUrl}${projectPath(p)}`
  const shown = displayName(p)
  const area = areaName(p)
  const builder = p.builder?.name || p.promoter
  const price = pagePrice(p, offer)
  // offices and shops are no apartment complex (`homes` false on the page data); Place is schema.org's plain word for a building
  const kind = p.homes === false ? 'Place' : 'ApartmentComplex'
  const complex = clean({
    '@context': 'https://schema.org', '@type': kind, name: shown, url,
    alternateName: otherNames(p),
    description: registerDescription(p, price),
    address: clean({ '@type': 'PostalAddress', addressLocality: area ? `${area}, Pune` : 'Pune', addressRegion: 'Maharashtra', postalCode: p.pincode || undefined, addressCountry: 'IN' }),
    geo: p.map ? { '@type': 'GeoCoordinates', latitude: p.map.lat, longitude: p.map.lon } : undefined,
    numberOfAccommodationUnits: p.homes === false ? undefined : homesOf(p).total || undefined,
    identifier: { '@type': 'PropertyValue', propertyID: 'MahaRERA registration', value: p.regno },
    builder: builder ? { '@type': 'Organization', name: builder } : undefined,
    // the builder's pictures we keep (profile): never illustrations, plans or unchecked ones
    image: photos.filter((x) => !!x.url && !isPlan(x)).slice(0, 6).map((x) => (x.url.startsWith('/') ? siteUrl + x.url : x.url)),
    offers: offers(p, shown, offer),
    sameAs: p.maharera_url || undefined,
    // one tower of a marketed project registered tower by tower: the whole project is the place this one is in
    containedInPlace: p.group ? { '@type': kind, name: p.group.name, url: siteUrl + p.group.path } : undefined,
    additionalProperty: p.homes === false ? undefined : landProperties(p),
  })
  // the same levels as the visible breadcrumb and the address: the place page the project sits under (/pune/<place>)
  const placeCrumb = projectPlaceCrumb(p)
  const crumbs = [{ name: 'Home', path: '/' }, { name: 'Projects', path: '/projects' }, ...(placeCrumb ? [placeCrumb] : []),
    { name: shown, path: projectPath(p) }]
  return [
    complex,
    breadcrumbJsonLd(siteUrl, crumbs),
    ...(faq.length ? [{ '@context': 'https://schema.org', '@type': 'FAQPage',
      mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) }] : []),
    ...(updated ? [{ '@context': 'https://schema.org', '@type': 'WebPage', url, name: shown, dateModified: updated }] : []),
  ]
}

/** The breadcrumb level above a project: the place page its address sits under, named as that place (its Pune place, else the
 *  area it was filed in); null for a project with no place. The visible trail and BreadcrumbList both use it, so they and the
 *  address say one hierarchy (owner 2026-12-04: "area/project"). */
export function projectPlaceCrumb(p: RegisterProject): { name: string; path: string } | null {
  const path = projectParent(p)
  const name = (p.pune_place?.key ? p.pune_place.name : null) ?? p.area?.name ?? null
  return path && name ? { name, path } : null
}
