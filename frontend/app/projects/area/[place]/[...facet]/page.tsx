import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound, permanentRedirect } from 'next/navigation'
import MarketingShell from '@/components/marketing/MarketingShell'
import FacetChips from '@/components/site/FacetChips'
import { CardRegisterFacts, ListGlance, otherSizes } from '@/components/site/ListFacts'
import ListFilter from '@/components/site/ListFilter'
import CallbackButton from '@/components/site/CallbackButton'
import ListAskBar from '@/components/site/ListAskBar'
import { cardTopic, ListPicture, RailCard, RankedCard, rowDates } from '@/components/site/ListCard'
import { BookedLine, DateStatusPill } from '@/components/site/CardStatus'
import ProjectRail, { READY_SUB, READY_TITLE } from '@/components/site/ProjectRail'
import { getLocality } from '@/lib/marketing/localities'
import { getMarketingConfig } from '@/lib/marketing/config'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { getCatalog } from '@/lib/site/api'
import { builderLine, facetFaq, getFacet, getFacetQuiet, getFacets, otherProjects, placeChips } from '@/lib/site/facets'
import type { FacetPage, FacetRow } from '@/lib/site/facets'
import { chatWhatsAppUrl } from '@/lib/site/links'
import { priceAskMessage } from '@/lib/site/listFilter'
import { livePages } from '@/lib/site/filters'
import { fitDescription, formatPrice, readableName } from '@/lib/site/format'
import { cardPossession, getRegisterPlaces, longDay, monthYear, placePath } from '@/lib/site/register'
import { HOW, HOW_PATH } from '@/lib/site/listRules'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { projectPath } from '@/lib/site/paths'
import { factAttrs } from '@/lib/site/facts'

// Area list pages (docs/plan/area-intent-pages.md): New launches, Top projects, Ready to move, Possession <year>, by builder, for
// any Pune place. The backend makes a page live only when people search for it and enough projects match (seo/grow.py); anything
// else is a 404. Rendered on first visit, then kept, remade on a change (lib/site/api KEEP_S).
export const revalidate = 86400   // a day, a backstop: the rebuild loop remakes it on a change (lib/site/api KEEP_S)
export const dynamicParams = true
export async function generateStaticParams(): Promise<{ place: string; facet: string[] }[]> {
  return []
}

type Props = { params: Promise<{ place: string; facet: string[] }> }

async function load(params: Props['params']): Promise<FacetPage | null> {
  const { place, facet } = await params
  const got = await getFacet(place, facet)
  if (got && 'redirect_to' in got) permanentRedirect(got.redirect_to)
  return got
}

// Over ~160 characters the date read (or price source) goes first, then the third and second project names, "Registration date",
// "MahaRERA's records" becomes "MahaRERA", and last the first name: the count, possession and bookings always stay
function description(p: FacetPage): string {
  // a tuned list's title and answer say the all-inclusive price, so its description says the same one
  const lows = p.rows.map((r) => (p.tuned ? r.price_cmp : r.price_from)).filter((v): v is number => v != null)
  const names = (has: (n: number) => boolean) => {
    const shown = p.rows.slice(0, has(2) ? 3 : has(3) ? 2 : has(6) ? 1 : 0).map((r) => readableName(r.name)).join(', ')
    return shown ? `: ${shown}` : ''
  }
  if (p.budget_label && lows.length) {
    return fitDescription((has) => `${p.count} new projects in ${p.place.name}, Pune with flats ${p.budget_label}, from ${formatPrice(Math.min(...lows))}${names(has)}. Each with its MahaRERA possession date and homes booked.`)
  }
  if (p.intent === 'ready-to-move') {
    // the list stands on a filed date that passed, so the snippet says that and what to ask for, not that the homes are ready
    const what = `${p.count} project${p.count === 1 ? '' : 's'}${p.bhk ? ` with ${p.bhk} BHK flats` : ''}`
    return fitDescription((has) => `Ready to move in ${p.place.name}? ${what} ${p.count === 1 ? 'is' : 'are'} past the completion date filed with MahaRERA${names(has)}. Ask the builder for the occupancy certificate (OC).`)
  }
  if (p.bhk && lows.length) {
    return fitDescription((has) => `${p.count} new projects in ${p.place.name}, Pune with ${p.bhk} BHK flats from ${formatPrice(Math.min(...lows))}${names(has)}. Each with its MahaRERA possession date and homes booked.`)
  }
  if (p.intent === 'top' && p.rows.length) {
    // the Top list's snippet answers "which projects sell best here" in its first words, with the leader named (it read
    // "27 top residential projects in Kharadi, Pune from MahaRERA's records: VJ IndiLife Kharadi.", 2026-11-04)
    return fitDescription((has) => `${p.count} projects in ${p.place.name}, Pune you can still buy, ranked by homes booked on MahaRERA${has(3) ? `: ${readableName(p.rows[0].name)} leads` : ''}. Each with its possession date and whether it moved${has(2) ? ", and the builder's date record" : ''}${has(1) ? `, read ${longDay(p.as_of)}` : ''}.`)
  }
  if (p.intent === 'new-launches' && p.rows.length) {
    // Google passed over the list of fragments this page had ("...: Dnyan Tej Residency. Possession filed and whether it moved,
    // homes booked.") and quoted the cards instead (2026-12-01): one sentence saying what the list is, its newest and its dates
    const newest = p.rows.reduce((a, r) => ((r.registered_on ?? '') > (a.registered_on ?? '') ? r : a))
    // the earliest date only when every row is here: a longer list sends its first rows, which need not hold it
    const soonest = p.rows.length >= p.count ? p.rows.map((r) => r.completion_now).filter((d): d is string => !!d).sort()[0] : undefined
    return fitDescription((has) => `${p.count} new projects in ${p.place.name}, Pune, registered with MahaRERA in the last 12 months${has(3) && newest.registered_on ? `; newest ${readableName(newest.name)}${has(1) ? ` (${longDay(newest.registered_on)})` : ''}` : ''}. ${soonest ? `Possession from ${monthYear(soonest)}` : 'Possession date'}${has(2) ? ', whether it moved' : ''} and homes booked.`)
  }
  const what = { 'new-launches': 'new projects and launches', top: 'top residential projects', all: 'projects' }[p.intent]
  // a sentence, not a run of labels: Google passed over "...: <name>. Possession filed and whether it moved, homes booked." and
  // quoted the cards instead (2026-12-01)
  return fitDescription((has) => `${p.count} ${what} in ${p.place.name}, Pune ${has(5) ? "from MahaRERA's records" : 'on MahaRERA'}${names(has)}. Each with its ${has(4) ? 'registration date, ' : ''}possession date, whether it moved, and homes booked${has(1) ? `, read ${longDay(p.as_of)}` : ''}.`)
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const p = await load(params)
  if (!p) return { title: 'List not found', robots: { index: false } }
  const meta = pageMetadata(getMarketingConfig(), { title: p.title, description: description(p), path: p.path })
  // under five projects, or held by the owner: a thin list stays out of search until it has more
  return p.indexable ? meta : { ...meta, robots: { index: false, follow: true } }
}

const n = (v: number | null | undefined) => (v == null ? null : v.toLocaleString('en-IN'))

// `ranked`: only the Top list is ordered by merit; numbering a list ordered by date or price read as "Rank 1" for the newest
// launch in Google's snippet (2026-12-01)
// `bhk`: the size the list is for. Its card leads with that size's own line, "2 BHK · 650-720 sq ft · from ₹78 L": a buyer of a
// 2 BHK read a price range over every size (owner's SEO list, 2026-12-24). A size no source gives is said to be missing.
function Row({ r, priceList, ranked, bhk = null }: { r: FacetRow; priceList: boolean; ranked: boolean; bhk?: number | null }) {
  const builder = builderLine(r)
  const a = r.size_area
  const area = a ? `${a.low === a.high ? n(a.low) : `${n(a.low)}-${n(a.high)}`} sq ft${a.kind && !/not stated/.test(a.kind) ? ` ${a.kind.replace(/ area$/, '')}` : ''}` : 'size not published'
  return (
    <li className="overflow-hidden rounded-xl border border-slate-200 bg-white sm:grid sm:grid-cols-[220px_1fr]" data-testid="facet-row">
      <ListPicture r={r} rank={ranked ? r.rank : undefined} tall />
      <div className="min-w-0 p-3 sm:p-4">
        <Link href={projectPath(r)} className="text-lg font-semibold text-[#0f2340] underline underline-offset-2">{r.name}</Link>
        {builder.name && (
          <span className="text-slate-700"> by {r.builder_slug ? <Link href={`/builders/${r.builder_slug}`} className="text-[#0f2340] underline underline-offset-2">{builder.name}</Link> : builder.name}</span>
        )}
        {bhk != null && r.price_from != null && (
          <p className="mt-1 font-semibold text-slate-900" data-testid="size-line">{bhk} BHK · {area} · from {formatPrice(r.price_from)}{r.price_all_in ? '' : ' + taxes'}{r.price_checked && <span className="font-normal text-slate-600"> · checked {longDay(r.price_checked)}</span>}</p>
        )}
        {bhk != null && otherSizes(r, bhk) && <p className="text-sm text-slate-700" data-testid="other-sizes">{otherSizes(r, bhk)}</p>}
        {/* on a size list the reason is the price, which the Price cell already shows */}
        {!priceList && <p className="mt-1 text-sm font-medium text-slate-800">{r.reason}</p>}
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-sm text-slate-700 sm:grid-cols-4">
          {r.price_from != null && <div><dt className="text-xs text-slate-500">Price</dt><dd><span className="font-semibold text-slate-900">{formatPrice(r.price_from)}{r.price_to ? ` to ${formatPrice(r.price_to)}` : ''}</span>{r.price_all_in != null && <span className="ml-1 text-xs text-slate-600" data-testid="price-footing">{r.price_all_in ? 'all in' : '+ taxes'}</span>}</dd></div>}
          {r.registered_on && <div><dt className="text-xs text-slate-500">Registered</dt><dd>{monthYear(r.registered_on)}</dd></div>}
          {r.completion_now && <div><dt className="text-xs text-slate-500">Possession filed</dt><dd className="font-mono tabular-nums">{cardPossession(r)}</dd></div>}
        </dl>
        {/* the one date status and the one bookings line every card says (audit 2026-12-11) */}
        <DateStatusPill d={rowDates(r)} className="mt-2" />
        <BookedLine r={r} className="mt-2 max-w-md" />
        <CardRegisterFacts r={r} />
        <p className="mt-1 text-xs text-slate-500">MahaRERA {r.regno}{r.legal_name && r.legal_name.toLowerCase() !== r.name.toLowerCase() ? ` · registered as ${readableName(r.legal_name)}` : ''}{builder.filedBy ? ` · filed by ${builder.filedBy}` : ''}</p>
        <div className="mt-2"><CallbackButton topic={cardTopic(r)} /></div>
      </div>
    </li>
  )
}

const TOP_CARDS = 10

// "Sold out or nearly": a project that cannot be bought from the builder stays findable, with a way to ask about resale
function SoldOut({ p }: { p: FacetPage }) {
  const rows = p.sold_out ?? []
  if (!rows.length) return null
  return (
    <section aria-labelledby="soldout-title" className="mt-10 rounded-2xl bg-slate-100 p-4 sm:p-5" data-testid="facet-sold-out">
      <h2 id="soldout-title" className="text-xl font-semibold text-slate-900">Sold out or nearly: {p.sold_out_count ?? rows.length} project{(p.sold_out_count ?? rows.length) === 1 ? '' : 's'}</h2>
      <p className="mt-1 text-sm text-slate-700">Fewer than 10 homes left with the builder, as MahaRERA shows. A resale flat or a cancelled booking can still come up.</p>
      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="px-3 py-2 font-semibold">Project</th><th className="px-3 py-2 font-semibold">Builder</th><th className="px-3 py-2 font-semibold">Booked</th><th className="px-3 py-2 font-semibold">Possession filed</th><th className="px-3 py-2"><span className="sr-only">Ask</span></th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.slug} className="border-t border-slate-200">
                <td className="px-3 py-2"><Link href={projectPath(r)} className="font-semibold text-[#0f2340] underline underline-offset-2">{r.name}</Link></td>
                <td className="px-3 py-2 text-slate-700">{r.builder_slug && builderLine(r).name
                  ? <Link href={`/builders/${r.builder_slug}`} className="text-[#0f2340] underline underline-offset-2">{builderLine(r).name}</Link>
                  : builderLine(r).name ?? ''}</td>
                <td className="px-3 py-2">{r.units_booked != null && r.units_total ? `${n(r.units_booked)} of ${n(r.units_total)}` : ''}</td>
                <td className="px-3 py-2 text-slate-700">{monthYear(r.completion_now)}</td>
                <td className="px-3 py-2 text-right"><Link href={`${projectPath(r)}#enquire`} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2">Ask about resale</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

// The Top list read by what a buyer needs: one project per need with the fact that puts it there, worked out by the backend from
// the same list on every build (seo/facets.picks), so it changes as the records do. None on a list too short to have three.
function Picks({ p }: { p: FacetPage }) {
  const picks = p.picks ?? []
  if (!picks.length) return null
  return (
    <section aria-labelledby="picks-title" className="mt-10" data-testid="facet-picks">
      <h2 id="picks-title" className="text-xl font-semibold text-slate-900">Pick by what you need in {p.place.name}</h2>
      <p className="mt-1 text-sm text-slate-600">From the list above: MahaRERA&apos;s records, and prices we have checked.</p>
      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200 bg-white">
        <table className="w-full min-w-[520px] text-left text-sm">
          <thead><tr className="text-xs text-slate-500"><th className="px-3 py-2 font-semibold">If you want</th><th className="px-3 py-2 font-semibold">Project</th><th className="px-3 py-2 font-semibold">Why</th></tr></thead>
          <tbody>
            {picks.map((x) => (
              <tr key={x.need} className="border-t border-slate-200 align-top">
                <th scope="row" className="px-3 py-2 font-semibold text-slate-900">{x.need}</th>
                <td className="px-3 py-2"><Link href={projectPath(x)} className="font-semibold text-[#0f2340] underline underline-offset-2">{x.name}</Link>{x.builder_name ? <span className="block text-xs text-slate-600">{readableName(x.builder_name)}</span> : null}</td>
                <td className="px-3 py-2 text-slate-800">{x.fact}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}


export default async function FacetPageView({ params }: Props) {
  const p = await load(params)
  if (!p) notFound()
  const cfg = getMarketingConfig()
  const [all, catalog, places] = await Promise.all([getFacets(), getCatalog().catch(() => []), getRegisterPlaces()])
  const guide = getLocality(p.place.slug) ? areaGuidePath(p.place.slug) : null
  const chips = placeChips(p.place, all, livePages(catalog), guide)
  const zone = places.find((x) => x.key === p.place.key)?.zone
  const zoneKeys = new Set(places.filter((x) => x.zone === zone).map((x) => x.key))
  const nearby = all.filter((f) => f.indexable && f.place !== p.place.key && zoneKeys.has(f.place) && f.intent === p.intent
    && f.possession === p.possession && (f.bhk ?? null) === (p.bhk ?? null) && (f.budget ?? null) === (p.budget ?? null) && !f.builder).slice(0, 8)
  const placeName = (key: string) => places.find((x) => x.key === key)?.name ?? key
  const faq = facetFaq(p)
  // the Top list is the buyer's shortlist: ranked cards, then rows into the other lists of the place, then the sold out ones
  const top = p.intent === 'top' && !p.bhk && !p.possession && !p.builder
  const [launches, ready, twoBhk] = top
    ? await Promise.all([getFacetQuiet(p.place.slug, ['new-launches']), getFacetQuiet(p.place.slug, ['ready-to-move']), getFacetQuiet(p.place.slug, ['2-bhk'])])
    : [null, null, null]
  // the size list holds only projects with a checked price for that size: the others still being sold follow it, marked as such
  const sizeList = !!p.bhk && p.intent === 'all' && !p.possession && !p.builder
  // the place page's price table tags the same facts as this plain size list (lib/site/facts), so the audit sets them side by side
  const sizeFacts = sizeList && !p.budget && p.bhk ? p.bhk : null
  const others = sizeList ? otherProjects(await getFacetQuiet(p.place.slug, ['top']), p) : []
  const cards = top ? p.rows.slice(0, TOP_CARDS) : []
  const rest = top ? p.rows.slice(TOP_CARDS) : p.rows
  // a size or budget list carries one WhatsApp ask at the bottom of a phone's screen; it asks for prices, which the list holds
  const ask = (p.bhk || p.budget) && p.rows.length > 0 ? {
    what: `${p.bhk ? `${p.bhk} BHK flats` : 'homes'}${p.budget_label ? ` ${p.budget_label}` : ''} in ${p.place.name}${p.possession ? ` with possession in ${p.possession}` : ''}${p.builder_name ? ` by ${p.builder_name}` : ''}`,
    label: p.bhk ? `Ask for ${p.bhk} BHK prices on WhatsApp` : 'Ask for prices on WhatsApp',
  } : null
  const chat = chatWhatsAppUrl()
  const ld = [
    breadcrumbJsonLd(cfg.siteUrl, [{ name: 'Home', path: '/' }, { name: 'Projects', path: '/projects' },
      { name: p.place.name, path: placePath(p.place.slug) }, { name: p.h1, path: p.path }]),
    { '@context': 'https://schema.org', '@type': 'ItemList', name: p.h1, numberOfItems: p.rows.length,
      itemListElement: p.rows.map((r) => ({ '@type': 'ListItem', position: r.rank, url: `${cfg.siteUrl}${projectPath(r)}`, name: r.name })) },
    { '@context': 'https://schema.org', '@type': 'FAQPage',
      mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) },
    { '@context': 'https://schema.org', '@type': 'WebPage', name: p.title, url: cfg.siteUrl + p.path,
      ...(p.page_updated ? { dateModified: p.page_updated } : {}) },
  ]
  return (
    <MarketingShell hot={{ area: p.place.slug }} liftChat={!!ask && !!chat}>
      <article className="mx-auto max-w-5xl px-4 py-8 sm:py-12" style={AVASETU_SITE_VARS}>
        {ld.map((x, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />)}
        <nav aria-label="Breadcrumb" className="text-sm text-slate-600">
          <Link href="/projects" className="text-[#0f2340] underline underline-offset-2">Projects</Link>
          <span aria-hidden className="px-1 text-slate-400">/</span>
          <Link href={placePath(p.place.slug)} className="text-[#0f2340] underline underline-offset-2">{p.place.name}</Link>
        </nav>
        <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">{p.h1}</h1>
        {/* the day a listed project's facts last changed (the WebPage dateModified below), else the day the list was worked out */}
        <p className="mt-2 text-sm text-slate-600" data-testid="facet-updated">Updated {longDay(p.page_updated ?? p.as_of)} · from MahaRERA&apos;s records</p>
        <p className="mt-4 max-w-3xl text-lg leading-relaxed text-slate-800" data-testid="facet-answer">{p.answer}</p>
        {p.possession_range && (
          <p className="mt-2 max-w-3xl text-slate-800" data-testid="possession-range">
            Possession dates filed with MahaRERA run from <b>{monthYear(p.possession_range.from)}</b>{p.possession_range.to.slice(0, 7) !== p.possession_range.from.slice(0, 7) && <> to <b>{monthYear(p.possession_range.to)}</b></>}.
          </p>
        )}
        <FacetChips chips={chips} current={p.path} label={`Lists for ${p.place.name}`} />
        {p.glance && <ListGlance g={p.glance} bhk={p.bhk ?? null} asOf={p.as_of} />}

        {cards.length > 0 && (
          <section aria-labelledby="top-title" className="mt-8">
            <h2 id="top-title" className="text-2xl font-bold text-slate-900">Top {cards.length} you can still buy</h2>
            {/* the measure, said where the ranking starts rather than only at the foot of the page (audit 2026-12-11) */}
            <div className="mt-2 rounded-xl border border-slate-200 bg-white p-4 text-sm text-slate-800" data-testid="rank-rule">
              <p className="font-mono text-[11px] uppercase tracking-wider text-[#9a6a0a]">Independent ranking from MahaRERA</p>
              <p className="mt-1">
                Ranked by <b>homes booked in the last 90 days</b>, where two of our readings of MahaRERA show it; else by homes booked
                a month since registration. Only projects with 10 or more homes still open. Towers and phases of one project count once.
                No builder pays to be on it. Each card says which measure ranked it. <a href="#how-title" className="font-semibold text-[#0f2340] underline underline-offset-2">How this list is made</a>
              </p>
            </div>
            <ol className="mt-3 grid list-none gap-4 p-0" data-testid="facet-cards">
              {cards.map((r) => <RankedCard key={r.slug} r={r} />)}
            </ol>
          </section>
        )}

        {top && <Picks p={p} />}

        {top && (
          <>
            <ProjectRail id="launches" title="Just launched" sub="Registered with MahaRERA in the last 12 months" href={launches?.path ?? ''} count={launches?.count ?? 0} rows={launches?.rows ?? []} />
            <ProjectRail id="ready" title={READY_TITLE} sub={READY_SUB} href={ready?.path ?? ''} count={ready?.count ?? 0} rows={ready?.rows ?? []} />
            <ProjectRail id="two-bhk" title="2 BHK, cheapest first" sub="Starting prices we have checked" href={twoBhk?.path ?? ''} count={twoBhk?.count ?? 0} rows={twoBhk?.rows ?? []} />
          </>
        )}

        {rest.length > 0 ? (
          <section aria-labelledby="list-title" className="mt-8">
            <h2 id="list-title" className="text-2xl font-bold text-slate-900">{top
              ? `More projects with homes open (${rest.length})`
              : <span {...(sizeFacts ? factAttrs(p.place.key, `bhk${sizeFacts}.projects`, p.count, p.as_of) : {})}>{p.count} project{p.count === 1 ? '' : 's'}{p.count > p.rows.length ? `, first ${p.rows.length}` : ''}</span>}</h2>
            {sizeFacts && p.rows[0]?.price_from != null && <span hidden {...factAttrs(p.place.key, `bhk${sizeFacts}.from`, p.rows[0].price_from, p.as_of)} />}
            {sizeList ? (
              // the filters are parts of this one address (?budget=1cr), which every copy names as its canonical
              <ListFilter what={`${p.bhk} BHK in ${p.place.name}, Pune`} url={cfg.siteUrl + p.path} whatsapp={chat} total={p.count} ask={ask ?? undefined}
                keys={rest.map((r) => ({ name: r.name, price: r.price_cmp ?? r.price_from ?? null, from: r.completion_now, to: r.possession_to ?? r.completion_now }))}>
                {rest.map((r) => <Row key={r.slug} r={r} priceList ranked={false} bhk={p.bhk} />)}
              </ListFilter>
            ) : (
            <ol className="mt-3 grid list-none gap-3 p-0" data-testid="facet-rows">
              {rest.map((r) => <Row key={r.slug} r={r} priceList={!!p.bhk && p.intent === 'all'} ranked={p.intent === 'top'} />)}
            </ol>
            )}
          </section>
        ) : cards.length > 0 ? null : (
          <p className="mt-8 rounded-xl bg-slate-50 p-4 text-slate-700">No project matches this list in MahaRERA&apos;s records right now.</p>
        )}

        {others.length > 0 && (
          <section aria-labelledby="others-title" className="mt-10" data-testid="facet-others">
            <h2 id="others-title" className="text-xl font-bold text-slate-900">More projects being sold in {p.place.name} ({others.length})</h2>
            <p className="text-sm text-slate-600">We have no checked {p.bhk} BHK price for these, and MahaRERA does not show home sizes, so ask whether they have {p.bhk} BHK homes.</p>
            <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
              {others.map((r) => <li key={r.slug}><RailCard r={r} /></li>)}
            </ul>
          </section>
        )}

        {top && <SoldOut p={p} />}

        {p.changes.length > 0 && (
          <section aria-labelledby="changes-title" className="mt-10">
            <h2 id="changes-title" className="text-xl font-semibold text-slate-900">What changed in the last month</h2>
            <ul className="mt-3 list-none space-y-2 p-0">
              {p.changes.map((c, i) => (
                <li key={i} className="text-slate-800">
                  <span className="text-sm text-slate-500">{longDay(c.at)}:</span>{' '}
                  <Link href={projectPath(c)} className="text-[#0f2340] underline underline-offset-2">{c.text}</Link>{' '}
                  <span className="text-sm text-slate-500">({c.source})</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {p.intent === 'new-launches' && (
          <section aria-labelledby="prelaunch-title" className="mt-10 rounded-2xl border border-slate-200 bg-slate-50 p-4 sm:p-5">
            <h2 id="prelaunch-title" className="text-xl font-semibold text-slate-900">Pre-launch offers in {p.place.name}: what is allowed</h2>
            <p className="mt-2 text-slate-800">
              Under RERA, a builder may not advertise, book or sell homes in a project before it is registered with MahaRERA. A
              &quot;pre-launch&quot; price for an unregistered project has no MahaRERA protection. Every project above is registered: the
              newest ones are where launch prices usually are. Check the MahaRERA number before you pay a booking amount.
            </p>
          </section>
        )}

        <section aria-labelledby="faq-title" className="mt-10">
          <h2 id="faq-title" className="text-xl font-semibold text-slate-900">Questions buyers ask</h2>
          <dl className="mt-3 space-y-4">
            {faq.map((f) => (
              <div key={f.q}>
                <dt className="font-semibold text-slate-900">{f.q}</dt>
                <dd className="mt-1 text-slate-800">{f.a}</dd>
              </div>
            ))}
          </dl>
        </section>

        {nearby.length > 0 && (
          <section aria-labelledby="nearby-title" className="mt-10">
            <h2 id="nearby-title" className="text-xl font-semibold text-slate-900">The same list near {p.place.name}</h2>
            <ul className="mt-3 flex list-none flex-wrap gap-2 p-0">
              {nearby.map((f) => (
                <li key={f.path}>
                  <Link href={f.path} className="inline-flex min-h-[44px] items-center rounded-full border border-slate-300 px-4 text-sm font-semibold text-[#0f2340] no-underline hover:border-[#0f2340]">
                    {placeName(f.place)} ({f.count})
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section aria-labelledby="how-title" className="mt-10">
          <h2 id="how-title" className="text-xl font-semibold text-slate-900">How this list is made</h2>
          <p className="mt-2 text-slate-800">
            {p.bhk ? `Only projects with a ${p.bhk} BHK price (${p.bhk}.5 BHK counts) we have checked in the last 45 days. ` : ''}
            {p.budget_label ? `Only projects with a size whose starting price is ${p.budget_label}, checked in the last 45 days. ` : ''}
            {(p.bhk || p.budget) && p.intent === 'all' ? 'Projects still being sold, cheapest first.' : HOW[p.intent]}{p.possession ? ` Only projects whose filed completion date is in ${p.possession}.` : ''}{p.builder_name ? ` Only projects by ${p.builder_name}.` : ''}{' '}
            Towers and phases of one project count once. From {p.source}, worked out on {longDay(p.as_of)}; each project&apos;s page shows the
            date we read its record. No builder pays to be on this list. This is general information, not investment or legal advice.
          </p>
          <p className="mt-2"><Link href={HOW_PATH} className="font-semibold text-[#0f2340] underline underline-offset-2">How we check every project, and what Avasetu is</Link></p>
        </section>
      </article>
      {/* the plain size list's bar sits with its filters (ListFilter), so its message follows them */}
      {ask && chat && !(sizeList && rest.length > 0) && (
        <ListAskBar href={`${chat}?text=${encodeURIComponent(priceAskMessage(ask.what, cfg.siteUrl + p.path))}`} label={ask.label} />
      )}
    </MarketingShell>
  )
}
