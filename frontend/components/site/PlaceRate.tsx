import React from 'react'
import Link from 'next/link'
import type { PlacePrices, PlaceRate as Rate } from '@/lib/site/facets'
import { statedRate } from '@/lib/site/facets'
import { formatPrice } from '@/lib/site/format'
import { longDay } from '@/lib/site/register'

export const perSqft = (n: number) => `₹${Math.round(n).toLocaleString('en-IN')}`

/** "₹11,900 per sq ft of carpet area, all in": the sentence a place states its rate with, here, in its FAQ and in search. */
export function rateSentence(place: string, r: Rate & { per_sqft: number }): string {
  const spread = r.q1 != null && r.q3 != null && r.q3 > r.q1 ? ` Half of them are between ${perSqft(r.q1)} and ${perSqft(r.q3)}.` : ''
  const when = r.read_from && r.read_to ? ` Prices read between ${longDay(r.read_from)} and ${longDay(r.read_to)}.` : ''
  return `New flats in ${place} cost a median ${perSqft(r.per_sqft)} per sq ft of carpet area all inclusive (about ` +
    `${perSqft(r.before_taxes ?? 0)} before GST, stamp duty and registration), worked out from the published prices of ${r.projects} ` +
    `projects being sold, each counted once.${spread}${when}`
}

/** The place's ₹ per sq ft of carpet area with its working (backend areastats.pagefacts.place_rate), under Property rates: the
 *  median, the middle half, the figure by size, and every project it comes from with the sizes behind its rate. Nothing shows
 *  when too few projects give a carpet area: one or two projects are not a place's rate. */
export default function PlaceRate({ place, prices, hrefOf }: { place: { key: string; name: string }; prices: PlacePrices;
  hrefOf: (slug: string) => string | null }) {
  const r = statedRate(prices)
  if (!r) return null
  const unusual = new Set(r.unusual)
  const left = r.priced - r.projects
  return (
    <section aria-labelledby="rate-title" className="mt-8" data-testid="place-rate">
      <h3 id="rate-title" className="text-xl font-bold text-[#0f2340]">Price per sq ft of carpet area</h3>
      <p className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="text-3xl font-bold text-slate-900">{perSqft(r.per_sqft)}</span>{' '}
        <span className="text-slate-700">per sq ft, carpet area, all inclusive (median of {r.projects} projects)</span>
      </p>
      <p className="mt-2 max-w-3xl text-slate-800" data-testid="place-rate-sentence">{rateSentence(place.name, r)}</p>
      {r.sizes.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[480px] border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-slate-300 text-slate-600">
                <th scope="col" className="py-2 pr-4 font-semibold">Size</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Median per sq ft, all in</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Before taxes</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Lowest to highest</th>
                <th scope="col" className="py-2 font-semibold">Projects</th>
              </tr>
            </thead>
            <tbody>
              {r.sizes.map((s) => (
                <tr key={s.bhk} className="border-b border-slate-200">
                  <th scope="row" className="py-2 pr-4 font-semibold text-slate-900">{s.bhk}</th>
                  <td className="py-2 pr-4 text-slate-800">{perSqft(s.per_sqft)}</td>
                  <td className="py-2 pr-4 text-slate-800">{perSqft(s.before_taxes)}</td>
                  <td className="py-2 pr-4 text-slate-800">{perSqft(s.low)} to {perSqft(s.high)}</td>
                  <td className="py-2 text-slate-800">{s.projects}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details className="mt-4 rounded-xl border border-slate-200 p-4" data-testid="place-rate-working">
        <summary className="cursor-pointer font-semibold text-[#0f2340]">How this is worked out, project by project</summary>
        <ol className="mt-3 list-decimal space-y-1 pl-5 text-sm text-slate-800">
          <li>For each published size: the starting price, all inclusive, divided by the carpet area that price is for.</li>
          <li>Each project&apos;s rate is the middle one of its sizes&apos; rates, so a project with four sizes counts as much as one with one.</li>
          <li>{place.name}&apos;s rate is the middle one of the projects&apos; rates (the median). Half the projects are between the
            first and third quartile; a project far outside them is marked, and kept.</li>
          <li>Only carpet area, the area MahaRERA registers. Saleable or built-up area runs 30 to 40% larger, so it is left out, not
            converted.{left > 0 ? ` Of ${r.priced} projects with a published price, ${left} gave no carpet area (${r.other_kind} another kind of area, ${r.no_size} no size) and are not counted.` : ''}</li>
          <li>Before taxes takes out GST (5%, or 1% for an affordable home), stamp duty with its cesses (7%) and registration (1%, at most
            ₹30,000), the footing builders and portals quote per sq ft on. These are asking prices, not what buyers paid; parking and
            club house charges are extra.</li>
        </ol>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left text-sm" data-testid="place-rate-projects">
            <thead>
              <tr className="border-b border-slate-300 text-slate-600">
                <th scope="col" className="py-2 pr-4 font-semibold">Project</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Sizes used (carpet, starting price all in)</th>
                <th scope="col" className="py-2 pr-4 font-semibold">Per sq ft, all in</th>
                <th scope="col" className="py-2 font-semibold">Before taxes</th>
              </tr>
            </thead>
            <tbody>
              {r.used.map((u) => {
                const href = u.slug ? hrefOf(u.slug) : null
                return (
                  <tr key={u.slug ?? u.name} className="border-b border-slate-200 align-top">
                    <th scope="row" className="py-2 pr-4 font-semibold text-slate-900">
                      {href ? <Link href={href} className="text-[#0f2340] underline underline-offset-2">{u.name}</Link> : u.name}
                      {u.slug && unusual.has(u.slug) && <>{' '}<span className="ml-2 rounded bg-amber-100 px-1.5 py-0.5 text-xs font-medium text-amber-900">far from the rest</span></>}
                    </th>
                    <td className="py-2 pr-4 text-slate-700">{u.sizes.map((x) => `${x.bhk} ${x.sqft.toLocaleString('en-IN')} sq ft: ${formatPrice(x.from_inr)} (${perSqft(x.per_sqft)}/sq ft)`).join('; ')}</td>
                    <td className="py-2 pr-4 text-slate-900">{perSqft(u.per_sqft)}</td>
                    <td className="py-2 text-slate-800">{perSqft(u.before_taxes)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  )
}
