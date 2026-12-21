'use client'
import React, { useState } from 'react'
import { BOARD_STAGES, overviewOf, type OverviewBy, type OverviewRow, type Setup } from '@/lib/app/pipeline'
import type { Lead, Stage } from '@/lib/app/types'

const SHORT: Record<Stage, string> = { new: 'New', contacted: 'Contacted', site_visit: 'Visit', negotiating: 'Talks', won: 'Won', lost: 'Lost' }
const INDENT = ['pl-0', 'pl-0', 'pl-5 border-l-2 border-gray-200 ml-3', 'pl-10 border-l-2 border-gray-200 ml-3']

const same = (a: string[], b: string[]) => a.length === b.length && a.every((x) => b.includes(x))

/**
 * The top of the manager's Pipeline: the same buyers as the board in a grid with a column per stage and how many wait on us,
 * grouped by agent or by zone. Everyone is the first row; a row with an arrow opens into the rows it sums up. A row's name filters
 * the board to it; a number filters it and brings that column into view.
 * Counts only: a few leads come in a day, so a percentage would mislead. Red marks waiting on us, never size.
 */
export function PipelineOverview({ leads, setup, now, by, onBy, selected, onPick }: {
  leads: Lead[]; setup?: Setup; now: Date; by: OverviewBy; onBy: (b: OverviewBy) => void
  /** what the board is filtered to */
  selected: { who: string[]; areas: string[] }
  onPick: (row: OverviewRow, stage?: Stage | 'waiting') => void
}) {
  const [open, setOpen] = useState<ReadonlySet<string> | null>(null)
  const root = overviewOf(leads, by, now, setup)
  // a tree: the first level opens from the start so its shape shows; the arrows open and close the rest
  const every = (r: OverviewRow): string[] => r.children.length ? [r.id, ...r.children.flatMap(every)] : []
  const opened: ReadonlySet<string> = open ?? new Set(root.children.filter((c) => c.children.length).map((c) => c.id))
  const all = every(root).filter((id) => id !== '')
  const allOpen = all.length > 0 && all.every((id) => opened.has(id))
  const flat = (r: OverviewRow): OverviewRow[] => [r, ...(r.id === '' || opened.has(r.id) ? r.children.flatMap(flat) : [])]
  const toggle = (id: string) => setOpen(() => {
    const next = new Set(opened)
    if (!next.delete(id)) next.add(id)
    return next
  })

  const cell = (r: OverviewRow, n: number, stage: Stage | 'waiting', label: string) => (
    <td key={stage} className="border-t border-gray-100 p-0.5 text-right">
      <button type="button" disabled={n === 0} onClick={() => onPick(r, stage)} aria-label={`${r.name}, ${label}: ${n}`}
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
        <button type="button" onClick={() => setOpen(allOpen ? new Set() : new Set(all))} className="ml-auto min-h-[36px] px-2 text-sm font-semibold text-blue-700">
          {allOpen ? 'Close all' : 'Open all'}
        </button>
        <div role="group" aria-label="Group by" className="flex overflow-hidden rounded-full border border-gray-300">
          {(['agent', 'area'] as OverviewBy[]).map((b) => (
            <button key={b} type="button" aria-pressed={by === b} onClick={() => { setOpen(null); onBy(b) }}
              className={`min-h-[36px] px-4 text-sm font-semibold ${by === b ? 'bg-[#0f2340] text-white' : 'bg-white text-gray-700'}`}>
              {b === 'agent' ? 'Agent' : 'Area'}
            </button>
          ))}
        </div>
      </div>
      {root.total === 0 ? <p className="text-sm text-gray-600">No buyers yet.</p> : (
        <div className="-mx-3 max-h-[60vh] overflow-auto px-3">
          <table className="w-full min-w-[560px] border-separate border-spacing-0 text-sm">
            <caption className="sr-only">Buyers by {by} and stage</caption>
            <thead className="sticky top-0 z-10 bg-white">
              <tr className="text-xs text-gray-600">
                <th scope="col" className="sticky left-0 z-20 bg-white py-2 pr-2 text-left">{by === 'agent' ? 'Agent › Zone › Area' : 'Zone › Area › Agent'}</th>
                <th scope="col" className="px-2 py-2 text-right text-red-700" title="Waiting on us: nobody reached them yet, or they wrote last">Waiting</th>
                {BOARD_STAGES.map((s) => <th key={s} scope="col" className="px-2 py-2 text-right">{SHORT[s]}</th>)}
              </tr>
            </thead>
            <tbody>
              {flat(root).map((r) => {
                const on = same(selected.who, r.who) && same(selected.areas, r.areas)
                const opens = r.id !== '' && r.children.length > 0
                return (
                  <tr key={r.id || 'all'} aria-selected={on} aria-level={r.level || 1} className={on ? 'bg-blue-50' : ''}>
                    <th scope="row" className={`sticky left-0 z-[5] max-w-[46vw] border-t border-gray-100 py-0.5 pr-2 text-left ${on ? 'bg-blue-50' : 'bg-white'}`}>
                      <div className={`flex items-center gap-1 ${INDENT[r.level]}`}>
                        {opens ? (
                          <button type="button" aria-expanded={opened.has(r.id)} aria-label={`${opened.has(r.id) ? 'Close' : 'Open'} ${r.name}`}
                            onClick={() => toggle(r.id)} className="min-h-[40px] w-7 flex-none text-gray-600">{opened.has(r.id) ? '▾' : '▸'}</button>
                        ) : <span className="w-7 flex-none" />}
                        <button type="button" onClick={() => onPick(r)}
                          className={`min-h-[40px] flex-1 truncate text-left ${r.level === 0 ? 'font-bold text-gray-900' : r.level === 1 ? 'font-semibold text-[#0f2340]' : 'font-normal text-gray-800'}`}>
                          {r.name}
                        </button>
                      </div>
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
      <p className="mt-2 text-xs text-gray-500">Open a row with its arrow. Tap a name to see only those buyers below, or a number to jump to them.</p>
    </section>
  )
}
