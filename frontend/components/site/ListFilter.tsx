'use client'

import React, { useEffect, useState } from 'react'
import { budgetLabel, choices, fits, priceAskMessage, readFilters, shortlistMessage, type Picked, type RowKey } from '@/lib/site/listFilter'
import ListAskBar from './ListAskBar'

/** The Budget and Possession filters over a size list's rows, and "Send me this shortlist on WhatsApp". The rows come drawn from the
 *  server, every one in the page for a reader without JavaScript and for Google; this only leaves some out. `keys` is one per child. */
export default function ListFilter({ keys, what, url, whatsapp, total, ask, children }:
  { keys: RowKey[]; what: string; url: string; whatsapp: string | null; total: number
    /** the phone bar's words; it follows the filters, so its message says what the buyer is looking at */
    ask?: { what: string; label: string }; children: React.ReactNode }) {
  const [on, setOn] = useState<Picked>({ budget: '', possession: '' })
  // the page is one kept file, so the address's filters are read after it opens
  useEffect(() => setOn(readFilters(window.location.search)), [])
  const pick = (next: Picked) => {
    setOn(next)
    const q = new URLSearchParams(window.location.search)
    for (const k of ['budget', 'possession'] as const) if (next[k]) q.set(k, next[k]); else q.delete(k)
    window.history.replaceState(window.history.state, '', window.location.pathname + (q.size ? `?${q}` : '') + window.location.hash)
  }
  const { budgets, years } = choices(keys)
  const kids = React.Children.toArray(children)
  const kept = keys.map((k, i) => ({ k, i })).filter(({ k }) => fits(k, on))
  const filtered = !!on.budget || !!on.possession
  const link = (text: string) => (whatsapp && kept.length > 0 ? `${whatsapp}${whatsapp.includes('?') ? '&' : '?'}text=${encodeURIComponent(text)}` : null)
  const wa = link(shortlistMessage(what, url, on, kept.map(({ k }) => k.name)))
  const askLink = ask ? link(priceAskMessage(ask.what, url, on)) : null
  const select = 'mt-1 block min-h-[44px] w-full rounded-lg border border-slate-300 bg-white px-3 text-base text-slate-900'
  // a filter set from an address stays offered, so it can be seen and taken off
  const withPicked = (list: string[], v: string) => (v && !list.includes(v) ? [...list, v] : list)
  return (
    <>
      <div className="mt-3 flex flex-wrap items-end gap-3" data-testid="list-filter">
        {withPicked(budgets, on.budget).length > 0 && (
          <label className="min-w-[9rem] flex-1 text-sm font-semibold text-slate-700 sm:flex-none">Budget, all inclusive
            <select className={select} value={on.budget} onChange={(e) => pick({ ...on, budget: e.target.value })}>
              <option value="">Any</option>
              {withPicked(budgets, on.budget).map((b) => <option key={b} value={b}>{budgetLabel(b)}</option>)}
            </select>
          </label>
        )}
        {withPicked(years, on.possession).length > 0 && (
          <label className="min-w-[9rem] flex-1 text-sm font-semibold text-slate-700 sm:flex-none">Possession filed
            <select className={select} value={on.possession} onChange={(e) => pick({ ...on, possession: e.target.value })}>
              <option value="">Any</option>
              {withPicked(years, on.possession).map((y) => <option key={y} value={y}>by {y}</option>)}
            </select>
          </label>
        )}
        {/* a plain wa.me link: Google Analytics' own listener counts the tap (lib/site ga4), there is no agent to count it for */}
        {wa && (
          <a href={wa} target="_blank" rel="noopener noreferrer" data-testid="shortlist-whatsapp"
            className="inline-flex min-h-[44px] items-center rounded-full bg-[#0b6b3a] px-5 font-semibold text-white no-underline">
            Send me this shortlist on WhatsApp<span className="sr-only"> (opens in a new tab)</span>
          </a>
        )}
      </div>
      {filtered && (
        <p className="mt-3 text-sm text-slate-700" role="status" data-testid="filter-count">
          {kept.length} of {keys.length < total ? `the first ${keys.length}` : keys.length} projects match.{' '}
          <button type="button" onClick={() => pick({ budget: '', possession: '' })} className="min-h-[44px] font-semibold text-[#0f2340] underline underline-offset-2">Show all</button>
        </p>
      )}
      <ol className="mt-3 grid list-none gap-3 p-0" data-testid="facet-rows">{kept.map(({ i }) => kids[i])}</ol>
      {ask && askLink && <ListAskBar href={askLink} label={ask.label} />}
    </>
  )
}
