import React from 'react'
import Link from 'next/link'
import { LinkFold } from './FoldBar'
import { bandList, type FacetLink } from '@/lib/site/facets'
import { formatPrice } from '@/lib/site/format'
import { formatDay } from '@/lib/site/projects'
import type { PriceBand, PriceIdea as Idea, PricePosition } from '@/lib/site/register'

/** "about ₹2.2 – 2.6 Cr": one unit when both ends share it, so a band reads as a rough guide, not a quoted price. */
export function bandText(b: { low: number; high: number }): string {
  const [lo, loUnit] = formatPrice(b.low).split(' ')
  const hi = formatPrice(b.high)
  const [hiNum, hiUnit] = hi.split(' ')
  return loUnit && loUnit === hiUnit ? `about ${lo} – ${hiNum.replace('₹', '')} ${hiUnit}` : `about ${formatPrice(b.low)} – ${hi}`
}

/** The area's usual asking band per home size (backend areastats/priceidea.py area_bands): projects being sold there, published
 *  prices and single-site ones, middle half, rounded. Used on project pages and the area page.
 *  `lists`: the place's live lists. The band's count is plain text and the link beside it says its list's own count: the band also
 *  counts single-site prices, which no list shows (21 against 20 for 3 BHK in Deccan, owner 2026-12-23). `others`: a project page's
 *  bands leave the project itself out, so its counts are of the other projects. The area page links from its price table instead. */
export function UsualBands({ place, rows, testId = 'usual-bands', lists = [], others = false }: { place: string; rows: PriceBand[]; testId?: string; lists?: FacetLink[]; others?: boolean }) {
  if (!rows.length) return null
  return (
    <div className="rounded-2xl bg-slate-50 p-4" data-testid={testId}>
      <p className="text-sm font-semibold text-slate-700">Where most new homes in {place} start, all inclusive</p>
      <ul className="mt-2 grid list-none gap-1 p-0 text-sm text-slate-800 sm:grid-cols-2">
        {rows.map((r) => {
          const list = bandList(lists, r.bhk)
          return (
            <li key={r.bhk}>
              <span className="font-semibold">{r.bhk}</span> {bandText(r)} <span className="text-slate-600">({r.projects} {others ? 'other ' : ''}projects)</span>
              {list && (
                <Link href={list.path} className="flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-2" data-testid="band-list">
                  See {list.count} projects with {r.bhk} prices
                </Link>
              )}
            </li>
          )
        })}
      </ul>
      <LinkFold title="How this guide is worked out">
      <p className="text-sm text-slate-700">
        Our own guide: the middle half of the starting prices we have read for projects being sold in {place}, rounded, with GST,
        stamp duty and registration in (added where a site quoted a price before taxes). A quarter of the projects start below
        each band and a quarter above it, so a price outside it is not wrong by itself. Use it to judge an offer, not as a price.
        The counts include prices only one site gives, which we do not list, so a list of projects can be shorter.
      </p>
      </LinkFold>
    </div>
  )
}

const sqft = (n: number) => `${n.toLocaleString('en-IN')} sq ft`
const rate = (n: number) => `${formatPrice(n)}/sq ft`

/** Why one size's starting price sits outside its area's band, in the facts that explain it (backend priceidea.position): the
 *  carpet area and the rate per sq ft of carpet against the area's usual for the size. PRK Miracle's ₹32 L 2 BHK under Moshi's
 *  "about ₹40 - 65 L" read as a wrong price (owner 2026-12-11); it was a 535 sq ft flat. Nothing else is offered as a reason. */
export function positionText(x: PricePosition, place: string): string[] {
  const below = x.side === 'below'
  const lines = [`The ${x.bhk} at ${formatPrice(x.from_inr)} starts ${below ? 'below' : 'above'} ${below ? x.higher : x.lower} of the ${x.of} projects in ${place} priced for a ${x.bhk}.`]
  const size = below ? 'smaller' : 'larger'
  const cheap = below ? 'lower_rate' : 'higher_rate'
  if (x.why.includes(size) && x.sqft && x.usual_sqft) {
    lines.push(`It is a ${size} flat: ${sqft(x.sqft)} carpet, where ${place}'s usual ${x.bhk} is about ${sqft(x.usual_sqft)}.`)
  }
  if (x.why.includes(cheap) && x.per_sqft && x.usual_per_sqft) {
    lines.push(`${x.why.includes(size) ? 'It also asks' : 'It asks'} ${below ? 'less' : 'more'} per sq ft of carpet: ${rate(x.per_sqft)}, against about ${rate(x.usual_per_sqft)} usual in ${place}.`)
  } else if (x.why.includes(size) && x.per_sqft && x.usual_per_sqft) {
    lines.push(`Per sq ft of carpet it asks ${rate(x.per_sqft)}, near ${place}'s usual ${rate(x.usual_per_sqft)}: the ${below ? 'lower' : 'higher'} price is the ${size} flat, not a ${below ? 'cheaper' : 'dearer'} rate.`)
  }
  if (!x.why.length) {
    lines.push(x.sqft && x.usual_sqft && x.per_sqft && x.usual_per_sqft
      ? `Its carpet area and rate per sq ft are close to ${place}'s usual, so neither explains it: ask the builder what the price ${below ? 'leaves out' : 'includes'} before you compare.`
      : 'We have no carpet size for it to say why: the builder\'s cost sheet gives the size and what the price includes.')
  }
  return lines
}

/** The rough price guide on a project page (owner 2026-10-31, "price idea"): the sizes no exact price can be published for (one
 *  site only), as rounded bands checked against the area, then the area's usual bands. Never in the hero price, the compare list
 *  or the JSON-LD offers. Who gets the exact price is the panel under it; where the band came from is in the Sources panel. A
 *  guide pricing only the bigger homes says so (`larger_only`): Vraja Vilas Tower's lone 4 BHK band read as the project's price. */
export default function PriceIdea({ idea, shown, lists = [] }: { idea: Idea | null | undefined; shown: string; lists?: FacetLink[] }) {
  if (!idea || (!idea.rows.length && !idea.area.length)) return null
  const read = idea.read_at ? formatDay(idea.read_at) : ''
  return (
    <div className="space-y-3" data-testid="price-idea">
      {idea.rows.length > 0 && (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-4">
          <p className="text-sm font-semibold text-slate-700">
            Rough price guide for {shown}{idea.larger_only ? ': the larger homes' : ''}
          </p>
          <ul className="mt-2 list-none space-y-1 p-0">
            {idea.rows.map((r) => (
              <li key={r.bhk} className="text-slate-900" data-testid="price-idea-row">
                <span className="font-semibold">{r.bhk}</span> {bandText(r)}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-600">
            {idea.larger_only && 'Smaller homes here have no price we could check yet. '}
            Our own rounded guide, checked against the area{read ? ` on ${read}` : ''}. It is not a quote: the exact price is on the
            builder&apos;s price sheet.
          </p>
        </div>
      )}
      {idea.place && <UsualBands place={idea.place} rows={idea.area} lists={lists} others />}
      {idea.place && (idea.position ?? []).length > 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4" data-testid="price-position">
          <p className="text-sm font-semibold text-slate-700">How this project&apos;s price compares</p>
          {(idea.position ?? []).map((x) => (
            <p key={x.bhk} className="mt-2 text-sm leading-relaxed text-slate-800" data-testid="price-position-row">
              {positionText(x, idea.place!).join(' ')}
            </p>
          ))}
        </div>
      )}
    </div>
  )
}
