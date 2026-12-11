import React from 'react'
import { BHKS, BUDGETS } from '@/lib/site/finder'
import { RESULT_PATH, WORK } from '@/lib/site/homeplan'

/** The home plan's three questions that make a plan (homeplan.complete: work, budget, size) as a plain form: it sends the
 *  answers to the result page in its address, so it works with no JavaScript and no phone number. */
export default function HeroPlanForm() {
  const field = 'flex min-w-0 flex-col gap-1 rounded-xl bg-white px-3.5 py-2.5 text-[#0b1626]'
  const label = 'font-mono text-[11px] uppercase tracking-wider text-slate-600'
  const select = 'min-h-[32px] w-full border-0 bg-transparent p-0 text-base font-semibold text-[#0b1626] focus:outline-none'
  return (
    <form action={RESULT_PATH} method="get" data-testid="hero-plan">
      <div className="grid gap-2 sm:grid-cols-3">
        <label className={field}><span className={label}>Where do you work</span>
          <select name="work" defaultValue="kharadi" className={select}>
            {WORK.map((w) => <option key={w.key} value={w.key}>{w.label}</option>)}
          </select>
        </label>
        <label className={field}><span className={label}>Your budget</span>
          <select name="budget" defaultValue="1-1.5cr" className={select}>
            {BUDGETS.map((b) => <option key={b.key} value={b.key}>{b.label}</option>)}
          </select>
        </label>
        <label className={field}><span className={label}>Looking for</span>
          <select name="bhk" defaultValue="2" className={select}>
            {BHKS.map((b) => <option key={b.key} value={b.key}>{b.label}</option>)}
          </select>
        </label>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
        <button type="submit" className="inline-flex min-h-[48px] items-center rounded-xl bg-[#f0b440] px-5 text-base font-semibold text-[#07111f] hover:bg-[#f5c75e]">
          Find matching projects <span aria-hidden className="ml-1">→</span>
        </button>
        <span className="text-sm text-white/75">Free. No phone number needed.</span>
      </div>
    </form>
  )
}
