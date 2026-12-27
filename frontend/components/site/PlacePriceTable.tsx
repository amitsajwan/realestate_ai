import React from 'react'
import Link from 'next/link'
import { UsualBands } from '@/components/site/PriceIdea'
import { LinkFold } from '@/components/site/FoldBar'
import type { PlacePrices } from '@/lib/site/facets'
import { formatPrice } from '@/lib/site/format'
import { factAttrs } from '@/lib/site/facts'
import { projectPath } from '@/lib/site/paths'
import type { RegisterPlace } from '@/lib/site/register'

/** "Flat prices in <place>": per home size, the range of starting prices among projects being sold, with a link to its list,
 *  then our rounded usual band per size (more sizes: single-site prices count there). Moved from the place page; a place hub
 *  (components/area/PlaceHub) shows it under its own heading. */
export default function PlacePriceTable({ place, prices, title }: { place: Pick<RegisterPlace, 'key' | 'name'>; prices: PlacePrices; title?: string }) {
  return (
    <section aria-labelledby="prices-title" className="mt-10" data-testid="place-prices">
      <h2 id="prices-title" className="text-2xl font-bold text-slate-900">{title ?? `Flat prices in ${place.name}`}</h2>
      <p className="mt-2 max-w-3xl text-slate-700">Starting prices of new flats in {place.name} by size, all inclusive.</p>
      {/* under sm each size is a block, the price on the right (the same cells laid out by CSS, so each price is on the page once):
          at 480 px wide the last column, the links to each size's list, sat off a phone's screen (2026-12-27) */}
      {prices.sizes.length > 0 && <div className="mt-4">
        <table className="block w-full border-collapse text-left text-sm sm:table">
          <thead className="hidden sm:table-header-group">
            <tr className="border-b border-slate-300 text-slate-600">
              <th scope="col" className="py-2 pr-4 font-semibold">Size</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Starting price, all in</th>
              <th scope="col" className="py-2 pr-4 font-semibold">Lowest at</th>
              <th scope="col" className="py-2 font-semibold">Projects</th>
            </tr>
          </thead>
          <tbody className="block sm:table-row-group">
            {prices.sizes.map((s) => (
              <tr key={s.bhk} className="border-b border-slate-200 max-sm:grid max-sm:grid-cols-[auto_1fr] max-sm:gap-x-3 max-sm:py-2">
                <th scope="row" className="py-2 pr-4 font-semibold text-slate-900 max-sm:py-1 max-sm:text-base">{s.bhk} BHK</th>
                <td className="py-2 pr-4 text-slate-800 max-sm:py-1 max-sm:pr-0 max-sm:text-right max-sm:text-base max-sm:font-semibold"><span {...factAttrs(place.key, `bhk${s.bhk}.from`, s.low, prices.as_of)}>{formatPrice(s.low)}</span>{s.high > s.low ? ` to ${formatPrice(s.high)}` : ''}</td>
                <td className="py-2 pr-4 max-sm:col-span-2 max-sm:py-1 max-sm:pr-0"><span className="text-slate-600 sm:hidden">Lowest at </span><Link href={projectPath(s.cheapest)} className="text-[#0f2340] underline underline-offset-2">{s.cheapest.name}</Link></td>
                <td className="py-2 max-sm:col-span-2 max-sm:py-1" {...factAttrs(place.key, `bhk${s.bhk}.projects`, s.projects, prices.as_of)}>{s.path
                  ? <Link href={s.path} className="text-[#0f2340] underline underline-offset-2">{s.projects} with {s.bhk} BHK flats</Link>
                  : <>{s.projects} with {s.bhk} BHK flats</>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
      <LinkFold title="How these prices are worked out" testId="place-prices-how">
        <p className="max-w-3xl text-sm text-slate-700">
          Prices come from the builder&apos;s own site, two property sites that
          agree or a site&apos;s price sheet, read in the last 45 days. Where a site quotes a price before taxes, GST, stamp duty and
          registration are added, so every project compares the same way. Parking and club house charges are extra.
        </p>
      </LinkFold>
      {(prices.usual ?? []).length > 0 && <div className="mt-4"><UsualBands place={place.name} rows={prices.usual ?? []} testId="place-usual" /></div>}
    </section>
  )
}

