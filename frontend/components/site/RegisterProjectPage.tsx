import React from 'react'
import ListThisProject from '@/components/site/ListThisProject'
import Link from 'next/link'
import AskPrompt from '@/components/site/AskPrompt'
import CallbackButton from '@/components/site/CallbackButton'
import PickButtons from '@/components/site/PickButtons'
import { soonerNearby } from '@/lib/site/projectCompare'
import { comparePath } from '@/lib/site/picks'
import EnquiryForm from '@/components/site/EnquiryForm'
import { NRI_PATH } from '@/lib/site/nri'
import ListingCard from '@/components/site/ListingCard'
import StickyJoinBar from '@/components/marketing/StickyJoinBar'
import { PROJECT_CTA, projectAsks } from '@/lib/site/strings'
import { pageWhatsApp, projectCallUrl, similarWhatsApp } from '@/lib/site/links'
import TrackedLink from '@/components/site/TrackedLink'
import NearbyProjects from '@/components/site/NearbyProjects'
import ProjectRow from '@/components/site/ProjectRow'
import SimilarOptions from '@/components/site/SimilarOptions'
import { jsonLdString } from '@/lib/marketing/seo'
import { projectPlaceCrumb, registerProjectJsonLd, soldAsLine } from '@/lib/site/projectSeo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import type { RegisterProject, PagePrice } from '@/lib/site/register'
import { DateStatusPill } from './CardStatus'
import { dateStatus } from '@/lib/site/dateStatus'
import type { FacetLink } from '@/lib/site/facets'
import ProjectProfile from '@/components/site/ProjectProfile'
import { isPlan, showsPlans } from '@/lib/site/floorPlans'
import GoogleMapsPhotos from '@/components/site/GoogleMapsPhotos'
import { distinctPhotos } from '@/components/site/ProfilePictures'
import CanIAfford from './CanIAfford'
import CostBreakdown from '@/components/site/CostBreakdown'
import PriceBox from '@/components/site/PriceBox'
import PriceIdea, { UsualBands } from '@/components/site/PriceIdea'
import { homeLine, sizeText } from '@/lib/site/homeLine'
import LocationMapSwitch from '@/components/site/LocationMapSwitch'
import AroundProject from '@/components/site/research/AroundProject'
import Fold from '@/components/site/Fold'
import FoldBar from '@/components/site/FoldBar'
import { compareSummary, recordSummary } from '@/lib/site/foldSummaries'
import { CommuteTable } from '@/components/site/research/ResearchBlocks'
import { researchPath } from '@/lib/site/research'
import { commuteFrom } from '@/lib/site/researchPages'
import type { PlaceResearch, ProjectResearch } from '@/lib/site/research'
import { withoutPlacesOfWorship } from '@/lib/site/researchPages'
import ProjectFromAbove from '@/components/site/ProjectFromAbove'
import EsriPastPictures from '@/components/site/EsriPastPictures'
import { datesSaid, esriPastFrom, type EsriPast } from '@/lib/site/esriPast'
import ProjectVideo from '@/components/site/ProjectVideo'
import { forPin, fromRecord } from '@/lib/site/fromAbove'
import ProjectHistory from '@/components/site/ProjectHistory'
import OnTheGround from '@/components/site/OnTheGround'
import { insideAllIn, isCommercial, onAllIn, type Stage } from '@/lib/site/allin'
import { areaCompareOf, areaKindWord, areaName, askedPrices, bhkRange, completionChange, completionPassedOf, displayName, headingName,
  bookedAge, homesOf, longDay, lowestPriceInr, possessionStatus, mainRegistration, monthYear, offerPrice, pagePrice, otherNames, pricesBesideOffer, possessionLabel, possessionOf, priceGap, projectFaq, placePath, soldOutOf, lowRise, unitsFiledPerBuilding,
  STAGE_LABEL, STAGE_NOTE, stageOf, unitWord, unitsSaid, isShops, wholeProject as projectScope,
  complaintsOf, compareStarsOf, landOf, pointsOf, NEARBY_SHOWN, roadsOf, roadsText, sheetFactsOf, starPill, starSentence } from '@/lib/site/register'
import type { AgentVideo, CompareStar, EnrichCheck, Faq, Offer } from '@/lib/site/register'
import { COMPARE_PATH } from '@/lib/site/compareRules'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { watchVideos } from '@/lib/site/projectVideos'
import type { ProfilePicture } from '@/lib/site/profile'
import HomeCards, { type HomeAsk } from '@/components/site/HomeCards'
import { homeTypes, oddRates, type HomeType } from '@/lib/site/homeCards'
import type { PropertyFactsView, PublicListing } from '@/lib/site/types'
import { formatPrice, groupIndian, readableName } from '@/lib/site/format'
import { agentPath } from '@/lib/site/slug'
import { emiFor, OWN_CASH_ALL_IN_NOTE, OWN_CASH_NOTE, ownCash, ownCashAllIn } from '@/lib/site/upfront'
import { projectUpdated, registerAnswer } from '@/lib/site/projectFacts'
import { DETAILS_COMING_PATH, missingDetails, sayList } from '@/lib/site/detailsComing'
import ProjectPoints, { HomeSizes, confirmedSize } from '@/components/site/ProjectPoints'
import { backing, priceHelp, sizeHelp, type Backing, type PriceHelpText } from '@/lib/site/sellerHelp'
import StickySubNav from '@/components/site/StickySubNav'
import { projectPath } from '@/lib/site/paths'
import { numberPromise } from '@/lib/site/promise'
import { PARTNER } from '@/lib/site/team'

/** The agent's offer on the fact sheet, when it says anything (a price or a size): what campaign posts quote. */
function liveOffer(facts: PropertyFactsView | null): Offer | null {
  const o = (facts as unknown as { offer?: Offer } | null)?.offer
  return o && (o.price_inr || o.plot_sqft || o.carpet_sqft || o.bhk) ? o : null
}

const perSqft = (x: number) => `₹${groupIndian(x)}/sq ft`

/** The agent's live offer, first in the price section when there is one: its price sheet is what the agent sells at today. */
/** The agent's own words for buyers (owner, 2026-12-21), said to be theirs and not checked by us. `data-nosnippet`: Google's
 *  snippet of the page stays our own text, never a seller's line. `by` null: our own listing, the Avasetu team's note. */
export function AgentNote({ note, by }: { note: string; by: string | null }) {
  return (
    <figure className="mt-3 rounded-xl border border-amber-200 bg-white p-3" data-testid="agent-note" data-nosnippet>
      <figcaption className="text-sm font-semibold text-slate-800">{by ? `In ${by}'s words` : 'A note from the Avasetu team'}</figcaption>
      <blockquote className="mt-1 whitespace-pre-line text-slate-900">{note}</blockquote>
      {by ? <p className="mt-1 text-xs text-slate-600">What the agent who lists this project says. Ask them to show you on a visit.</p> : null}
    </figure>
  )
}

function OfferBox({ o, numbers, stage, cards = null }: { o: Offer; numbers: PropertyFactsView['numbers']; stage: Stage; cards?: OfferCards | null }) {
  const sheet = o.homes && o.homes.length > 1 ? o.homes : null
  // the Homes block: a card a home type with its plan in place of the table; the hero already says the range and the "from" price
  const homes = sheet && cards ? cards : null
  // the home the headline price is for: its size decides the affordable GST rate, so it is never taken from another home
  const priced = sheet ? sheet.find((h) => h.price_inr === o.price_inr) : null
  const sizes = (sheet || []).map((h) => h.carpet_sqft || 0).filter(Boolean)
  const what = sheet
    ? [bhkRange(sheet), o.property_type ? `${o.property_type}s` : null,
      sizes.length ? `${Math.min(...sizes).toLocaleString('en-IN')} to ${Math.max(...sizes).toLocaleString('en-IN')} sq ft carpet` : null]
      .filter(Boolean).join(' · ')
    : [o.bhk ? `${o.bhk} BHK` : null, o.property_type, o.plot_sqft ? `plot ${o.plot_sqft.toLocaleString('en-IN')} sq ft` : null,
      o.carpet_sqft ? `${o.carpet_sqft.toLocaleString('en-IN')} sq ft carpet` : null].filter(Boolean).join(' · ')
  // a size priced far above the others per sq ft: a note to confirm it (lib/site/homeCards oddRates)
  const odd = oddRates(sheet ?? [])
  const oddRate = (i: number) => odd[i]
  const n = numbers || {}
  const shop = isCommercial(o.property_type)
  // an all-inclusive quote holds the taxes already: the loan, the EMI and the own cash are worked on the agreement value inside it
  const sqftOfPrice = sheet ? priced?.carpet_sqft : o.carpet_sqft
  const inside = o.all_in && o.price_inr ? insideAllIn(o.price_inr, stage, sqftOfPrice, shop) : null
  const base = inside?.lines[0]?.amount ?? null
  const emi = o.all_in ? (base ? emiFor(base) : null) : n.emi
  return (
    <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4" data-testid="offer">
      <h3 className="text-lg font-bold text-slate-900">On offer</h3>
      {o.agent?.name && o.agent.slug !== HOUSE_AGENT ? (
        <p className="mt-1 text-slate-900" data-testid="offer-agent">
          Listed by{' '}
          <Link href={agentPath(o.agent.slug, 'listings/' + o.agent.listing_id)} className="font-semibold underline underline-offset-2">{o.agent.name}</Link>
        </p>
      ) : null}
      {o.agent_note ? <AgentNote note={o.agent_note} by={o.agent?.slug === HOUSE_AGENT ? null : o.agent?.name ?? null} /> : null}
      {o.price_inr && !homes ? <p className="mt-1 text-2xl font-extrabold text-slate-900">{sheet ? 'From ' : ''}{formatPrice(o.price_inr)}</p> : null}
      {what && !homes && <p className="mt-1 text-slate-800">{what}</p>}
      {o.payment_plan ? (
        <p className="mt-2 text-slate-900" data-testid="payment-plan">
          Payment plan: <strong>{o.payment_plan}</strong> <span className="text-sm text-slate-600">(the builder&apos;s plan)</span>
        </p>
      ) : null}
      {homes ? <div className="mt-3"><HomeCards types={homes.types} allIn={!!o.all_in} ask={homes.ask} /></div> : sheet ? (
        <div className="mt-3 overflow-x-auto">
          <table className="block w-full text-left text-sm sm:table sm:min-w-[16rem]" data-testid="price-sheet">
            <thead className="hidden sm:table-header-group">
              <tr className="border-b border-amber-200 text-slate-600">
                <th className="py-1.5 pr-3 font-medium">Home</th>
                <th className="py-1.5 pr-3 font-medium">Carpet area</th>
                <th className="py-1.5 pr-3 font-medium">{o.all_in ? 'Price, all in' : 'Price'}</th>
                <th className="py-1.5 font-medium">Per sq ft</th>
              </tr>
            </thead>
            {/* under sm each size is one row: size, carpet and rate on the left, the price on the right (the same cells, laid out by CSS, so the page holds each price once) */}
            <tbody className="block sm:table-row-group">
              {sheet.map((h, i) => (
                <tr key={i} className="border-b border-amber-100 transition-colors hover:bg-amber-50/70 last:border-0 max-sm:grid max-sm:grid-cols-[1fr_auto] max-sm:gap-x-3 max-sm:py-2.5 max-sm:pr-11">
                  <td className="py-1.5 pr-3 font-semibold text-slate-900 max-sm:col-start-1 max-sm:row-start-1 max-sm:py-0 max-sm:pr-0">
                    {h.label}
                    <a href="#enquire" data-enquiry-note={`Please send the cost breakup for ${h.label}${h.carpet_sqft ? `, ${h.carpet_sqft.toLocaleString('en-IN')} sq ft` : ''}${h.price_inr ? ` at ${formatPrice(h.price_inr)}` : ''}.`}
                      aria-label={`Request a cost breakup for ${h.label}${h.carpet_sqft ? `, ${h.carpet_sqft.toLocaleString('en-IN')} square feet` : ''}${h.price_inr ? ` at ${formatPrice(h.price_inr)}` : ''}`}
                      className="mt-0.5 block min-h-8 text-xs font-semibold text-[#0f2340] underline underline-offset-2">Request cost breakup</a>
                    {oddRate(i) && <span className="block text-xs font-normal text-amber-800" data-testid="price-odd">Priced well above the other sizes per sq ft: ask the agent to confirm it.</span>}
                  </td>
                  <td className="py-1.5 pr-3 text-slate-800 max-sm:col-start-1 max-sm:row-start-2 max-sm:py-0 max-sm:pr-0 max-sm:text-[13px] max-sm:text-slate-600">{h.carpet_sqft ? `${h.carpet_sqft.toLocaleString('en-IN')} sq ft` : '—'}</td>
                  <td className="py-1.5 pr-3 font-semibold text-slate-900 max-sm:col-start-2 max-sm:row-span-3 max-sm:row-start-1 max-sm:self-center max-sm:py-0 max-sm:pr-0 max-sm:text-right max-sm:text-lg">{h.price_inr ? formatPrice(h.price_inr) : '—'}</td>
                  <td className="py-1.5 text-slate-800 max-sm:col-start-1 max-sm:row-start-3 max-sm:py-0 max-sm:text-[13px] max-sm:text-slate-600">{h.price_inr && h.carpet_sqft ? perSqft(Math.round(h.price_inr / h.carpet_sqft)) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      {!sheet && n.price_per_sqft ? <p className="mt-1 text-sm text-slate-800" data-testid="offer-rate">{perSqft(n.price_per_sqft)}</p> : null}
      {n.plot_guntha ? <p className="mt-1 text-sm text-slate-800">Plot of {n.plot_guntha} guntha{n.plot_sqm ? ` (about ${n.plot_sqm} sq.m)` : ''}</p> : null}
      {o.all_in && o.price_inr && o.transaction !== 'rent' ? (
        <p className="mt-2 text-sm text-slate-800" data-testid="offer-all-in">
          {o.homes && o.homes.length > 1 ? 'These prices are' : 'This price is'} <strong>all inclusive</strong>: GST, stamp duty and
          registration are in {o.homes && o.homes.length > 1 ? 'them' : 'it'}, as {o.agent?.name || 'the agent'} quotes.
        </p>
      ) : null}
      <MoneyFold folded={!!homes} what={priced ? `the ${priced.label}` : 'this home'}>
      {o.price_inr && o.transaction !== 'rent' && !shop && (!o.all_in || base) ? (
        <p className="mt-2 text-sm text-slate-800" data-testid="own-cash">
          With a home loan, your own cash{priced ? ` for the ${priced.label}` : ''}: about <strong>{formatPrice(base ? ownCashAllIn(o.price_inr, base) : ownCash(o.price_inr))}</strong>
          <span className="mt-1 block text-xs text-slate-600">{base ? OWN_CASH_ALL_IN_NOTE : OWN_CASH_NOTE}</span>
        </p>
      ) : null}
      {emi && !shop ? (
        <p className="mt-2 text-sm text-slate-800" data-testid="emi">
          EMI, as an example: about <strong>{formatPrice(emi.emi)} a month</strong>
          <span className="mt-1 block text-xs text-slate-600">
            On a {formatPrice(emi.loan)} loan (80% of the {base ? 'agreement value' : 'price'}) at {emi.rate}% for {emi.years} years. Ask your bank for its rate.
          </span>
        </p>
      ) : null}
      {o.price_inr && o.transaction !== 'rent' && !/plot/i.test(o.property_type || '') ? (
        <CostBreakdown price={o.price_inr} stage={stage} sqft={sqftOfPrice} commercial={shop} included={!!o.all_in}
          what={`${priced ? `the ${priced.label}` : shop ? 'this unit' : 'this home'} at ${formatPrice(o.price_inr)}`} />
      ) : null}
      </MoneyFold>
      <p className="mt-2 text-xs text-slate-600">From {o.source || "the agent's listing"}{o.read_at ? `, ${longDay(o.read_at)}` : ''}.</p>
    </div>
  )
}

/** The Homes block's cards for the offer's price sheet: the home types with their plans, and where each card's ask goes. */
export interface OfferCards { types: HomeType[]; ask: HomeAsk }

/** The loan, own cash and all-in lines: open under a single price, folded under the Homes block's cards, where they are the
 *  detail after the choice of home and not the first thing on a phone. */
function MoneyFold({ folded, what, children }: { folded: boolean; what: string; children: React.ReactNode }) {
  if (!folded) return <>{children}</>
  return (
    <details className="mt-3 rounded-xl border border-amber-200 bg-white px-3 py-2" data-testid="offer-money">
      <summary className="min-h-[44px] cursor-pointer py-2 font-semibold text-slate-900">Loan, own cash and what the price holds, for {what}</summary>
      {children}
    </details>
  )
}

const HOUSE_AGENT = process.env.NEXT_PUBLIC_DEFAULT_AGENT_SLUG || 'avasetu'
// enquiries here go to the house account (HOUSE_AGENT), so the team is who gets back to the buyer
export const ASK_NOTE = numberPromise('The Avasetu team')

function Row({ label, value, note }: { label: string; value: React.ReactNode; note?: React.ReactNode }) {
  return (
    <div className="min-w-0 border-b border-slate-200 py-3">
      <dt className="text-sm text-slate-600">{label}</dt>
      <dd className="mt-0.5 text-lg font-semibold text-slate-900">{value}</dd>
      {note && <dd className="mt-0.5 text-xs text-slate-500">{note}</dd>}
    </div>
  )
}

const H2 = 'text-xl font-semibold text-slate-900'
const n = (v: number | null | undefined) => (v == null ? null : v.toLocaleString('en-IN'))
const months = (m: number) => `${m} month${m === 1 ? '' : 's'}`
const km = (x: number) => `${Number.isInteger(x) ? x : x.toFixed(1)} km`
const LINK = 'inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2'

type Source = 'rera' | 'checked' | 'unchecked'

/** Where a block's facts come from: MahaRERA (the regulator's own record), gathered from other sources and checked by us, or not checked. */
function SourceTag({ kind, children }: { kind: Source; children?: React.ReactNode }) {
  const style = kind === 'rera' ? 'bg-emerald-50 text-emerald-800 ring-emerald-200'
    : kind === 'checked' ? 'bg-sky-50 text-sky-800 ring-sky-200' : 'bg-slate-100 text-slate-700 ring-slate-300'
  const text = children ?? (kind === 'rera' ? 'From MahaRERA' : kind === 'checked' ? 'Gathered and checked' : 'Not checked yet')
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style}`}>
      <span aria-hidden>{kind === 'unchecked' ? '?' : '✓'}</span>{text}
    </span>
  )
}

/** A heading with its source tag. `level` 3 and 4 are the parts of a section ("<name> RERA details" holds several). */
function SectionHead({ id, title, kind, tag, level = 2 }: { id: string; title: string; kind?: Source; tag?: React.ReactNode; level?: 2 | 3 | 4 }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      {level === 2 ? <h2 id={id} className={H2}>{title}</h2>
        : level === 3 ? <h3 id={id} className="text-lg font-semibold text-slate-900">{title}</h3>
        : <h4 id={id} className="text-base font-semibold text-slate-900">{title}</h4>}
      {kind && <SourceTag kind={kind}>{tag}</SourceTag>}
    </div>
  )
}

/** One row of the hero's record table: the label on the left, what MahaRERA's record says on the right. */
function RecordRow({ label, value, sub, testId }: { label: string; value: React.ReactNode; sub?: React.ReactNode; testId: string }) {
  return (
    <div className="flex items-start justify-between gap-3 py-2.5" data-testid={testId}>
      <dt className="shrink-0 pt-0.5 text-sm text-slate-300">{label}</dt>
      <dd className="min-w-0 text-right"><span className="block text-base font-bold text-white">{value}</span>{sub && <span className="block text-xs text-slate-300">{sub}</span>}</dd>
    </div>
  )
}

/** "by Goyal Properties · Baner, Pune · 411045" under the name: the builder opens its page and the place its project list, the
 *  two things a buyer reads there and then wants more of. Plain text on an agent's copy of the page (linkless). The builder is
 *  the brand buyers know; the company MahaRERA has (often an SPV such as "Manjari Housing Projects LLP") is in the record's
 *  promoter row, since in the headline it read as a second builder (design review 2026-10-25). */
function HeroLine({ p, where, linkless }: { p: RegisterProject; where: string; linkless: boolean }) {
  // MahaRERA files many builders in capitals; shown as people write the name
  const brand = readableName(p.builder?.name || p.promoter)
  const placeHref = p.pune_place && !linkless ? placePath(p.pune_place.key.replace(/_/g, '-')) : null
  const builderHref = brand && p.builder_slug && !linkless ? `/builders/${p.builder_slug}` : null
  const link = 'text-white underline decoration-white/50 underline-offset-2 hover:decoration-white'
  const parts: React.ReactNode[] = []
  if (brand) parts.push(builderHref ? <>by <Link href={builderHref} className={link}>{brand}</Link></> : `by ${brand}`)
  if (where) parts.push(placeHref ? <Link href={placeHref} className={link} aria-label={`All projects in ${p.pune_place?.name ?? where}`}>{where}</Link> : where)
  if (p.pincode) parts.push(p.pincode)
  return (
    <p className="mt-2 text-base text-slate-100" data-testid="hero-line">
      {parts.map((x, i) => <React.Fragment key={i}>{i > 0 && ' · '}{x}</React.Fragment>)}
    </p>
  )
}

/** The page's opening: the builder's first picture, then name (with its phase), builder, area and registration on a dark band,
 *  the actions, then the price in one box (which home, whose quote, which day) beside MahaRERA's record as a table (2027-01-02,
 *  in place of four tiles that left the price's source and home unsaid). The picture comes
 *  first on phones because a navy card of numbers was all the first screen showed (design review 2026-10-25); it is only ever
 *  the builder's own picture, never an AI illustration standing in for a real one. With no picture (most projects, 2026-10-31),
 *  a street map around the project's pin takes its place with the builder's logo over it (backend areastats/locmap.py,
 *  logos.py), else the logo alone. Over a photo the builder's logo sits in a white badge (owner 2026-11-03). */
function Hero({ p, price, photo, photoCount = 0, linkless = false, closed = false, callback, emi, whatsappAsk, fromAboveYears = null, ctaHidden = false, similarAsk = null, callUrl = null, sqft = null, sizesLine = null, takesInterest = false, priceBy = null, priceHome = null, asks = projectAsks(showsPlans(p)) }: { p: RegisterProject; fromAboveYears?: [number, number] | null; price: { from: string; bhks: string; allIn?: boolean } | null; photo: ProfilePicture | null; photoCount?: number; linkless?: boolean; closed?: boolean
  /** the asks' words, by what the page holds (lib/site/strings projectAsks) */
  asks?: ReturnType<typeof projectAsks>
  /** the price-sheet ask on WhatsApp (lib/site/links pageWhatsApp): when set it is the first button and the form comes after it */
  whatsappAsk?: string | null
  /** the example EMI on the price the chip quotes (homes only): buyers weigh a flat by the monthly payment first */
  emi?: { emi: number; rate: number; years: number } | null
  /** who the "Call me back" button's lead goes to, and what about: the same as the page's enquiry form */
  callback?: { agentSlug: string; agentName: string; topic: string }
  /** hide every "enquire" call to action: the project carries a MahaRERA warning, so the page never pushes an enquiry */
  ctaHidden?: boolean
  /** registered and still on sale: a buyer may express interest in it (the form's third choice) */
  takesInterest?: boolean
  /** the project is 90% or more booked: the WhatsApp ask for similar options nearby, offered beside this project's own ask */
  similarAsk?: string | null
  /** the project pages' Call number as a tel link (lib/site/links projectCallUrl), or null: no Call button */
  callUrl?: string | null
  /** this page's lowest all-in price per sq ft, and the area's middle one, said in the price box (step 3 of docs/plan/phone-project-page.md) */
  /** "2 to 4 BHK · 811 to 1,688 sq ft carpet", from the live price sheet: the sizes the old Homes tile said */
  sizesLine?: string | null
  /** whose price the hero quotes and when we had it, said under the price so a buyer knows before asking (2027-01-02) */
  priceBy?: string | null
  /** which home that price is for ("2 BHK · 759 sq ft carpet"), from the same sheet line or published row as the price */
  priceHome?: string | null
  /** `on`: what the rate is worked on, said when there is no area rate beside it */
  sqft?: { mine: number; area: { place: string; per_sqft: number } | null; on: string } | null }) {
  const tapSlug = callback?.agentSlug ?? HOUSE_AGENT
  const record: { label: string; value: React.ReactNode; sub?: React.ReactNode; id: string }[] = []
  // the agent's live sheet when there is one, else the portals' prices: one price on the page, never both
  const asked = p.plotted ? null : price ?? askedPrices(p)
  // no price of its own: the first box is what the homes are, never a gap or another project's price (2026-12-24)
  const own = asked || p.plotted || p.homes === false ? null : homeLine(p)
  // the whole project's possession and homes (one registration's only when the page is one registration's)
  const possession = possessionOf(p)
  // a filed date already behind us is said as a status, never as if it were still to come (Nirvana Lifecity showed "Mar 2026"
  // in December 2026), with MahaRERA and the day we read it as the source
  const due = possessionStatus(p)
  // a page of one registration says the date's one status in the cards' words (lib/site/dateStatus, audit 2026-12-11); a page
  // of several says its parts' dates instead, since its own record is one part's (CLAUDE.md rule 11)
  const main = projectScope(p) ? null : mainRegistration(p)
  // without the registration day MahaRERA's own extension cannot be told from a move, so no pill then; the record's own
  // `extension_only` (backend) settles it when set
  const ownDates = main && main.details?.registered_on
    ? { now: main.completion_now, first: main.completion_at_registration, registeredOn: main.details.registered_on, ...(main.extension_only ? { monthsLater: 0 } : {}) }
    : null
  if (possession.date || possession.from) {
    record.push({ id: 'chip-possession', label: 'Possession', value: due ? due.value : possessionLabel(p),
      sub: main?.extension_only ? `Builder has not moved it (MahaRERA added ${main.details?.extension_months ?? 4} months)`
        : due ? due.sub : possession.from ? `its parts filed ${monthYear(possession.from)} to ${monthYear(possession.to)}`
        : ownDates && dateStatus(ownDates) ? <DateStatusPill d={ownDates} note={false} className="mt-1" /> : 'completion filed with MahaRERA' })
  }
  const homes = homesOf(p)
  // `sales` comes from the backend already summed over the parts for a page of several registrations
  // the label already says "Booked"; a record of no homes ("0 of 0") says nothing, so it shows no chip
  if (homes.booked != null && homes.of) {
    record.push({ id: 'chip-booked', label: 'Booked', value: `${n(homes.booked)} of ${n(homes.of as number)}`,
      sub: p.sales && p.sales.booked > 0 ? `${n(p.sales.booked)} booked in the last ${p.sales.days} days`
        : homes.across ? homes.across : bookedAge(homes.dated, true) ?? undefined })
  } else if (homes.total) record.push({ id: 'chip-homes', label: isShops(p) ? 'Units' : 'Homes', value: `${n(homes.total)} ${unitsSaid(p)}`, sub: homes.across ?? undefined })
  // the phone's one line of facts under the name: what the price box, sizes and record table say, before the buttons
  const keyFacts = [sizesLine ? null : asked?.bhks || (own ? [own.types, sizeText(own)].filter(Boolean).join(' · ') : null), asked ? `from ${asked.from}` : null,
    due ? `possession ${due.value.replace(/^Was/, 'was')}` : possession.date || possession.from ? `possession ${possessionLabel(p)}` : null].filter(Boolean).join(' · ')
  const stage = stageOf(p)
  const where = p.area ? `${p.area.name}, Pune` : [p.pune_place?.name ?? p.place, p.taluka, 'Pune district'].filter(Boolean).join(', ')
  const shown = displayName(p)
  const heading = headingName(p)
  const area = areaName(p)
  const aka = otherNames(p, [p.name, heading])   // the legal name has its own line
  const legal = p.name.trim().toLowerCase() !== heading.trim().toLowerCase()
  const soldAs = soldAsLine(p)
  const logo = p.builder?.logo ?? null
  const whereMap = photo ? null : p.location_picture ?? null
  return (
    <header id="project-hero" className={`flex flex-col overflow-hidden rounded-3xl bg-[#0f2340] text-white shadow-lg ${photo || logo || whereMap ? 'lg:grid lg:grid-cols-5' : ''}`}>
      {photo && (
        <figure className="order-0 relative m-0 aspect-[39/20] bg-slate-800 lg:order-last lg:col-span-2 lg:aspect-auto lg:h-full" data-testid="hero-photo">
          {/* 210px, not the full width: a phone then takes the 640px copy up to a 3x screen. At 100vw a 1.75x phone asked for 721px, got
              the 1600px picture (112 KB) and drew the page's largest part at 4.2 s (Lighthouse, VJ Indilife, 2026-12-24) */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={photo.small_url || photo.url} srcSet={photo.small_url ? `${photo.small_url} 640w, ${photo.url} 1600w` : undefined}
            sizes="(max-width: 639px) 210px, 1600px" alt={photo.alt || shown} width={photo.width ?? 1600} height={photo.height ?? 1000}
            loading="eager" fetchPriority="high" decoding="async" className="h-full w-full object-cover" />
          <figcaption className="absolute bottom-2 left-2 rounded bg-black/60 px-2 py-0.5 text-xs text-white">
            {photo.credit ? `Photo: ${photo.credit}` : photo.source === 'agent' ? `From ${photo.site}'s listing` : photo.source === 'manual' ? 'Project photo' : <>The builder&apos;s picture</>}
          </figcaption>
          {photoCount > 0 && (
            <a href="#project-photos" aria-label={`View all ${photoCount} project photos`}
              className="absolute bottom-2 right-2 inline-flex min-h-10 items-center rounded-full bg-white/95 px-3 text-sm font-bold text-[#0f2340] shadow hover:bg-white">
              1 / {photoCount} photos
            </a>
          )}
        </figure>
      )}
      {whereMap && (
        // no picture of the project: where it is, drawn around its checked pin, with the builder's logo over it when we have one
        <figure className="order-2 relative m-0 aspect-[16/9] bg-slate-200 lg:order-last lg:col-span-2 lg:aspect-auto lg:h-full lg:min-h-[16rem]" data-testid="hero-map">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={whereMap.url} alt={`Map: where ${heading} is`} width={whereMap.width} height={whereMap.height}
            loading="eager" decoding="async" className="h-full w-full object-cover" />
          {logo && (
            <span className="absolute left-3 top-3 flex h-14 max-w-[55%] items-center rounded-xl bg-white px-3 py-2 shadow" data-testid="hero-map-logo">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={logo.url} alt={`${p.builder?.name ?? 'The builder'} logo`} width={logo.width ?? undefined} height={logo.height ?? undefined}
                className={`max-h-full max-w-full object-contain ${logo.tone === 'light' ? 'rounded bg-[#0f2340] p-1' : ''}`} />
            </span>
          )}
          <figcaption className="sr-only">The project&apos;s position on the map</figcaption>
        </figure>
      )}
      {!photo && !whereMap && logo && (
        // no picture and no map: the builder's logo in the picture's place (owner 2026-10-31, "the page looks empty"); a logo
        // drawn for a dark header sits on the band itself, any other on white
        <figure className={`order-2 relative m-0 flex h-36 items-center justify-center px-8 py-6 lg:order-last lg:col-span-2 lg:h-full lg:min-h-[16rem] ${logo.tone === 'light' ? 'bg-[#16305a]' : 'bg-white'}`} data-testid="hero-logo">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={logo.url} alt={`${p.builder?.name ?? 'The builder'} logo`} width={logo.width ?? undefined} height={logo.height ?? undefined}
            loading="eager" decoding="async" className="max-h-full max-w-full object-contain lg:max-h-28" />
          <figcaption className={`absolute bottom-2 right-2 text-xs ${logo.tone === 'light' ? 'text-slate-300' : 'text-slate-500'}`}>
            The builder&apos;s logo{logo.site ? `, from ${logo.site}` : ''}
          </figcaption>
        </figure>
      )}
      {/* on a phone the first screen is the name, the key facts, the WhatsApp button and the registration, in that order (the price
          and the button sat below the fold on every reference page, 2026-12-05); from md up the order is as written */}
      <div className="order-1 flex flex-col px-5 py-7 sm:px-8 sm:py-9 md:block lg:col-span-3">
      <div className="order-4 mt-4 flex flex-wrap items-center gap-2 md:mt-0">
        {/* the badge says what MahaRERA's record says: a registration it has deregistered, put in abeyance or lists as lapsed is
            never shown as "registered ✓" beside the warning (owner's page review, 2026-12-17) */}
        {p.maharera_status ? (
          <span className="inline-flex items-center gap-1 rounded-full bg-red-500/20 px-3 py-1 text-xs font-semibold text-red-100 ring-1 ring-inset ring-red-300/50" data-testid="regno">
            <span aria-hidden>⚠</span> MahaRERA: {STATUS_WORD[p.maharera_status]} <span className="font-mono font-normal text-slate-200">{p.regno}</span>
          </span>
        ) : (
          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-400/15 px-3 py-1 text-xs font-semibold text-emerald-200 ring-1 ring-inset ring-emerald-300/30" data-testid="regno">
            <span aria-hidden>✓</span> MahaRERA registered <span className="font-mono font-normal text-slate-200">{p.regno}</span>
          </span>
        )}
        {/* the regulator's own record one tap from the claim (an outside link, so agents' copies keep it too) */}
        {p.maharera_url && (
          <a href={p.maharera_url} target="_blank" rel="noopener noreferrer" data-testid="verify-rera"
            className="inline-flex min-h-[32px] items-center rounded-full px-2 text-xs font-semibold text-emerald-200 underline underline-offset-2 hover:text-white">
            Verify on MahaRERA<span aria-hidden>&nbsp;↗</span><span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
        {completionPassedOf(p) && <span className="rounded-full bg-amber-400/20 px-3 py-1 text-xs font-semibold text-amber-200">Completion date passed</span>}
        {/* plain words on the badge; how the stage is worked out (by dates, not a site check) is its title */}
        {stage && stage !== 'passed' && <span className="rounded-full bg-sky-400/20 px-3 py-1 text-xs font-semibold text-sky-100" title={STAGE_NOTE} data-testid="stage">{STAGE_LABEL[stage]}</span>}
        {soldOutOf(p) && <span className="rounded-full bg-rose-400/20 px-3 py-1 text-xs font-semibold text-rose-100">Sold out on MahaRERA</span>}
      </div>
      <h1 className="order-1 text-3xl font-bold tracking-tight sm:text-4xl md:mt-4">{heading}{area && !shown.toLowerCase().includes(area.toLowerCase()) ? `, ${area}` : ''}</h1>
      {sizesLine && <p className="order-2 mt-2 text-base text-slate-200" data-testid="hero-sizes">{sizesLine}</p>}
      {keyFacts && <p className="order-2 mt-2 text-base font-semibold text-amber-200" data-testid="hero-key-facts">{keyFacts}</p>}
      <div className="order-5">
      <ListThisProject regno={p.regno} />
      {legal && <p className="mt-2 text-sm text-slate-300" data-testid="legal-name">Filed on MahaRERA as {p.name}</p>}
      {aka.length > 0 && <p className="mt-1 text-sm text-slate-300" data-testid="aka">Also known as: {aka.join(', ')}</p>}
      {soldAs && <p className="mt-1 text-sm text-slate-300" data-testid="sold-as">{soldAs}</p>}
      {fromAboveYears && (
        <a href="#from-above" className="mt-2 inline-flex min-h-[44px] items-center gap-1 text-sm font-semibold text-amber-300 underline underline-offset-2"
          data-testid="hero-from-above">See the site from above</a>
      )}
      {p.group && (
        <p className="mt-2 text-base text-white" data-testid="group">
          Sold as <span className="font-semibold">{p.group.name}</span>{p.group.tower ? ` (${p.group.tower})` : ''} —{' '}
          {linkless ? <span className="font-semibold text-amber-300">{p.group.towers} towers</span>
            : <Link href={p.group.path} className="inline-flex min-h-[44px] items-center font-semibold text-amber-300 underline underline-offset-2">see all {p.group.towers} towers</Link>}
        </p>
      )}
      <HeroLine p={p} where={where} linkless={linkless} />
      </div>
      {ctaHidden ? null : closed ? (
        <div className="order-3 mt-4 md:mt-6">
          <a href="#same-title" className="inline-flex min-h-[48px] items-center rounded-full bg-amber-400 px-6 font-bold text-slate-900 no-underline" data-testid="see-building">
            See projects still being built nearby
          </a>
        </div>
      ) : (
      <div className="order-3 mt-4 flex flex-wrap items-center gap-2 sm:gap-3 md:mt-6">
        {/* the contact redesign (owner approved 2026-12-18): this project's own WhatsApp ask first, then Call once a number is set,
            then a visit, each reporting its tap with the project; a nearly sold-out page still asks about this project, with
            similar homes as the second ask */}
        {whatsappAsk ? (
          <TrackedLink href={whatsappAsk} target="_blank" rel="noopener noreferrer" data-testid="hero-whatsapp"
            event={similarAsk ? 'whatsapp_click' : 'whatsapp_price_sheet'} agentSlug={tapSlug} listingId={p.slug}
            className="inline-flex min-h-[48px] w-full items-center justify-center rounded-full bg-[#25D366] px-6 sm:w-auto font-bold text-[#053b1a] no-underline">
            {similarAsk ? PROJECT_CTA.askThis : asks.whatsapp}
            <span className="sr-only"> (opens WhatsApp)</span>
          </TrackedLink>
        ) : (
          <a href="#enquire" className="inline-flex min-h-[48px] w-full items-center justify-center rounded-full bg-amber-400 px-4 text-center sm:w-auto sm:px-6 font-bold text-slate-900 no-underline">{asks.today}</a>
        )}
        {callUrl && (
          <TrackedLink href={callUrl} event="call_click" agentSlug={tapSlug} listingId={p.slug} data-testid="hero-call"
            className="inline-flex min-h-[48px] flex-1 items-center justify-center whitespace-nowrap rounded-full px-2 text-sm sm:flex-none sm:px-5 sm:text-base font-semibold text-white no-underline ring-1 ring-inset ring-white/30 hover:bg-white/10">
            {PROJECT_CTA.call}
          </TrackedLink>
        )}
        {/* no number to ring: the owner's Call is a call back (2026-12-18, "its call back") */}
        {callback && !callUrl && <CallbackButton tone="dark" agentSlug={callback.agentSlug} agentName={callback.agentName} topic={callback.topic} projectId={p.slug} />}
        <TrackedLink href="#visit" event="site_visit" agentSlug={tapSlug} listingId={p.slug} data-testid="hero-visit"
          className="inline-flex min-h-[48px] flex-1 items-center justify-center whitespace-nowrap rounded-full px-2 text-sm sm:flex-none sm:px-5 sm:text-base font-semibold text-white no-underline ring-1 ring-inset ring-white/30 hover:bg-white/10">
          {PROJECT_CTA.visit}
        </TrackedLink>
        {takesInterest && (
          <a href="#interest" data-testid="hero-interest"
            className="inline-flex min-h-[48px] flex-1 items-center justify-center whitespace-nowrap rounded-full px-2 text-sm sm:flex-none sm:px-5 sm:text-base font-semibold text-white no-underline ring-1 ring-inset ring-white/30 hover:bg-white/10">
            {PROJECT_CTA.interestChoice}
          </a>
        )}
        {similarAsk && (
          <TrackedLink href={similarAsk} target="_blank" rel="noopener noreferrer" data-testid="hero-similar" event="whatsapp_click"
            agentSlug={tapSlug} listingId={p.slug} className="inline-flex min-h-[44px] items-center font-semibold text-white underline underline-offset-2">
            {isShops(p) ? PROJECT_CTA.similarProjects : PROJECT_CTA.similarHomes}
          </TrackedLink>
        )}
      </div>
      )}
      {/* compare and save, Avasetu's own page only: an agent's copy is theirs (components/site/PickButtons); after the numbers on a phone */}
      {!linkless && !closed && <div className="order-7 mt-4"><PickButtons slug={p.slug} name={heading} dark /></div>}
      {(!!asked || !!own || record.length > 0) && (
        <div className={`order-6 mt-6 grid gap-2 ${(asked || own) && record.length ? 'sm:grid-cols-2' : ''}`} data-testid="hero-facts">
          {(asked || own) && (
            <div className="min-w-0 rounded-xl bg-white/10 px-4 py-3 ring-1 ring-inset ring-white/15" data-testid="price-box">
              {asked ? (
                <div data-testid="chip-price">
                  <p className="text-xs text-slate-300">{asked.allIn ? 'Price, all in' : 'Price'}</p>
                  <p className="mt-0.5 text-2xl font-bold text-white">from {asked.from}</p>
                  {priceHome && <p className="text-sm text-slate-100" data-testid="hero-price-home">{priceHome}</p>}
                  {priceBy && <p className="mt-1 text-xs text-slate-300" data-testid="hero-price-by">{priceBy}</p>}
                  {emi && <p className="mt-2 text-sm text-slate-100"><span title={`80% loan at ${emi.rate}% for ${emi.years} years; ask your bank for its rate`} data-testid="hero-emi">EMI about {formatPrice(emi.emi)} a month</span></p>}
                </div>
              ) : own && (
                <div data-testid="chip-types">
                  <p className="text-xs text-slate-300">Home types</p>
                  <p className="mt-0.5 text-lg font-bold text-white">{own.types || sizeText(own)}</p>
                  {own.types && sizeText(own, true) && <p className="text-xs text-slate-300">{sizeText(own, true)}</p>}
                </div>
              )}
              {sqft && sqft.mine > 0 && (
                <p className="mt-1 text-sm text-slate-100" data-testid="chip-sqft">
                  ₹{groupIndian(sqft.mine)} per sq ft<span className="text-slate-300"> · {sqft.area ? `${sqft.area.place}: ₹${groupIndian(sqft.area.per_sqft)}` : sqft.on}</span>
                </p>
              )}
            </div>
          )}
          {record.length > 0 && (
            <div className="min-w-0 rounded-xl bg-white/10 px-4 py-3 ring-1 ring-inset ring-white/15" data-testid="record-box">
              <p className="text-xs text-slate-300">From the MahaRERA record</p>
              <dl className="mt-1 divide-y divide-white/15">
                {record.map((r) => <RecordRow key={r.id} testId={r.id} label={r.label} value={r.value} sub={r.sub} />)}
              </dl>
            </div>
          )}
        </div>
      )}
      </div>
    </header>
  )
}

/** The way from a published price to the buyer's own: one panel in the hero's colours, so the section ends on what we do for them
 *  and not on a footnote. What it promises comes from what stands behind the page (lib/site/sellerHelp). */
function PriceHelp({ help }: { help: PriceHelpText | null }) {
  if (!help) return null
  return (
    <div className="rounded-2xl bg-[var(--site-primary,#0f2340)] p-4 text-white sm:flex sm:items-center sm:justify-between sm:gap-4 sm:p-5" data-testid="price-help">
      <div className="min-w-0">
        <p className="font-bold">{help.title}</p>
        <p className="mt-1 text-sm text-slate-200">{help.body}</p>
      </div>
      <a href="#enquire" className="mt-3 inline-flex min-h-[48px] shrink-0 items-center rounded-full bg-amber-400 px-6 font-bold text-slate-900 no-underline sm:mt-0" data-testid="ask-offer">
        {help.action}
      </a>
    </div>
  )
}

/** The example EMI on the lowest published price, worked out as the agent's offer card does (lib/site/upfront emiFor). Homes only:
 *  shops and offices are bought with other loans. */
function PublishedEmi({ p, stage }: { p: RegisterProject; stage: Stage }) {
  if (p.homes === false) return null
  const rows = (p.prices?.rows ?? []).filter((r) => r.from_inr > 0)
  if (!rows.length) return null
  const low = rows.reduce((a, r) => (r.from_inr < a.from_inr ? r : a))
  // an all-inclusive price holds the taxes: the bank lends on the agreement value inside it (2026-11-30)
  const base = low.all_in ? insideAllIn(low.from_inr, stage, low.sqft)?.lines[0]?.amount ?? null : low.from_inr
  const e = base ? emiFor(base) : null
  if (!e) return null
  return (
    <p className="text-sm text-slate-800" data-testid="published-emi">
      EMI on the lowest price, as an example: about <strong>{formatPrice(e.emi)} a month</strong>
      <span className="mt-1 block text-xs text-slate-600">
        On a {formatPrice(e.loan)} loan (80% of {low.all_in ? `about ${formatPrice(base!)}, the agreement value inside ${formatPrice(low.from_inr)}` : formatPrice(low.from_inr)}) at {e.rate}% for {e.years} years. Ask your bank for its rate.
      </span>
    </p>
  )
}

/** Prices and sizes ("<name> price"): the agent's offer first when there is one (the page's one price), else the published asked
 *  prices per home size, then the rough price guide (sizes one site prices, the area's usual bands); the area's ₹ per sq ft
 *  beside them, then what the buyer gets by asking. */
function PricesSection({ p, shown, offer, priced, numbers, stage, help, lists, cards = null, afford = null }: {
  p: RegisterProject; shown: string; offer: Offer | null; priced: boolean; numbers: PropertyFactsView['numbers']; stage: Stage
  help: PriceHelpText | null; lists: FacetLink[]; cards?: OfferCards | null
  afford?: React.ComponentProps<typeof CanIAfford> | null
}) {
  const rows = !priced && (p.prices?.rows ?? []).length > 0
  const besides = priced ? pricesBesideOffer(p.prices, offer) : null
  const rate = p.area_rate && p.area_rate.per_sqft > 0 ? p.area_rate : null
  // the rounded price idea only where no offer is the page's one price
  const idea = !offer && !priced && p.price_idea && (p.price_idea.rows.length || p.price_idea.area.length) ? p.price_idea : null
  // with no price of its own the section opens on the project's own homes, and what other projects ask comes last, under its own
  // heading: VJ Indilife's page led with Wakad's 2 BHK prices while every home in it is a studio (2026-12-24)
  const unpriced = !offer && !priced && !rows
  const own = unpriced && p.homes !== false ? homeLine(p) : null
  if (!offer && !rows && !rate && !idea && !own) return null
  const place = idea?.place ?? rate?.place ?? null
  const areaRate = rate && (
    <p className="rounded-xl bg-slate-50 px-3 py-2 text-sm text-slate-800" data-testid="area-rate">
      <span className="font-semibold">{rate.place} middle rate {perSqft(rate.per_sqft)}</span>, all inclusive, across {rate.projects} projects
      <span className="block text-xs text-slate-600">The middle asking price per sq ft of other projects in {rate.place}, with GST, stamp duty and registration in.</span>
    </p>
  )
  // said where the doubt arises, with the date: a price we read weeks ago is not today's (owner 2026-12-27)
  const checked = offer ? offer.read_at : rows ? p.prices?.read_at : idea?.rows.length ? idea.read_at : null
  return (
    <section aria-labelledby="prices-title" data-testid="prices-section">
      <SectionHead id="prices-title" title={cards ? 'Homes and prices' : own ? 'Homes and price' : 'Price'} />
      <div className="mt-3 space-y-4">
        {(offer || rows || !!idea?.rows.length) && (
          <p className="text-sm text-slate-700" data-testid="price-checked">
            Prices change.{checked ? ` Last checked ${longDay(checked)}.` : ''}{' '}
            <a href="#enquire" data-enquiry-note="Please send today's price." className="inline-block py-1 font-semibold text-[#0f2340] underline underline-offset-2">Get today&apos;s price</a>
          </p>
        )}
        {offer && <OfferBox o={offer} numbers={numbers} stage={stage} cards={cards} />}
        {!priced && <PriceBox prices={p.prices} stage={stage}>{!offer && rows && <PublishedEmi p={p} stage={stage} />}</PriceBox>}
        {besides && (
          <div data-testid="prices-beside-offer">
            <h3 className="mb-2 text-base font-semibold text-slate-900">Other home sizes in {shown}</h3>
            <PriceBox prices={besides} stage={stage} />
          </div>
        )}
        {own && (
          <div className="rounded-2xl border border-slate-200 bg-white p-4" data-testid="own-homes">
            <p className="text-lg font-bold text-slate-900">{[own.types, sizeText(own, true)].filter(Boolean).join(' · ')}</p>
            <p className="mt-1 text-sm text-slate-600">The homes in {shown}.</p>
          </div>
        )}
        {!offer && !rows && !idea?.rows.length && <p className="text-slate-800">No price for {shown} is published yet.</p>}
        {afford && <CanIAfford {...afford} />}
        {idea && <PriceIdea idea={unpriced ? { ...idea, area: [] } : idea} shown={shown} lists={lists} />}
        {!unpriced && areaRate}
        {/* each card asks for its home's price: "Want this at today's price?" under them asked a fourth time */}
        {!cards && <PriceHelp help={help} />}
        {unpriced && place && (!!idea?.area.length || areaRate) && (
          <div className="space-y-3 pt-2" data-testid="area-prices">
            <h3 className="text-base font-semibold text-slate-900">What other projects in {place} ask</h3>
            <p className="text-sm text-slate-600">These are {place}&apos;s prices, not {shown}&apos;s.</p>
            {idea?.place && <UsualBands place={idea.place} rows={idea.area} lists={lists} others />}
            {areaRate}
          </div>
        )}
      </div>
    </section>
  )
}

type Near = { label: string; name: string; km: number }

/** A place's name as comparable text, so "EON IT Park" in Nearby and "EON IT Park, Kharadi" in the commute table are one place. */
const hubKey = (name: string) => name.toLowerCase().replace(/,.*$/, '').replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim()

/** The roads on the plot's boundaries as the builder filed them with MahaRERA, widest first. Never called the approach road: a
 *  boundary road is what the sheet says, not how you reach the gate. */
function PlotRoadsRow({ p }: { p: RegisterProject }) {
  const r = roadsOf(p)
  if (!r) return null
  return (
    <dl className="mt-1" data-testid="plot-roads">
      <Row label="Roads at the plot" value={roadsText(r)}
        note={`From the plot's boundaries filed with MahaRERA${r.scope === 'registration' && r.regno ? ` for registration ${r.regno}` : ''}.`} />
    </dl>
  )
}

/** "<name> location": the map around the position we checked against the pincode (without one, a map search by name and area,
 *  marked as not checked), then what is nearby. */
function LocationSection({ p, shown, nearby, sources, esriPast = null, around = null, placeName = 'Pune' }: { p: RegisterProject; shown: string; nearby: Near[]; sources: { name: string; url: string }[]; esriPast?: EsriPast | null; around?: Around | null; placeName?: string }) {
  const m = p.map
  // one list of distances: the road times to the work hubs (research's commute block) sit under the map, and the straight-line
  // "Nearby" list keeps only what the table does not name (hospital, college, station). On Pristine O2 World EON IT Park read 1.6, 4
  // and 1.7 km in three lists (2026-12-20). A project with no commute research keeps its Nearby list whole.
  const research = around?.project ?? null
  const commute = research?.blocks?.commute?.rows?.length ? research.blocks.commute : null
  const hubs = (commute?.rows ?? []).map((r) => hubKey(r.hub))
  if (commute) nearby = nearby.filter((x) => !hubs.some((h) => h && (hubKey(x.name).includes(h) || h.includes(hubKey(x.name)))) && !/industrial|\bit park\b|work/i.test(x.label))
  const where = [p.name, p.area?.name ?? p.place, 'Pune', p.pincode].filter(Boolean).join(', ')
  let src: string, link: string
  if (m) {
    const d = 0.01
    const bbox = [m.lon - d, m.lat - d, m.lon + d, m.lat + d].map((x) => x.toFixed(5)).join(',')
    src = `https://www.openstreetmap.org/export/embed.html?bbox=${bbox}&layer=mapnik&marker=${m.lat.toFixed(5)},${m.lon.toFixed(5)}`
    link = `https://www.openstreetmap.org/?mlat=${m.lat.toFixed(5)}&mlon=${m.lon.toFixed(5)}#map=15/${m.lat.toFixed(5)}/${m.lon.toFixed(5)}`
  } else {
    src = `https://maps.google.com/maps?q=${encodeURIComponent(where)}&z=14&output=embed`
    link = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(where)}`
  }
  // no straight-line "Work hubs" list (spec Part 3, 2026-12-18): it measured from the pin while Commute's road times measure from the
  // place's centre, so the two disagreed on the same page; Commute and "Work nearby" below keep the hubs
  return (
    <section aria-labelledby="map-title">
      {/* a tag only for a position we checked: without one the map below says it is a search by name, and a "?" badge on every
          such page read as an unfinished template (2026-11-20) */}
      <SectionHead id="map-title" title="Location" kind={m ? 'checked' : undefined} tag={m ? 'Position checked' : undefined} />
      {m ? (
        <LocationMapSwitch lat={m.lat} lon={m.lon} shown={shown} osmSrc={src} osmLink={link} picture={p.location_picture ?? null} />
      ) : (
        <iframe title={`Map around ${p.name}`} src={src} loading="lazy" referrerPolicy="no-referrer-when-downgrade"
          className="mt-3 h-64 w-full rounded-xl border border-slate-200 sm:h-80" />
      )}
      <p className="mt-2 text-xs text-slate-500">
        {m && p.map_from === 'google' ? "The project's pin on Google Maps, checked against its MahaRERA name and pincode."
          : m ? "Approximate area from OpenStreetMap, checked to be near the project's pincode; not the exact plot."
          : 'A map search by name.'}{' '}
        <a href={link} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">Open the map<span className="sr-only"> (opens in a new tab)</span></a>
      </p>
      <PlotRoadsRow p={p} />
      {commute && research && (
        <div className="mt-4">
          <CommuteTable b={commute} from={commuteFrom(commute, placeName)} heading="By road, 9 am"
            more={around?.pages?.commute ? { href: researchPath(research.place, 'commute'), label: `Commute from ${placeName}` } : null} />
        </div>
      )}
      {/* a page with no timeline from space still gets the sharp past pictures at its checked pin (areastats.esripast) */}
      {m && esriPast && (
        <Fold level={3} testId="esri-fold" className="mt-4" title="Satellite pictures, year by year" action="See the pictures" summary={`Taken in ${datesSaid(esriPast.shots)}, up close at the map pin`}>
          <EsriPastPictures past={esriPast} lat={m.lat} lon={m.lon} name={shown} centredOn="the project's map pin" ringM={100} className="" />
        </Fold>
      )}
      {nearby.length > 0 && (
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          {/* min-w-0 on both columns: a grid item is otherwise as wide as its longest unbroken line, and one long place name
              pushed the distances off a phone's screen and widened the whole page (with it the fixed WhatsApp bar), 2026-12-06 */}
          {nearby.length > 0 && (
            <div className="min-w-0" data-testid="nearby-col">
              <h3 className="text-base font-semibold text-slate-900">Nearby{commute ? <span className="font-normal text-slate-500"> (straight line)</span> : null}</h3>
              <ul className="mt-2 list-none space-y-2 p-0" data-testid="nearby">
                {nearby.slice(0, 8).map((x) => (
                  <li key={x.label + x.name} className="flex items-baseline justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2 text-sm">
                    <span className="min-w-0"><span className="text-slate-600">{x.label}</span><span className="block break-words font-semibold text-slate-900">{x.name}</span></span>
                    <span className="whitespace-nowrap font-semibold text-slate-900">{km(x.km)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
      {nearby.length > 0 && (
        <p className="mt-2 text-xs text-slate-500" data-testid="distance-note">
          Straight-line distances; the drive is longer.
          {sources.length > 0 && <> Places:{' '}
            {sources.map((s, i) => (
              <React.Fragment key={s.url}>
                {i > 0 && ' and '}
                {/openstreetmap/i.test(s.name) ? '© ' : ''}
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{s.name}</a>
              </React.Fragment>
            ))}.</>}
        </p>
      )}
    </section>
  )
}

/** True when the agent's price sheet gives each home's carpet area: the sheet is then the page's one statement of sizes, as it
 *  is of prices. A list of sizes from other sites under it said 729 sq ft beside the sheet's 730 and 875 to 1,250 beside 890 to
 *  1,234 (outside review of Godrej Ivara, 2026-11-20): two answers to one question. */
export function sheetSizes(o: Offer | null | undefined): boolean {
  return !!o && (!!o.carpet_sqft || (o.homes ?? []).some((h) => !!h.carpet_sqft))
}

const CHECK_KEYS = ['maharera_general', 'buildings', 'places', 'text'] as const
const CHECK_NAMES: Record<string, string> = { maharera_general: 'Dates and homes booked', buildings: 'Buildings and wings',
  places: 'Location and nearby', text: 'Description' }

/** Where the price, size and highlight facts were read: said once here, so the blocks above read as ours and not as notes on other
 *  sites. It stays in the page's text for search and for anyone who wants to check. */
function readSources(p: RegisterProject, offer: Offer | null): { label: string; kind: Source; note: string }[] {
  const rows: { label: string; kind: Source; note: string }[] = []
  const when = (at?: string | null) => (at ? ` (${longDay(at)})` : '')
  if (offer) rows.push({ label: 'Price', kind: 'checked', note: `The agent's price sheet${when(offer.read_at)}` })
  else if (p.prices?.rows.length) rows.push({ label: 'Prices', kind: 'checked', note: `The builder's site, or two property sites that agree${when(p.prices.read_at)}` })
  if (!offer && p.price_idea?.rows.length) rows.push({ label: 'Rough price guide', kind: 'checked', note: `An asking price seen on one site, rounded and checked against the area${when(p.price_idea.read_at)}` })
  if (!sheetSizes(offer) && p.home_sizes?.some(confirmedSize)) rows.push({ label: 'Home sizes', kind: 'checked', note: "The builder's site, or two property sites that agree" })
  if (p.profile?.highlights.length) rows.push({ label: 'Project facts and amenities', kind: 'checked', note: `The builder's site and property sites, which can be wrong: where they differ from MahaRERA, MahaRERA counts${when(p.profile.read_at)}` })
  if (p.web_facts?.facts.length) rows.push({ label: 'More about the project', kind: 'checked', note: `The builder's site, or two property sites that agree${when(p.web_facts.read_at)}` })
  return rows
}

/** Every check behind the page: what came from MahaRERA, what we gathered elsewhere and checked, and what is still waiting. */
function Checks({ p, offer }: { p: RegisterProject; offer: Offer | null }) {
  const byKey = Object.fromEntries((p.checks ?? []).map((c) => [c.key, c])) as Record<string, EnrichCheck | undefined>
  const rows: { label: string; kind: Source; note: string }[] = [
    { label: 'Registration, promoter, pincode', kind: 'rera', note: p.listed_or_updated ? `MahaRERA listing, updated ${longDay(p.listed_or_updated)}` : 'MahaRERA listing' },
  ]
  for (const key of CHECK_KEYS) {
    const c = byKey[key]
    const label = key === 'maharera_general' && unitWord(p) === 'units' ? 'Dates and units booked' : CHECK_NAMES[key]
    const fromRera = key === 'maharera_general' || key === 'buildings'
    // the date only: the check's own note ("regno matches", "within 15 km of the pincode") is our working, the same words on
    // every page, and told a buyer nothing (own-text measure 2026-11-19)
    // dates and bookings the page already shows from MahaRERA's record, before our own check reached the page: said as MahaRERA's
    // with the day we read it, not "Not checked yet" beside the dates it states (Alapshree, 2026-12-19)
    if (!c && key === 'maharera_general' && p.details_read_at) rows.push({ label, kind: 'rera', note: `MahaRERA record, read ${longDay(p.details_read_at)}` })
    else if (!c) rows.push({ label, kind: 'unchecked', note: 'Still checking' })
    else rows.push({ label, kind: c.ok ? (fromRera ? 'rera' : 'checked') : 'unchecked',
      note: c.ok ? (c.at ? `Checked ${longDay(c.at)}` : 'Checked') : 'Still checking' })
  }
  rows.push(...readSources(p, offer))
  return (
    <details className="rounded-2xl border border-slate-200 bg-white p-4 sm:p-5" data-testid="checks">
      <summary className="min-h-[44px] cursor-pointer py-2 font-semibold text-slate-900">Sources</summary>
      <ul className="mt-3 list-none space-y-3 p-0">
        {rows.map((r) => (
          <li key={r.label}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-medium text-slate-900">{r.label}</span>
              <SourceTag kind={r.kind} />
            </div>
            <p className="mt-0.5 text-xs text-slate-600">{r.note}</p>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** 'Check before you book': the weak points the record shows, each with what to ask (backend areastats/cautions.py). */
/** MahaRERA's own warning, led at the top of the page: the registration is deregistered, lapsed or in abeyance.
 *  States only what MahaRERA's record says, with the date we read it and a link, and tells the buyer to confirm before booking. */
/** The status a flagged registration's hero badge names, as MahaRERA's record puts it. */
const STATUS_WORD: Record<NonNullable<RegisterProject['maharera_status']>, string> = {
  deregistered: 'deregistered', abeyance: 'in abeyance', lapsed: 'lapsed',
}

function StatusWarning({ p }: { p: RegisterProject }) {
  if (!p.maharera_status) return null
  const headline = p.maharera_status === 'deregistered'
    ? 'MahaRERA has deregistered this project.'
    : p.maharera_status === 'abeyance'
      ? 'MahaRERA has put this project in abeyance (its registration is on hold).'
      : 'MahaRERA lists this registration as lapsed.'
  return (
    <div role="alert" data-testid="maharera-status" className="mb-6 rounded-2xl border-2 border-red-300 bg-red-50 p-4 text-slate-900">
      <p className="flex items-start gap-2 text-lg font-bold text-red-800">
        <span aria-hidden>⚠</span><span>{headline}</span>
      </p>
      <p className="mt-2 text-sm text-slate-800">
        This is what MahaRERA&apos;s public record showed{p.status_read_at ? ` when we read it on ${longDay(p.status_read_at)}` : ''}.
        A deregistered, lapsed or paused registration is a serious warning: do not pay anything before you confirm the current status with
        MahaRERA and the builder.
      </p>
      {p.maharera_url && (
        <a href={p.maharera_url} target="_blank" rel="noopener noreferrer" data-testid="status-rera"
          className="mt-3 inline-flex min-h-[44px] items-center font-semibold text-red-800 underline underline-offset-2">
          Open this project on MahaRERA<span className="sr-only"> (opens in a new tab)</span>
        </a>
      )}
    </div>
  )
}

function Cautions({ p }: { p: RegisterProject }) {
  const rows = p.cautions ?? []
  if (!rows.length) return null
  const web = rows.some((c) => c.source === 'web')
  return (
    <div role="group" aria-labelledby="cautions-title" data-testid="cautions">
      <SectionHead id="cautions-title" title="Check before you book" kind={web ? 'checked' : 'rera'} level={3}
        tag={web ? 'From MahaRERA and checked sites' : 'From MahaRERA'} />
      <ul className="mt-3 list-none space-y-2 p-0">
        {rows.map((c) => (
          <li key={c.key} className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-slate-800">
            <span aria-hidden className="font-bold text-amber-700">!</span><span>{c.text}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function BuildingsTable({ p }: { p: RegisterProject }) {
  const rows = p.buildings ?? []
  if (!rows.length) return null
  const units = unitsFiledPerBuilding(p)   // villas are filed with no units per building: a column of zeros says nothing
  const shops = isShops(p)   // and a "Homes" column of zeros on shops and offices reads as homes
  return (
    <div role="group" aria-labelledby="buildings-title">
      <SectionHead id="buildings-title" title="Buildings" kind="rera" level={4} />
      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr><th className="px-3 py-2 font-semibold">Building</th><th className="px-3 py-2 font-semibold">Floors</th>
              {units && <>{!shops && <th className="px-3 py-2 font-semibold">Homes</th>}<th className="px-3 py-2 font-semibold">{shops ? 'Shops and offices' : 'Other'}</th></>}</tr>
          </thead>
          <tbody>
            {rows.map((b, i) => (
              <tr key={i} className="border-t border-slate-200">
                <td className="px-3 py-2 font-semibold text-slate-900">{[b.name, b.wing].filter(Boolean).join(', ') || `Building ${i + 1}`}</td>
                <td className="px-3 py-2">{n(b.floors) ?? '-'}</td>
                {units && <>{!shops && <td className="px-3 py-2">{n(b.units_residential) ?? '-'}</td>}
                <td className="px-3 py-2">{n(b.units_other) ?? '-'}</td></>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-slate-500">As filed with MahaRERA (sanctioned floors){units ? '' : '; no unit count is filed per building'}.</p>
    </div>
  )
}

/** One project that MahaRERA holds tower by tower or phase by phase: every registration, each with its own dates and bookings. */
function TowersTable({ p }: { p: RegisterProject }) {
  const rows = p.towers ?? []
  if (rows.length < 2) return null
  const total = rows.reduce((s, t) => s + (t.units_total ?? 0), 0)
  const sold = rows.every((t) => t.units_booked != null) ? rows.reduce((s, t) => s + (t.units_booked ?? 0), 0) : null
  return (
    <div role="group" aria-labelledby="towers-title" data-testid="towers">
      <SectionHead id="towers-title" title={`Towers and phases (${rows.length} registrations)`} kind="rera" level={4} />
      <p className="mt-2 text-slate-800">
        MahaRERA holds {displayName(p)} as {rows.length} registrations.
        {total > 0 && <> Together they list {n(total)} {unitsSaid(p)}{sold != null ? `, ${n(sold)} booked` : ''}.</>}
      </p>
      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-200">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr><th className="px-3 py-2 font-semibold">Registration</th><th className="px-3 py-2 font-semibold">Completion filed</th><th className="px-3 py-2 font-semibold">Booked</th></tr>
          </thead>
          <tbody>
            {rows.map((t) => (
              <tr key={t.regno} className="border-t border-slate-200 align-top">
                <td className="px-3 py-2">
                  <span className="block font-semibold text-slate-900">{t.name}</span>
                  {t.maharera_url ? <a href={t.maharera_url} target="_blank" rel="noopener noreferrer" className="font-mono text-xs text-[#0f2340] underline underline-offset-2">{t.regno}<span className="sr-only"> (opens in a new tab)</span></a>
                    : <span className="font-mono text-xs text-slate-600">{t.regno}</span>}
                </td>
                <td className="px-3 py-2">{t.completion_now ? longDay(t.completion_now) : '-'}
                  {t.completion_at_registration && t.completion_now && t.completion_at_registration !== t.completion_now &&
                    <span className="block text-xs text-slate-500">at registration {longDay(t.completion_at_registration)}</span>}</td>
                <td className="px-3 py-2">{t.units_total ? (t.units_booked != null ? `${n(t.units_booked)} of ${n(t.units_total)}` : `${n(t.units_total)} ${unitsSaid(p)}`) : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-xs text-slate-500">Each row is its own MahaRERA registration, as filed.</p>
    </div>
  )
}

/** The tower and building tables, folded: long on a big project and the numbers a buyer checks last, so the page stays short on a
 *  phone (design review 2026-10-25: 15,700 px). Folded content is still in the page, so search engines read it. */
function TowerByTower({ p }: { p: RegisterProject }) {
  const towers = (p.towers ?? []).length >= 2
  const buildings = (p.buildings ?? []).length > 0
  if (!towers && !buildings) return null
  return (
    <details className="overflow-hidden rounded-2xl border border-slate-200 bg-white" data-testid="tower-by-tower">
      <summary className="block cursor-pointer list-none px-4 py-3 text-slate-900 sm:px-5 [&::-webkit-details-marker]:hidden">
        <h3 className="m-0 text-lg font-semibold">{lowRise(p) ? 'Building by building' : 'Tower by tower'}</h3>
        <span className="block text-sm text-slate-600">
          {[towers ? `${p.towers!.length} registrations` : null, buildings ? `${p.buildings!.length} building${p.buildings!.length === 1 ? '' : 's'}` : null].filter(Boolean).join(', ')}
        </span>
        <FoldBar action={towers ? 'See every registration' : 'See every building'} />
      </summary>
      <div className="space-y-8 border-t border-slate-200 p-4 sm:p-5">
        <TowersTable p={p} />
        <BuildingsTable p={p} />
      </div>
    </details>
  )
}

/** This project beside the other projects still being built in its area (backend pages.area_compare): the share booked and the
 *  filed date move. Each record on MahaRERA or a portal stands alone; set side by side they say what no single record does. A
 *  part shows only when the backend had enough projects to compare with. No ₹ per sq ft comparison: sites mix carpet and super
 *  built-up areas, so a gap may be only the measure (owner 2026-11-03). */
function AreaCompare({ p, shown }: { p: RegisterProject; shown: string }) {
  const c = areaCompareOf(p)
  if (!c || !(c.booked || c.moved)) return null
  return (
    <div role="group" aria-labelledby="compare-area-title" data-testid="area-compare">
      <SectionHead id="compare-area-title" title={`Beside other ${c.place} projects`} kind="checked" tag="Worked out by Avasetu" level={3} />
      <dl className="mt-1 grid gap-x-6 sm:grid-cols-2">
        {c.booked && <Row label="Homes booked" value={`${c.booked.pct}%`}
          note={`The middle of ${n(c.booked.projects)} ${c.place} projects registered within a year of it: ${c.booked.area_pct}%.`} />}
        {c.moved && <Row label="Completion date" value={c.moved.months > 0 ? `Moved ${months(c.moved.months)} later` : 'Not moved by the builder'}
          note={`${n(c.moved.area_moved)} of ${n(c.moved.area_with_dates)} ${c.place} projects being built moved theirs 3 months or more.`} />}
      </dl>
      <p className="mt-2 text-xs text-slate-500" data-testid="area-compare-note">
        From MahaRERA records{p.details_read_at ? ` read ${longDay(p.details_read_at)}` : ''}.
        {c.booked ? " Homes booked are the builders' own quarterly counts." : ''}
        {c.moved ? " Dates net of MahaRERA's August 2026 order." : ''}
      </p>
    </div>
  )
}

/** The builder's track record from the MahaRERA records we hold: how many of their projects moved the completion date. */
function BuilderRecord({ p, linkless = false }: { p: RegisterProject; linkless?: boolean }) {
  const b = p.builder
  if (!b || !b.count) return null
  const others = b.projects.filter((x) => !x.this)
  return (
    <div role="group" aria-labelledby="builder-title">
      <SectionHead id="builder-title" title={`${readableName(b.name)}: track record`} kind="rera" tag="From MahaRERA records" level={3} />
      <p className="mt-2 text-slate-800">
        {readableName(b.name)} has {b.count} project{b.count === 1 ? '' : 's'} in our MahaRERA register for Pune.
        {/* with too few dated projects there is no record to state, so nothing is said (the same sentence was on 2 in 3 pages) */}
        {b.record_ok ? <> {b.moved_later} of {b.with_dates} with both dates moved the completion date 3 months or more later{b.avg_months_later ? `, by ${months(b.avg_months_later)} on average` : ''}.</> : null}
      </p>
      {others.length > 0 && (
        <ul className="mt-3 space-y-1 p-0">
          {others.map((x) => (
            <li key={x.regno} className="list-none">
              {x.slug && !linkless ? <Link href={projectPath(x)} className={LINK}>{x.name}</Link>
                : <span className="font-semibold text-slate-900">{x.name}</span>}
              <span className="ml-2 text-sm text-slate-600">
                {x.completion_now ? `completion filed ${longDay(x.completion_now)}` : x.regno}
                {x.months_later ? `, moved ${months(x.months_later)} later` : ''}
              </span>
            </li>
          ))}
        </ul>
      )}
      {p.builder_slug && b.count > 1 && !linkless && (
        <p className="mt-2"><Link href={`/builders/${p.builder_slug}`} className={LINK}>All {b.count} projects by {readableName(b.name)} in Pune</Link></p>
      )}
    </div>
  )
}

/** Each kept agent video's watch page by its key (the first video of a project is at /video, lib/site/projectVideos). */
function videoPaths(page: string, shown: string, offer?: Offer | null): Record<string, string> {
  const watch = watchVideos(page, shown, offer?.main_video, offer?.agent_videos)
  return Object.fromEntries((offer?.agent_videos ?? []).map((a) => [a.key, watch.find((w) => w.video.url === a.url)?.path ?? '']))
}

/** Sample-flat videos under the pictures. Each plays our own copy when we keep one (propertyfacts agentvideos.py, owner
 *  2026-11-20: so Google credits this page), with its poster and a link to its watch page; else straight from the agent's website,
 *  where nothing downloads until a buyer presses play beyond the first frame (#t=0.1 with preload=metadata). Videos the agent
 *  uploaded in Studio show once we keep them. */
/** The agent's sample-flat videos the page plays: from their website (https .mp4 only), then the ones uploaded to us. */
function sampleVideos(videos: { url: string; label: string }[], kept: AgentVideo[]) {
  const bySource = new Map(kept.map((k) => [k.source, k]))
  const fromSite = videos.filter((v) => /^https:\/\/[^/\s]+\/\S+\.mp4$/i.test(v.url)).slice(0, 6)
    .map((v) => ({ label: v.label, site: v.url, own: bySource.get(v.url) }))
  const uploaded = kept.filter((k) => !fromSite.some((v) => v.site === k.source)).map((k) => ({ label: k.label, site: null, own: k }))
  return [...fromSite, ...uploaded]
}

function Videos({ videos, kept, paths, name, agent }: {
  videos: { url: string; label: string }[]; kept: AgentVideo[]; paths: Record<string, string>; name: string; agent: string | null
}) {
  const shown = sampleVideos(videos, kept)
  if (!shown.length) return null
  return (
    <section aria-labelledby="videos-title" className="mt-4 max-sm:contents" data-testid="videos">
      {/* on a phone the sample videos and the project video are one swipe row (the Video section's wrapper), each card a narrow player: two full-height players were two screens */}
      <h3 id="videos-title" className="text-lg font-semibold text-slate-900 max-sm:sr-only">{shown.length > 1 ? 'Sample flat videos' : 'Sample flat video'}</h3>
      <ul className="mt-3 grid list-none gap-4 p-0 max-sm:contents sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((v) => (
          <li key={v.own?.url ?? v.site} className="max-sm:w-[62%] max-sm:shrink-0 max-sm:snap-start">
            <figure className="m-0">
              {v.own ? (
                // eslint-disable-next-line jsx-a11y/media-has-caption
                <video controls playsInline preload="none" poster={v.own.poster ?? undefined} src={v.own.url}
                  className="aspect-[9/16] max-h-[55vh] w-full rounded-2xl bg-black object-contain sm:aspect-video sm:max-h-[70vh]" />
              ) : (
                // eslint-disable-next-line jsx-a11y/media-has-caption
                <video controls playsInline preload="metadata" src={v.site + '#t=0.1'} className="aspect-[9/16] max-h-[55vh] w-full rounded-2xl bg-black object-contain sm:aspect-video sm:max-h-[70vh]" />
              )}
              <figcaption className="mt-1 text-sm text-slate-700">{v.label || 'Video'}{agent ? <span className="text-slate-500"> · from {agent}</span> : null}
                {v.own && paths[v.own.key] ? <> · <a href={paths[v.own.key]} className="font-semibold text-[#0f2340] underline underline-offset-2">Watch</a></> : null}
              </figcaption>
            </figure>
          </li>
        ))}
      </ul>
    </section>
  )
}


/** Said beside a count the sites give for the whole marketed project, next to MahaRERA's count for this registration, so five
 *  towers and two buildings do not read as a contradiction. */
const WHOLE_PROJECT = 'whole project'

/** "<name> possession date": the completion date filed with MahaRERA and how it changed since registration. MahaRERA's 2026
 *  blanket extension is the regulator's, so when it is the only change the date is never said to have moved. */
function Possession({ p, shown }: { p: RegisterProject; shown: string }) {
  const change = completionChange(p)
  const main = mainRegistration(p)
  if (!main.completion_now || !change) {
    return <p className="mt-3 text-sm text-slate-600">We are still reading this project&apos;s details from MahaRERA; this page fills in by itself.</p>
  }
  const movedMonths = main.details?.completion_moved_months
  // a project in several registrations has a filed date for each: the span leads, then the main registration's date and its moves
  const span = possessionOf(p)
  const whole = projectScope(p)
  return (
    <div role="group" aria-labelledby="possession-title" data-testid="possession">
      <SectionHead id="possession-title" title="Possession date" level={3} />
      <p className="mt-2 text-2xl font-bold text-slate-900">{span.from ? `${longDay(span.from)} to ${longDay(span.to)}` : longDay(span.date ?? main.completion_now)}</p>
      {span.from && whole && <p className="mt-1 text-slate-800">The completion dates filed with MahaRERA for its {whole.registrations} registrations; each is in the table of towers and phases below.</p>}
      <p className="mt-1 text-slate-800">
        {whole ? <>For {p.regno}: {longDay(main.completion_now)}. </> : null}
        {change.kind === 'extension' ? <>Completion date filed with MahaRERA. At registration: {longDay(change.from)}. Builder has not moved it (MahaRERA added {change.months ?? 'an unspecified number of'} months).</>
          : change.kind === 'moved' ? <>Completion date filed with MahaRERA. At registration: {longDay(change.from)}.
            {movedMonths ? ` Moved ${months(movedMonths)} later` : ' Moved later'}
            {change.extension ? `, ${change.extension} of them by MahaRERA's August 2026 order for most projects.` : '.'}</>
          : change.kind === 'same' ? <>Completion date filed with MahaRERA. Not moved since registration.</>
          : <>Completion date filed with MahaRERA.</>}
      </p>
      <ComplaintsLine p={p} />
      {completionPassedOf(p) && <p className="mt-3 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">The filed completion date has passed. Ask for the occupancy certificate (OC) before you book.</p>}
      {/* said where the filed date moved or passed, where it matters; on every page it was the same line 700 times */}
      {(change.kind === 'moved' || completionPassedOf(p)) && <p className="mt-2 text-xs text-slate-500">Ask for the possession date in writing in your agreement for sale.</p>}
    </div>
  )
}

/** Buyers' complaints on MahaRERA (counts, never names), only while the switch is on (COMPLAINTS_SHOWN, off for now). */
function ComplaintsLine({ p }: { p: RegisterProject }) {
  const c = complaintsOf(p)
  if (!c || !c.count) return null
  // the counted registration's own date and number: another registration's complaints were printed under this page's (2026-12-22)
  const registered = c.registered_on
  const parts = [`${n(c.decided)} decided`, `${n(c.heard)} being heard`, ...(c.other ? [`${n(c.other)} other`] : [])].join(', ')
  return (
    <p className="mt-2 text-slate-800" data-testid="complaints">
      Complaints on MahaRERA: {n(c.count)} by buyers{registered ? ` since ${longDay(registered)}` : ''}
      {c.booked != null ? `, against ${n(c.booked)} ${unitsSaid(p)} booked` : ''}: {parts}.
      {c.scope === 'registration' ? ` For registration ${c.regno ?? p.regno}.` : ''}
    </p>
  )
}

const STAR = '10,1.5 12.5,7.2 18.6,7.7 14,11.8 15.4,17.8 10,14.6 4.6,17.8 6,11.8 1.4,7.7 7.5,7.2'

/** Five small stars, `filled` of them in the brand's navy. Hidden from screen readers: the figure and the sentence beside it say
 *  what they show. */
function Meter({ filled }: { filled: number }) {
  return (
    <svg aria-hidden="true" focusable="false" width="90" height="18" viewBox="0 0 100 20" className="shrink-0" data-filled={filled}>
      {[0, 1, 2, 3, 4].map((i) => (
        <polygon key={i} points={STAR} transform={`translate(${i * 20} 0)`} fill={i < filled ? '#0f2340' : '#cbd5e1'} />
      ))}
    </svg>
  )
}

function CompareRow({ r, place }: { r: CompareStar; place: string }) {
  const pill = starPill(r)
  const said = starSentence(r, place)
  return (
    <div className="min-w-0 border-b border-slate-200 py-3" data-testid="compare-row" data-key={r.key}>
      <dt className="text-sm text-slate-600">{r.label}</dt>
      <dd className="mt-0.5 grid grid-cols-[1fr_auto] items-baseline gap-x-3">
        <span className="text-lg font-semibold text-slate-900">{r.value_text}</span>
        {r.stars != null ? <Meter filled={r.stars} />
          : pill ? <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-700 ring-1 ring-inset ring-slate-300">{pill}</span>
          : <span />}
      </dd>
      {said && <dd className="mt-0.5 text-sm text-slate-700">{said}</dd>}
      {r.area_median_text && <dd className="mt-0.5 text-xs text-slate-500">{r.area_median_text}</dd>}
    </div>
  )
}

/** "How it compares": the project beside the other projects in its place, one MahaRERA measure a row, by one rule written once on
 *  /about (lib/site/compareRules). The stars are a picture of the sentence beside them; the page never calls them a rating, and
 *  there is no overall mark and no structured-data rating (self-serving reviews). */
function CompareStarsBlock({ p }: { p: RegisterProject }) {
  const c = compareStarsOf(p)
  if (!c) return null
  // a row with no figure to show (no sheet, not every registration read) is left out
  const rows = c.rows.filter((r) => r.value_text)
  return (
    <Fold testId="compare-stars" headingId="how-it-compares" title={`How it compares with other ${c.place} projects`} action="See the comparison" summary={compareSummary({ ...c, rows })}
      className="scroll-mt-32">
      <p><SourceTag kind="checked">Worked out by Avasetu</SourceTag></p>
      {c.scope === 'registration' && c.regno && <p className="mt-1 text-sm text-slate-600">For registration {c.regno}.</p>}
      <dl className="mt-2">
        {rows.map((r) => <CompareRow key={r.key} r={r} place={c.place} />)}
      </dl>
      <p className="mt-2 text-xs text-slate-500">
        Compared on {longDay(c.read_on)} among {c.place} projects in our MahaRERA register.{' '}
        <a href={COMPARE_PATH} className={LINK}>How we compare</a>
      </p>
    </Fold>
  )
}

const AUTHORITIES: [RegExp, string][] = [[/pune metropolitan region development/i, 'PMRDA'], [/pimpri[\s-]*chinchwad/i, 'PCMC'],
  [/pune municipal corporation/i, 'PMC']]

/** "PMRDA" for "Pune Metropolitan Region Development Authority", with the long name as the note; else the name as filed. */
function authorityName(a: string): { short: string; long: string | null } {
  const hit = AUTHORITIES.find(([re]) => re.test(a))
  return hit ? { short: hit[1], long: a } : { short: a, long: null }
}

/** The facts read off the MahaRERA sheets ("Court cases" first), each said as the backend words it, with when it was read and
 *  the MahaRERA page to check it on. */
function SheetFacts({ p }: { p: RegisterProject }) {
  return (
    <>
      {sheetFactsOf(p).map((f) => (
        <div key={f.key} role="group" aria-labelledby={`fact-${f.key}`} data-testid={`fact-${f.key}`}>
          <SectionHead id={`fact-${f.key}`} title={f.title} kind="rera" tag={f.read_on ? `From MahaRERA, read ${longDay(f.read_on)}` : 'From MahaRERA'} level={3} />
          <p className="mt-2 text-slate-800">{f.text}</p>
          {f.url && <p className="mt-1"><a href={f.url} target="_blank" rel="noopener noreferrer" className={LINK}>Check it on MahaRERA<span className="sr-only"> (opens in a new tab)</span></a></p>}
        </div>
      ))}
    </>
  )
}

/** "Land and open space": the land sheet the builder filed on MahaRERA. For a project in several registrations it is the whole
 *  project's only when every registration has a sheet; else it names the one registration it is for. */
function LandOpenSpace({ p }: { p: RegisterProject }) {
  const l = landOf(p)
  if (!l) return null
  const sqft = (sqm: number) => n(Math.round(sqm * 10.7639))
  const several = !!projectScope(p) || l.registrations > 1
  const auth = l.authority ? authorityName(l.authority) : null
  const a = l.area
  return (
    <div role="group" aria-labelledby="land-title" data-testid="land-open-space">
      <SectionHead id="land-title" title="Land and open space" kind="rera" tag={`From MahaRERA, read ${longDay(l.read_on)}`} level={3} />
      {several && (
        <p className="mt-2 text-slate-800" data-testid="land-scope">
          {l.scope === 'project' ? 'For the whole project, as the builder filed it on MahaRERA.'
            : `For registration ${l.regno ?? p.regno}, one of the project's ${l.registrations}.`}
        </p>
      )}
      <dl className="mt-1 grid gap-x-6 sm:grid-cols-2">
        <Row label="Land" value={`${n(l.land_sqm)} m² (${n(l.land_acres)} acres)`}
          note={l.layout_sqm && l.layout_sqm > l.land_sqm ? `Part of an approved layout of ${n(l.layout_sqm)} m².` : undefined} />
        {l.open_space_sqm != null && <Row label="Open space for residents" value={`${n(l.open_space_sqm)} m²`}
          note={[l.open_space_pct != null ? `${n(l.open_space_pct)}% of the land` : null,
            l.open_space_per_home_sqm != null ? `${n(l.open_space_per_home_sqm)} m² (${n(l.open_space_per_home_sqft) ?? sqft(l.open_space_per_home_sqm)} sq ft) a home` : null]
            .filter(Boolean).join('; ').replace(/.$/, '$&.') || undefined} />}
        {l.open_space_sqm == null && l.open_space_filed_zero && <Row label="Open space for residents" value="The filed sheet shows 0"
          note="Ask the builder how much open space the layout has, and where." />}
        {l.homes_per_acre != null && <Row label="Homes per acre" value={n(l.homes_per_acre)}
          note={l.homes ? `${n(l.homes)} homes on ${n(l.land_acres)} acres.` : undefined} />}
        {l.built_up_sqm != null && <Row label="Built-up area" value={`${n(l.built_up_sqm)} m²`}
          note={l.built_over_land != null ? `${n(l.built_over_land)} times the land.` : undefined} />}
        {auth && <Row label="Planning authority" value={auth.short} note={auth.long ?? undefined} />}
      </dl>
      {!isShops(p) && a && (a.open_space_per_home_sqm != null || a.homes_per_acre != null) && (
        <p className="mt-2 text-xs text-slate-500" data-testid="land-area-median">
          The middle {a.place} project with a land sheet: {[a.open_space_per_home_sqm != null ? `${n(a.open_space_per_home_sqm)} m² a home` : null,
            a.homes_per_acre != null ? `${n(a.homes_per_acre)} homes an acre` : null].filter(Boolean).join(', ')} ({n(a.projects)} projects).
        </p>
      )}
    </div>
  )
}

/** "Checked by us" ("<name> RERA details"): one section for the MahaRERA record, the possession date, the checks, the cautions,
 *  tower by tower, what the builder's and property sites say and the builder's track record. It used to be six blocks saying the
 *  same dates and counts (design review 2026-10-25, docs/plan/project-page-v2.md): each fact is said here once. */
function RecordSection({ p, shown, facts, linkless = false }: { p: RegisterProject; shown: string; facts: PropertyFactsView | null; linkless?: boolean }) {
  // MahaRERA's figures here are the page's own registration's; the whole project's homes come from homesOf
  const main = mainRegistration(p)
  const whole = projectScope(p)
  const homes = homesOf(p)
  const mixedBookings = whole?.mixed_counted ? whole.mixed_unit_bookings ?? null : p.mixed_unit_bookings ?? null
  const d = main.details
  const web = (p.web_facts?.facts ?? []).filter((f) => f.text)
  const webTowers = web.find((f) => f.key === 'towers')
  const webHomes = web.find((f) => f.key === 'homes_total')
  // a whole-project count sits beside MahaRERA's; a count about this registration is MahaRERA's to give, so it is not said twice
  const towersNote = d?.towers && webTowers?.scope === 'project' ? `${webTowers.text} in the ${WHOLE_PROJECT}` : null
  const units = d?.units_total ?? main.units_total
  const homesNote = units && webHomes?.scope === 'project' ? `${webHomes.text} in the ${WHOLE_PROJECT}` : null
  // the "Units" row is there only for the split, or when bookings are not; the whole project's homes go beside whichever shows
  const unitsRow = !!(d?.units_total && (d.units_other || !main.units_total))
  const merged = new Set<string>([...(d?.towers && webTowers ? ['towers'] : []), ...(units && webHomes ? ['homes_total'] : [])])
  // MahaRERA's land sheet says the land and the open space: the sites' figures for them are not said beside it (the backend
  // drops them too)
  const land = landOf(p)
  if (land) merged.add('land_acres')
  if (land?.open_space_sqm != null || land?.open_space_pct != null) merged.add('open_space_pct')
  const rest = web.filter((f) => !merged.has(f.key))
  const stars = compareStarsOf(p)
  const projectType = facts?.maharera?.project_type
  const registeredOn = d?.registered_on ?? facts?.maharera?.registered_on
  return (
    <div className="space-y-4">
      {/* "How it compares" leads the record when a row has stars, in place of the area comparison it covers; a fold of its own */}
      {stars && <CompareStarsBlock p={p} />}
      <Fold testId="record" headingId="facts-title" title="MahaRERA record" action="See the full record" summary={recordSummary(p, facts)}>
      <p><SourceTag kind="rera">{p.details_read_at ? `From MahaRERA, read ${longDay(p.details_read_at)}` : 'From MahaRERA'}</SourceTag></p>
      <div className="mt-3 space-y-8">
        <Possession p={p} shown={shown} />
        <ProjectHistory p={p} shown={shown} />
        {!stars && <AreaCompare p={p} shown={shown} />}
        <div role="group" aria-labelledby="record-title">
          <h3 id="record-title" className="text-lg font-semibold text-slate-900">The record</h3>
          <dl className="mt-1 grid gap-x-6 sm:grid-cols-2">
            {homes.total ? <Row label={unitWord(p) === 'units' ? 'Units booked' : 'Homes booked'} value={homes.booked != null ? `${n(homes.booked)} of ${n(homes.of as number)}` : mixedBookings?.booked_counted ? `Home-only count not reported (${n(homes.total)} homes)` : `Not reported (${n(homes.total)} ${unitWord(p)})`}
              note={[homes.booked != null ? bookedAge(homes.dated) : null,
                whole && homes.across ? `${homes.across.charAt(0).toUpperCase()}${homes.across.slice(1)}.` : null,
                whole && main.units_total ? `${p.regno} alone: ${main.units_booked != null ? `${n(main.units_booked)} of ` : ''}${n(main.units_total)}.` : null,
                !unitsRow && homesNote ? `${homesNote}.` : null].filter(Boolean).join(' ') || undefined} /> : null}
            {mixedBookings && <Row label="Units booked (combined)"
              value={mixedBookings.units_booked != null && mixedBookings.booked_of != null
                ? `${n(mixedBookings.units_booked)} of ${n(mixedBookings.booked_of)} units`
                : 'Combined booking count not reported'}
              note={[
                'Combined homes and shops or offices; MahaRERA does not separate home bookings.',
                mixedBookings.scope === 'project'
                  ? `Count reported for ${mixedBookings.booked_counted} of ${mixedBookings.registrations} registrations.`
                  : `MahaRERA registration ${p.regno}.`,
                mixedBookings.read_on ? `Record read ${longDay(mixedBookings.read_on)}.` : null,
                mixedBookings.booked_dated ? bookedAge(mixedBookings.booked_dated) : null,
              ].filter(Boolean).join(' ')} />}
            {d?.towers ? <Row label={lowRise(p) ? 'Buildings' : 'Towers'} value={`${n(d.towers)} in this registration`}
              note={[d.max_floors ? (lowRise(p) ? `Low-rise: none taller than ${d.max_floors} floor${d.max_floors === 1 ? '' : 's'}.` : `The tallest has ${d.max_floors} floors.`) : null,
                towersNote ? `${towersNote}.` : null].filter(Boolean).join(' ') || undefined} /> : null}
            {/* the total is in "Homes booked" already: a row of its own only for the split, or when bookings are not there */}
            {unitsRow && d?.units_total ? <Row label="Units" value={n(d.units_total)}
              note={[d.units_other ? isShops(p) ? `${n(d.units_other)} shops or offices.` : `${n(d.units_residential ?? d.units_total - d.units_other)} homes, ${n(d.units_other)} shops or offices.` : null,
                homesNote ? `${homesNote}.` : null].filter(Boolean).join(' ') || undefined} /> : null}
            {registeredOn && <Row label="Registered on" value={longDay(registeredOn)} />}
            <Row label={whole ? 'Main MahaRERA registration' : 'MahaRERA registration'} value={p.regno} note={p.listed_or_updated ? `Listed or updated on MahaRERA ${longDay(p.listed_or_updated)}.` : undefined} />
            {p.promoter && <Row label="Promoter (builder)" value={readableName(p.promoter)} />}
            {projectType && <Row label="Project type" value={projectType} />}
            {p.pincode && <Row label="Pincode" value={p.pincode} />}
          </dl>
          {p.maharera_url && (
            <p className="mt-2"><a href={p.maharera_url} target="_blank" rel="noopener noreferrer" className={LINK}>Open the MahaRERA record<span className="sr-only"> (opens in a new tab)</span></a></p>
          )}
        </div>
        <SheetFacts p={p} />
        <LandOpenSpace p={p} />
        <TowerByTower p={p} />
        {rest.length > 0 && (
          <div role="group" aria-labelledby="web-facts-title" data-testid="web-facts">
            <SectionHead id="web-facts-title" title="More about the project" kind="checked" level={3} />
            <dl className="mt-3 grid gap-3 sm:grid-cols-2">
              {rest.map((f) => (
                <div key={f.key} className="rounded-2xl border border-slate-200 bg-white p-4">
                  <dt className="text-sm text-slate-600">{f.label}{f.scope === 'project' ? `, ${WHOLE_PROJECT}` : ''}</dt>
                  <dd className="mt-1 text-lg font-bold text-slate-900">{f.text}</dd>
                </div>
              ))}
            </dl>
            {p.web_facts?.read_at && <p className="mt-2 text-xs text-slate-600">Last checked {longDay(p.web_facts.read_at)}. MahaRERA counts where they differ.</p>}
          </div>
        )}
        <BuilderRecord p={p} linkless={linkless} />
      </div>
      </Fold>
    </div>
  )
}

function FaqBox({ faq }: { faq: Faq[] }) {
  if (!faq.length) return null
  return (
    <section aria-labelledby="faq-title">
      <h2 id="faq-title" className={H2}>FAQ</h2>
      <div className="mt-3 space-y-2">
        {faq.map((f) => (
          <details key={f.q} className="rounded-xl border border-slate-200 bg-white p-3">
            <summary className="min-h-[44px] cursor-pointer py-2 font-semibold text-slate-900">{f.q}</summary>
            <p className="mt-1 text-slate-800">{f.a}</p>
          </details>
        ))}
      </div>
    </section>
  )
}

/** Avasetu's own page for a MahaRERA project, in the order a buyer asks (docs/plan/project-page-v2.md): the hero, one answer,
 *  pictures, prices and sizes, floor plans, location, amenities, the model's words about the project, what we checked, other
 *  projects nearby, questions and the forms. Each fact is said once, with its source and date. */
/** The agent whose listing this page is (their own site's listing page, inside their SiteShell): enquiries go to them, the page
 *  takes their colours, and the way back is their home. Without it the page is Avasetu's /projects page. */
export interface Seller {
  slug: string
  name: string
  home: string
  listingId: string
  /** the agent's other live listings, same area first: "More from <agent>" takes the place of other projects (owner
   *  2026-10-30: on an agent's page they sell their own homes, so it links nowhere else) */
  others?: PublicListing[]
  /** the listing's own pictures, in the agent's order: shown when the kept facts carry none for it (a project with no facts
   *  record yet, or one whose record has no offer: VTP Aurelia, Yashoda East Rise, 2026-10-30) */
  photos?: string[]
}

/** What the neighbourhood research measured around the project (lib/site/research.ts), and which of its place's research pages
 *  are worth linking. Absent on an agent's copy of the page and when nothing is measured yet. */
export interface Around { project: ProjectResearch | null; pages?: PlaceResearch['pages'] | null }

export default function RegisterProjectPage({ p, siteUrl, facts, lists = [], whatsappUrl, seller, around = null, afterHero = null }: { p: RegisterProject; siteUrl: string; facts: PropertyFactsView | null; lists?: FacetLink[]; whatsappUrl?: string | null; seller?: Seller; around?: Around | null
  /** what the page shows right under its hero: the hot projects banner on Avasetu's page, which above the hero advertised another
   *  project before this one (2026-12-05) */
  afterHero?: React.ReactNode }) {
  // the site from above (the daily pass, areastats.fromabove), only while the checked pin is where the pictures were taken
  const fromAboveView = forPin(fromRecord(p.from_above, p.slug, projectPath(p)), p.map)
  // Esri's sharp past pictures at the checked pin (areastats.esripast): in the from-space section, else under the location map
  const esriPast = p.map ? esriPastFrom(p.esri_past) : null
  const url = `${siteUrl}${projectPath(p)}`
  // the WhatsApp ask names this project; on an agent's listing page (seller) the agent's form stays first
  const plans = showsPlans(p)
  const asks = projectAsks(plans)
  const waAsk = pageWhatsApp(whatsappUrl, displayName(p), p.slug, url, plans)
  const leadSlug = seller?.slug ?? HOUSE_AGENT
  const leadName = seller?.name ?? 'Avasetu'
  const askNote = seller ? numberPromise(seller.name) : ASK_NOTE
  const shown = displayName(p)
  // GST is added only while MahaRERA's completion date is ahead; past it (or not yet read) the OC decides, so the page asks
  const filed = possessionOf(p)
  const stage: Stage = (filed.date || filed.from) && !completionPassedOf(p) ? 'building' : 'completion_passed'
  // the Pune place page listing this project's neighbours (every Pune district project has one)
  const placeName = p.pune_place?.name ?? null
  const placeHref = p.pune_place ? placePath(p.pune_place.key.replace(/_/g, '-')) : null
  const crumb = projectPlaceCrumb(p)
  // the same copies the gallery keeps (a render saved twice shows once), so the hero's picture is the one the gallery skips
  const offer = (facts as unknown as { offer?: Offer } | null)?.offer
  // the listing agent's photos come first (owner 2026-10-30: the agent sells it), then the builder's
  const kept = offer?.agent && offer.agent.slug !== HOUSE_AGENT ? (offer.photos ?? []) : []
  const pics = kept.length ? kept : (seller?.photos ?? []).map((url) => ({ url, small_url: null as string | null, width: null, height: null }))
  const listed: ProfilePicture[] = pics.map((x, i) => ({ url: x.url, small_url: x.small_url ?? null, width: x.width ?? null, height: x.height ?? null, alt: `${shown}, picture ${i + 1}`,
    site: (kept.length ? offer?.agent?.name : seller?.name) ?? null, page_url: null, source: 'agent' as const }))
  // a floor plan is never the hero or in the gallery (owner 2026-12-24): the backend sends the owner's in profile.plans, this is
  // the last check
  const profilePhotos = distinctPhotos(p.profile?.photos ?? []).filter((x) => ['builder', 'manual'].includes(x.source ?? 'builder') && !!x.url
    && !isPlan(x))
  const ownPhotos = seller ? [...listed, ...profilePhotos] : [...profilePhotos.filter((x) => x.source === 'manual'), ...listed,
    ...profilePhotos.filter((x) => x.source !== 'manual')]
  // the hero's picture: the first one; the gallery below starts from the next, so it is not shown twice
  const heroPhoto = ownPhotos[0] ?? null
  // one photo list the hero's count and the gallery's "See all" both read: the copies the gallery keeps (a render saved twice
  // shows once), never an AI drawing
  const pagePhotos = distinctPhotos(ownPhotos).filter((x) => x.source !== 'ai')
  // what the page has, decided once for the section bar and the sections it points at: no bar item leads to an empty section
  const has = {
    photos: pagePhotos.filter((x) => x.url !== heroPhoto?.url).length > 0,
    plans: !!(p.profile?.plans?.length || p.plans_3d?.items?.length),
    brochure: !!p.profile?.brochure,
  }
  const gallery = listed.length || profilePhotos.length ? { read_at: null, highlights: [], plans: [], ...p.profile, photos: ownPhotos } : p.profile
  // places of worship never go in the list (owner 2026-11-28: no religion on our pages); the backend drops them too
  const nearby = withoutPlacesOfWorship((facts as unknown as { nearby?: Near[] } | null)?.nearby ?? [])
  // the agent's live price sheet is the page's one price: the hero quotes it and the portals' prices are not shown beside it
  // ... unless a size the agent does not sell is published lower: then the page's "from" is that one, on our own page only
  const price = p.plotted && !seller ? null : seller ? offerPrice(offer) : pagePrice(p, offer)
  const lower = !!price && 'asked' in price && !!price.asked
  // whose price it is: the selling agent's sheet, else a published one (an agent's own copy of the page is theirs throughout)
  const priceDay = price && !lower ? offer?.read_at : lower ? (price as PagePrice).on : askedPrices(p)?.on
  const priceBy = seller || p.plotted ? null
    : [price && !lower ? `Price from ${offer?.agent?.name ? `${offer.agent.name}'s` : "the agent's"} listing` : 'Published price',
      priceDay ? `${price && !lower ? 'dated' : 'checked'} ${longDay(priceDay)}` : null].filter(Boolean).join(', ')
  // the lowest price the page quotes: the hero's example EMI and the neighbours' "starts ₹20 L lower" are both from it
  const myLow = lowestPriceInr(p, price)
  // an all-inclusive offer's EMI is on the agreement value inside it, as the offer box says
  const lowAllIn = price ? !!price.allIn : !!askedPrices(p)?.allIn
  // the size of the home the lowest price is for: it decides the 1% affordable GST, as in the price section (Ritzz City's hero said
  // ₹24,501 a month on 5% while its price section said ₹25,408 on 1%, 2026-12-01)
  const lowSqft = lower ? (price as PagePrice).sqft ?? null : price
    ? (offer?.homes ?? []).find((h) => h.price_inr === offer?.price_inr)?.carpet_sqft ?? offer?.carpet_sqft ?? null
    : (p.prices?.rows ?? []).filter((r) => r.from_inr === myLow).map((r) => r.sqft ?? null)[0] ?? null
  const heroBase = lowAllIn && myLow ? insideAllIn(myLow, stage, lowSqft, !lower && isCommercial(offer?.property_type))?.lines[0]?.amount ?? null : myLow
  // this page's lowest price on the all-inclusive footing, for the nearby cards' "starts lower" (as backend pagefacts.all_in)
  const myCmp = myLow ? onAllIn(myLow, lowAllIn) : null
  // the home the price is for, off the same sheet line or published row as the price, so one home's price never sits beside
  // another's size; a published size says its kind, since sites mix carpet and saleable area
  const lowRow = lower
    ? (pricesBesideOffer(p.prices, offer)?.rows ?? []).find((r) => r.from_inr === (price as PagePrice).inr && (r.sqft ?? null) === lowSqft)
    : price ? undefined : (p.prices?.rows ?? []).find((r) => r.from_inr === myLow)
  const sheetLine = price && !lower ? (offer?.homes ?? []).find((h) => h.price_inr === offer?.price_inr) : undefined
  const oneHome = price && !lower && (offer?.homes?.length ?? 0) < 2 ? offer : null
  const homeName = lowRow ? (/bhk/i.test(lowRow.bhk) ? lowRow.bhk : null) : sheetLine?.label ?? (oneHome?.bhk ? `${oneHome.bhk} BHK` : null)
  const homeSqft = lowRow ? lowRow.sqft : sheetLine?.carpet_sqft ?? oneHome?.carpet_sqft
  const priceHome = p.plotted ? null : [homeName, homeSqft ? `${groupIndian(homeSqft)} sq ft${lowRow ? areaKindWord(lowRow.area_kind) : ' carpet'}` : null]
    .filter(Boolean).join(' · ') || null
  // the lowest all-in price over its area, beside the area's middle rate, which is on carpet: a saleable or unstated size is
  // never set against it (never on a plot or shop, whose area is not carpet)
  const notCarpet = !!lowRow?.area_kind && lowRow.area_kind !== 'carpet area'
  const heroRate = myCmp && lowSqft && lowSqft > 0 && p.homes !== false && !isCommercial(offer?.property_type) && !p.plotted
    ? { mine: Math.round(myCmp / lowSqft), area: !notCarpet && p.area_rate && p.area_rate.per_sqft > 0 ? { place: p.area_rate.place, per_sqft: p.area_rate.per_sqft } : null,
      on: !notCarpet ? 'all inclusive, on carpet' : lowRow?.area_kind === 'saleable area' ? 'on saleable area' : 'area kind not stated' } : null
  // the sheet's sizes are the agent's homes only: beside a lower price for another size they would read as what it buys
  const sheetHomes = !lower && offer?.homes && offer.homes.length > 1 ? offer.homes : null
  const carpets = (sheetHomes ?? []).map((h) => h.carpet_sqft || 0).filter(Boolean)
  const sizesLine = sheetHomes ? [bhkRange(sheetHomes), carpets.length ? `${Math.min(...carpets).toLocaleString('en-IN')} to ${Math.max(...carpets).toLocaleString('en-IN')} sq ft carpet` : null].filter(Boolean).join(' · ') || null : null
  const heroEmi = p.homes !== false && !isCommercial(offer?.property_type) && !/plot/i.test(offer?.property_type || '') ? emiFor(heroBase) : null
  // the same price and EMI the hero quotes, set beside what the buyer earns; not on a page that takes no enquiry
  const afford = heroEmi && myLow && !p.maharera_status && !(p.finished && !seller && !offer)
    ? { from: myLow, emi: heroEmi.emi, cash: lowAllIn && heroBase ? ownCashAllIn(myLow, heroBase) : ownCash(myLow), rate: heroEmi.rate, years: heroEmi.years } : null
  // the FAQ's nearest school is the board school the schools table on the page lists first, so the two never disagree
  // only when measured from the project's own pin: from the place's centre it is the school nearest the middle of the area, not
  // the project (Alapshree's "0.8 km from the map position" was from Kothrud's centre, 2026-12-19)
  const boardSchool = around?.project?.pinned ? around.project.blocks.schools?.schools?.[0] : undefined
  const faqNearby = boardSchool ? [...nearby.filter((n) => n.label !== 'School'), { label: 'School', name: boardSchool.name, km: boardSchool.km }] : nearby
  const faq = projectFaq(p, faqNearby, !p.plotted && offer?.price_inr ? `${offer.homes && offer.homes.length > 1 ? 'from ' : ''}${formatPrice(offer.price_inr)}` : null,
    lower ? pricesBesideOffer(p.prices, offer) : null)
  // the dated answer AI answers and snippets quote, first in the page's text; only once the record's dates or homes are read
  const answer = filed.date || filed.from || homesOf(p).total ? registerAnswer(p, price) : null
  const updated = projectUpdated(p)
  const byPromoter = (p.same_promoter ?? []).filter((x) => x.slug && x.slug !== p.slug)
  // the hero names the BHK types, so the highlights' "homes" bullet would say them again
  const heroBhks = !!(price ?? askedPrices(p))?.bhks
  const sections = (p.sections ?? []).filter((x) => x.heading && x.text)
  // the model's points and the land sheet's (lib/site/register pointsOf)
  const points = pointsOf(p)
  // "How it compares" shows (a row with stars): the nav and the land point link to it
  const compares = !!compareStarsOf(p)
  const soldOut = soldOutOf(p)
  const enquiryTopic = `${p.name} (MahaRERA ${p.regno})`
  // a finished project on Avasetu's own page takes no enquiries (owner 2026-11-01: "for completed projects ... no enquiry"): no
  // form, ask box or phone bar, and the projects still being built nearby come straight after the answer; an agent's listing of
  // one (a resale flat) keeps its form
  const closed = !!p.finished && !seller && !offer
  // MahaRERA has deregistered, lapsed or put the registration in abeyance (backend pages.status_flag): every copy leads with the
  // warning and takes no enquiry, including an agent's copy.
  const flagged = !!p.maharera_status
  const notActive = closed || flagged
  // expression of interest (owner, 30 Dec 2026): only where there is something to buy. The server checks the registration again
  const takesInterest = !notActive && !p.finished && !soldOut
  // 90% or more booked (backend areastats.alternatives): similar projects nearby lead, and every WhatsApp ask on the page asks
  // for them, ending "(page <slug>, alt)" so the team can tell these leads apart; never on an agent's copy or a page with no ask
  const alt = !seller && !notActive ? p.alternatives ?? null : null
  const similarAsk = alt ? similarWhatsApp(whatsappUrl, shown, alt.area, p.slug) : null
  // the project's own ask leads everywhere, a nearly sold-out page's too (the contact redesign, owner approved 2026-12-18: a buyer
  // who came for this project could not ask about it); the similar-homes ask sits beside it
  const ask = waAsk
  // the Call button, Avasetu's own page only: an agent's copy keeps their own ways to reach them
  const callUrl = seller ? null : projectCallUrl()
  // only Avasetu's own page of a project still being built, out of search, and an agent not selling it (their sheet is the details)
  const gaps = !p.indexable && !closed && !seller && !offer && !soldOutOf(p) ? missingDetails(p) : []
  // a flagged registration keeps its prices as the filed record but never a prompt to buy: no price help, no size help
  const backs: Backing = backing({ closed: notActive, offer: !!liveOffer(facts)?.price_inr })
  // "possession sooner" from the same list: filed dates at least a year before this project's (lib/site/projectCompare)
  const sooner = closed ? [] : soonerNearby(p)
  // the projects within 2 or 5 km, by distance (owner 2026-12-22); the area list under it then leaves out the ones linked there
  const near = !seller && p.nearby ? p.nearby : null
  const named = new Set(closed ? [] : near?.items.slice(0, NEARBY_SHOWN).map((s) => s.slug))
  const sameArea = p.same_area.filter((s) => !named.has(s.slug))
  const priceGapOf = (s: RegisterProject['same_area'][number]) =>
    closed ? null : priceGap(myCmp, s.price_cmp ?? (s.price_from ? onAllIn(s.price_from, !!s.price_all_in) : null), shown)
  const nearbyList = near && (
    <NearbyProjects slug={p.slug} name={shown} first={near}
      gaps={Object.fromEntries(p.same_area.flatMap((s) => { const g = priceGapOf(s); return g ? [[s.slug, g]] : [] }))} />
  )
  const others = !seller && (p.same_area.length > 0 || closed) && (p.area || placeName) ? (
            <section id="project-compare" aria-labelledby="same-title" data-testid="compare" className="scroll-mt-32">
              <h2 id="same-title" className={H2}>{closed ? `Other projects still being built in ${p.area?.name ?? placeName}` :`Other projects in ${p.area?.name ?? placeName}`}</h2>
              {closed && (
                <p className="mt-2 text-slate-800" data-testid="finished-note">
                  {shown} is finished{filed.date || filed.to ? ` (completion filed for ${monthYear(filed.to ?? filed.date)})` : ''}, so we do not take
                  enquiries for it. These projects nearby still have homes to book, the soonest possession first.
                </p>
              )}
              {sooner.length > 0 && (
                <p className="mt-2 text-slate-800" data-testid="sooner-nearby">
                  Want possession sooner? {sooner.map((s, i) => (
                    <React.Fragment key={s.slug}>
                      {i > 0 && ' Or '}
                      {`${s.name} is filed for ${monthYear(s.on)}, ${s.months >= 24 ? `${Math.floor(s.months / 12)} years` : `${s.months} months`} earlier: `}
                      <Link href={comparePath([p.slug, s.slug])} className="font-semibold text-[#0f2340] underline underline-offset-2">compare the two</Link>.
                    </React.Fragment>
                  ))}
                </p>
              )}
              {sameArea.length > 0 && (
              <ul className="mt-3 grid list-none gap-2 p-0 sm:grid-cols-2">
                {sameArea.map((s) => (
                  // "starts ₹20 L lower" sets both projects on the all-inclusive footing; the card says what its price holds
                  <ProjectRow key={s.slug} gap={priceGapOf(s)} s={{ ...s, possession: s.completion_now ? monthYear(s.completion_now) : null }} />
                ))}
              </ul>
              )}
              <div className="mt-3 flex flex-wrap gap-x-5">
                {placeHref && <Link href={placeHref} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">All projects{isShops(p) ? '' : ' and flats'} in {placeName ?? p.area?.name}</Link>}
                {/* the place's lists (docs/plan/area-intent-pages.md): links into them from every project page in the place */}
                {!isShops(p) && lists.map((f) => (
                  <Link key={f.path} href={f.path} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2" data-testid="facet-link">
                    {f.label} in {placeName ?? p.area?.name}
                  </Link>
                ))}
                {p.area && <Link href={areaGuidePath(p.area.slug)} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">{p.area.name} area guide</Link>}
                {p.near_guide && <Link href={p.near_guide.path} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2" data-testid="near-guide">Near {p.near_guide.name} ({p.near_guide.km} km): neighbourhood guide</Link>}
              </div>
            </section>
  ) : null
  // a few items, in the page's order (docs/plan/phone-project-page.md step 3; Nearby added 2026-12-22, six screens down with nothing
  // pointing to it); a section the page lacks is not listed. The
  // rest of the page is one scroll away, and a longer bar scrolled sideways on a phone.
  // the Homes block (owner 2026-12-25, "you decide"): the agent's price sheet as a card a home type, each size with the plan that
  // draws it; the plans no card shows stay in Floor plans, and the master and site plans join the pictures
  const sheetOffer = !closed && !p.plotted ? liveOffer(facts) : null
  const split = sheetOffer?.homes && sheetOffer.homes.length > 1 ? homeTypes(sheetOffer.homes, p.profile?.plans ?? []) : null
  const cards: OfferCards | null = split ? { types: split.types,
    ask: { base: seller ? null : whatsappUrl ?? null, name: shown, slug: p.slug, pageUrl: url, agentSlug: leadSlug, listingId: p.slug } } : null
  const sitePlans = split && has.photos ? split.site : []
  const plansLeft = split ? [...split.rest, ...(sitePlans.length ? [] : split.site)] : p.profile?.plans ?? []
  const planPart = { plans: plansLeft.length > 0 || !!p.plans_3d?.items?.length, brochure: has.brochure }
  const sectionNav = [
    ...(!closed && !p.plotted ? [{ id: 'project-prices', label: cards ? 'Homes' : 'Prices' }] : []),
    ...(!closed && planPart.plans ? [{ id: 'project-floor-plans', label: 'Floor plans' }] : []),
    ...(has.photos ? [{ id: 'project-photos', label: 'Photos' }] : []),
    { id: 'project-location', label: 'Location' },
    { id: 'project-record', label: 'MahaRERA' },
    ...(near ? [{ id: 'project-nearby', label: 'Nearby' }] : []),
    // the bar stays short: Floor plans takes the place of the FAQ, the page's last section
    ...(faq.length && !(planPart.plans && !closed) ? [{ id: 'project-faq', label: 'FAQ' }] : []),
  ]
  return (
    <div className="mx-auto max-w-6xl px-4 pb-28 pt-6 sm:pb-8 sm:pt-8" style={seller ? undefined : AVASETU_SITE_VARS}>
      {/* the project's structured data belongs to its canonical page, /projects/<slug>; a listing page carries its own */}
      {!seller && registerProjectJsonLd({ p, siteUrl, faq, photos: ownPhotos, offer, updated }).map((x, i) => (
        <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />
      ))}
      {seller ? (
        <p className="mb-2 text-sm">
          <Link href={seller.home + '#listings'} className="inline-flex min-h-[44px] items-center text-[var(--site-primary)]">&larr; All properties</Link>
        </p>
      ) : (
      <nav aria-label="Breadcrumb" className="mb-4 text-sm">
        <Link href="/" className="text-[#0f2340] underline underline-offset-2">Home</Link>
        <span aria-hidden className="px-1 text-slate-400">/</span>
        <Link href="/projects" className="text-[#0f2340] underline underline-offset-2">Projects</Link>
        {crumb && <> <span aria-hidden className="px-1 text-slate-400">/</span> <Link href={crumb.path} className="text-[#0f2340] underline underline-offset-2">{crumb.name}</Link></>}
        {/* the area's guide beside the trail, not in it: the trail is the address's folders (/pune/<place>/<project>) */}
        {p.area && !others && <> <span aria-hidden className="px-2 text-slate-400">·</span> <Link href={areaGuidePath(p.area.slug)} className="text-[#0f2340] underline underline-offset-2">{p.area.name} area guide</Link></>}
      </nav>
      )}

      {flagged && <StatusWarning p={p} />}

      <Hero p={p} price={price} photo={heroPhoto} photoCount={has.photos ? pagePhotos.length : 0} linkless={!!seller} closed={closed} ctaHidden={flagged} emi={closed || flagged ? null : heroEmi} callback={{ agentSlug: leadSlug, agentName: leadName, topic: enquiryTopic }} whatsappAsk={seller ? null : ask} similarAsk={similarAsk} callUrl={callUrl} sqft={heroRate} sizesLine={sizesLine} takesInterest={takesInterest} priceBy={priceBy} priceHome={priceHome}
        fromAboveYears={fromAboveView ? [fromAboveView.frames[0].year, fromAboveView.frames[fromAboveView.frames.length - 1].year] : null} />

      {/* a partner agent's listing names them at the top and opens their own page for it (owner 2026-10-30); on that page itself
          (seller) it would link to itself, and Avasetu's own listings need no line */}
      {!seller && offer?.agent?.name && offer.agent.slug !== HOUSE_AGENT && offer.agent.listing_id && (
        <p className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2" data-testid="listed-by">
          {/* the one link from a page in search to the agent's own site: without it Google had found /agent/house-deal and never read it */}
          <span className="text-slate-900">Listed by <Link href={agentPath(offer.agent.slug)} className="font-bold underline underline-offset-2">{offer.agent.name}</Link></span>
          {/* our partner is said as one, with the number MahaRERA gave it and the way to its people (owner 2026-12-29) */}
          {offer.agent.slug === PARTNER.slug && <>
            <span className="text-slate-800">Our partner &middot; MahaRERA agent {PARTNER.rera}</span>
            <a href={PARTNER.teamPath} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2">Meet their team</a>
          </>}
          <Link href={agentPath(offer.agent.slug, 'listings/' + offer.agent.listing_id)}
            className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2">
            See it on {offer.agent.name}&apos;s page &rarr;
          </Link>
        </p>
      )}

      <StickySubNav items={sectionNav} />

      {/* the one answer, written by code from the facts below: what AI search quotes (the model's old summary is not shown) */}
      <div id="project-insights" className="scroll-mt-32">
      {points.length > 0 ? (
        <div className="mt-6"><ProjectPoints p={p} updated={updated} booked={homesOf(p).dated} compareLink={compares} /></div>
      ) : answer && (
        <div className="mt-6 max-w-4xl">
          <p className="text-lg font-medium leading-relaxed text-slate-900" data-testid="project-answer">{answer}</p>
          {updated && <p className="mt-1 text-sm text-slate-600" data-testid="updated">Updated {longDay(updated)}</p>}
        </div>
      )}

      {/* right under the opening (owner 2026-12-27; it sat in the record, ten screens down) and never folded: what a buyer is told to
          check before booking stays open, as the status warnings at the top do */}
      {(p.cautions ?? []).length > 0 && <div className="mt-6 max-w-4xl"><Cautions p={p} /></div>}

      {/* a page not in search yet says what it lacks instead of passing for a finished page (owner 2026-11-19): our team is
          reading it, this is what we have now */}
      {gaps.length > 0 && (
        <div className="mt-6 max-w-4xl rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3" data-testid="details-coming">
          <p className="font-semibold text-slate-900">Our team is still collecting details on {shown}.</p>
          <p className="mt-1 text-slate-800">
            We do not have {sayList(gaps)} yet. What you see here is what we have now: MahaRERA&apos;s record, read on the date shown.
            Ask us and we send you what we find first.
          </p>
          <p className="mt-1 flex flex-wrap gap-x-5">
            <a href="#enquire" className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2">Ask for the details</a>
            <Link href={DETAILS_COMING_PATH} className="inline-flex min-h-[44px] items-center text-[#0f2340] underline underline-offset-2">Other new projects we are reading</Link>
          </p>
        </div>
      )}
      </div>

      {/* a person's note from the site, right under the opening: the one part of the page only a visit gives (2026-11-20) */}
      {p.site_visit && <div className="mt-6"><OnTheGround visit={p.site_visit} /></div>}

      {closed && <div className="mt-8 max-w-4xl space-y-8">{others}{nearbyList}</div>}

      <div className="mt-8 grid gap-8 lg:grid-cols-3">
        <div className="min-w-0 space-y-10 lg:col-span-2">
          {/* nothing left to buy here: what can still be bought comes before this project's prices (owner 2026-12-27) */}
          {alt && soldOut && <SimilarOptions alt={alt} whatsappUrl={similarAsk} agentSlug={leadSlug} projectId={p.slug} what={isShops(p) ? 'units' : 'homes'} />}
          {/* the order a buyer asked for (spec Part 3, 2026-12-18): prices, sizes and plans first, then pictures and videos */}
          {!closed && !p.plotted && <div id="project-prices" className="scroll-mt-32"><PricesSection p={p} shown={shown} offer={liveOffer(facts)} priced={!!price} numbers={facts?.numbers} stage={stage} help={priceHelp(backs, leadName)} lists={lists} cards={cards} afford={afford} /></div>}
          {!p.plotted && !sheetSizes(liveOffer(facts)) && <HomeSizes sizes={p.home_sizes} name={shown} help={sizeHelp(backs, leadName)} />}
          {/* One form for the hero's two actions (two side-by-side copies read as a duplicate): the buyer picks price sheet or visit in
              it, `#visit` opens it on the visit, and a visit carries its own topic so the team knows what to arrange. Right after the
              prices and sizes (the contact redesign, owner approved 2026-12-18): at the end of the page it sat 20 to 30 screens down
              on a phone, and Site visit jumped all that way. */}
          {!notActive && <div className="max-w-2xl scroll-mt-32" data-testid="prefer-a-call">
            <h2 className={`${H2} mb-3`}>{asks.formHeading}</h2>
            <EnquiryForm agentSlug={leadSlug} agentName={leadName} topic={enquiryTopic} listingId={seller?.listingId} use={isShops(p) ? 'commercial' : p.use}
              waMessage={`Hi, I want to know about ${shown} (MahaRERA ${p.regno}): ${url}`}
              choices={[
                { anchor: 'enquire', label: asks.choice, title: asks.formTitle(shown), topic: enquiryTopic,
                  waMessage: `Hi, I want to know about ${shown} (MahaRERA ${p.regno}): ${url}`, submitLabel: asks.today },
                { anchor: 'visit', label: PROJECT_CTA.visitChoice, title: PROJECT_CTA.visitTitle(shown), topic: `Site visit: ${enquiryTopic}`,
                  waMessage: `Hi, I want to book a site visit to ${shown} (MahaRERA ${p.regno}): ${url}`, submitLabel: PROJECT_CTA.visit },
                ...(takesInterest ? [{ anchor: 'interest', label: PROJECT_CTA.interestChoice, title: PROJECT_CTA.interestTitle(shown),
                  topic: `Expression of interest: ${enquiryTopic}`, note: PROJECT_CTA.interestNote, interest: { slug: p.slug, name: shown },
                  waMessage: `Hi, I want to express my interest in ${shown} (MahaRERA ${p.regno}): ${url}`, submitLabel: PROJECT_CTA.interestSubmit }] : []),
              ]} />
            {/* homes only, as the page it leads to is about buying a home from abroad (app/nri); not on an agent's own page,
                which links nowhere outside the agent's site */}
            {!seller && !isShops(p) && p.use !== 'commercial' && <p className="mt-3 text-slate-700" data-testid="nri-link">
              Buying from outside India? <Link href={NRI_PATH} className="font-semibold text-[#0f2340] underline underline-offset-2">See how it works</Link>.
            </p>}
          </div>}
          {/* no plans, no section: "We have not found the builder's floor plans yet" filled a section the bar pointed at; the
              price sheet button already offers the plans */}
          {!closed && (planPart.plans || planPart.brochure) && <div id="project-floor-plans" className="scroll-mt-32"><ProjectProfile profile={p.profile ? { ...p.profile, plans: plansLeft } : p.profile} name={shown} part="plans" plans3d={p.plans_3d?.items ?? []} /></div>}
          {/* options like it, and what is hot nearby, under the prices: above them they pushed the price down the page */}
          {alt && !soldOut && <SimilarOptions alt={alt} whatsappUrl={similarAsk} agentSlug={leadSlug} projectId={p.slug} what={isShops(p) ? 'units' : 'homes'} />}
          {afterHero && <div className="-mx-4 sm:mx-0 sm:overflow-hidden sm:rounded-2xl">{afterHero}</div>}
          {/* pictures after the prices and plans (spec Part 3, 2026-12-18): first they came before them, and a buyer scrolled past
              a big photo, the Maps photos and the videos to reach a price; the hero still opens on the main photo */}
          <div id="project-photos" className="scroll-mt-32"><ProjectProfile profile={gallery} name={shown} part="photos" skip={heroPhoto?.url} photoPreview count={pagePhotos.length} sitePlans={sitePlans} /></div>
          {/* visitors' photos from Google Maps, under ours and apart from them, for a project the owner turned on (backend mapphotos) */}
          <GoogleMapsPhotos regnos={[p.regno, ...(p.towers ?? []).map((t) => t.regno)]} name={shown} />
          {/* one "Video" section for both: the listing agent's sample-flat videos (our kept copies, else from their website; owners
              2026-10-30, 2026-11-20) and our own marketing video of the listing, kept on our server (owner 2026-11-20) */}
          {(sampleVideos(offer?.videos ?? [], offer?.agent_videos ?? []).length > 0 || (!closed && !!offer?.main_video)) && (
            <section aria-labelledby="video-title" data-testid="video-section">
              <h2 id="video-title" className={H2}>Video</h2>
              <div className="-mx-4 flex snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:block sm:overflow-visible sm:px-0" data-testid="video-row">
              <Videos videos={offer?.videos ?? []} kept={offer?.agent_videos ?? []} name={shown} agent={offer?.agent?.name ?? null}
                paths={videoPaths(projectPath(p), shown, offer)} />
              {!closed && offer?.main_video && <ProjectVideo video={offer.main_video} shown={shown} siteUrl={siteUrl} pageUrl={url} ld={!seller}
                watchHref={`${projectPath(p)}/video`} sub />}
              </div>
            </section>
          )}
          <div id="project-location" className="scroll-mt-32"><LocationSection p={p} shown={shown} nearby={nearby} sources={facts?.nearby_sources ?? []} esriPast={fromAboveView ? null : esriPast} around={around} placeName={placeName ?? p.area?.name ?? 'Pune'} />
            {near && <a href="#project-nearby" className="mt-3 inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2" data-testid="nearby-link">See other projects within {near.km} km</a>}
          </div>
          {/* what is around it, measured from data with sources and dates (docs/plan/pune-intelligence.md C) */}
          {around?.project && <AroundProject research={around.project} name={shown} placeName={placeName ?? p.area?.name ?? 'Pune'} pages={around.pages} homes={!isShops(p)} />}
          {/* the site from above after Location (owner 2026-12-22: over 1,000 px of it stood before the map): Google's sharp view, the latest reading, the Sentinel video in the
              open while the project is being built, then the yearly pictures as a proof badge (owner 2026-11-20, 2026-11-21) */}
          {fromAboveView && <ProjectFromAbove view={fromAboveView} shown={shown} siteUrl={siteUrl} possession={possessionLabel(p)} esriPast={esriPast}
            building={!p.finished} />}
          <ProjectProfile profile={p.profile} name={shown} part="highlights" omit={heroBhks ? ['homes'] : []} />

          {/* the model's sections only: the answer above already says the facts, so with no sections there is no About */}
          {sections.length > 0 && (
            <section aria-labelledby="about-title" data-testid="about">
              <SectionHead id="about-title" title="About the project" kind={p.text_checked ? 'checked' : 'unchecked'}
                tag={p.text_checked ? 'Written from checked facts' : 'Not checked yet'} />
              {sections.map((x) => (
                <div key={x.heading} className="mt-4">
                  <h3 className="text-base font-semibold text-slate-900">{x.heading}</h3>
                  <p className="mt-1.5 leading-relaxed text-slate-800">{x.text}</p>
                </div>
              ))}
            </section>
          )}

          <div id="project-record" className="scroll-mt-32"><RecordSection p={p} shown={shown} facts={facts} linkless={!!seller} /></div>

          {seller && (seller.others ?? []).length > 0 && (
            <section aria-labelledby="more-title" data-testid="more-from-agent">
              <h2 id="more-title" className={H2}>More from {seller.name}</h2>
              <ul className="mt-3 grid list-none gap-4 p-0 sm:grid-cols-2">
                {(seller.others ?? []).slice(0, 6).map((l) => <ListingCard key={l.id} slug={seller.slug} listing={l} />)}
              </ul>
              <Link href={seller.home + '#listings'} className="mt-3 inline-flex min-h-[44px] items-center font-semibold text-[var(--site-primary)] underline underline-offset-2">
                All homes from {seller.name}
              </Link>
            </section>
          )}

          {!closed && nearbyList}
          {!closed && others}

          {!seller && byPromoter.length > 0 && p.promoter && (
            <section aria-labelledby="promoter-title" data-testid="same-promoter">
              <h2 id="promoter-title" className={H2}>More by {readableName(p.promoter)}</h2>
              <ul className="mt-3 grid list-none gap-2 p-0 sm:grid-cols-2">
                {byPromoter.map((s) => {
                  const line = [s.bhk || null, s.price_from ? `from ${formatPrice(s.price_from)}${s.price_all_in == null ? '' : s.price_all_in ? ' all in' : ' + taxes'}` : null,
                    s.completion_now ? `possession ${monthYear(s.completion_now)}` : null].filter(Boolean).join(' · ')
                  return (
                    <li key={s.slug}>
                      <Link href={projectPath(s)} className="block min-h-[44px] rounded-xl border border-slate-200 bg-white px-3 py-2 no-underline hover:border-[#0f2340]">
                        <span className="block font-semibold text-[#0f2340]">{displayName(s)}</span>
                        {line && <span className="text-sm text-slate-600">{line}</span>}
                      </Link>
                    </li>
                  )
                })}
              </ul>
            </section>
          )}

          <Checks p={p} offer={liveOffer(facts)} />

          {/* the FAQ is the last block of the main column (phone page, step 2): its questions were already folds */}
          <div id="project-faq" className="scroll-mt-32"><FaqBox faq={faq} /></div>
        </div>

        <aside className="min-w-0 space-y-6 lg:sticky lg:top-20 lg:self-start">
          {/* the side column stays in view on desktop, so the ask does too; phones get the bottom bar instead */}
          {!notActive && <div className="hidden lg:block"><AskPrompt name={shown} whatsappUrl={ask} plans={plans} label={asks.short} compact siteVisitHref="#visit" agentSlug={leadSlug} projectId={p.slug} /></div>}
        </aside>
      </div>

      <div className="mt-10 space-y-8">
      <footer className="border-t border-slate-200 pt-4 text-sm text-slate-600">
        Source: {p.source}.{' '}
        {p.maharera_url && <a href={p.maharera_url} target="_blank" rel="noopener noreferrer" className="text-[#0f2340] underline underline-offset-2">See the official MahaRERA record<span className="sr-only"> (opens in a new tab)</span></a>}
        {' '}Facts can change; check the record and your agreement before you book.
      </footer>
      </div>
      {/* on a phone one green WhatsApp button stays at the bottom the whole time (hidden while the form is on screen), with the
          hero's own link; an agent's copy keeps their form first */}
      {!notActive && !seller && ask ? <StickyJoinBar watchId="project-hero" formId="enquire" label="" whatsappUrl={ask} whatsappLabel={PROJECT_CTA.whatsappShort}
        projectActions askLabel={asks.whatsapp} callUrl={callUrl} similarUrl={similarAsk} similarLabel={isShops(p) ? PROJECT_CTA.similarProjects : undefined} callbackTopic={enquiryTopic} agentName={leadName} agentSlug={leadSlug} projectId={p.slug} /> : !notActive
        && <StickyJoinBar watchId="project-hero" formId="enquire" label={asks.short} whatsappUrl={waAsk} whatsappLabel={seller ? 'WhatsApp' : PROJECT_CTA.whatsappShort} whatsappFirst={!seller}
          agentSlug={leadSlug} projectId={p.slug} />}
    </div>
  )
}
