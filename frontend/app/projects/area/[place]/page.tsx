import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import MarketingShell from '@/components/marketing/MarketingShell'
import HomePlanBox from '@/components/site/homeplan/HomePlanBox'
import ActiveProjects from '@/components/site/ActiveProjects'
import AreaMap, { showsMap } from '@/components/site/AreaMap'
import CheckBadge from '@/components/site/CheckBadge'
import { comingSoonFor } from '@/components/site/ComingSoonBand'
import ComingSoonDock from '@/components/site/ComingSoonDock'
import { COMING_SOON_DOCK_SHOWN } from '@/lib/site/shown'
import FacetChips from '@/components/site/FacetChips'
import ProjectRail from '@/components/site/ProjectRail'
import HomeFinder from '@/components/site/finder/HomeFinder'
import { BRAND_NAME } from '@/lib/brand'
import { areaSlug } from '@/lib/site/finder'
import { inFinder } from '@/lib/site/detailsComing'
import { fromRegister, type AgentOffer } from '@/lib/site/finderItems'
import { agentOffers } from '@/lib/site/offers'
import { getLocality } from '@/lib/marketing/localities'
import { getMarketingConfig } from '@/lib/marketing/config'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { getCatalog, KEEP_S } from '@/lib/site/api'
import { getFacetQuiet, getFacets, getPlacePrices, placeChips } from '@/lib/site/facets'
import type { PlacePrices } from '@/lib/site/facets'
import { finderCount, placeAnswer, placeFaq, placeGoodToKnow, placeStats, placeUpdated } from '@/lib/site/placeFacts'
import { livePages } from '@/lib/site/filters'
import { fitDescription, fitTitle, formatPrice } from '@/lib/site/format'
import { getActive, getAreaMap, getListed } from '@/lib/site/hubs'
import { displayName, getRegisterPlacesOrThrow, longDay, getRegisterProjects, placePath, projectSummary, sizePriceLine, STAGE_LABEL, STAGE_NOTE, STAGES } from '@/lib/site/register'
import type { RegisterListItem, RegisterPlace } from '@/lib/site/register'
import PlacePriceTable from '@/components/site/PlacePriceTable'
import { areaGuidePath } from '@/lib/site/areaGuide'
import LivingHere from '@/components/site/research/LivingHere'
import { getPlaceResearch } from '@/lib/site/research'
import { projectPath } from '@/lib/site/paths'
import PlaceHub, { hubMetadata } from '@/components/area/PlaceHub'
import PlaceNews, { getPlaceNews } from '@/components/area/PlaceNews'
import { isPlaceHub } from '@/lib/site/placeHub'
import { HubLinks } from '@/components/localities/AreaCompare'
import { getAreaPairs, hubsNear } from '@/lib/site/compare'

export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)

/** Each page is made on its first visit and then kept, remade in the background at most once per `revalidate`. Without this
 *  (an empty list) a page with a [segment] is rendered on every visit and sent `no-store` (Next 16, generateStaticParams). */
export async function generateStaticParams() {
  return []
}


type Props = { params: Promise<{ place: string }> }

async function load(slug: string): Promise<{ place: RegisterPlace; projects: RegisterListItem[] } | null> {
  const places = await getRegisterPlacesOrThrow()   // an outage is an error page, never a 404 for a real place
  const place = places.find((p) => p.slug === slug)
  if (!place) return null
  const projects = await getRegisterProjects(undefined, true, place.key)
  return { place, projects }
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { place: slug } = await params
  const got = await load(slug)
  if (!got) return { title: 'Projects in Pune' }
  const { place } = got
  if (isPlaceHub(place.slug)) return hubMetadata(place, got.projects)
  // once the place has its own New launches page, that page answers "new projects in <place>" and this one is the full list
  // (docs/plan/area-intent-pages.md section 5): two of our pages never aim at the same search
  const launches = (await getFacets()).some((f) => f.place === place.key && f.intent === 'new-launches' && !f.possession && !f.builder && f.indexable)
  const tn = place.title_name || place.name   // the searched spelling beside ours once the title hold ends
  const meta = pageMetadata(getMarketingConfig(), {
    // "flats" is in the title because people also search "flats in <place>" and "properties in <place>": Google did not show
    // this page for those while every word on it said "projects"
    // Google shows about 70 characters: a long place name keeps the search words and drops the tail
    title: fitTitle(launches
      ? [`Flats & Residential Projects in ${tn}, Pune: all ${place.projects} on MahaRERA`,
        `Flats & Residential Projects in ${tn}, Pune: ${place.projects} on MahaRERA`, `Flats & Residential Projects in ${tn}, Pune`]
      : [`New Projects & Flats in ${tn}, Pune: Price, Possession, MahaRERA (${place.projects})`,
        `New Projects & Flats in ${tn}, Pune: Price, Possession, RERA (${place.projects})`,
        `New Projects & Flats in ${tn}, Pune: Price, Possession`, `New Projects & Flats in ${tn}, Pune`]),
    description: placeDescription(place, launches, (await getActive({ place: place.key })).slice(0, 2).map((a) => a.name), await getPlacePrices(place.slug)),
    path: placePath(place.slug),
  })
  // an area with no project that has real facts yet stays out of search until it has one
  return place.indexable > 0 ? meta : { ...meta, robots: { index: false, follow: true } }
}

// Google rewrote the old generic description from page text ("Lodha Camelot completion filed ..."): this one starts with the
// words people search ("projects in Upper Kharadi") and names the most active projects, so it is the better snippet to keep.
// Over ~160 characters the "what to check" tail goes first, then the second and first project names, then the second price
function placeDescription(place: RegisterPlace, launches: boolean, names: string[], prices: PlacePrices | null): string {
  const kind = launches ? 'residential' : 'new'
  // a price is what most "flats in <place>" and "property rates in <place>" searchers want first: lead with it when we have one
  const sizes = (prices?.sizes ?? []).slice(0, 2).map((s) => `${s.bhk} BHK from ${formatPrice(s.low)}`)
  return fitDescription((has) => {
    const shown = names.slice(0, has(2) ? 2 : has(3) ? 1 : 0)
    const incl = shown.length ? `, including ${shown.join(' and ')}` : ''
    const from = sizes.slice(0, has(4) ? 2 : 1).join(', ')
    return `${place.projects} ${kind} projects and flats in ${place.name}, Pune${incl}${from ? `; ${from}` : ''}: MahaRERA possession date, whether it moved, homes booked${has(1) ? ', what to check before you buy property' : ''}.`
  })
}

/** "<place>: the good and what to check": both sides from the place's own MahaRERA counts (lib/site/placeFacts placeGoodToKnow). */
function GoodToKnow({ place, good, check }: { place: RegisterPlace; good: string[]; check: string[] }) {
  if (!good.length && !check.length) return null
  const col = (title: string, items: string[], tone: string, mark: string, id: string) => items.length > 0 && (
    <div className={`rounded-2xl p-4 ring-1 ring-inset ${tone}`} data-testid={id}>
      <h3 className="text-base font-semibold text-slate-900">{title}</h3>
      <ul className="mt-2 list-none space-y-2 p-0">
        {items.map((x) => <li key={x} className="flex gap-2 text-slate-800"><span aria-hidden className="font-bold">{mark}</span><span>{x}</span></li>)}
      </ul>
    </div>
  )
  return (
    <section aria-labelledby="know-title" className="mt-10" data-testid="place-good-to-know">
      <h2 id="know-title" className="text-2xl font-bold text-slate-900">{place.name}: the good and what to check</h2>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        {col("What's going for it", good, 'bg-emerald-50 ring-emerald-200', '✓', 'place-good')}
        {col('Check before you book', check, 'bg-amber-50 ring-amber-200', '!', 'place-check')}
      </div>
      <p className="mt-2 text-xs text-slate-600">Counted from MahaRERA records of the projects on this page.</p>
    </section>
  )
}

function Row({ r }: { r: RegisterListItem }) {
  return (
    <li className="break-inside-avoid py-1.5">
      <Link href={projectPath(r)} className="font-medium text-[#0f2340] underline underline-offset-2">{displayName(r)}</Link>
      {' '}<CheckBadge checked={r.checked} total={r.checks_total} compact />
      <span className="block text-sm text-slate-600">{projectSummary(r)}{sizePriceLine(r.homes) ? ` · ${sizePriceLine(r.homes)}` : r.price_from ? ` · from ${formatPrice(r.price_from)}` : ''}</span>
    </li>
  )
}

export default async function PlaceProjectsPage({ params }: Props) {
  const { place: slug } = await params
  const got = await load(slug)
  if (!got) notFound()
  const { place, projects } = got
  // a place hub (lib/site/placeHub.ts) is its own layout: the list first, then the sections of the pages folded into it
  if (isPlaceHub(place.slug)) return PlaceHub({ place, projects })
  const cfg = getMarketingConfig()
  const comingSoon = await comingSoonFor(place.slug)
  const [active, facets, catalog, prices, map, listed, research, pairs, placeNews] = await Promise.all([getActive({ place: place.key }), getFacets(), getCatalog().catch(() => []),
    getPlacePrices(place.slug), getAreaMap(place.key), getListed(), getPlaceResearch(place.slug, true).catch(() => null), getAreaPairs().catch(() => []),
    getPlaceNews(place)])
  const chips = placeChips(place, facets, livePages(catalog), getLocality(place.slug) ? areaGuidePath(place.slug) : null)
  const launches = facets.some((f) => f.place === place.key && f.intent === 'new-launches' && !f.possession && !f.builder && f.indexable)
  // rows of cards into the place's own lists (top, new launches, ready to move): only lists that are live in search
  const live = (intent: string) => facets.some((f) => f.place === place.key && f.intent === intent && !f.possession && !f.builder && !f.bhk && f.indexable)
  const [topList, offers] = await Promise.all([live('top') ? getFacetQuiet(place.slug, ['top']) : Promise.resolve(null),
    // an agent's sheet is a bonus on a card: without it (an outage) the register's own facts still make the directory
    agentOffers(KEEP_S).catch(() => new Map<string, AgentOffer>())])
  const building = projects.filter((r) => r.active !== false && !r.sold_out).sort((a, b) => displayName(a).localeCompare(displayName(b)))
  // the directory: this place's projects still being sold, each card named for this place so the finder's area choice matches
  const finderItems = fromRegister(building.filter((r) => inFinder(r, offers)), offers).map((i) => ({ ...i, area: place.name }))
  const finderMaps = showsMap(map) && map ? { [areaSlug(place.name)]: { name: map.name, map: map.map, box: map.box, attribution: map.attribution } } : {}
  const soldOut = projects.filter((r) => r.active !== false && r.sold_out).sort((a, b) => displayName(a).localeCompare(displayName(b)))
  // Housiey-style stage groups (docs/plan/project-pages.md): by dates, with the ones we cannot place last
  const groups = [...STAGES.map((st) => ({ key: st, title: STAGE_LABEL[st], items: building.filter((r) => r.stage === st) })),
    { key: 'unknown', title: 'Dates not read yet', items: building.filter((r) => !r.stage) }].filter((g) => g.items.length > 0)
  const finished = projects.filter((r) => r.active === false).sort((a, b) => displayName(a).localeCompare(displayName(b)))
  const spellings = place.spellings ?? []
  const asOf = new Date().toISOString().slice(0, 10)
  const answer = placeAnswer(place, building, soldOut, asOf, prices)
  const faq = placeFaq(place, building, soldOut, asOf, prices)
  const stats = placeStats(building, soldOut, prices)
  const know = placeGoodToKnow(place, building, soldOut, asOf, prices)
  const updated = placeUpdated(projects)
  return (
    <MarketingShell hot={{ area: place.slug }}>
      <div className="mx-auto max-w-5xl px-4 py-10 sm:py-14" style={AVASETU_SITE_VARS}>
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(breadcrumbJsonLd(cfg.siteUrl, [
          { name: 'Home', path: '/' }, { name: 'Projects', path: '/projects' }, { name: place.name, path: placePath(place.slug) },
        ])) }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString({
          '@context': 'https://schema.org', '@type': 'FAQPage',
          mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })),
        }) }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString({
          '@context': 'https://schema.org', '@type': 'WebPage', url: cfg.siteUrl + placePath(place.slug), ...(updated ? { dateModified: updated } : {}),
        }) }} />
        {/* the list itself and the place it is about (with the other spellings people search) as structured data */}
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString({
          '@context': 'https://schema.org', '@type': 'ItemList', name: `${launches ? 'Flats and residential projects' : 'New projects and flats'} in ${place.name}, Pune`,
          numberOfItems: building.length + soldOut.length,
          itemListElement: [...building, ...soldOut].slice(0, 50).map((r, i) => ({ '@type': 'ListItem', position: i + 1, url: `${cfg.siteUrl}${projectPath(r)}`, name: displayName(r) })),
          about: { '@type': 'Place', name: `${place.name}, Pune`, ...(spellings.length ? { alternateName: spellings.map((x) => `${x}, Pune`) } : {}),
            containedInPlace: { '@type': 'City', name: 'Pune' } },
        }) }} />
        <nav aria-label="Breadcrumb" className="text-sm text-slate-600">
          <Link href="/projects" className="text-[#0f2340] underline underline-offset-2">Projects</Link>
          <span aria-hidden className="px-1 text-slate-400">/</span> {place.zone}
        </nav>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">{launches ? 'Flats and residential projects' : 'New projects and flats'} in {place.name}, Pune</h1>
        {spellings.length > 0 && <p className="mt-1 text-sm text-slate-600">Also spelt {spellings.join(', ')}</p>}
        {updated && <p className="mt-1 text-sm text-slate-600">Updated {longDay(updated)}</p>}
        {stats.length > 1 && (
          <dl className="mt-5 grid grid-cols-2 gap-x-4 gap-y-4 border-y border-slate-200 py-4 sm:grid-cols-4" data-testid="place-stats">
            {stats.map((x) => (
              <div key={x.label} className="flex flex-col-reverse">
                <dt className="mt-1 text-[11px] font-bold uppercase tracking-wider text-slate-600">{x.label}</dt>
                <dd className="m-0 text-4xl font-light leading-none text-[#0f2340] sm:text-5xl">{x.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {projects.length > 0 && <p className="mt-4 max-w-3xl text-lg font-medium leading-relaxed text-slate-900" data-testid="place-answer">{answer}</p>}
        {/* kept for the words people search ("flats and apartments", "buy a property in <place>"); smaller now the strip leads */}
        <p className="mt-3 max-w-3xl text-sm leading-relaxed text-slate-600">
          Every residential project MahaRERA lists in {place.name}, the flats and apartments on sale here and the ones already
          handed over: {building.length + soldOut.length} being built or recently finished
          {finished.length > 0 ? `, and ${finished.length} older ones` : ''}, from {place.projects} MahaRERA registrations (a project filed
          in several phases or towers is one page). Before you buy a property in {place.name}, each page shows the completion date the builder filed with
          MahaRERA, whether it has moved, and how many homes are booked, with the date we read the record.
        </p>

        <FacetChips chips={chips} current={placePath(place.slug)} label={`Lists for ${place.name}`} />

        {place.zone === 'East Pune' && <div className="mt-8"><HomePlanBox area={place.name} /></div>}

        {COMING_SOON_DOCK_SHOWN && <ComingSoonDock items={comingSoon} />}

        {/* one compact Top 5, then one directory with filters (audit 2026-12-11: the same projects came round in three rows of
            cards and two lists). Just launched and ready to move are their own list pages, linked by the chips above. */}
        {topList && <ProjectRail id="top" title="Top 5 you can still buy" sub="Ranked by homes booked in the last 90 days (else a month since registration), with 10 or more open" href={topList.path} count={topList.count} rows={topList.rows.slice(0, 5)} ranked />}

        {finderItems.length > 0 && (
          <section aria-labelledby="find-title" className="mt-10" data-testid="place-finder">
            {/* the finder's choices are links to /projects?area=… (a page made per ask); this page stays one kept copy */}
            {/* the finder holds the projects whose pages have facts beyond the MahaRERA record (and agents' listings): say how many of
                those on sale that is, so 105 against 131 is not a contradiction (2026-12-12) */}
            {finderItems.length < building.length && (
              <p className="mb-2 text-sm text-slate-600" data-testid="finder-scope">
                {finderCount(finderItems.length, building.length)}
              </p>
            )}
            <HomeFinder id="find" title={`Explore ${place.name} projects`} q={{ area: areaSlug(place.name) }} basePath="/projects" items={finderItems}
              maps={finderMaps} lead={{ agentSlug: process.env.NEXT_PUBLIC_DEFAULT_AGENT_SLUG || 'avasetu', agentName: BRAND_NAME }} origin={cfg.siteUrl} />
          </section>
        )}

        {prices && (prices.sizes.length > 0 || (prices.usual ?? []).length > 0) && <PlacePriceTable place={place} prices={prices} />}

        {/* the place's research pages (schools, commute, rent), its work hubs and what is changing (docs/plan/pune-intelligence.md C) */}
        <LivingHere research={research?.ok ? research.data : null} placeName={place.name} />

        <GoodToKnow place={place} good={know.good} check={know.check} />

        {showsMap(map)
          ? <AreaMap data={map} listed={listed} className="mt-10" />
          : <ActiveProjects title={`Most active projects in ${place.name}`} items={active} className="mt-10" />}

        <HubLinks hubs={hubsNear(pairs, place.slug)} name={place.name} />

        {/* the place's news: a story the newsroom placed here is found from this page (docs/plan/newsroom-pune-wide.md step 6) */}
        <PlaceNews name={place.name} data={placeNews} />

        {building.length > 0 && (
          <details className="mt-10 rounded-xl border border-slate-200 bg-white p-4" data-testid="all-building">
            <summary className="flex min-h-[44px] cursor-pointer items-center text-lg font-semibold text-slate-900">
              <span id="building-title">Every project being built in {place.name}, by stage ({building.length} on sale{soldOut.length ? `, ${soldOut.length} sold out below` : ''})</span>
            </summary>
            {groups.length > 1 && (
              <nav aria-label="Stages" className="mt-3 flex flex-wrap gap-2">
                {groups.map((g) => (
                  <a key={g.key} href={`#stage-${g.key}`} className="inline-flex min-h-[44px] items-center rounded-full border border-slate-300 bg-white px-4 text-sm font-semibold text-[#0f2340] no-underline">
                    {g.title} ({g.items.length})
                  </a>
                ))}
              </nav>
            )}
            <div data-testid="place-projects">
              {groups.map((g) => (
                <div key={g.key} id={`stage-${g.key}`} className="mt-6 scroll-mt-20">
                  <h3 className="text-lg font-semibold text-slate-900">{g.title} ({g.items.length})</h3>
                  <ul className="mt-2 list-none columns-1 p-0 sm:columns-2">
                    {g.items.map((r) => <Row key={r.slug} r={r} />)}
                  </ul>
                </div>
              ))}
            </div>
            <p className="mt-4 text-xs text-slate-600">{STAGE_NOTE}</p>
          </details>
        )}
        {soldOut.length > 0 && (
          <details className="mt-8 rounded-xl border border-slate-200 bg-white p-4" data-testid="sold-out">
            <summary className="flex min-h-[44px] cursor-pointer items-center text-lg font-semibold text-slate-900">
              Sold out on MahaRERA ({soldOut.length})
            </summary>
            <ul className="mt-3 list-none columns-1 p-0 sm:columns-2">
              {soldOut.map((r) => <Row key={r.slug} r={r} />)}
            </ul>
          </details>
        )}
        {finished.length > 0 && (
          <details className="mt-8 rounded-xl border border-slate-200 bg-white p-4">
            <summary className="flex min-h-[44px] cursor-pointer items-center text-lg font-semibold text-slate-900">
              Finished more than a year ago ({finished.length})
            </summary>
            <ul className="mt-3 list-none columns-1 p-0 sm:columns-2">
              {finished.map((r) => <Row key={r.slug} r={r} />)}
            </ul>
          </details>
        )}
        {projects.length === 0 && <p className="mt-8 rounded-xl bg-slate-50 p-4 text-slate-700">No projects are in our register here yet.</p>}

        {projects.length > 0 && (
          <section aria-labelledby="faq-title" className="mt-10">
            <h2 id="faq-title" className="text-xl font-semibold text-slate-900">Questions buyers ask about {place.name}</h2>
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

        <p className="mt-10 text-sm text-slate-600">
          From MahaRERA&apos;s public records, read on the date shown on each project&apos;s page. A project is listed under the area of the
          pincode it is filed under. This is general information, not investment or legal advice.
        </p>
      </div>
    </MarketingShell>
  )
}
