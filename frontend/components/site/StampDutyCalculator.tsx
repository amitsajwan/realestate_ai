'use client'

import React, { useState } from 'react'
import { rupees, stampCost } from '@/lib/site/stampDuty'

/** The stamp duty page's calculator (app/stamp-duty-pune): a price in lakh, who buys, and whether the home is being built. The
 *  server renders it with the page's example filled in, so the answer is in the page Google reads before any script runs. */
export default function StampDutyCalculator({ initialLakh }: { initialLakh: number }) {
  const [lakh, setLakh] = useState(String(initialLakh))
  const [woman, setWoman] = useState(false)
  const [building, setBuilding] = useState(true)
  const value = Number(lakh.replace(/[^\d.]/g, ''))
  const ok = Number.isFinite(value) && value > 0 && value <= 100000
  const c = ok ? stampCost(value * 1e5, { woman, gst: building ? 0.05 : 0 }) : null
  const rows: [string, number][] = c ? [
    ['Price (agreement value)', c.price],
    [`Stamp duty (${Math.round(c.stampRate * 100)}%)`, c.stamp],
    ['Registration (1%, at most ₹30,000)', c.registration],
    ...(building ? [['GST (5%, home being built)', c.gst] as [string, number]] : []),
  ] : []
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" data-testid="stamp-calculator">
      <label className="block text-sm font-semibold text-slate-900" htmlFor="stamp-price">Flat price in lakh (₹)</label>
      <input id="stamp-price" inputMode="decimal" value={lakh} onChange={(e) => setLakh(e.target.value)}
        className="mt-2 w-full rounded-xl border border-slate-300 px-3 py-3 text-lg text-slate-900 focus:border-[#0f2340] focus:outline-none" />
      <div className="mt-3 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-800">
        <label className="flex min-h-[44px] items-center gap-2"><input type="checkbox" checked={woman} onChange={(e) => setWoman(e.target.checked)} /> Bought in a woman&apos;s name</label>
        <label className="flex min-h-[44px] items-center gap-2"><input type="checkbox" checked={building} onChange={(e) => setBuilding(e.target.checked)} /> Being built (GST applies)</label>
      </div>
      {c ? (
        <table className="mt-4 w-full text-sm">
          <tbody>
            {rows.map(([label, n]) => (
              <tr key={label} className="border-t border-slate-100"><td className="py-2 pr-3 text-slate-700">{label}</td><td className="py-2 text-right font-medium text-slate-900">{rupees(n)}</td></tr>
            ))}
            <tr className="border-t-2 border-slate-300"><td className="py-2 pr-3 font-semibold text-slate-900">In all</td><td className="py-2 text-right text-lg font-bold text-slate-900" data-testid="stamp-total">{rupees(c.total)}</td></tr>
          </tbody>
        </table>
      ) : <p className="mt-4 text-sm text-slate-600">Type the price in lakh, for example 85 for ₹85 L.</p>}
      <p className="mt-3 text-xs text-slate-600">Inside PMC and PCMC limits. Parking, club house, maintenance deposit and society charges come on top: only the builder&apos;s cost sheet has them.</p>
    </div>
  )
}
