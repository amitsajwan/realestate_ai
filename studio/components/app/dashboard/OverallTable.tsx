'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { PillSwitch } from '@/components/app/dashboard/PillSwitch'
import { leadsHref } from '@/lib/app/leadsView'
import { CLOSED_DAYS, overviewOf, type OverviewBy, type OverviewRow, type Setup } from '@/lib/app/pipeline'
import { STAGES, type Stage } from '@/lib/app/stages'
import type { Lead } from '@/lib/app/types'

const INDENT = ['pl-0', 'pl-0', 'pl-5 border-l-2 border-gray-200 ml-3', 'pl-10 border-l-2 border-gray-200 ml-3']

/** A row's buyers, or the ones behind one of its numbers. A state opens as a list; the rest opens on the board, where the states show. */
const hrefOf = (r: OverviewRow, only?: Stage | 'waiting') =>
  leadsHref(only && only !== 'waiting' ? 'leads' : 'pipeline', { who: r.who, area: r.areas, ...(only === 'waiting' ? { need: 'waiting' } : only ? { stage: [only] } : {}) }, 'dashboard')

/**
 * Overall tracking, on the Dashboard: every buyer in a grid with a column per state and how many wait on us, grouped by agent or by
 * zone. Everyone is the first row; a row with an arrow opens into the rows it sums up. A name or a number opens Leads on exactly those
 * buyers (it sat on top of the Pipeline until the team moved it here, 24 Dec 2026).
 * Counts only: a few leads come in a day, so a percentage would mislead. Red marks waiting on us, never size.
 */
export function OverallTable({ leads, setup, now, byPerson }: {
  leads: Lead[]; setup?: Setup; now: Date
  /** False for someone who works alone: then only areas make rows. */
  byPerson: boolean
}) {
  const [by, setBy] = useState<OverviewBy>(byPerson ? 'agent' : 'area')
  const [open, setOpen] = useState<ReadonlySet<string> | null>(null)
  const root = overviewOf(leads, by, now, setup)
  // a tree, closed from the start: one line per agent or zone, and its arrow opens the rest
  const every = (r: OverviewRow): string[] => r.children.length ? [r.id, ...r.children.flatMap(every)] : []
  const opened: ReadonlySet<string> = open ?? new Set()
  const all = every(root).filter((id) => id !== '')
  const allOpen = all.length > 0 && all.every((id) => opened.has(id))
  const flat = (r: OverviewRow): OverviewRow[] => [r, ...(r.id === '' || opened.has(r.id) ? r.children.flatMap(flat) : [])]
  const toggle = (id: string) => setOpen(() => {
    const next = new Set(opened)
    if (!next.delete(id)) next.add(id)
    return next
  })

  const cell = (r: OverviewRow, n: number, only: Stage | 'waiting', label: string) => {
    const cls = `min-h-[40px] w-full items-center justify-end rounded-lg px-2 tabular-nums [display:flex] ${
      n === 0 ? 'text-gray-400' : only === 'waiting' ? 'bg-red-50 font-bold text-red-700' : 'text-gray-900 hover:bg-gray-100'}`
    return (
      <td key={only} className="border-t border-gray-100 p-0.5">
        {n === 0 ? <span className={cls}>0</span> : <Link href={hrefOf(r, only)} aria-label={`${r.name}, ${label}: ${n}`} className={`${cls} no-underline`}>{n}</Link>}
      </td>
    )
  }

  return (
    <section aria-label="Overall tracking" className="space-y-2">
      <div className="flex-wrap items-center gap-2 [display:flex]">
        <h2 className="flex-1 text-lg font-semibold text-gray-900">Overall tracking</h2>
        {all.length > 0 && <button type="button" onClick={() => setOpen(allOpen ? new Set() : new Set(all))} className="min-h-[40px] px-2 text-sm font-semibold text-blue-700">{allOpen ? 'Close all' : 'Open all'}</button>}
        {byPerson && <PillSwitch label="Group by" options={[{ key: 'agent', label: 'By agent' }, { key: 'area', label: 'By area' }]} value={by} onChange={(b) => { setOpen(null); setBy(b) }} />}
      </div>
      <div className="rounded-2xl bg-white p-3 shadow-sm">
      {root.total === 0 ? <p className="text-sm text-gray-600">No buyers yet.</p> : (
        <div className="-mx-3 isolate max-h-[60vh] overflow-auto px-3">
          <table className="w-full min-w-[720px] border-separate border-spacing-0 text-sm">
            <caption className="sr-only">Buyers by {by} and stage</caption>
            <thead className="sticky top-0 z-10 bg-white">
              <tr className="text-xs text-gray-600">
                <th scope="col" className="sticky left-0 z-20 bg-white py-2 pr-2 text-left">{by === 'agent' ? 'Agent › Zone › Area' : 'Zone › Area › Agent'}</th>
                <th scope="col" className="px-2 py-2 text-right text-red-700" title="Waiting on us: nobody reached them yet, or they wrote last">Waiting</th>
                {STAGES.map((s) => <th key={s.key} scope="col" className="px-2 py-2 text-right">{s.label}</th>)}
              </tr>
            </thead>
            <tbody>
              {flat(root).map((r) => {
                const opens = r.id !== '' && r.children.length > 0
                return (
                  <tr key={r.id || 'all'}>
                    <th scope="row" className="sticky left-0 z-[5] max-w-[46vw] border-t border-gray-100 bg-white py-0.5 pr-2 text-left">
                      <div className={`items-center gap-1 [display:flex] ${INDENT[r.level]}`}>
                        {opens ? (
                          <button type="button" aria-expanded={opened.has(r.id)} aria-label={`${opened.has(r.id) ? 'Close' : 'Open'} ${r.name}`}
                            onClick={() => toggle(r.id)} className="min-h-[40px] w-7 flex-none text-gray-600">{opened.has(r.id) ? '▾' : '▸'}</button>
                        ) : <span className="w-7 flex-none" />}
                        <Link href={hrefOf(r)}
                          className={`!min-h-[40px] flex-1 items-center truncate no-underline [display:flex] ${r.level === 0 ? 'font-bold text-gray-900' : r.level === 1 ? 'font-semibold text-[#0f2340]' : 'font-normal text-gray-800'}`}>
                          {r.name}
                        </Link>
                      </div>
                    </th>
                    {cell(r, r.waiting, 'waiting', 'waiting on us')}
                    {STAGES.map((s) => cell(r, r.stages[s.key], s.key, s.label))}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
      </div>
      <p className="text-xs text-gray-600">Tap a name or a number to open those leads. Won, Lost and Not interested are the last {CLOSED_DAYS} days.</p>
    </section>
  )
}
