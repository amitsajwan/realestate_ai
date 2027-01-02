'use client'
import React, { useState } from 'react'
import { useMinWidth } from '@/components/app/lead/useWide'
import { MultiPick } from '@/components/app/MultiPick'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, Choice, ChoiceMany, inputCls } from '@/components/app/ui'
import type { Leads, LeadsData } from '@/components/app/leads/useLeads'
import { bhkOfLine } from '@/lib/app/projectLink'
import { originKey, sourceLabel } from '@/lib/app/leads'
import {
  ALL_OPEN, BUDGETS, filterCount, leadsIn, NEED_LABEL, nothingPicked, savedNow, SORTS, TABS,
  type LeadsView, type ListFilter, type Need, type SavedView, type Sort,
} from '@/lib/app/leadsView'
import { isUnassigned, NOT_GIVEN, workersOf, zonesOf } from '@/lib/app/pipeline'
import { STAGES } from '@/lib/app/stages'
import type { Lead, Temperature } from '@/lib/app/types'

const MORE: ListFilter[] = ['stage', 'from', 'heat', 'bhk', 'budget', 'project']
const HEAT: Array<{ key: Temperature; label: string }> = [{ key: 'hot', label: 'Hot' }, { key: 'warm', label: 'Warm' }, { key: 'cold', label: 'Cold' }]
/** The sorts that are not a heading of the List. */
const MENU: Sort[] = ['buyer', 'newest', 'best', 'oldest', 'needs', 'waiting', 'followup', 'hottest', 'value', 'activity']

/** Every value these leads have, the most common first. */
function found(leads: Lead[], read: (l: Lead) => string | null | undefined): string[] {
  const n = new Map<string, number>()
  for (const l of leads) { const k = read(l); if (k) n.set(k, (n.get(k) ?? 0) + 1) }
  return [...n.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([k]) => k)
}

/** The filters, the sort and the tabs over the leads: the same bar on Pipeline and List. */
export function LeadsBar({ data, byPerson, view, saved, canSave, now, passed, onPassed, onChange, onView, onSave, onForget }: {
  data: LeadsData; byPerson: Leads['byPerson']; view: LeadsView; saved: SavedView[]; canSave: boolean; now: Date
  /** The desk's list of leads it gave to agents, with the rules that give them; null when this person has none. */
  passed: boolean | null; onPassed: (on: boolean) => void
  onChange: (p: Partial<LeadsView>) => void; onView: (v: LeadsView) => void; onSave: (name: string) => void; onForget: (name: string) => void
}) {
  const [sheet, setSheet] = useState<'more' | 'save' | null>(null)
  const { leads, setup } = data
  const more = filterCount(view, MORE) + Number(!!view.need && !TABS.some((t) => t.need === view.need))
  const mine = savedNow(view, saved)
  const count = (v: LeadsView) => leadsIn(leads, v, setup, now).length
  const custom = view.need && !TABS.some((t) => t.need === view.need) ? view.need : null
  const tab = (key: string, label: string, n: number | null, on: boolean, pick: () => void) => (
    <button key={key} type="button" aria-pressed={on} onClick={pick}
      className={`min-h-[40px] flex-none items-center gap-2 whitespace-nowrap rounded-full border px-3.5 text-sm font-semibold [display:flex] ${on ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`}>
      {label}{n !== null && <span className={`rounded-full px-1.5 text-xs tabular-nums ${on ? 'bg-white/20' : 'bg-gray-200'}`}>{n}</span>}
    </button>
  )
  const wide = useMinWidth(1024)
  // on a phone these two move into the Filters sheet, so the buyers start near the top; the sort stays in sight under the search
  const agent = byPerson && (
    <MultiPick label="Agent" all="Everyone" value={view.who} onChange={(who) => onChange({ who })}
      groups={[{ options: [{ key: NOT_GIVEN, name: 'Not given yet', count: leads.filter(isUnassigned).length }, ...workersOf(leads).map((w) => ({ key: w.id, name: w.name, count: w.count }))] }]} />
  )
  const area = (
    <MultiPick label="Area" all="All areas" value={view.area} onChange={(area) => onChange({ area })}
      groups={zonesOf(leads, setup).map((z) => ({ name: z.zone, count: z.count, options: z.areas }))} />
  )
  const sort = (
    <label className={wide ? 'block text-xs font-semibold text-gray-600' : 'items-center gap-2 text-sm font-semibold text-gray-600 [display:flex]'}>Sort
      <select value={view.sort} onChange={(e) => onChange({ sort: e.target.value as Sort, back: false })} className={`${inputCls} !min-h-[44px] !text-sm ${wide ? 'mt-1' : '!w-auto'}`}>
        {/* one picked on a heading of the List shows here too */}
        {[...MENU, ...(MENU.includes(view.sort) ? [] : [view.sort])].map((s) => <option key={s} value={s}>{SORTS[s]}</option>)}
      </select>
    </label>
  )
  const on = more + (wide ? 0 : filterCount(view, ['who', 'area']))
  return (
    <div className="space-y-2.5">
      <div role="group" aria-label="Filters" className={`items-end gap-2 [display:flex] lg:[display:grid] ${byPerson ? 'lg:grid-cols-[1fr_1fr_auto_1.4fr_1fr]' : 'lg:grid-cols-[1fr_auto_1.4fr_1fr]'}`}>
        {wide && agent}{wide && area}
        <button type="button" onClick={() => setSheet('more')}
          className={`order-last min-h-[44px] flex-none whitespace-nowrap rounded-xl border px-4 text-sm font-semibold lg:order-none ${on ? 'border-[#0f2340] bg-[#e7ebf2] text-[#0f2340]' : 'border-gray-300 bg-white text-gray-800'}`}>
          {wide ? 'More filters' : 'Filters'}{on ? ` (${on})` : ''}
        </button>
        <label className="min-w-0 flex-1 text-xs font-semibold text-gray-600"><span className="sr-only lg:not-sr-only">Search</span>
          <input type="search" value={view.q} onChange={(e) => onChange({ q: e.target.value })} placeholder="Name, project, phone" className={`${inputCls} !min-h-[44px] !text-base lg:mt-1 lg:!text-sm`} />
        </label>
        {wide && sort}
      </div>
      {!wide && sort}
      <div role="group" aria-label="Show" className="-mx-4 gap-2 overflow-x-auto px-4 [display:flex] [scrollbar-width:none]">
        {TABS.map((t) => tab(t.need || 'open', t.label, count({ ...view, need: t.need }), !passed && !mine && view.need === t.need, () => { onPassed(false); onChange({ need: t.need }) }))}
        {!mine && custom && tab('custom', NEED_LABEL[custom], count(view), !passed, () => undefined)}
        {saved.map((s) => tab(`saved-${s.name}`, s.name, count(s.view), !passed && mine === s, () => { onPassed(false); onView(s.view) }))}
        {passed !== null && tab('passed', 'Passed to agents', null, passed, () => onPassed(true))}
        {!passed && !mine && canSave && !nothingPicked(view) && (
          <button type="button" onClick={() => setSheet('save')} className="min-h-[40px] flex-none whitespace-nowrap rounded-full border border-dashed border-gray-500 px-3.5 text-sm font-semibold text-gray-800">+ Save this filter</button>
        )}
        {!passed && mine && <button type="button" onClick={() => onForget(mine.name)} className="min-h-[40px] flex-none whitespace-nowrap px-2 text-sm font-semibold text-gray-700 underline">Remove this tab</button>}
        {!passed && (!nothingPicked(view) || view.need) && (
          <button type="button" onClick={() => onView({ ...ALL_OPEN, sort: view.sort, back: view.back })} className="min-h-[40px] flex-none whitespace-nowrap px-2 text-sm font-semibold text-[#0f2340] underline">Clear</button>
        )}
      </div>
      {sheet === 'more' && <MoreFilters top={!wide && <>{agent}{area}</>} leads={leads} view={view} found={count(view)} onChange={onChange} onDismiss={() => setSheet(null)} />}
      {sheet === 'save' && <SaveFilter taken={saved.map((s) => s.name)} onSave={(name) => { onSave(name); setSheet(null) }} onDismiss={() => setSheet(null)} />}
    </div>
  )
}

function MoreFilters({ top, leads, view, found: n, onChange, onDismiss }: { top: React.ReactNode; leads: Lead[]; view: LeadsView; found: number; onChange: (p: Partial<LeadsView>) => void; onDismiss: () => void }) {
  const same = (keys: string[]) => keys.map((k) => ({ key: k, label: k }))
  const lists: Array<{ title: string; key: ListFilter; options: Array<{ key: string; label: string }> }> = [
    { title: 'State', key: 'stage', options: STAGES },
    { title: 'Hot, warm, cold', key: 'heat', options: HEAT },
    { title: 'BHK', key: 'bhk', options: same(found(leads, (l) => bhkOfLine(l.requirement_line)).sort()) },
    { title: 'Budget', key: 'budget', options: BUDGETS },
    { title: 'Source', key: 'from', options: found(leads, originKey).map((k) => ({ key: k, label: sourceLabel(k) })) },
    { title: 'Project', key: 'project', options: same(found(leads, (l) => l.project?.name)) },
  ]
  const needs: Need[] = ['due', 'recent', 'idle', 'no_visit', 'interest']
  return (
    <BottomSheet title={top ? 'Filters' : 'More filters'} onDismiss={onDismiss}>
      {top}
      <Block title="Needs"><Choice<Need> label="Needs" options={needs.map((k) => ({ key: k, label: NEED_LABEL[k] }))} value={view.need || null} onChange={(need) => onChange({ need: need ?? '' })} /></Block>
      {lists.filter((x) => x.options.length > 0).map((x) => (
        <Block key={x.key} title={x.title}><ChoiceMany label={x.title} options={x.options} value={view[x.key] as string[]} onChange={(v) => onChange({ [x.key]: v })} /></Block>
      ))}
      <Btn onClick={onDismiss}>Show {n} {n === 1 ? 'lead' : 'leads'}</Btn>
    </BottomSheet>
  )
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-2"><h3 className="text-sm font-semibold text-gray-900">{title}</h3>{children}</section>
}

function SaveFilter({ taken, onSave, onDismiss }: { taken: string[]; onSave: (name: string) => void; onDismiss: () => void }) {
  const [name, setName] = useState('')
  const clean = name.trim()
  return (
    <BottomSheet title="Save this filter" onDismiss={onDismiss}>
      <label htmlFor="filter-name" className="block text-sm text-gray-700">It becomes a tab on Leads, with its sort. Only you see it, on this device.</label>
      <input id="filter-name" className={inputCls} maxLength={30} value={name} onChange={(e) => setName(e.target.value)} placeholder="Baner, 2 BHK, hot" />
      {taken.includes(clean) && <p className="text-sm text-gray-700">You have a tab with this name. It will be replaced.</p>}
      <Btn disabled={!clean} onClick={() => onSave(clean)}>Save</Btn>
    </BottomSheet>
  )
}
