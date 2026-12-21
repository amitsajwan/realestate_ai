'use client'
import React from 'react'
import { BOARD_STAGES, overviewOf, type OverviewBy, type OverviewRow } from '@/lib/app/pipeline'
import type { Lead, Stage } from '@/lib/app/types'

const SHORT: Record<Stage, string> = { new: 'New', contacted: 'Contacted', site_visit: 'Visit', negotiating: 'Talks', won: 'Won', lost: 'Lost' }

/**
 * The top of the manager's Pipeline: the same buyers as the board, one row per agent or per area and a column per stage, with how
 * many wait on us. A row's name filters the board to that agent or area; a number filters it and brings that column into view.
 * Counts only: a few leads come in a day, so a percentage would mislead. Red marks waiting on us, never size.
 */
export function PipelineOverview({ leads, now, by, onBy, selected, onPick }: {
  leads: Lead[]; now: Date; by: OverviewBy; onBy: (b: OverviewBy) => void
  /** the row the board is filtered to, if any */
  selected: string | null
  onPick: (key: string | null, stage?: Stage | 'waiting') => void
}) {
  const rows = overviewOf(leads, by, now)
  const all: OverviewRow = rows.reduce((t, r) => {
    for (const s of BOARD_STAGES) t.stages[s] += r.stages[s]
    t.open += r.open; t.waiting += r.waiting; t.total += r.total
    return t
  }, { key: '', name: 'Everyone', stages: Object.fromEntries(BOARD_STAGES.map((s) => [s, 0])) as Record<Stage, number>, open: 0, waiting: 0, total: 0 })

  const cell = (r: OverviewRow, n: number, stage: Stage | 'waiting', label: string) => (
    <td key={stage} className="p-0.5 text-right">
      <button type="button" disabled={n === 0} onClick={() => onPick(r.key || null, stage)} aria-label={`${r.name}, ${label}: ${n}`}
        className={`min-h-[40px] w-full rounded-lg px-2 text-right tabular-nums disabled:text-gray-300 ${
          stage === 'waiting' && n > 0 ? 'bg-red-50 font-bold text-red-700' : 'text-gray-900 hover:bg-gray-100'}`}>
        {n}
      </button>
    </td>
  )

  return (
    <section aria-label="Overview" className="rounded-2xl bg-white p-3 shadow-sm">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h2 className="font-semibold text-gray-900">By {by === 'agent' ? 'agent' : 'area'}</h2>
        <div role="group" aria-label="Group by" className="flex overflow-hidden rounded-full border border-gray-300">
          {(['agent', 'area'] as OverviewBy[]).map((b) => (
            <button key={b} type="button" aria-pressed={by === b} onClick={() => onBy(b)}
              className={`min-h-[36px] px-4 text-sm font-semibold ${by === b ? 'bg-[#0f2340] text-white' : 'bg-white text-gray-700'}`}>
              {b === 'agent' ? 'Agent' : 'Area'}
            </button>
          ))}
        </div>
      </div>
      {rows.length === 0 ? <p className="text-sm text-gray-600">No buyers yet.</p> : (
        <div className="-mx-3 max-h-[50vh] overflow-auto px-3">
          <table className="w-full min-w-[520px] border-separate border-spacing-0 text-sm">
            <caption className="sr-only">Buyers by {by} and stage</caption>
            <thead className="sticky top-0 z-10 bg-white">
              <tr className="text-xs text-gray-600">
                <th scope="col" className="sticky left-0 z-20 bg-white py-2 pr-2 text-left">{by === 'agent' ? 'Agent' : 'Area'}</th>
                <th scope="col" className="px-2 py-2 text-right text-red-700" title="Waiting on us: nobody reached them yet, or they wrote last">Waiting</th>
                {BOARD_STAGES.map((s) => <th key={s} scope="col" className="px-2 py-2 text-right">{SHORT[s]}</th>)}
              </tr>
            </thead>
            <tbody>
              {[all, ...rows].map((r) => {
                const on = r.key ? selected === r.key : selected === null
                return (
                  <tr key={r.key || 'all'} aria-selected={on} className={on ? 'bg-blue-50' : ''}>
                    <th scope="row" className={`sticky left-0 z-[5] max-w-[40vw] border-t border-gray-100 py-0.5 pr-2 text-left ${on ? 'bg-blue-50' : 'bg-white'}`}>
                      <button type="button" onClick={() => onPick(r.key || null)}
                        className={`min-h-[40px] w-full truncate text-left ${r.key ? 'font-semibold text-[#0f2340] underline decoration-gray-300 underline-offset-4' : 'font-bold text-gray-900'}`}>
                        {r.name}
                      </button>
                    </th>
                    {cell(r, r.waiting, 'waiting', 'waiting on us')}
                    {BOARD_STAGES.map((s) => cell(r, r.stages[s], s, SHORT[s]))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-gray-500">Tap a name to see only their buyers below, or a number to jump to them.</p>
    </section>
  )
}
