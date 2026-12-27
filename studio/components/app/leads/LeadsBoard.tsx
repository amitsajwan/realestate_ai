'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { LeadCard, type OnAct } from '@/components/app/LeadCard'
import type { LeadsData } from '@/components/app/leads/useLeads'
import { formatPrice } from '@/lib/app/format'
import { leadsHref } from '@/lib/app/leadsView'
import { reasonLabel } from '@/lib/app/outcomes'
import { columnsOf, totalLine } from '@/lib/app/pipeline'
import { isClosed, stageMeaning } from '@/lib/app/stages'
import type { Lead, PipelineColumn } from '@/lib/app/types'

/**
 * The Pipeline: a column per state, as the admin set them (/studio/pipeline/columns). A card is dragged to another column on a computer
 * and moved from its ⋯ anywhere; both ask the same thing (MoveLead). The closed columns are folded to a strip so the open ones have the
 * room; a tap opens one, and a card can be dropped on it folded.
 */
export function LeadsBoard({ data, leads, filtered, desk, showWho, canAssign, now, onAct, onMore, onDrop }: {
  data: LeadsData
  /** Filtered and in order: the columns keep it. */
  leads: Lead[]
  /** A filter counts its own cards; without one the server's totals count everyone, also past the 1000 leads a list holds. */
  filtered: boolean
  desk: boolean; showWho: boolean; canAssign: (l: Lead) => boolean; now: Date
  onAct: (l: Lead) => OnAct | undefined; onMore: (l: Lead) => void; onDrop: (l: Lead, to: PipelineColumn) => void
}) {
  const { columns, totals, titles } = data
  const [dragging, setDragging] = useState<string | null>(null)
  const [opened, setOpened] = useState<string[]>([])
  const cards = columnsOf(leads, columns, now)
  const rows = Object.fromEntries(totals.stages.map((r) => [r.stage, r]))
  const alone = (c: PipelineColumn) => columns.filter((x) => x.stage === c.stage).length === 1
  const firstOf = (c: PipelineColumn) => columns.find((x) => x.stage === c.stage)?.id === c.id
  const hidden = columns.filter((c) => c.hidden && cards[c.id].length > 0)

  const drop = (c: PipelineColumn): React.HTMLAttributes<HTMLElement> => ({
    onDragOver: (e) => { if (dragging) e.preventDefault() },
    onDrop: (e) => {
      e.preventDefault()
      const lead = data.leads.find((l) => l.id === (e.dataTransfer?.getData('text/plain') || dragging))
      setDragging(null)
      if (lead && !cards[c.id].some((l) => l.id === lead.id)) onDrop(lead, c)
    },
  })
  const toggle = (id: string) => setOpened((o) => (o.includes(id) ? o.filter((x) => x !== id) : [...o, id]))

  return (
    <div className="space-y-3">
      <p data-testid="pipeline-summary" className="text-sm text-gray-700 empty:hidden">
        {/* the whole pipeline's worth: said only while the whole pipeline is on show */}
        {!filtered && <>
          <b>{totals.open.count}</b> open {totals.open.count === 1 ? 'buyer' : 'buyers'}
          {totals.open.valued > 0 && <> · <b>{formatPrice(totals.open.value_inr)}</b> expected from {totals.open.valued}</>}
          {rows.lost?.count ? <> · {rows.lost.count} lost in {totals.closed_days} days{totals.top_lost_reason ? `, mostly ${reasonLabel(totals.top_lost_reason).toLowerCase()}` : ''}</> : null}
        </>}
        {hidden.length > 0 && <>{!filtered && ' · '}Hidden: {hidden.map((c, i) => (
          <React.Fragment key={c.id}>{i > 0 && ', '}<Link href={leadsHref('leads', { stage: [c.stage] })} className="font-semibold text-blue-700 underline">{c.name} ({cards[c.id].length})</Link></React.Fragment>
        ))}</>}
      </p>
      <div role="list" aria-label="Pipeline" className="-mx-4 snap-x snap-mandatory items-stretch gap-2.5 overflow-x-auto px-4 pb-4 [display:flex] lg:mx-0 lg:snap-none lg:px-0">
        {columns.filter((c) => !c.hidden).map((c) => {
          const mine = cards[c.id]
          const total = filtered || !alone(c) ? mine.length : rows[c.stage]?.count ?? mine.length
          const bg = dragging ? 'bg-blue-50' : 'bg-gray-100'
          if (isClosed(c.stage) && !opened.includes(c.id)) {
            return (
              <section key={c.id} role="listitem" aria-label={c.name} {...drop(c)} className={`w-[46px] flex-none rounded-2xl ${bg}`}>
                <button type="button" aria-expanded={false} aria-label={`Open ${c.name}, ${total}`} onClick={() => toggle(c.id)} className="h-full min-h-[200px] w-full flex-col items-center gap-2.5 py-3 [display:flex]">
                  <span className="text-sm tabular-nums text-gray-600">{total}</span>
                  <span className={`text-sm font-semibold [writing-mode:vertical-rl] ${c.stage === 'won' ? 'text-green-800' : 'text-gray-700'}`}>{c.name}</span>
                </button>
              </section>
            )
          }
          return (
            <section key={c.id} role="listitem" aria-label={c.name} data-stage={c.stage} {...drop(c)}
              className={`w-[82vw] max-w-[320px] flex-none snap-start space-y-2 rounded-2xl p-2 lg:w-auto lg:min-w-[220px] lg:max-w-none lg:flex-1 ${bg}`}>
              <header className="px-1">
                <h2 className="items-baseline justify-between font-semibold text-gray-900 [display:flex]">
                  {isClosed(c.stage) ? <button type="button" aria-expanded onClick={() => toggle(c.id)}>{c.name} <span aria-hidden className="text-gray-500">‹</span></button> : <span>{c.name}</span>}
                  <span className="text-sm font-normal tabular-nums text-gray-600">{total}</span>
                </h2>
                {/* a column the admin added has its own meaning; the state's stands under the first */}
                {firstOf(c) && <p data-testid="column-meaning" className="text-xs text-gray-600 first-letter:uppercase">{stageMeaning(c.stage)}</p>}
                {!filtered && alone(c) && !!rows[c.stage]?.valued && <p className="text-xs text-gray-600">{totalLine(rows[c.stage])}</p>}
              </header>
              {mine.map((l) => (
                <article key={l.id} draggable aria-label={l.name || 'Buyer'}
                  onDragStart={(e) => { e.dataTransfer?.setData('text/plain', l.id); setDragging(l.id) }} onDragEnd={() => setDragging(null)}
                  className="rounded-xl bg-white p-3 shadow-sm lg:cursor-grab">
                  <LeadCard lead={l} title={l.first_listing_id ? titles[l.first_listing_id] : undefined} desk={desk} who={showWho} canAssign={canAssign(l)} now={now} onAct={onAct(l)} onMore={() => onMore(l)} />
                </article>
              ))}
              {total > mine.length && <p className="px-1 text-xs text-gray-600">{total - mine.length} older ones are not shown here.</p>}
              {total === 0 && <p className="px-1 text-xs text-gray-500">Nobody here.</p>}
            </section>
          )
        })}
      </div>
      <p className="text-xs text-gray-500">Won, Lost and Not interested show the last {totals.closed_days} days. A value is what you expect the deal to be worth; nothing is guessed.</p>
    </div>
  )
}
