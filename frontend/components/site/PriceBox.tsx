import React from 'react'
import SourceKind from './SourceKind'
import { LinkFold } from './FoldBar'
import CostBreakdown from '@/components/site/CostBreakdown'
import { BUILDER_CHARGES_NOTE, type Stage } from '@/lib/site/allin'
import { formatPrice } from '@/lib/site/format'
import { formatDay } from '@/lib/site/projects'
import { priceRowLabel, type ProjectPrices } from '@/lib/site/register'

const sqft = (x: number) => `${x.toLocaleString('en-IN')} sq ft`
/** "carpet" / "saleable" after a size, so a 321 sq ft carpet flat does not read as small beside a portal's 610 sq ft saleable one */
const kindOf = (k?: string | null) => (k === 'carpet area' ? ' carpet' : k === 'saleable area' ? ' saleable' : '')

/** Asked prices per home size (backend areastats/prices.py): from the builder's own site, or two property sites that agree. One
 *  small table, a row a size (home, size, price), then one fold with what the prices hold and leave out (owner 2026-12-27: a card
 *  a size with its own notes was two screens on a phone). The section around it gives the heading and says when the prices were
 *  read. Only the builder's site is named and linked, in the fold (owner 2026-10-20: we do not send buyers to portals); the other
 *  sources are in the page's Sources panel. Every published price is all inclusive (backend prices.public adds the taxes to a
 *  before-taxes quote and keeps it as `quoted_inr`, 2026-12-11), so the fold holds each size's breakdown (CostBreakdown); a plot's
 *  does not (GST and the affordable rate work differently). `children`: the section's own notes on these prices (the example EMI). */
export default function PriceBox({ prices, stage, children }: { prices: ProjectPrices | null | undefined; stage: Stage; children?: React.ReactNode }) {
  if (!prices || !prices.rows.length) return null
  const read = prices.read_at ? formatDay(prices.read_at) : ''
  const allIn = prices.rows.every((r) => r.all_in)
  const sized = prices.rows.some((r) => r.sqft || r.per_sqft)
  const th = 'py-2 pr-3 font-semibold'
  return (
    <div data-testid="prices">
      <table className="w-full border-collapse text-left text-sm">
        <thead>
          <tr className="border-b border-slate-300 text-slate-600">
            <th scope="col" className={th}>Home</th>
            {sized && <th scope="col" className={th}>Size</th>}
            <th scope="col" className="py-2 font-semibold">{allIn ? 'Price, all in' : 'Price'}</th>
          </tr>
        </thead>
        <tbody>
          {prices.rows.map((r) => (
            <tr key={r.bhk} className="border-b border-slate-200 align-top" data-testid="price-row">
              <th scope="row" className="py-2.5 pr-3 font-semibold text-slate-900">{priceRowLabel(r.bhk)}</th>
              {sized && (
                <td className="py-2.5 pr-3 text-slate-800">
                  {r.sqft ? `${sqft(r.sqft)}${kindOf(r.area_kind)}` : null}
                  {r.per_sqft ? <span className="block text-xs text-slate-600">{formatPrice(r.per_sqft)}/sq ft</span> : null}
                </td>
              )}
              <td className="py-2.5 text-base font-bold text-slate-900">
                {r.to_inr && r.to_inr !== r.from_inr ? `${formatPrice(r.from_inr)} – ${formatPrice(r.to_inr)}` : `From ${formatPrice(r.from_inr)}`}
                {r.all_in && !allIn ? <span className="block text-xs font-semibold text-emerald-800">all in</span> : null}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {/* the size the lowest price is for, not the smallest home: "from 789 sq ft" sat beside a size table that started at 726
          (2026-12-17) */}
      <p className="mt-2 text-xs text-slate-600">
        {allIn ? <span className="font-semibold text-emerald-800" data-testid="price-all-in">All inclusive (GST, stamp duty, registration).</span> : null}
        {sized ? ' Each size is the home the lowest price is for.' : ''}
      </p>
      <LinkFold title="What the price includes and leaves out" testId="price-notes">
        <p className="text-sm text-slate-700">Starting prices; tower, floor, parking and floor-rise change the final price. {BUILDER_CHARGES_NOTE}</p>
        {prices.rows.map((r) => {
          const builder = r.sources.find((s) => s.url)
          return (
            <div key={r.bhk}>
              {r.quoted_inr ? (
                <p className="text-sm text-slate-700" data-testid="price-quoted">
                  {priceRowLabel(r.bhk)}: Quoted {r.quoted_to_inr && r.quoted_to_inr !== r.quoted_inr ? `${formatPrice(r.quoted_inr)} – ${formatPrice(r.quoted_to_inr)}` : formatPrice(r.quoted_inr)} before
                  taxes; we added them at the rates the law fixes.
                </p>
              ) : null}
              {builder ? <p className="text-sm text-slate-700">{priceRowLabel(r.bhk)}: As listed on <SourceKind sources={[builder]} />{read ? `, ${read}` : ''}</p> : null}
              {r.bhk !== 'Plot' && (
                <CostBreakdown brief price={r.from_inr} stage={stage} sqft={r.sqft} included={!!r.all_in}
                  what={`${/^all homes$/i.test(r.bhk) ? 'a home' : `the ${r.bhk}`} at ${formatPrice(r.from_inr)}`} />
              )}
            </div>
          )
        })}
        {children}
      </LinkFold>
    </div>
  )
}
