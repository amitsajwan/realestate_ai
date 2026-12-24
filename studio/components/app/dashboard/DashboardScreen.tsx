'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { OverallTable } from '@/components/app/dashboard/OverallTable'
import { PillSwitch } from '@/components/app/dashboard/PillSwitch'
import { useLeads } from '@/components/app/leads/useLeads'
import { ErrorBox, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { api } from '@/lib/app/client'
import { sourceLabel } from '@/lib/app/leads'
import { ALL_OPEN, leadsHref, leadsIn, type LeadsView } from '@/lib/app/leadsView'
import { stageLabel } from '@/lib/app/stages'
import type { Reach } from '@/lib/app/types'
import { useAsync } from '@/lib/app/useAsync'
import { stoppingWord } from '@/lib/app/visit'
import { t } from '@shared/strings'

const PERIODS = [7, 30, 90, 365]
const KPIS: Array<{ label: string; view: Partial<LeadsView>; colour?: string }> = [
  { label: 'Open leads', view: {} },
  { label: 'Waiting on us', view: { need: 'waiting' }, colour: 'text-red-700' },
  { label: 'Follow-ups late or due', view: { need: 'due' } },
  { label: 'Won in 30 days', view: { stage: ['won'] }, colour: 'text-green-800' },
  { label: 'Lost in 30 days', view: { stage: ['lost'] } },
  { label: 'Not interested in 30 days', view: { stage: ['not_interested'] } },
]

/**
 * Studio > Dashboard: how we are doing, beside Home (what to do now) and Leads (where each buyer is). Two kinds of number. The ones
 * that can be tapped count the same leads, by the same rule, as the list they open. The rest say how far the leads that came in over
 * a period got, worked out on the server (backend tracking/reach.py).
 */
export function DashboardScreen({ now: fixed }: { now?: Date }) {
  const { data, error, reload, desk, byPerson } = useLeads()
  const [days, setDays] = useState(30)
  const reach = useAsync(() => api.getReach(days, { passed: desk }), [days, desk])
  const now = React.useMemo(() => fixed ?? new Date(), [fixed, data])   // eslint-disable-line react-hooks/exhaustive-deps
  const count = (view: Partial<LeadsView>) => (data ? leadsIn(data.leads, { ...ALL_OPEN, ...view }, data.setup, now).length : 0)
  const noVisit = count({ need: 'no_visit' })
  return (
    <div className="space-y-4">
      <PageTitle>{t('dashboard')}</PageTitle>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!data ? !error && <Spinner /> : (
        <>
          <div role="group" aria-label="Now" className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6">
            {KPIS.map((k) => (
              <Link key={k.label} href={leadsHref('leads', k.view, 'dashboard')} className="block rounded-2xl bg-white p-3.5 no-underline shadow-sm hover:bg-gray-50">
                <span className={`block text-3xl font-bold leading-tight tabular-nums ${k.colour ?? 'text-[#0f2340]'}`}>{count(k.view)}</span>
                <span className="block text-sm text-gray-700">{k.label}</span>
              </Link>
            ))}
          </div>
          {data.totals.open.count > count({}) && <p className="text-xs text-gray-600">These count the leads Studio has loaded. {data.totals.open.count} are open in all.</p>}
          {noVisit > 0 && (
            <Link href={leadsHref('leads', { need: 'no_visit' }, 'dashboard')} className="block rounded-xl bg-red-50 px-3 py-2.5 text-sm font-semibold text-red-700 no-underline">
              {noVisit} interested {noVisit === 1 ? 'buyer has' : 'buyers have'} no visit booked after 48 hours ›
            </Link>
          )}
          <OverallTable leads={data.leads} setup={data.setup} now={now} byPerson={byPerson} />
        </>
      )}
      <section aria-label="Leads that came in" className="space-y-3">
        <div className="flex-wrap items-center gap-2 [display:flex]">
          <h2 className="flex-1 text-lg font-semibold text-gray-900">Leads that came in</h2>
          <select aria-label="Period" value={days} onChange={(e) => setDays(Number(e.target.value))} className={`${inputCls} !min-h-[44px] !w-auto !text-sm`}>
            {PERIODS.map((d) => <option key={d} value={d}>{d === 365 ? 'Last 12 months' : `Last ${d} days`}</option>)}
          </select>
        </div>
        {reach.error && <ErrorBox message={reach.error} onRetry={reach.reload} />}
        {reach.data ? <ReachBoxes r={reach.data} byPerson={byPerson} /> : !reach.error && <Spinner />}
      </section>
    </div>
  )
}

function Bars({ title, rows, extra }: { title: string; rows: Array<{ label: string; n: number; extra?: string }>; extra?: string }) {
  const most = Math.max(1, ...rows.map((r) => r.n))
  return (
    <section aria-label={title} className="rounded-2xl bg-white p-4 shadow-sm">
      <h3 className="mb-2 font-semibold text-gray-900">{title}</h3>
      {rows.length === 0 && <p className="text-sm text-gray-600">Nobody came in.</p>}
      <ul className="space-y-2 p-0 text-sm">
        {rows.map((r) => (
          <li key={r.label} className="items-center gap-2.5 [display:flex]">
            <span className="w-24 flex-none truncate text-gray-800">{r.label}</span>
            <span aria-hidden className="min-w-0 flex-1"><span className="block h-5 rounded-md bg-[#0f2340]" style={{ width: `${(r.n / most) * 100}%` }} /></span>
            <b className="w-8 flex-none text-right tabular-nums">{r.n}</b>
            {r.extra && <span className="w-20 flex-none text-gray-600">{r.extra}</span>}
          </li>
        ))}
      </ul>
      {extra && <p className="mt-2 text-xs text-gray-600">{extra}</p>}
    </section>
  )
}

const BY = { project: 'Project', source: 'Source', agent: 'Agent' } as const
type By = keyof typeof BY

function ReachBoxes({ r, byPerson }: { r: Reach; byPerson: boolean }) {
  const [by, setBy] = useState<By>('project')
  const ways = (Object.keys(BY) as By[]).filter((k) => k !== 'agent' || byPerson)
  const rows = r.visits[by]
  const num = 'border-t border-gray-100 px-3 py-2.5 text-right tabular-nums'
  return (
    <>
      <div className="grid gap-3 lg:grid-cols-2">
        <Bars title="How far leads got" rows={r.steps.map((s) => ({ label: s.stage === 'new' ? 'Came in' : stageLabel(s.stage), n: s.count }))} extra="Each lead counts at every step it reached, also if it was lost later." />
        <Bars title="Which source brings visits" rows={r.sources.map((s) => ({ label: sourceLabel(s.source), n: s.leads, extra: `${s.visits} visited` }))} />
      </div>
      <div className="flex-wrap items-center gap-2 pt-1 [display:flex]">
        <h2 className="flex-1 text-lg font-semibold text-gray-900">Visits that turn into bookings</h2>
        <PillSwitch label="Visits by" options={ways.map((k) => ({ key: k, label: `By ${BY[k].toLowerCase()}` }))} value={by} onChange={setBy} />
      </div>
      {rows.length === 0 ? <p className="rounded-2xl bg-white p-4 text-sm text-gray-600 shadow-sm">No site visits yet from these leads.</p> : (
        <div className="overflow-x-auto rounded-2xl bg-white shadow-sm">
          <table className="w-full min-w-[520px] border-separate border-spacing-0 text-sm">
            <caption className="sr-only">Visits by {BY[by].toLowerCase()}</caption>
            <thead><tr className="text-xs text-gray-600">
              <th scope="col" className="px-3 py-2 text-left">{BY[by]}</th>
              {['Visits done', 'Liked it', 'Booked', 'Main reason for no'].map((h) => <th key={h} scope="col" className="px-3 py-2 text-right">{h}</th>)}
            </tr></thead>
            <tbody>
              {rows.map((x) => (
                <tr key={x.name}>
                  <th scope="row" className="border-t border-gray-100 px-3 py-2.5 text-left font-semibold text-gray-900">{by === 'source' ? sourceLabel(x.name) : x.name}</th>
                  <td className={num}>{x.visits}</td><td className={num}>{x.liked}</td><td className={num}>{x.booked}</td><td className={num}>{stoppingWord(x.stopping) || 'Not said yet'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
