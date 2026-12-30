'use client'

import React, { useState } from 'react'
import { allInCost, BUILDER_CHARGES_NOTE } from '@/lib/site/allin'
import { formatPrice } from '@/lib/site/format'
import type { LaunchHome } from '@/lib/site/launch'

/** The monthly payment on a loan, by the usual reducing-balance sum. */
export function monthlyPayment(loan: number, ratePct: number, years: number): number {
  const n = years * 12
  const r = ratePct / 1200
  return r === 0 ? loan / n : (loan * r) / (1 - Math.pow(1 + r, -n))
}

const range = 'min-h-[44px] w-full accent-[#0f4a3c]'

/** Pick a home, see what it costs with taxes and what a loan on it costs a month. Sites quote prices with the taxes in or left
 *  out and often do not say which: then both answers are shown, never one of them as if it were known. */
export default function LaunchCost({ homes }: { homes: LaunchHome[] }) {
  const priced = homes.filter((h) => h.from_inr)
  const [at, setAt] = useState(0)
  const [down, setDown] = useState(20)
  const [years, setYears] = useState(20)
  const [rate, setRate] = useState(8.5)
  const home = priced[at]
  if (!home?.from_inr) return null
  const price = home.from_inr
  const cost = allInCost(price, 'building', home.sqft)
  const total = home.all_in ? price : cost.total
  const loan = price * (1 - down / 100)
  return (
    <div className="mt-8 grid overflow-hidden rounded-2xl border border-slate-200 bg-white lg:grid-cols-2" data-testid="launch-cost">
      <div className="p-5 sm:p-7">
        <h3 className="text-xl font-bold">What it really costs</h3>
        <div role="group" aria-label="Home" className="mt-4 flex flex-wrap gap-2">
          {priced.map((h, i) => (
            <button key={h.label + h.sqft} type="button" aria-pressed={i === at} onClick={() => setAt(i)}
              className={'min-h-[44px] rounded-full border px-4 text-sm font-semibold ' + (i === at ? 'border-[#0f4a3c] bg-[#0f4a3c] text-white' : 'border-slate-300 bg-white text-slate-800')}>
              {h.label}{h.sqft ? `, ${h.sqft.toLocaleString('en-IN')} sq ft` : ''}
            </button>
          ))}
        </div>
        <dl className="mt-5 divide-y divide-slate-200">
          {(home.all_in ? [] : cost.lines).map((l) => (
            <div key={l.key} className="flex justify-between gap-4 py-2">
              <dt className="text-slate-700">{l.label}</dt><dd className="m-0 whitespace-nowrap font-semibold">{l.amount != null ? formatPrice(l.amount) : 'Ask'}</dd>
            </div>
          ))}
          <div className="flex justify-between gap-4 py-3 text-lg font-bold">
            <dt>{home.all_in ? 'Price with taxes' : 'Total with taxes'}</dt><dd className="m-0 whitespace-nowrap">{formatPrice(total)}</dd>
          </div>
        </dl>
        {home.all_in == null && (
          <p className="text-sm text-slate-700">
            The site quoting this price does not say if taxes are inside it. If they are, the total is {formatPrice(price)}. Ask before you compare.
          </p>
        )}
        <p className="mt-2 text-sm text-slate-600">{BUILDER_CHARGES_NOTE}</p>
      </div>
      <div className="bg-[#eef4ef] p-5 sm:p-7">
        <h3 className="text-xl font-bold">What it costs a month</h3>
        <p className="mt-3 text-4xl font-bold tracking-tight text-[#0f4a3c]" aria-live="polite">
          ₹{Math.round(monthlyPayment(loan, rate, years)).toLocaleString('en-IN')}
        </p>
        <p className="mt-1 text-slate-700">on a loan of {formatPrice(loan)}</p>
        <label className="mt-5 block text-sm font-medium">You pay {down}% yourself: {formatPrice(price - loan)}
          <input type="range" min={10} max={60} step={5} value={down} onChange={(e) => setDown(Number(e.target.value))} className={range} />
        </label>
        <label className="mt-2 block text-sm font-medium">Loan for {years} years
          <input type="range" min={5} max={30} step={1} value={years} onChange={(e) => setYears(Number(e.target.value))} className={range} />
        </label>
        <label className="mt-2 block text-sm font-medium">Interest at {rate.toFixed(1)}% a year
          <input type="range" min={7} max={12} step={0.1} value={rate} onChange={(e) => setRate(Number(e.target.value))} className={range} />
        </label>
        <p className="mt-2 text-sm text-slate-600">An estimate, not a loan offer. Taxes are usually paid from your own money, not the loan.</p>
      </div>
    </div>
  )
}
