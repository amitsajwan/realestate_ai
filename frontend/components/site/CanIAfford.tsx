'use client'

import React, { useState } from 'react'
import { formatPrice } from '@/lib/site/format'

/** Banks often stop at about this share of take-home for all EMIs together; each bank has its own rule. */
const COMFORT = 0.4
const LIMIT = 0.5

const amount = (v: string) => Math.max(0, Number(v.replace(/[^0-9]/g, '')) || 0)

function verdict(share: number): string {
  if (share <= COMFORT) return 'Banks usually lend at this level. Your bank decides.'
  if (share <= LIMIT) return 'That is close to the most banks usually allow.'
  return 'That is more than banks usually allow. A bigger down payment or a co-applicant with income can help.'
}

/** "Can I afford this home?" on a project page (ranked plan of 2 Jan 2027, idea 6): the page's own example EMI set beside what
 *  the buyer earns. Worked out in the browser; nothing typed is sent or kept, and nothing is said about returns. */
export default function CanIAfford({ from, emi, cash, rate, years }: { from: number; emi: number; cash: number; rate: number; years: number }) {
  const [income, setIncome] = useState('')
  const [other, setOther] = useState('')
  const pay = amount(income)
  const share = pay ? (emi + amount(other)) / pay : null
  const field = 'mt-1 block min-h-[44px] w-full rounded-lg border border-slate-300 px-3 text-base'
  return (
    <details className="rounded-2xl border border-slate-200 bg-white p-4" data-testid="can-i-afford">
      <summary className="cursor-pointer text-base font-semibold text-[#0f2340]">Can I afford this home?</summary>
      <p className="mt-2 text-sm text-slate-800">
        At {formatPrice(from)}: an EMI of about <strong>{formatPrice(emi)} a month</strong> and about <strong>{formatPrice(cash)}</strong> of
        your own money. Banks often keep all EMIs within about half of take-home pay, so this one needs about {formatPrice(emi * 2)} a month.
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        <label className="text-sm font-medium text-slate-800">Your monthly take-home (₹)
          <input className={field} inputMode="numeric" value={income} onChange={(e) => setIncome(e.target.value)} data-testid="afford-income" />
        </label>
        <label className="text-sm font-medium text-slate-800">EMIs you pay now (₹)
          <input className={field} inputMode="numeric" value={other} onChange={(e) => setOther(e.target.value)} data-testid="afford-other" />
        </label>
      </div>
      {share != null && (
        <p className="mt-3 text-sm text-slate-900" role="status" data-testid="afford-result">
          Your EMIs would be <strong>{Math.round(share * 100)}% of your take-home</strong>. {verdict(share)}
        </p>
      )}
      <p className="mt-2 text-xs text-slate-600">
        An estimate on an 80% loan at {rate}% for {years} years. Nothing you type here is sent or saved.
      </p>
    </details>
  )
}
