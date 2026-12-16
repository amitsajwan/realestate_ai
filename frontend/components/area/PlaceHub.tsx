import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import MarketingShell from '@/components/marketing/MarketingShell'
import AreaMap, { showsMap } from '@/components/site/AreaMap'
import CheckBadge from '@/components/site/CheckBadge'
import FacetChips from '@/components/site/FacetChips'
import PlacePriceTable from '@/components/site/PlacePriceTable'
import PlaceRate, { perSqft, rateSentence } from '@/components/site/PlaceRate'
import { CommuteTable } from '@/components/site/research/ResearchBlocks'
import AreaLatest from '@/components/localities/AreaLatest'
import { PairLinks } from '@/components/localities/AreaCompare'
import { getAreaNews, getAreaPosts } from '@/components/localities/areaFeed'
import { getCommunities } from '@/components/localities/communities'
import { AreaTrackers } from '@/components/news/Trackers'
import { getMarketingConfig } from '@/lib/marketing/config'
import { getInsight } from '@/lib/marketing/insights'
import { getLocality, type Locality } from '@/lib/marketing/localities'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { fetchTrackers } from '@/lib/news/trackers'
import { KEEP_S } from '@/lib/site/api'
import { AREA_GUIDES } from '@/lib/site/areaGuide'
import { fetchTopic, say, type Topic } from '@/lib/site/topics'
import { TopicLinks, TopicSection, TopicStatus, TopicStory, UI, day } from '@/components/guides/TopicBody'
import PostsGrid from '@/components/site/PostsGrid'
import { areaPhotoOgImage, getAreaPhotos } from '@/components/localities/areaPhotoData'
import { areaOgImage, readAreaPictures } from '@/components/localities/areaPictures'
import { getAreaPairs, pairsWith } from '@/lib/site/compare'
import { getFacetQuiet, getFacets, getPlacePrices, statedRate, type FacetLink, type PlacePrices } from '@/lib/site/facets'
import { fitDescription, fitTitle, formatPrice, readableName, shortCompanyName } from '@/lib/site/format'
import { getAreaMap, getBuilders, getListed, type BuilderCard } from '@/lib/site/hubs'
import { chatWhatsAppUrl, pageWhatsApp } from '@/lib/site/links'
import { placeFaq, placeStats, placeUpdated } from '@/lib/site/placeFacts'
import { FOLDED_SECTIONS } from '@/lib/site/placeHub'
import { projectPath, projectPathFor } from '@/lib/site/paths'
import { getPlaceResearch } from '@/lib/site/research'
import { cardPossession, displayName, longDay, placePath, sizePriceLine } from '@/lib/site/register'
import type { RegisterListItem, RegisterPlace } from '@/lib/site/register'
import { MOVED_MIN_MONTHS } from '@shared/site/definitions'

/**
 * A place hub (lib/site/placeHub.ts; owner's "Upper Kharadi hub merge plan", 2026-12-16): the one page for the bare search
 * ("upper kharadi"). It answers "what is <place> and what can I buy there" on one page, live listings first: every project on
 * sale in one table (a card per project on a phone), the place's facts in plain text, then the sections the folded pages had
 * (New launches, Connectivity) and the place's area summary. Every figure is from our own records with the day we read it; a
 * section with nothing to show is left out rather than filled.
 *
 * Stage 2 (owner 2026-12-16): the place's written guide (/guides/<place>, calendar/topics) is folded in. Its summary opens the
 * page, its status line, key dates and sections (headings and wording kept) are the "Living in" section, its questions lead the
 * FAQs, its video updates join the news and its sources and official links close the page; /guides/<place> redirects here.
 */

const h2 = 'text-2xl font-bold text-slate-900'
const link = 'font-semibold text-[#0f2340] underline underline-offset-2'
const chip = 'inline-flex min-h-[44px] items-center rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-[#0f2340] no-underline hover:border-[#0f2340]'

/** Projects on sale: being built or finished within a year (`active`), with homes still open. */
export function onSale(projects: RegisterListItem[]): RegisterListItem[] {
  return projects.filter((r) => r.active !== false && !r.sold_out).sort((a, b) => displayName(a).localeCompare(displayName(b)))
}

/** The hub's title: the place first ("Upper Kharadi, Pune"), the live count of projects on sale, then what the page has. */
export function hubTitle(name: string, selling: number, guide = false): string {
  // with a folded guide the title keeps its words ("prices, metro ... area guide"), so the searches it answered still match
  if (guide) {
    return fitTitle([
      `${name}, Pune: ${selling} Projects, Prices, Metro & Area Guide`,
      `${name}, Pune: ${selling} Projects, Prices & Area Guide`,
      `${name}, Pune: Projects, Prices & Area Guide`,
      `${name}, Pune`,
    ])
  }
  return fitTitle([
    `${name}, Pune: ${selling} Projects, Flat Prices & MahaRERA Dates`,
    `${name}, Pune: ${selling} Projects, Prices & MahaRERA Dates`,
    `${name}, Pune: ${selling} Projects & Prices`,
    `${name}, Pune`,
  ])
}

/** The hub's snippet: the count and the starting prices people search for, then what each row shows. */
export function hubDescription(name: string, selling: number, prices: PlacePrices | null, guide = false): string {
  const sizes = (prices?.sizes ?? []).slice(0, 2).map((s) => `${s.bhk} BHK from ${formatPrice(s.low)}`)
  return fitDescription((has) => {
    const from = sizes.slice(0, has(2) ? 2 : has(3) ? 1 : 0).join(', ')
    return `${selling} residential projects on sale in ${name}, Pune${from ? `; ${from}` : ''}: possession date, MahaRERA number and homes booked for each${has(1) ? (guide ? ', plus metro, drive times and what to check before you buy' : ', plus drive times and new launches') : ''}.`
  })
}

/** The fact strip: projects on sale, the starting price range, how many are past their filed completion date, and the price
 *  of the most searched size. Plain text, each label beside its number; a figure we lack is left out. */
export function hubFacts(building: RegisterListItem[], soldOut: RegisterListItem[], prices: PlacePrices | null): { value: string; label: string }[] {
  const out: { value: string; label: string }[] = []
  if (building.length) out.push({ value: building.length.toLocaleString('en-IN'), label: building.length === 1 ? 'Project on sale' : 'Projects on sale' })
  const from = building.map((r) => r.price_from).filter((x): x is number => !!x && x > 0).sort((a, b) => a - b)
  if (from.length >= 2) out.push({ value: `${formatPrice(from[0])} to ${formatPrice(from[from.length - 1])}`, label: 'Starting prices' })
  // the place's carpet-area rate, where enough projects give one, in the place of "2 BHK from" (the starting prices say that)
  const rate = statedRate(prices)
  if (rate) out.push({ value: perSqft(rate.per_sqft), label: 'Per sq ft, carpet, all in' })
  else for (const s of placeStats(building, soldOut, prices)) {
    if (/BHK from/.test(s.label)) out.push(s)
  }
  const passed = building.filter((r) => r.stage === 'passed').length
  out.push({ value: passed.toLocaleString('en-IN'), label: 'Past their filed completion date' })
  return out
}

/** Each builder's possession record in this place, from the place's own projects: how many have dates we have read and how
 *  many of those moved their filed date by MOVED_MIN_MONTHS months or more. Builders with the most projects first. */
export function builderRecords(rows: RegisterListItem[], cards: BuilderCard[]): { name: string; href: string | null; projects: number; read: number; moved: number }[] {
  const key = (s: string) => readableName(s).toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
  const page = new Map(cards.filter((c) => c.indexable).map((c) => [key(c.name), `/builders/${c.slug}`]))
  const by = new Map<string, { name: string; projects: number; read: number; moved: number }>()
  for (const r of rows) {
    if (!r.promoter) continue
    const k = key(r.promoter)
    const b = by.get(k) ?? { name: shortCompanyName(readableName(r.promoter)), projects: 0, read: 0, moved: 0 }
    b.projects += 1
    if (r.months_later != null) {
      b.read += 1
      if (r.months_later >= MOVED_MIN_MONTHS) b.moved += 1
    }
    by.set(k, b)
  }
  return [...by.entries()].map(([k, b]) => ({ ...b, href: page.get(k) ?? null }))
    .sort((a, b) => b.projects - a.projects || a.name.localeCompare(b.name))
}

const BUDGET_WORDS: Record<string, string> = {
  'under-50-lakh': 'under 50 lakh', '50-lakh-to-1-crore': 'from 50 lakh to 1 crore', '1-to-2-crore': 'from 1 to 2 crore', 'above-2-crore': 'above 2 crore',
}

/** A chip's short words: "2 BHK", "₹1 to 2 Cr". */
export function chipLabel(f: Pick<FacetLink, 'bhk' | 'budget' | 'label'>): string {
  if (f.bhk) return `${f.bhk} BHK`
  if (f.budget && BUDGET_WORDS[f.budget]) return BUDGET_WORDS[f.budget].replace(/^from /, '').replace(/^./, (c) => c.toUpperCase())
  return f.label
}

/** A child page's link words, the search it answers: "2 BHK flats in Upper Kharadi", "Flats from 1 to 2 crore in Upper Kharadi". */
export function childLabel(f: Pick<FacetLink, 'bhk' | 'budget' | 'label'>, name: string): string {
  if (f.bhk) return `${f.bhk} BHK flats in ${name}`
  if (f.budget && BUDGET_WORDS[f.budget]) return `Flats ${BUDGET_WORDS[f.budget]} in ${name}`
  return `${f.label} in ${name}`
}

/** The hub's questions: the folded guide's own first (in its language), then the ones our lists answer, each asked once. */
export function hubFaq(topic: Topic | null, ours: { q: string; a: string }[]): { q: string; a: string }[] {
  const lang = topic?.lang ?? 'en'
  const all = [...(topic?.faq ?? []).map((f) => ({ q: say(f.q, lang), a: say(f.a, lang) })), ...ours]
  const seen = new Set<string>()
  return all.filter((f) => {
    const k = f.q.toLowerCase().replace(/[^a-z0-9ऀ-ॿ]+/g, ' ').trim()
    if (seen.has(k)) return false
    seen.add(k)
    return true
  })
}

/** "PR1260...", or "PR1260... and 2 more" for a page that stands for several registrations. */
function regnoText(r: RegisterListItem): string {
  return r.registrations && r.registrations > 1 ? `${r.regno} and ${r.registrations - 1} more` : r.regno
}

function bookedText(r: RegisterListItem): string {
  if (!r.units_total) return 'Not filed'
  if (r.units_booked == null) return `${r.units_total} homes, bookings not reported`
  return `${r.units_booked} of ${r.units_total}`
}

/** The project list: a table on a laptop, one card per project on a phone (the same rows, laid out by CSS, said once). */
function ProjectTable({ rows, wa }: { rows: RegisterListItem[]; wa: string | null }) {
  const cell = 'block px-0 py-0.5 sm:table-cell sm:px-3 sm:py-2'
  const tag = 'mr-1 text-xs font-semibold uppercase tracking-wide text-slate-500 sm:hidden'
  return (
    <div className="mt-4 sm:overflow-x-auto sm:rounded-xl sm:border sm:border-slate-200 sm:bg-white">
      <table className="w-full text-left text-sm" data-testid="hub-projects">
        <caption className="sr-only">Every project on sale, with its starting price, filed possession date, MahaRERA number and homes booked</caption>
        <thead className="hidden bg-slate-50 text-xs text-slate-600 sm:table-header-group">
          <tr>
            <th scope="col" className="px-3 py-2 font-semibold">Project</th>
            <th scope="col" className="px-3 py-2 font-semibold">Homes and starting price</th>
            <th scope="col" className="px-3 py-2 font-semibold">Possession (filed)</th>
            <th scope="col" className="px-3 py-2 font-semibold">MahaRERA</th>
            <th scope="col" className="px-3 py-2 font-semibold">Homes booked</th>
            {wa && <th scope="col" className="px-3 py-2 font-semibold"><span className="sr-only">Ask</span></th>}
          </tr>
        </thead>
        <tbody className="block space-y-3 sm:table-row-group sm:space-y-0">
          {rows.map((r) => {
            const ask = pageWhatsApp(wa, displayName(r), r.slug)
            const sizes = sizePriceLine(r.homes)
            return (
              <tr key={r.slug} className="block rounded-xl border border-slate-200 bg-white p-4 align-top sm:table-row sm:rounded-none sm:border-0 sm:border-t sm:p-0">
                <th scope="row" className={`${cell} font-semibold text-slate-900`}>
                  <Link href={projectPath(r)} className="text-[#0f2340] underline underline-offset-2">{displayName(r)}</Link>
                  {' '}<CheckBadge checked={r.checked} total={r.checks_total} compact />
                  {r.promoter && <span className="block text-xs font-normal text-slate-600">by {readableName(r.promoter)}</span>}
                </th>
                <td className={`${cell} text-slate-800`}><span className={tag}>Price</span>{sizes || (r.price_from ? `from ${formatPrice(r.price_from)}` : 'Not published')}</td>
                <td className={`${cell} text-slate-800`}><span className={tag}>Possession</span>{cardPossession(r) || 'Not read yet'}</td>
                <td className={`${cell} text-slate-800`}><span className={tag}>MahaRERA</span>{regnoText(r)}</td>
                <td className={`${cell} text-slate-800`}><span className={tag}>Booked</span>{bookedText(r)}</td>
                {wa && <td className={`${cell} pt-2 sm:pt-2`}>
                  {ask && <a href={ask} target="_blank" rel="noopener" className="inline-flex min-h-[44px] items-center rounded-full bg-[#25D366] px-4 text-sm font-bold text-white no-underline">WhatsApp</a>}
                </td>}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function ProjectLinks({ rows }: { rows: RegisterListItem[] }) {
  return (
    <ul className="mt-3 list-none columns-1 p-0 sm:columns-2">
      {rows.map((r) => (
        <li key={r.slug} className="break-inside-avoid py-1.5">
          <Link href={projectPath(r)} className={link}>{displayName(r)}</Link>
          <span className="block text-sm text-slate-600">possession {cardPossession(r) || 'not read yet'}{r.price_from ? ` · from ${formatPrice(r.price_from)}` : ''}</span>
        </li>
      ))}
    </ul>
  )
}

export async function hubMetadata(place: RegisterPlace, projects: RegisterListItem[]): Promise<Metadata> {
  const selling = onSale(projects).length
  const guide = AREA_GUIDES.has(place.slug)
  // the folded guide's picture from above (or its first photo) stays the link preview
  const l = getLocality(place.slug)
  const image = l ? areaOgImage(l.name, await readAreaPictures(l.slug)) ?? areaPhotoOgImage(await getAreaPhotos(l.slug)) : undefined
  const meta = pageMetadata(getMarketingConfig(), {
    title: hubTitle(place.name, selling, guide),
    description: hubDescription(place.name, selling, await getPlacePrices(place.slug), guide),
    path: placePath(place.slug),
    image,
  })
  return place.indexable > 0 ? meta : { ...meta, robots: { index: false, follow: true } }
}

/** The folded guide's sections the hub says better in its own: the guide's project table (figures of the day it was checked) is
 * the live table at the top, so it goes; its prices go to Property rates, where a buyer looks for them. */
export const GUIDE_REPLACED = new Set(['projects'])
export const GUIDE_RATES = 'prices'

/** The guide's summary's first sentence: the one line under the name, so a phone's first screen reaches the list. */
export function firstSentence(text: string): string {
  const m = /^.*?[.!?](?=\s+[A-Z]|$)/.exec(text.trim())
  return m ? m[0] : text.trim()
}

/** The guide's price section for Property rates: its area-wide figures, without its tables of named projects (each row a link to
 * a project), which the live table already prices. */
export function guideRates(topic: Topic | null): Topic['sections'][number] | null {
  const sec = topic?.sections.find((x) => x.id === GUIDE_RATES)
  if (!sec) return null
  const tables = (sec.tables ?? []).filter((tb) => !(tb.rows.length > 0 && tb.rows.every((r) => r.href)))
  return { ...sec, heading: { ...sec.heading, en: 'What portals say per sq ft' }, tables }
}

export default async function PlaceHub({ place, projects }: { place: RegisterPlace; projects: RegisterListItem[] }) {
  const cfg = getMarketingConfig()
  const l: Locality | null = getLocality(place.slug) ?? null
  const ref = { key: place.key, slug: place.slug }
  const [topicRead, prices, facets, research, launches, map, listed, trackers, posts, news, pairs, hoods, builders] = await Promise.all([
    // the folded guide (an outage is an error page, as on the guide: never a kept hub without its text)
    AREA_GUIDES.has(place.slug) ? fetchTopic(place.slug) : Promise.resolve(null),
    getPlacePrices(place.slug), getFacets(), getPlaceResearch(place.slug, true).catch(() => null),
    // the folded New launches list: the backend still makes it, the hub shows it as a section
    getFacetQuiet(place.slug, ['new-launches']), getAreaMap(place.key), getListed(), fetchTrackers(place.key, KEEP_S).catch(() => []),
    getAreaPosts(ref, 4).catch(() => []), getAreaNews(ref, 5).catch(() => []), getAreaPairs().catch(() => []),
    getCommunities(place.key).catch(() => []), getBuilders().catch(() => [] as BuilderCard[]),
  ])
  const building = onSale(projects)
  const soldOut = projects.filter((r) => r.active !== false && r.sold_out).sort((a, b) => displayName(a).localeCompare(displayName(b)))
  const bySlug = new Map(projects.map((r) => [r.slug, r]))
  const asOf = new Date().toISOString().slice(0, 10)
  const facts = hubFacts(building, soldOut, prices)
  const updated = placeUpdated(projects)
  const topic: Topic | null = topicRead?.ok ? topicRead.topic : null
  const lang = topic?.lang ?? 'en'
  // the guide's questions first, then the ones our lists answer, each asked once
  const stated = statedRate(prices)
  const rateQ = stated ? [{ q: `What is the price per sq ft in ${place.name}?`, a: rateSentence(place.name, stated) }] : []
  const faq = hubFaq(topic, [...rateQ, ...placeFaq(place, building, soldOut, asOf, prices)])
  const changed = [updated, topic?.checked_on].filter((d): d is string => !!d).sort().pop() ?? null
  const wa = chatWhatsAppUrl()
  const showPrices = !!prices && (prices.sizes.length > 0 || (prices.usual ?? []).length > 0)
  const rates = guideRates(topic)
  const commute = research?.ok ? research.data?.blocks?.commute : undefined
  const ready = building.filter((r) => r.stage === 'passed')
  const underway = building.filter((r) => r.stage !== 'passed')
  const records = builderRecords([...building, ...soldOut], builders).filter((b) => b.read > 0).slice(0, 8)
  const insight = getInsight('kharadi-upper-kharadi-wagholi')
  const nearby = trackers.some((t) => t.areas.some((a) => a.slug === place.slug)) ? trackers : []
  const plainList = (f: FacetLink) => f.place === place.key && f.indexable && !f.possession && !f.builder
  const sizes = facets.filter((f) => plainList(f) && f.intent === 'all' && (f.bhk || f.budget)).sort((a, b) => (a.bhk ?? 9) - (b.bhk ?? 9) || a.count - b.count)
  const top = facets.find((f) => plainList(f) && f.intent === 'top' && !f.bhk)
  const readyList = facets.find((f) => plainList(f) && f.intent === 'ready-to-move' && !f.bhk)
  // the filter chips: the child pages in short words, then the hub's own sections (a chip is a real link either way)
  const chips = [
    ...(top ? [{ path: top.path, label: 'Top projects', count: top.count }] : []),
    ...sizes.map((f) => ({ path: f.path, label: chipLabel(f), count: f.count })),
    ...(launches?.rows.length ? [{ path: `#${FOLDED_SECTIONS['new-launches']}`, label: 'New launches', count: launches.rows.length }] : []),
    ...(ready.length ? [{ path: '#ready', label: 'Ready to move', count: ready.length }] : []),
  ]

  const ld = [
    breadcrumbJsonLd(cfg.siteUrl, [{ name: 'Pune', path: '/projects' }, { name: place.name, path: placePath(place.slug) }]),
    { '@context': 'https://schema.org', '@type': 'WebPage', url: cfg.siteUrl + placePath(place.slug), ...(changed ? { dateModified: changed } : {}) },
    {
      '@context': 'https://schema.org', '@type': 'ItemList', name: `Residential projects on sale in ${place.name}, Pune`, numberOfItems: building.length,
      itemListElement: building.slice(0, 50).map((r, i) => ({ '@type': 'ListItem', position: i + 1, url: cfg.siteUrl + projectPath(r), name: displayName(r) })),
      about: { '@type': 'Place', name: `${place.name}, Pune`, ...(place.spellings?.length ? { alternateName: place.spellings.map((x) => `${x}, Pune`) } : {}),
        containedInPlace: { '@type': 'City', name: 'Pune' } },
    },
    ...(faq.length ? [{ '@context': 'https://schema.org', '@type': 'FAQPage',
      mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) }] : []),
  ]

  return (
    <MarketingShell hot={{ area: place.slug }}>
      <div className="mx-auto max-w-5xl px-4 pb-24 pt-8 sm:py-14" style={AVASETU_SITE_VARS} data-testid="place-hub">
        {ld.map((x, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />)}

        {/* the first phone screen: where we are, the name, the facts and the top of the list; no large picture */}
        <nav aria-label="Breadcrumb" className="text-sm text-slate-600">
          <Link href="/projects" className="text-[#0f2340] underline underline-offset-2">Pune</Link>
          <span aria-hidden className="px-1 text-slate-400">/</span> {place.name}
        </nav>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">{place.name}, Pune</h1>
        {(place.spellings ?? []).length > 0 && <p className="mt-1 text-sm text-slate-600">Also spelt {place.spellings!.join(', ')}</p>}
        {(topic || l) && (
          <p lang={topic ? lang : undefined} className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-800 sm:mt-3 sm:text-lg" data-testid="hub-intro">
            {topic ? firstSentence(say(topic.summary, lang)) : l!.summary}{' '}
            <a href="#living" className={link}>Living in {place.name}</a>
          </p>
        )}

        {facts.length > 1 && (
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 border-y border-slate-200 py-3 sm:grid-cols-4" data-testid="hub-facts">
            {facts.map((x) => (
              <div key={x.label} className="flex flex-col-reverse">
                <dt className="text-[10px] font-bold uppercase leading-tight tracking-wider text-slate-600 sm:mt-1 sm:text-[11px]">{x.label}</dt>
                <dd className="m-0 text-lg font-semibold leading-tight text-[#0f2340] sm:text-3xl">{x.value}</dd>
              </div>
            ))}
          </dl>
        )}
        <p className="mt-2 text-xs text-slate-600" data-testid="hub-updated">
          From MahaRERA&apos;s register and the prices we read{updated ? <>, updated <time dateTime={updated}>{longDay(updated)}</time></> : ''}.
        </p>

        <FacetChips chips={chips} label={`Lists for ${place.name}`} className="mt-4" scroll />

        {/* the list a buyer came for, and what portals do not show side by side */}
        <section id="projects" aria-labelledby="projects-title" className="mt-6 scroll-mt-20 rounded-2xl bg-amber-50/60 p-3 ring-1 ring-amber-200 sm:p-5">
          <h2 id="projects-title" className={h2}>Projects in {place.name}</h2>
          <p className="mt-1 text-sm text-slate-700">
            All {building.length} projects on sale, with the possession date the builder filed with MahaRERA and how many homes are
            booked. Starting prices are all inclusive, from the builder&apos;s own site or two property sites that agree.
          </p>
          {building.length > 0
            ? <ProjectTable rows={building} wa={wa} />
            : <p className="mt-3 rounded-xl bg-white p-4 text-slate-700">No project is on sale in our register here just now.</p>}
          {soldOut.length > 0 && (
            <details className="mt-4 rounded-xl border border-slate-200 bg-white p-4">
              <summary className="flex min-h-[44px] cursor-pointer items-center font-semibold text-slate-900">Sold out on MahaRERA ({soldOut.length})</summary>
              <ProjectLinks rows={soldOut} />
            </details>
          )}
        </section>

        {(sizes.length > 0 || top) && (
          <section aria-labelledby="browse-title" className="mt-10">
            <h2 id="browse-title" className={h2}>Browse {place.name} by home size and budget</h2>
            <ul className="mt-3 flex list-none flex-wrap gap-2 p-0">
              {top && <li><Link href={top.path} className={chip}>Top projects in {place.name} ({top.count})</Link></li>}
              {sizes.map((f) => (
                <li key={f.path}><Link href={f.path} className={chip}>
                  {childLabel(f, place.name)} ({f.count})
                </Link></li>
              ))}
            </ul>
          </section>
        )}

        {launches && launches.rows.length > 0 && (
          <section id={FOLDED_SECTIONS['new-launches']} aria-labelledby="launches-title" className="mt-10 scroll-mt-20" data-testid="hub-launches">
            <h2 id="launches-title" className={h2}>New launch projects in {place.name}</h2>
            <p className="mt-1 text-sm text-slate-700">Registered with MahaRERA in the last 12 months, newest first.</p>
            <ul className="mt-3 list-none space-y-2 p-0">
              {launches.rows.map((r) => {
                const own = bySlug.get(r.slug)
                return (
                  <li key={r.slug} className="rounded-xl border border-slate-200 bg-white p-4">
                    <Link href={own ? projectPath(own) : projectPathFor(r.slug, place.key)} className={link}>{own ? displayName(own) : r.name}</Link>
                    <span className="block text-sm text-slate-600">
                      {[r.registered_on ? `registered ${longDay(r.registered_on)}` : null, r.completion_now ? `possession filed for ${cardPossession(r)}` : null,
                        r.price ? `${r.price.bhk} BHK from ${formatPrice(r.price.from_inr)}` : null].filter(Boolean).join(' · ')}
                    </span>
                  </li>
                )
              })}
            </ul>
          </section>
        )}

        {building.length > 0 && (
          <section id="ready" aria-labelledby="ready-title" className="mt-10 scroll-mt-20" data-testid="hub-ready">
            <h2 id="ready-title" className={h2}>Ready to move or under construction</h2>
            <p className="mt-1 text-sm text-slate-700">
              By the completion date filed with MahaRERA. A date that has passed does not mean the building is finished: ask for the
              occupancy certificate (OC) before you pay.
            </p>
            <div className="mt-2 grid gap-6 sm:grid-cols-2">
              <div>
                <h3 className="mt-2 text-lg font-semibold text-slate-900">Ready to move flats: filed date passed ({ready.length})</h3>
                {ready.length > 0 ? <ProjectLinks rows={ready} /> : <p className="mt-2 text-slate-700">None on sale just now.</p>}
                {readyList && <p className="mt-2"><Link href={readyList.path} className={link}>Ready to move projects in {place.name}</Link></p>}
              </div>
              <div>
                <h3 className="mt-2 text-lg font-semibold text-slate-900">Under construction ({underway.length})</h3>
                {underway.length > 0 ? <ProjectLinks rows={underway} /> : <p className="mt-2 text-slate-700">None on sale just now.</p>}
              </div>
            </div>
          </section>
        )}

        {showPrices && (
          <PlacePriceTable place={place} title={`Property rates in ${place.name}`}
            // the cheapest project's own address, so its link does not go through /projects/<slug>'s redirect
            prices={{ ...prices, sizes: prices.sizes.map((x) => ({ ...x, cheapest: { ...x.cheapest, path: bySlug.has(x.cheapest.slug) ? projectPath(bySlug.get(x.cheapest.slug)!) : null } })) }} />
        )}

        {prices && <PlaceRate place={place} prices={prices} hrefOf={(slug) => (bySlug.has(slug) ? projectPath(bySlug.get(slug)!) : null)} />}

        {rates && <div lang={lang} className="max-w-full" data-testid="hub-guide-rates">
          <TopicSection sec={rates} lang={lang} heading={showPrices ? 'h3' : 'h2'} />
          {topic?.checked_on && <p className="mt-2 text-xs text-slate-600">{say(UI.checked, lang)}: {day(topic.checked_on, lang)}</p>}
        </div>}

        {(commute?.rows?.length || l?.gettingAround.length) ? (
          <section id={FOLDED_SECTIONS.commute} aria-labelledby="connectivity-title" className="mt-10 scroll-mt-20" data-testid="hub-connectivity">
            <h2 id="connectivity-title" className={h2}>Connectivity</h2>
            {commute?.rows?.length ? (
              <div className="mt-2">
                <CommuteTable b={commute} from={commute.from ?? `from the ${place.name} centre`} level={2} />
              </div>
            ) : null}
            {l?.gettingAround.map((p) => <p key={p} className="mt-3 leading-relaxed text-slate-800">{p}</p>)}
          </section>
        ) : null}

        <section id="living" aria-labelledby="living-title" className="mt-10 scroll-mt-20" data-testid="hub-living">
          <h2 id="living-title" className={h2}>Living in {place.name}</h2>
          {topic?.checked_on && <p className="mt-1 text-sm text-slate-600">{say(UI.checked, lang)}: {day(topic.checked_on, lang)}</p>}
          {topic && <div lang={lang} data-testid="hub-guide">
            <p className="mt-3 max-w-3xl leading-relaxed text-slate-800">{say(topic.summary, lang)}</p>
            <TopicStatus t={topic} lang={lang} className="mt-3" />
            <TopicStory t={{ ...topic, sections: topic.sections.filter((x) => !GUIDE_REPLACED.has(x.id) && x.id !== GUIDE_RATES) }} lang={lang} status={false} />
          </div>}
          {/* the guide says who the area suits in its own words; the short list is for a hub without a guide */}
          {l && l.suits.length > 0 && !topic?.sections.some((x) => x.id === 'fit') && <>
            <h3 className="mt-8 text-lg font-semibold text-slate-900">Who {place.name} suits</h3>
            <ul className="mt-2 list-disc space-y-1 pl-6 leading-relaxed text-slate-800">{l.suits.map((s) => <li key={s}>{s}</li>)}</ul>
          </>}
          {hoods.length > 0 && <>
            <h3 className="mt-6 text-lg font-semibold text-slate-900">Neighbourhoods in {place.name}</h3>
            <ul className="mt-2 grid list-none gap-3 p-0 sm:grid-cols-2">
              {hoods.map((h) => (
                <li key={h.slug}><Link href={`/localities/${h.area_slug}/${h.slug}`} className="block h-full rounded-xl border border-slate-200 bg-white p-4 no-underline hover:border-slate-400">
                  <span className="font-semibold text-[#0f2340]">{h.name}</span>
                  {h.summary && <span className="mt-1 block text-sm text-slate-600">{h.summary}</span>}
                </Link></li>
              ))}
            </ul>
          </>}
          {showsMap(map) && <AreaMap data={map} listed={listed} className="mt-6" />}
        </section>

        {records.length > 0 && (
          <section aria-labelledby="builders-title" className="mt-10" data-testid="hub-builders">
            <h2 id="builders-title" className={h2}>Builder delivery and MahaRERA</h2>
            <p className="mt-1 text-sm text-slate-700">
              How many of each builder&apos;s projects here moved their filed possession date by {MOVED_MIN_MONTHS} months or more, among those
              whose date history we have read.
            </p>
            <ul className="mt-3 list-none space-y-1 p-0">
              {records.map((b) => (
                <li key={b.name} className="text-slate-800">
                  {b.href ? <Link href={b.href} className={link}>{b.name}</Link> : <span className="font-semibold">{b.name}</span>}
                  {`: ${b.moved} of ${b.read} moved`}{b.projects > b.read ? ` (${b.projects} projects here)` : ''}
                </li>
              ))}
            </ul>
          </section>
        )}

        {(pairsWith(pairs, place.slug).length > 0 || insight) && (
          <section aria-labelledby="compare-title" className="mt-10">
            <h2 id="compare-title" className={h2}>Compare nearby areas</h2>
            <PairLinks pairs={pairsWith(pairs, place.slug)} title={`${place.name} side by side`} />
            {insight && <p className="mt-4"><Link href={`/insights/${insight.slug}`} className={link}>{insight.title}</Link></p>}
          </section>
        )}

        {(nearby.length > 0 || posts.length > 0 || news.length > 0 || (topic?.updates.length ?? 0) > 0) && (
          <section aria-labelledby="news-title" className="mt-10">
            <h2 id="news-title" className={h2}>{place.name} news</h2>
            <AreaTrackers name={place.name} items={nearby} />
            <AreaLatest name={place.name} posts={posts} news={news} />
            {topic && topic.updates.length > 0 && (
              <div className="mt-9">
                <h3 lang={lang} className="text-xl font-semibold text-slate-900">{say(UI.updates, lang)}</h3>
                <div className="mt-4"><PostsGrid posts={topic.updates} /></div>
              </div>
            )}
          </section>
        )}

        {faq.length > 0 && (
          <section aria-labelledby="faq-title" className="mt-10">
            <h2 id="faq-title" className={h2}>{place.name} FAQs</h2>
            <dl className="mt-3 space-y-4">
              {faq.map((f) => (
                <div key={f.q}>
                  <dt className="font-semibold text-slate-900">{f.q}</dt>
                  <dd className="mt-1 text-slate-800">{f.a}</dd>
                </div>
              ))}
            </dl>
          </section>
        )}

        {topic && <div lang={lang}><TopicLinks t={topic} lang={lang} /></div>}
        {topic && topic.sources.length > 0 && (
          <section className="mt-10 border-t border-slate-200 pt-6" data-testid="hub-sources">
            <h2 className="text-lg font-semibold text-slate-900">Sources</h2>
            <ul className="mt-2 list-disc space-y-1 pl-6 text-sm">{topic.sources.map((x) => (
              <li key={x.name + (x.url ?? '')}>{x.url ? <a href={x.url} target="_blank" rel="nofollow noopener" className="text-[#0f2340] underline underline-offset-2">{x.name}</a> : x.name}{x.read_on ? ` (${x.read_on})` : ''}</li>
            ))}</ul>
          </section>
        )}

        <p className="mt-10 text-sm text-slate-600" data-testid="hub-trust">
          Possession dates, homes booked and MahaRERA numbers are from MahaRERA&apos;s public register, read on the date shown on each
          project&apos;s page; prices are from the builder&apos;s own site or two property sites that agree. No builder pays to be listed.
          See <Link href="/how-we-check" className={link}>how we check</Link> and our <Link href="/editorial-policy" className={link}>editorial policy</Link>.
          This is general information, not investment or legal advice.
        </p>
      </div>

      {/* on a phone, WhatsApp is always one tap away; never a pop-up */}
      {wa && (
        <div className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 py-2 pl-2 pr-20 backdrop-blur sm:hidden" data-testid="hub-whatsapp-bar">
          <a href={`${wa}?text=${encodeURIComponent(`Hi, I am looking for a flat in ${place.name}`)}`} target="_blank" rel="noopener"
            className="flex min-h-[48px] items-center justify-center rounded-full bg-[#25D366] font-bold text-white no-underline">
            WhatsApp about {place.name}
          </a>
        </div>
      )}
    </MarketingShell>
  )
}
