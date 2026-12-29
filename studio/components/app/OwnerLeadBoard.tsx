'use client'
import { AbroadTag } from '@/components/app/AbroadTag'
import Link from 'next/link'
import React, { useEffect, useMemo, useState } from 'react'
import { AgentAsks } from '@/components/app/AgentAsks'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { PassBox } from '@/components/app/PassBox'
import { ProjectLine } from '@/components/app/ProjectLine'
import { STAGES } from '@/lib/app/stages'
import { errorMessage } from '@/lib/app/client'
import { contactLine } from '@/lib/app/leads'
import { expectedPrice } from '@/lib/app/projectLink'
import {
  OWNER_TABS, RANGES, SORTS, areaCounts, waitingOf, boardApi, reachedShort, inRange, isLate, matchesSearch, needLine, onTab, projectOf, reachedLine, sortCards, waitedText,
  type BoardCard, type BoardTotals, type OwnerTab, type Range, type SortKey,
} from '@/lib/app/leadBoard'

/**
 * The owner's lead board (owner's design, 5 Dec 2026): it answers "who is waiting on us, and what did we promise?", where the old
 * board answered "who came in?". Four numbers on top, tabs by stage (it opens on Act now), the newest lead on top (owner, 27 Dec
 * 2026) or sorted by who has waited longest, each row with what the buyer needs, what they asked of us, how long they have waited (red past 12 hours), where they
 * came from, who has the lead, its status and whether a person has reached them. Tapping a row opens what we owe them and what
 * happened, with the buttons to act. Agents keep the card board (lead-board/page.tsx).
 */
const STAGE_WORD = Object.fromEntries(STAGES.map((s) => [s.key, s.label])) as Record<string, string>
const DOT: Record<string, string> = { buyer: 'bg-orange-600', bot: 'bg-gray-400', team: 'bg-blue-700', auto: 'bg-gray-300', site: 'bg-gray-400', call: 'bg-green-600' }
const PASSED_BY: Record<string, string> = { owner: 'by you', board: 'from the board', rule: 'by a rule', auto_callback: 'automatically, by area' }

export function OwnerLeadBoard({ items, totals, onChange, onViewAsAgent }: { items: BoardCard[]; totals?: BoardTotals; onChange: () => void; onViewAsAgent?: () => void }) {
  const [tab, setTab] = useState<OwnerTab>('act')
  // an alert that an agent asked opens straight on Agents asked (?tab=asks)
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get('tab') === 'asks') setTab('asks')
  }, [])
  const [range, setRange] = useState<Range>(7)
  const [sort, setSort] = useState<SortKey>('newest')
  const [area, setArea] = useState<string | null>(null)
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  // a computer shows a panel beside the table for one lead at a time, the first one until another is picked; Assign opens it on
  // the pass box
  const [picked, setPicked] = useState<{ ref: string; assign: boolean } | null>(null)
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 60_000)
    return () => clearInterval(id)
  }, [])

  // every tab keeps to the date range, Act now too (older unkept promises: All time)
  // Agents asked keeps to no date: an ask from October is still an agent waiting on us
  const dated = (c: BoardCard, t: OwnerTab) => t === 'asks' || inRange(c, range, now)
  const kept = (c: BoardCard, t: OwnerTab) => onTab(c, t) && dated(c, t) && matchesSearch(c, q)
    && (!area || c.areas.includes(area))
  // the areas of the leads on this tab, busiest first, with how many each has (the owner, 5 Dec 2026: "how do we see by area")
  const areas = areaCounts(items.filter((c) => onTab(c, tab) && dated(c, tab) && matchesSearch(c, q)))
  const counts = useMemo(() => Object.fromEntries(OWNER_TABS.map(({ key }) => [key, items.filter((c) => kept(c, key)).length])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [items, range, q, now, area])
  const shown = sortCards(items.filter((c) => kept(c, tab)), sort)
  const today = new Date(now).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', timeZone: 'Asia/Kolkata' })

  const selected = shown.find((c) => c.ref === picked?.ref) ?? shown[0]

  return (
    <div className="space-y-4 lg:space-y-5">
      <div className="space-y-3 lg:flex lg:flex-wrap lg:items-end lg:justify-between lg:gap-4 lg:space-y-0">
      <div className="space-y-1">
        <h1 className="text-2xl font-bold text-gray-900 lg:text-[28px]">Lead board</h1>
        <p className="text-sm text-gray-600">{today} · sorted by {SORTS.find((o) => o.key === sort)!.label.toLowerCase()}</p>
      </div>
      <div className="flex flex-wrap items-center gap-2 lg:flex-nowrap">
        {onViewAsAgent && (
          <button type="button" onClick={onViewAsAgent}
            className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-800">View as an agent</button>
        )}
        <div role="group" aria-label="Date range" className="flex rounded-xl border border-gray-200 bg-white p-0.5">
          {RANGES.map(({ days: d, label }) => (
            <button key={d} type="button" aria-pressed={range === d} onClick={() => setRange(d)}
              className={`min-h-[40px] rounded-lg px-3 text-sm ${range === d ? 'bg-gray-900 font-semibold text-white' : 'text-gray-700'}`}>{label}</button>
          ))}
        </div>
        <SortMenu value={sort} onChange={setSort} />
        <label className="flex min-h-[44px] min-w-0 flex-1 items-center gap-2 rounded-xl border border-gray-200 bg-white px-3 lg:w-64 lg:flex-none">
          <span className="sr-only">Search leads</span>
          <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#5B6170" strokeWidth="2" strokeLinecap="round"><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></svg>
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Area, project or BHK" className="min-w-0 flex-1 bg-transparent text-sm outline-none" />
        </label>
      </div>
      </div>

      {totals && <Totals t={totals} now={now} waiting={waitingOf(items.filter((c) => c.stage === 'act' && inRange(c, range, now)))}
        rangeLabel={RANGES.find((r) => r.days === range)!.label} />}

      <div role="tablist" aria-label="Lead stage" className="-mx-4 flex gap-1 overflow-x-auto border-b border-gray-200 px-4 lg:mx-0 lg:px-0">
        {OWNER_TABS.map(({ key, label }) => (
          <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => { setTab(key); setOpen(null); setPicked(null) }}
            className={`min-h-[44px] shrink-0 whitespace-nowrap px-3 text-sm ${tab === key ? 'border-b-2 border-gray-900 font-semibold text-gray-900' : 'text-gray-600'}`}>
            {label}{' '}
            {key === 'act'
              ? <span className="rounded-full bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800">{counts[key]}</span>
              : key === 'asks'
              ? <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${counts[key] ? 'bg-violet-600 text-white' : 'bg-gray-100 text-gray-600'}`}>{counts[key]}</span>
              : key !== 'closed' && key !== 'all' && <span className="text-gray-500">{counts[key]}</span>}
          </button>
        ))}
      </div>

      {areas.length > 0 && (
        <div role="group" aria-label="Area" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-wrap lg:px-0">
          {[{ area: null as string | null, count: 0 }, ...areas].map(({ area: a, count }) => (
            <button key={a ?? 'all'} type="button" aria-pressed={area === a} onClick={() => { setArea(a); setOpen(null); setPicked(null) }}
              className={`min-h-[40px] shrink-0 whitespace-nowrap rounded-full border px-3 text-sm font-semibold ${area === a ? 'border-gray-900 bg-gray-900 text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
              {a ?? 'All areas'}{a && <span className={area === a ? ' text-white/80' : ' text-gray-500'}> {count}</span>}
            </button>
          ))}
        </div>
      )}

      {tab === 'asks' ? (
        <AgentAsks items={shown} all={items.filter((c) => matchesSearch(c, q) && (!area || c.areas.includes(area)))} now={now} onChange={onChange} />
      ) : shown.length === 0 ? (
        <p className="rounded-2xl bg-gray-50 p-4 text-sm text-gray-700">
          {area ? `No leads in ${area} here.` : tab === 'act' ? 'Nobody is waiting on us right now.' : q ? 'No lead matches this search.' : 'No leads here in this date range.'}
        </p>
      ) : (
        <>
          {/* a phone: one column, the panel opens under the row */}
          <ul className="divide-y divide-gray-100 overflow-hidden rounded-2xl border border-gray-200 bg-white lg:hidden">
            {shown.map((c) => (
              <Row key={c.ref} c={c} now={now} open={open === c.ref} onOpen={() => setOpen(open === c.ref ? null : c.ref)} onChange={onChange} />
            ))}
          </ul>
          {/* a computer: the table, and the selected lead's panel beside it */}
          <div className="hidden items-start gap-5 lg:flex">
            <div className="min-w-0 flex-1 overflow-x-auto rounded-2xl border border-gray-200 bg-white">
              <Table items={shown} now={now} selected={selected?.ref} onPick={(ref, assign) => setPicked({ ref, assign })} />
            </div>
            {selected && (
              <aside aria-label="Selected lead" className="sticky top-0 w-[340px] shrink-0 rounded-2xl border border-gray-200 bg-white pt-5 2xl:w-[400px]">
                <PanelHead c={selected} />
                <Panel key={`${selected.ref}-${picked?.assign ? 'a' : ''}`} c={selected} now={now} onChange={onChange} assignOpen={!!picked?.assign && picked.ref === selected.ref} />
              </aside>
            )}
          </div>
        </>
      )}
    </div>
  )
}

function Totals({ t, now, waiting, rangeLabel }: { t: BoardTotals; now: number; waiting: ReturnType<typeof waitingOf>; rangeLabel: string }) {
  const top = Math.max(1, ...t.new.per_day.map((d) => d.need + d.contact_only + d.wrong_number))
  const card = 'flex flex-col gap-1 rounded-2xl border bg-white p-3 lg:px-[18px] lg:py-4'
  return (
    <div className="grid grid-cols-2 gap-2 lg:grid-cols-4 lg:gap-3">
      <div className={`${card} border-orange-200`}>
        {/* the leads in the date range picked, as Act now lists them */}
        <span className="text-xs font-semibold text-orange-800">Waiting on us · {rangeLabel.toLowerCase()}</span>
        <span className="text-3xl font-bold text-gray-900">{waiting.count}</span>
        {waiting.oldest?.request && <span className="text-xs text-gray-600">Oldest: {waitedText(waiting.oldest.request.at, now)} ({[waiting.oldest.areas[0] ?? waiting.oldest.project_name, waiting.oldest.request.label.toLowerCase()].filter(Boolean).join(' ')})</span>}
      </div>
      <div className={`${card} border-gray-200`}>
        <span className="text-xs font-semibold text-gray-700">Callbacks asked</span>
        <span className="text-3xl font-bold text-gray-900">{t.callbacks.count}</span>
        <span className="text-xs text-gray-600">{t.callbacks.assigned} assigned to an agent</span>
      </div>
      <div className={`${card} border-gray-200`}>
        <span className="text-xs font-semibold text-gray-700">Promises not kept</span>
        <span className="text-3xl font-bold text-gray-900">{t.promises_broken}</span>
        <span className="text-xs text-gray-600">Replied “nobody called” to our check-in</span>
      </div>
      <div className={`${card} border-gray-200`}>
        <span className="text-xs font-semibold text-gray-700">New in {t.days} days</span>
        <div className="flex items-end justify-between gap-2">
          <span className="text-3xl font-bold text-gray-900">{t.new.count}</span>
          <div role="img" aria-label={`Leads per day: ${t.new.per_day.map((d) => d.need + d.contact_only + d.wrong_number).join(', ')}`} className="flex h-10 items-end gap-1 lg:h-14">
            {t.new.per_day.map((d) => (
              <div key={d.date} className="flex flex-col items-center gap-0.5">
                <div className="flex h-8 w-2 flex-col justify-end gap-px lg:h-11 lg:w-3">
                  {d.contact_only + d.wrong_number > 0 && <div className="rounded-sm bg-indigo-200" style={{ height: `${((d.contact_only + d.wrong_number) / top) * 100}%` }} />}
                  {d.need > 0 && <div className="rounded-sm bg-blue-700" style={{ height: `${(d.need / top) * 100}%` }} />}
                </div>
                <span className="text-[9px] text-gray-500">{d.label}</span>
              </div>
            ))}
          </div>
        </div>
        <span className="text-xs text-gray-600">
          <b className="text-blue-700">{t.new.need} with a need</b> · {t.new.contact_only} contact only{t.new.wrong_number ? ` · ${t.new.wrong_number} wrong number` : ''}
        </span>
      </div>
    </div>
  )
}

function Row({ c, now, open, onOpen, onChange }: { c: BoardCard; now: number; open: boolean; onOpen: () => void; onChange: () => void }) {
  const r = c.request
  const late = r ? isLate(r.at, now) : false
  const detail = [c.budget ?? expectedPrice(c.project_price, c.bhk), c.came_in && `came in ${c.came_in}`].filter(Boolean).join(' · ')
  return (
    <li className={open ? 'bg-blue-50/60' : ''}>
      <button type="button" onClick={onOpen} aria-expanded={open} className="w-full space-y-1.5 p-3 text-left">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="flex items-center gap-1.5">
              <Temp t={c.temperature} />
              <span className="break-words font-semibold text-gray-900">{needLine(c)}</span>
            </p>
            <AbroadTag abroad={c.abroad} />
            {detail && <p className="text-xs text-gray-600">{detail}</p>}
          </div>
          {r && <span className={`shrink-0 text-sm ${late ? 'font-semibold text-red-700' : 'text-gray-700'}`}>{waitedText(r.at, now)}</span>}
        </div>
        {r && (
          <p className="text-sm font-medium text-gray-900">
            Wants: {r.label}{r.broken && <span className="ml-1.5 rounded bg-red-100 px-1.5 py-0.5 text-xs font-semibold text-red-800">said nobody called</span>}
          </p>
        )}
        <p className="text-xs text-gray-600">
          {c.came_from} · {STAGE_WORD[c.status ?? 'new'] ?? c.status} ·{' '}
          {c.holder ? <span className="text-gray-800">with {c.holder}</span> : <span className="text-orange-800">Unassigned</span>}
        </p>
        <AskedBy c={c} />
        <Reached c={c} now={now} />
      </button>
      {open && <Panel c={c} now={now} onChange={onChange} />}
    </li>
  )
}

const TH = 'whitespace-nowrap border-b border-gray-200 px-3 py-2.5 text-left text-xs font-semibold text-gray-600'
const TD = 'border-b border-gray-100 px-3 py-3 align-top text-sm'

/** The order, as a button that opens the four choices (2026-12-05: the native box beside the search showed one choice and did not
 *  open for the owner). */
function SortMenu({ value, onChange }: { value: SortKey; onChange: (k: SortKey) => void }) {
  const [open, setOpen] = useState(false)
  const box = React.useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const away = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', esc) }
  }, [open])
  const label = SORTS.find((o) => o.key === value)!.label
  return (
    <div ref={box} className="relative">
      <button type="button" aria-haspopup="listbox" aria-expanded={open} onClick={() => setOpen((v) => !v)}
        className="flex min-h-[44px] items-center gap-2 whitespace-nowrap rounded-xl border border-gray-200 bg-white px-3 text-sm text-gray-700">
        Sort <span className="font-semibold text-gray-900">{label}</span>
        <svg aria-hidden width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="M6 9l6 6 6-6" /></svg>
      </button>
      {open && (
        <ul role="listbox" aria-label="Sort" className="absolute left-0 z-30 lg:left-auto lg:right-0 mt-1 w-52 overflow-hidden rounded-xl border border-gray-200 bg-white py-1 shadow-lg">
          {SORTS.map((o) => (
            <li key={o.key} role="option" aria-selected={o.key === value}>
              <button type="button" onClick={() => { onChange(o.key); setOpen(false) }}
                className={`flex min-h-[44px] w-full items-center justify-between px-3 text-left text-sm ${o.key === value ? 'bg-gray-100 font-semibold text-gray-900' : 'text-gray-800 hover:bg-gray-50'}`}>
                {o.label}{o.key === value && <span aria-hidden>✓</span>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** The computer's table: one row per lead, the selected one tinted; a row opens in the panel, Assign opens it on the pass box.
 *  Where they came from sits under the need, and the buttons stack, so the table fits beside the panel (2026-12-05: at 1900 px
 *  the row's buttons were cut off and the table scrolled sideways). */
function Table({ items, now, selected, onPick }: { items: BoardCard[]; now: number; selected?: string; onPick: (ref: string, assign: boolean) => void }) {
  return (
    <table className="w-full border-collapse">
      <thead>
        <tr>
          <th className={TH}>Buyer needs</th><th className={TH}>Wants from us</th><th className={TH}>Waiting</th>
          <th className={TH}>Owner</th><th className={TH}>Status</th><th className={TH}><span className="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        {items.map((c) => {
          const r = c.request
          const line = c.stage === 'closed' ? null : reachedShort(c.reached, now)
          const detail = [c.budget ?? expectedPrice(c.project_price, c.bhk), c.came_from, c.came_in].filter(Boolean).join(' · ')
          return (
            <tr key={c.ref} onClick={() => onPick(c.ref, false)} aria-selected={selected === c.ref}
              className={`cursor-pointer ${selected === c.ref ? 'bg-blue-50' : 'hover:bg-gray-50'}`}>
              <td className={TD}>
                <p className="flex items-center gap-2"><Temp t={c.temperature} /><span className="font-semibold text-gray-900">{needLine(c)}</span></p>
                <p className="mt-1 text-[13px] text-gray-600">{detail}</p>
                {c.project_url && <a href={c.project_url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}
                  className="mt-0.5 block max-w-[300px] truncate text-xs text-blue-700 underline">{c.project_url.replace(/^https?:\/\//, '')}</a>}
              </td>
              <td className={TD}>
                {r ? <span className="font-medium text-gray-900">{r.label}</span> : <span className="text-gray-400">Nothing open</span>}
                {r?.broken && <p className="mt-1"><span className="rounded bg-red-100 px-1.5 py-0.5 text-xs font-semibold text-red-800">said nobody called</span></p>}
              </td>
              <td className={`${TD} whitespace-nowrap`}>{r ? <span className={isLate(r.at, now) ? 'font-semibold text-red-700' : 'text-gray-700'}>{waitedText(r.at, now)}</span> : <span className="text-gray-400">—</span>}</td>
              <td className={`${TD} text-[13px]`}>
                {c.holder ? <span className="text-gray-800">{c.holder}</span> : <span className="text-orange-800">Unassigned</span>}
                <AskedBy c={c} />
              </td>
              <td className={`${TD} text-[13px]`}>
                <p className="text-gray-800">{STAGE_WORD[c.status ?? 'new'] ?? c.status}</p>
                {line && <p className={`mt-0.5 text-xs font-semibold ${line.tone === 'bad' ? 'text-red-700' : 'text-green-700'}`}>{line.text}</p>}
              </td>
              <td className={`${TD} w-[104px]`}>
                <div className="flex flex-col items-stretch gap-1.5">
                  {c.lead_id && (
                    <Link href={`/studio/leads/${c.lead_id}`} onClick={(e) => e.stopPropagation()}
                      className="inline-flex min-h-[36px] items-center justify-center rounded-lg bg-blue-700 px-3 text-[13px] font-semibold text-white">{r?.action ?? 'Open'}</Link>
                  )}
                  <button type="button" onClick={(e) => { e.stopPropagation(); onPick(c.ref, true) }}
                    className="min-h-[36px] rounded-lg border border-gray-300 bg-white px-3 text-[13px] font-medium text-gray-900">Assign</button>
                </div>
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

/** The panel's head on a computer: temperature, where they came from, and their need with the budget. */
function PanelHead({ c }: { c: BoardCard }) {
  const more = [c.when && `Buying: ${c.when}`, c.paying].filter(Boolean).join(' · ')
  return (
    <div className="space-y-1.5 px-5 pb-3">
      <p className="flex items-center gap-2"><Temp t={c.temperature} /><span className="text-[13px] text-gray-600">Came from {c.came_from}{c.came_in ? ` · ${c.came_in}` : ''}</span></p>
      <h2 className="text-xl font-bold text-gray-900">{[needLine(c), c.budget].filter(Boolean).join(' · ')}</h2>
      {more && <p className="text-sm text-gray-700">{more}</p>}
      <ProjectLine project={projectOf(c)} bhk={c.bhk} />
    </div>
  )
}

/** "Asked by Royal Estate +1": agents waiting on our answer for this lead. */
function AskedBy({ c }: { c: BoardCard }) {
  const asks = c.asks ?? []
  if (!asks.length || c.stage === 'closed') return null
  return (
    <p className="mt-1">
      <span className="inline-flex items-center gap-1 rounded-md bg-violet-100 px-1.5 py-0.5 text-[11px] font-semibold text-violet-800">
        Asked by {asks[0].agent_name}{asks.length > 1 ? ` +${asks.length - 1}` : ''}
      </span>
    </p>
  )
}

function Temp({ t }: { t: BoardCard['temperature'] }) {
  const cls = t === 'hot' ? 'bg-orange-100 text-orange-800' : t === 'warm' ? 'bg-amber-100 text-amber-800' : 'bg-gray-100 text-gray-700'
  return <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${cls}`}>{t === 'hot' ? 'Hot' : t === 'warm' ? 'Warm' : 'Cold'}</span>
}

/** Whether a person reached them: only a logged call or a person's message counts, never the automatic ones. */
function Reached({ c, now }: { c: BoardCard; now: number }) {
  const line = reachedLine(c.reached, now)
  if (!line || c.stage === 'closed') return null
  return <p className={`text-xs font-semibold ${line.tone === 'bad' ? 'text-red-700' : 'text-green-700'}`}>{line.text}</p>
}

function Panel({ c, now, onChange, assignOpen = false }: { c: BoardCard; now: number; onChange: () => void; assignOpen?: boolean }) {
  const [assign, setAssign] = useState(assignOpen)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // "Mark done" and removing a wrong call each say why, in a note (5 Dec 2026): `asking` is the one open
  const [asking, setAsking] = useState<{ done: true } | { call: string } | null>(null)
  const r = c.request
  const contact = contactLine(c.contact)

  async function save(note: string) {
    if (!asking) return
    setBusy(true)
    setError(null)
    try {
      if ('done' in asking) await boardApi.done(c.ref, note)
      else await boardApi.removeCall(c.ref, asking.call, note)
      setAsking(null)
      onChange()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section aria-label="What we owe them" className="space-y-3 px-3 pb-4 lg:px-5 lg:pb-5">
      <ProjectLine project={projectOf(c)} bhk={c.bhk} className="lg:hidden" />
      {r && (
        <div className="rounded-xl border border-orange-200 bg-orange-50 p-3">
          <p className="text-xs font-semibold text-orange-800">{r.broken ? 'Promised, not done' : 'Asked, not done'} · {waitedText(r.at, now)}</p>
          <p className="text-sm text-gray-900">{r.what || r.label}</p>
        </div>
      )}
      {(c.asks ?? []).length > 0 && (
        <div className="rounded-xl border border-violet-200 bg-violet-50 p-3">
          <p className="text-xs font-semibold text-violet-800">Agents asked for this lead</p>
          <ul className="mt-1 space-y-0.5 text-sm text-gray-900">
            {c.asks!.map((a) => <li key={a.agent_id}>{a.agent_name} <span className="text-gray-600">· {waitedText(a.at, now)} ago</span></li>)}
          </ul>
          <p className="mt-1.5 text-xs text-gray-700">Give or decline on the <b>Agents asked</b> tab.</p>
        </div>
      )}
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 rounded-xl bg-white p-3 text-sm">
        <dt className="text-gray-600">Status</dt><dd className="text-gray-900">{STAGE_WORD[c.status ?? 'new'] ?? c.status}</dd>
        <dt className="text-gray-600">Passed to</dt>
        <dd className="text-gray-900">{c.passed ? `${c.passed.to}${c.passed.at ? `, ${waitedText(c.passed.at, now)} ago` : ''}${c.passed.by && PASSED_BY[c.passed.by] ? ` (${PASSED_BY[c.passed.by]})` : ''}` : 'Nobody: it is ours'}</dd>
        <dt className="text-gray-600">Reached</dt><dd className="text-gray-900">{reachedLine(c.reached, now)?.text ?? '—'}</dd>
        {contact && <><dt className="text-gray-600">Last word</dt><dd className="text-gray-900">{contact.text}</dd></>}
      </dl>
      {(c.history ?? []).length > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-semibold text-gray-600">What happened</h3>
          <ol>
            {c.history!.map((h, i) => (
              <li key={`${h.at}-${i}`} className="flex gap-3">
                <div className="flex w-2.5 flex-col items-center">
                  <span className={`mt-1 h-2.5 w-2.5 rounded-full ${DOT[h.who] ?? 'bg-gray-400'}`} />
                  {i < c.history!.length - 1 && <span className="w-0.5 flex-1 bg-gray-200" />}
                </div>
                <div className="min-w-0 flex-1 pb-3">
                  <p className="text-xs text-gray-500">{h.when} · {h.who_word}</p>
                  <p className="break-words text-sm text-gray-900">{h.what}</p>
                  {h.call && !(asking && 'call' in asking && asking.call === h.at) && (
                    <button type="button" onClick={() => { setError(null); setAsking({ call: h.at }) }}
                      className="mt-1 min-h-[32px] text-xs font-semibold text-red-700 underline">Logged by mistake? Remove</button>
                  )}
                  {asking && 'call' in asking && asking.call === h.at && (
                    <div className="mt-2">
                      <NoteConfirm title="Remove this call: why is it wrong?" placeholder='e.g. "Nobody called, tapped by mistake"'
                        saveLabel="Remove the call" busy={busy} error={error} onSave={save} onCancel={() => { setAsking(null); setError(null) }} />
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </div>
      )}
      <div className="space-y-2">
        {c.lead_id && (
          <Link href={`/studio/leads/${c.lead_id}`} className="flex min-h-[44px] items-center justify-center rounded-xl bg-blue-700 px-4 text-sm font-semibold text-white">
            {r ? `${r.action}: open the lead` : 'Open the lead'}
          </Link>
        )}
        <div className="flex gap-2">
          <button type="button" onClick={() => setAssign((v) => !v)} aria-expanded={assign}
            className="min-h-[44px] flex-1 rounded-xl border border-gray-300 bg-white text-sm font-medium text-gray-900">
            {c.holder ? 'Pass to another agent' : 'Assign to agent'}
          </button>
          {r && (
            <button type="button" disabled={busy} onClick={() => { setError(null); setAsking({ done: true }) }} aria-expanded={!!asking && 'done' in asking}
              className="min-h-[44px] flex-1 rounded-xl border border-gray-300 bg-white text-sm font-medium text-gray-900">
              Mark done
            </button>
          )}
        </div>
        {asking && 'done' in asking && (
          <NoteConfirm title="Mark done: what was done?" placeholder='e.g. "Sent the price sheet on WhatsApp"' saveLabel="Mark done"
            busy={busy} error={error} onSave={save} onCancel={() => { setAsking(null); setError(null) }} />
        )}
        {error && !asking && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
        {assign && c.lead_id && <PassBox leadId={c.lead_id} onPassed={() => onChange()} />}
      </div>
    </section>
  )
}
