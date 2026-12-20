'use client'
import Link from 'next/link'
import React from 'react'
import { Btn, ErrorBox, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { BUCKETS, cellTone, deskApi, GROUPS, WINDOWS, type Bucket, type GroupBy, type Summary, type SummaryLead, type SummaryRow } from '@/lib/app/desk'
import { inboxApi } from '@/lib/app/inbox'
import { useAsync } from '@/lib/app/useAsync'

const TONE_CLS = { late: 'bg-red-50 text-red-700', waiting: 'bg-amber-50 text-amber-800', none: 'text-gray-900' } as const

/** Studio > Desk > Summary: every lead of the house by whose turn it is, per agent, area or zone. Counts only (about three leads
 *  come in a day, so a percentage would be two of three); the colour says how long something has waited, never how big a row is. */
export function SummaryView() {
  const [group, setGroup] = React.useState<GroupBy>('agent')
  const [days, setDays] = React.useState(30)
  const [areas, setAreas] = React.useState<string[]>([])
  const [open, setOpen] = React.useState<{ row: SummaryRow; bucket: string } | null>(null)
  const { data, error, loading, reload } = useAsync(() => deskApi.summary(group, days, areas), [group, days, areas.join(',')])

  const toggleArea = (id: string) => setAreas((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]))
  const pick = (g: GroupBy) => { setGroup(g); setOpen(null) }

  return (
    <div className="space-y-4" data-testid="desk-summary">
      <Filters group={group} onGroup={pick} days={days} onDays={setDays} />
      {data && data.areas.length > 1 && <AreaChips data={data} selected={areas} onToggle={toggleArea} onClear={() => setAreas([])} />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data ? <Spinner /> : data && (
        <>
          <Strip data={data} onOpen={(bucket) => setOpen({ row: { key: '', name: 'Everyone' } as SummaryRow, bucket })} />
          <Matrix data={data} onOpen={(row, bucket) => setOpen({ row, bucket })} />
        </>
      )}
      {open && data && <DrillPanel group={group} days={days} areas={areas} target={open} onClose={() => setOpen(null)} onChanged={reload} />}
    </div>
  )
}

function Filters({ group, onGroup, days, onDays }: { group: GroupBy; onGroup: (g: GroupBy) => void; days: number; onDays: (d: number) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <div role="group" aria-label="Group by" className="flex overflow-hidden rounded-xl border border-gray-300 bg-white">
        {GROUPS.map((g) => (
          <button key={g.key} type="button" aria-pressed={group === g.key} onClick={() => onGroup(g.key)}
            className={`min-h-[44px] px-4 text-sm font-semibold ${group === g.key ? 'bg-[#0f2340] text-white' : 'text-gray-700'}`}>{g.label}</button>
        ))}
      </div>
      <label className="flex items-center gap-2 text-sm text-gray-700">
        Leads from the last
        <select aria-label="Days" value={days} onChange={(e) => onDays(Number(e.target.value))} className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-3 text-sm">
          {WINDOWS.map((d) => <option key={d} value={d}>{d} days</option>)}
        </select>
      </label>
    </div>
  )
}

function AreaChips({ data, selected, onToggle, onClear }: { data: Summary; selected: string[]; onToggle: (id: string) => void; onClear: () => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Areas">
      {data.areas.map((a) => (
        <button key={a.id} type="button" aria-pressed={selected.includes(a.id)} onClick={() => onToggle(a.id)}
          className={`min-h-[36px] rounded-full border px-3 text-sm ${selected.includes(a.id) ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`}>{a.name}</button>
      ))}
      {selected.length > 0 && <button type="button" onClick={onClear} className="min-h-[36px] px-2 text-sm font-semibold text-[#0f2340] underline">All areas</button>}
    </div>
  )
}

/** The headline: five numbers, the same words as the columns. The late count sits inside "Waiting on us", the only one that asks for action. */
function Strip({ data, onOpen }: { data: Summary; onOpen: (bucket: Bucket) => void }) {
  const t = data.totals
  return (
    <section aria-label="Totals" className="grid grid-cols-2 gap-2 sm:grid-cols-5">
      {BUCKETS.map((b) => {
        const n = t[b.key]
        const red = b.key === 'us' && t.late > 0
        return (
          <button key={b.key} type="button" onClick={() => onOpen(b.key)} disabled={n === 0}
            className={`rounded-2xl border p-3 text-left disabled:opacity-60 ${red ? 'border-red-200 bg-red-50' : 'border-gray-200 bg-white'}`}>
            <span className="block text-3xl font-bold tabular-nums text-gray-900">{n}</span>
            <span className="flex items-center gap-1 text-sm font-semibold text-gray-700">
              {b.label}
              <span title={data.definitions[b.key === 'won' || b.key === 'lost' ? 'closed' : b.key]} aria-label={`What ${b.label} means: ${data.definitions[b.key === 'won' || b.key === 'lost' ? 'closed' : b.key]}`} className="cursor-help text-xs text-gray-400">ⓘ</span>
            </span>
            {b.key === 'us' && <span className={`block text-xs font-semibold ${t.late ? 'text-red-700' : 'text-gray-500'}`} title={data.definitions.late}>{t.late ? `${t.late} late` : 'none late'}</span>}
            {b.key === 'us' && t.unassigned > 0 && <span className="block text-xs text-gray-600">{t.unassigned} with nobody</span>}
          </button>
        )
      })}
    </section>
  )
}

function Matrix({ data, onOpen }: { data: Summary; onOpen: (row: SummaryRow, bucket: string) => void }) {
  if (!data.rows.length) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">No leads in these days{data.selected_areas.length ? ' for these areas' : ''}.</p>
  const label = GROUPS.find((g) => g.key === data.group_by)?.label ?? ''
  const agent = data.group_by === 'agent'
  return (
    <>
      {/* a computer: one table, longest-waiting first */}
      <div className="hidden overflow-x-auto rounded-2xl bg-white lg:block">
        <table className="w-full text-sm">
          <caption className="sr-only">Leads by {label.toLowerCase()} and whose turn it is</caption>
          <thead>
            <tr className="border-b border-gray-200 text-left text-gray-600">
              <th scope="col" className="px-4 py-3">{label}</th>
              {BUCKETS.map((b) => <th key={b.key} scope="col" className="px-3 py-3 text-right">{b.label}</th>)}
              <th scope="col" className="px-3 py-3 text-right">Waiting longest</th>
              {agent && <th scope="col" className="px-3 py-3 text-right" title="Median time from enquiry to the first call, in working hours">First call</th>}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((r) => (
              <tr key={r.key} className="border-b border-gray-100 last:border-0">
                <th scope="row" className="px-4 py-3 text-left font-semibold text-gray-900">
                  {r.name}{r.unsorted && <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">sort it in Coverage</span>}
                </th>
                {BUCKETS.map((b) => {
                  const n = r[b.key]
                  const tone = b.key === 'us' ? TONE_CLS[cellTone(r)] : TONE_CLS.none
                  return (
                    <td key={b.key} className="px-1 py-1 text-right">
                      <button type="button" disabled={n === 0} onClick={() => onOpen(r, b.key)} aria-label={`${r.name}, ${b.label}: ${n}`}
                        className={`min-h-[40px] w-full rounded-lg px-3 text-right tabular-nums disabled:text-gray-300 ${tone}`}>
                        {n}{b.key === 'us' && r.late > 0 ? <span className="ml-1 text-xs font-semibold">({r.late} late)</span> : null}
                      </button>
                    </td>
                  )
                })}
                <td className="px-3 py-3 text-right tabular-nums text-gray-700">{r.oldest ?? '–'}</td>
                {agent && <td className="px-3 py-3 text-right tabular-nums text-gray-700">{r.first_call ?? '–'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {/* a phone: one card each, a bar of the five buckets */}
      <ul className="space-y-2 lg:hidden">
        {data.rows.map((r) => (
          <li key={r.key} className="rounded-2xl bg-white p-4">
            <div className="flex items-start justify-between gap-2">
              <p className="font-semibold text-gray-900">{r.name}</p>
              {r.late > 0 ? <span className="rounded-full bg-red-100 px-2.5 py-1 text-xs font-bold text-red-700">{r.late} late</span>
                : r.us > 0 ? <span className="rounded-full bg-amber-100 px-2.5 py-1 text-xs font-bold text-amber-800">{r.us} waiting</span> : null}
            </div>
            {r.unsorted && <p className="mt-1 text-xs font-semibold text-amber-800">Not in an area yet: sort it in Coverage</p>}
            <Bar row={r} />
            <div className="mt-2 flex flex-wrap gap-2">
              {BUCKETS.map((b) => r[b.key] > 0 && (
                <button key={b.key} type="button" onClick={() => onOpen(r, b.key)} className="min-h-[36px] rounded-full border border-gray-300 px-3 text-sm text-gray-800">
                  {b.label} <b className="tabular-nums">{r[b.key]}</b>
                </button>
              ))}
            </div>
            {(r.oldest || r.first_call) && <p className="mt-2 text-xs text-gray-600">{r.oldest ? `Waiting longest ${r.oldest}` : ''}{r.oldest && r.first_call ? ' · ' : ''}{r.first_call ? `First call ${r.first_call}` : ''}</p>}
          </li>
        ))}
      </ul>
    </>
  )
}

const BAR: Record<Bucket, string> = { us: 'bg-red-500', buyer: 'bg-amber-400', moving: 'bg-green-500', won: 'bg-gray-400', lost: 'bg-gray-300' }
function Bar({ row }: { row: SummaryRow }) {
  return (
    <div className="mt-2 flex h-2 overflow-hidden rounded-full bg-gray-100" aria-hidden>
      {BUCKETS.map((b) => row[b.key] > 0 && <span key={b.key} className={BAR[b.key]} style={{ width: `${(100 * row[b.key]) / Math.max(row.total, 1)}%` }} />)}
    </div>
  )
}

/** The leads behind one number, longest waiting first. A lead nobody holds says who a rule would give it to, with one tap to pass it. */
function DrillPanel({ group, days, areas, target, onClose, onChanged }: {
  group: GroupBy; days: number; areas: string[]; target: { row: SummaryRow; bucket: string }; onClose: () => void; onChanged: () => void
}) {
  const key = target.row.key || 'all'
  const everyone = target.row.key === ''
  const [busy, setBusy] = React.useState<string | null>(null)
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null)
  const { data, error, loading, reload } = useAsync(() => deskApi.cell(everyone ? 'zone' : group, everyone ? '' : key, target.bucket, days, areas), [key, target.bucket])
  const title = BUCKETS.find((b) => b.key === target.bucket)?.label ?? target.bucket
  const pass = async (l: SummaryLead) => {
    if (!l.suggested) return
    setBusy(l.lead_id)
    setMsg(null)
    try {
      await inboxApi.passLead(l.lead_id, l.suggested.agent_id)
      setMsg({ ok: true, text: `${l.name || 'The lead'} went to ${l.suggested.name}.` })
      await reload()
      onChanged()
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) })
    } finally {
      setBusy(null)
    }
  }
  return (
    <aside role="dialog" aria-label={`${target.row.name}: ${title}`} className="fixed inset-x-0 bottom-0 z-40 max-h-[75vh] overflow-y-auto rounded-t-3xl border-t border-gray-200 bg-white p-4 shadow-2xl lg:inset-y-0 lg:left-auto lg:right-0 lg:max-h-none lg:w-[420px] lg:rounded-none">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <h2 className="font-bold text-gray-900">{everyone ? 'Everyone' : target.row.name}</h2>
          <p className="text-sm text-gray-600">{title}{data ? `: ${data.total}` : ''}</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close" className="min-h-[44px] min-w-[44px] rounded-xl text-2xl text-gray-600">×</button>
      </div>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data ? <Spinner /> : (
        <ul className="space-y-2">
          {data?.items.map((l) => (
            <li key={l.lead_id} className="rounded-xl border border-gray-200 p-3">
              <div className="flex items-start justify-between gap-2">
                <Link href={`/studio/leads/${l.lead_id}`} className="font-semibold text-[#0f2340] underline">{l.name || 'A buyer'}</Link>
                {l.waited && <span className={`text-xs font-bold ${l.late ? 'text-red-700' : 'text-gray-600'}`}>{l.late ? 'Late · ' : ''}waiting {l.waited}</span>}
              </div>
              <p className="text-sm text-gray-600">{[l.project, l.area].filter(Boolean).join(' · ') || 'No project or area'}</p>
              <p className="text-xs text-gray-500">With {l.holder}</p>
              {l.suggested && (
                <div className="mt-2 flex items-center justify-between gap-2 rounded-lg bg-gray-50 p-2">
                  <span className="text-sm text-gray-700">Rule: <b>{l.suggested.name}</b> <span className="text-xs text-gray-500">({l.suggested.why})</span></span>
                  <Btn block={false} className="!min-h-[40px] !px-3 !text-sm" disabled={busy === l.lead_id} onClick={() => pass(l)}>{busy === l.lead_id ? 'Passing…' : 'Pass'}</Btn>
                </div>
              )}
            </li>
          ))}
          {data && data.total > data.items.length && <li className="text-center text-xs text-gray-500">Showing the {data.items.length} waiting longest of {data.total}.</li>}
        </ul>
      )}
      {msg && <p role={msg.ok ? 'status' : 'alert'} className={`mt-3 text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p>}
    </aside>
  )
}
