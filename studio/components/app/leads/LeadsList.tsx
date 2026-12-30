'use client'
import Link from 'next/link'
import React from 'react'
import { aboutAndWants, ActionButton, LeadCard, StepLine, WhoText, type OnAct } from '@/components/app/LeadCard'
import { useMinWidth } from '@/components/app/lead/useWide'
import { OutcomeBadge } from '@/components/app/OutcomeSheets'
import { AbroadTag } from '@/components/app/AbroadTag'
import { InterestTag } from '@/components/app/InterestTag'
import { TempChip } from '@/components/app/ui'
import { expectedPrice } from '@/lib/app/projectLink'
import { timeAgo } from '@/lib/app/format'
import { cardActions, leadHref, nextStep } from '@/lib/app/leadCard'
import type { LeadsView, Sort } from '@/lib/app/leadsView'
import { columnOf } from '@/lib/app/pipeline'
import { isClosed } from '@/lib/app/stages'
import type { Lead, PipelineColumn } from '@/lib/app/types'

interface Props {
  leads: Lead[]; titles: Record<string, string>; columns: PipelineColumn[]; selected: string | null
  desk: boolean; showWho: boolean; canAssign: (l: Lead) => boolean; now: Date
  view: LeadsView; onChange: (p: Partial<LeadsView>) => void
  onAct: (l: Lead) => OnAct | undefined; onMore: (l: Lead) => void
  /** The leads ticked to be moved together; null or absent when nothing is being ticked. */
  picked?: string[] | null; onPick?: (ids: string[]) => void
}

function Tick({ lead, picked, onPick }: { lead: Lead } & Pick<Props, 'picked' | 'onPick'>) {
  if (!picked) return null
  const on = picked.includes(lead.id)
  return (
    <label className="relative z-10 min-h-[44px] min-w-[36px] flex-none cursor-pointer items-center justify-center [display:flex]">
      <input type="checkbox" className="h-5 w-5" aria-label={`Select ${lead.name || 'Buyer'}`} checked={on}
        onChange={() => onPick?.(on ? picked.filter((x) => x !== lead.id) : [...picked, lead.id])} />
    </label>
  )
}

/** The List: a table on a computer, whose headings sort it, and the same cards as the Pipeline on a phone. */
export function LeadsList(p: Props) {
  const table = useMinWidth(1024)
  if (p.leads.length === 0) return <p className="rounded-2xl bg-white p-6 text-center text-sm text-gray-600">No leads here. Clear a filter to see more.</p>
  if (table) return <Table {...p} />
  return (
    <ul className="space-y-2 p-0">
      {p.leads.map((l) => (
        <li key={l.id} className="items-start gap-2 rounded-2xl bg-white p-3 shadow-sm [display:flex]">
          <Tick lead={l} picked={p.picked} onPick={p.onPick} />
          <div className="min-w-0 flex-1"><LeadCard lead={l} title={l.first_listing_id ? p.titles[l.first_listing_id] : undefined} who={p.showWho} desk={p.desk} canAssign={p.canAssign(l)} now={p.now} onAct={p.onAct(l)} onMore={() => p.onMore(l)} /></div>
        </li>
      ))}
    </ul>
  )
}

function Table({ leads, titles, columns, selected, desk, showWho, canAssign, now, view, onChange, onAct, onMore, picked, onPick }: Props) {
  // a second tap on a heading turns the order round
  const heading = (label: string, sort: Sort) => {
    const on = view.sort === sort
    return (
      <th scope="col" aria-sort={on ? (view.back ? 'descending' : 'ascending') : undefined} className="px-3 py-1 text-left font-semibold">
        <button type="button" onClick={() => onChange({ sort, back: on && !view.back })} className={`min-h-[36px] whitespace-nowrap ${on ? 'text-[#0f2340]' : ''}`}>
          {label} <span aria-hidden>{on ? (view.back ? '↑' : '↓') : '↕'}</span>
        </button>
      </th>
    )
  }
  const cell = 'border-t border-gray-100 px-3 py-2 align-middle'
  return (
    <div className="isolate overflow-x-auto rounded-2xl bg-white shadow-sm">
      <table className="w-full min-w-[900px] border-separate border-spacing-0 text-sm">
        <caption className="sr-only">Leads</caption>
        <thead><tr className="text-xs text-gray-600">
          {heading('Buyer', 'name')}{heading('What now', 'needs')}
          <th scope="col" className="px-3 text-left font-semibold">Wants</th>
          {heading('State', 'stage')}{showWho && heading('Agent', 'agent')}{heading('Came in', 'newest')}
          <th scope="col"><span className="sr-only">Actions</span></th>
        </tr></thead>
        <tbody>
          {leads.map((l) => {
            const { about, wants } = aboutAndWants(l, l.first_listing_id ? titles[l.first_listing_id] : undefined)
            const { actions, filled } = cardActions(l, { canAssign: canAssign(l), desk, now })
            const name = l.name || 'Buyer'
            return (
              <tr key={l.id} aria-label={name} className={`relative ${selected === l.id ? 'bg-[#e7ebf2]' : 'hover:bg-gray-50'}`}>
                <td className={cell}>
                  <span className="items-center gap-2 [display:flex]">
                    <Tick lead={l} picked={picked} onPick={onPick} />
                    <Link href={leadHref(l.id)} className="!min-h-0 max-w-[160px] truncate font-semibold text-gray-900 no-underline after:absolute after:inset-0">{name}</Link>
                    <span className="flex-none whitespace-nowrap">{isClosed(l.stage) ? <OutcomeBadge outcome={l.outcome} /> : <TempChip temperature={l.temperature} score={l.score} />}</span>
                  </span>
                  <AbroadTag abroad={l.abroad} />
                  <InterestTag eoi={l.eoi} />
                </td>
                <td className={cell}><StepLine step={nextStep(l, now)} className="inline-block" /></td>
                <td className={`${cell} max-w-[320px]`}><span className="block truncate font-semibold text-gray-900">{about}</span><span className="block truncate text-gray-600">{[!l.budget_inr && expectedPrice(l.project?.price, null)?.replace(/^Expected /, ''), wants].filter(Boolean).join(' · ')}</span></td>
                <td className={`${cell} whitespace-nowrap`}>{columnOf(l, columns).name}</td>
                {showWho && <td className={`${cell} whitespace-nowrap`}><WhoText lead={l} canAssign={canAssign(l)} /></td>}
                <td className={`${cell} whitespace-nowrap text-gray-600`}>{l.created_at ? timeAgo(l.created_at, now) : ''}</td>
                <td className={cell}>
                  <span className="relative z-10 justify-end gap-1.5 [display:flex]">
                    {actions.slice(0, 2).map((a, i) => <ActionButton key={a.do} a={a} lead={l} small={i > 0 || a.do === 'call' || a.do === 'whatsapp'} filled={filled && i === 0} onAct={onAct(l)} />)}
                    <button type="button" onClick={() => onMore(l)} aria-label={`More for ${name}`} className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-3 text-lg font-bold leading-none text-gray-800">⋯</button>
                  </span>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
