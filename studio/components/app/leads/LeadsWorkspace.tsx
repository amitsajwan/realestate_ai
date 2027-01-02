'use client'
import Link from 'next/link'
import { useParams, usePathname, useRouter, useSearchParams } from 'next/navigation'
import React, { Suspense, useEffect, useRef, useState } from 'react'
import { AddBuyerSheet } from '@/components/app/AddBuyerSheet'
import type { OnAct } from '@/components/app/LeadCard'
import { LeadPanel } from '@/components/app/leads/LeadPanel'
import { LeadsBar } from '@/components/app/leads/LeadsBar'
import { LeadsBoard } from '@/components/app/leads/LeadsBoard'
import { LeadsList } from '@/components/app/leads/LeadsList'
import { useLeads, type LeadsData } from '@/components/app/leads/useLeads'
import { useLeadsView } from '@/components/app/leads/useLeadsView'
import { MoveLead, type MoveStart } from '@/components/app/MoveLead'
import { PassedPanel } from '@/components/app/PassedPanel'
import { AssignMany } from '@/components/app/team/AssignMany'
import { NoLeadsNote } from '@/components/app/team/ChairSwitch'
import { ErrorBox, Spinner } from '@/components/app/ui'
import { leadHref } from '@/lib/app/leadCard'
import { filterCount, filterLeads, leadsIn, NEED_LABEL, savedNow, sortLeads, SORTS, type LeadsView } from '@/lib/app/leadsView'
import { areaOf, columnsOf, NOT_GIVEN, workerOf } from '@/lib/app/pipeline'
import { isClosed } from '@/lib/app/stages'
import type { Lead, PipelineColumn } from '@/lib/app/types'
import { t } from '@shared/strings'

type Mode = 'pipeline' | 'leads'
interface Moving { lead: Lead; to?: PipelineColumn; start?: MoveStart; n: number }

/** A person or area that no longer holds anyone (their last buyer moved on) drops out of the filter, or it would hide everyone. */
function still(view: LeadsView, { leads, setup }: LeadsData): LeadsView {
  return {
    ...view,
    who: view.who.filter((w) => w === NOT_GIVEN || leads.some((l) => workerOf(l)?.id === w)),
    area: view.area.filter((k) => leads.some((l) => areaOf(l, setup).key === k)),
  }
}

/** The board's leads as the eye reads them, column by column. The closed columns are folded, so they are walked only from a closed lead. */
function downTheBoard(leads: Lead[], { columns, leads: all }: LeadsData, now: Date, id: string | null): Lead[] {
  const by = columnsOf(leads, columns, now)
  const shut = all.some((l) => l.id === id && isClosed(l.stage))
  return columns.filter((c) => !c.hidden && isClosed(c.stage) === shut).flatMap((c) => by[c.id])
}

/**
 * Studio > Leads (owner's team, 24 Dec 2026): one screen, two ways to see it, Pipeline and List, with the same filters, sort and tabs. A
 * lead opens over the right side of it, so closing it returns to the same place with the filters kept, and ← → go through the leads in
 * the order they were listed. The addresses are as before: /studio/pipeline, /studio/leads and /studio/leads/<id>; the layout of the
 * three (app/studio/(leads)/layout.tsx) is this component, so nothing under an open lead is loaded or scrolled again.
 */
export function LeadsWorkspace({ now: fixed }: { now?: Date }) {
  return <Suspense fallback={<Spinner />}><Workspace fixed={fixed} /></Suspense>
}

function Workspace({ fixed }: { fixed?: Date }) {
  const router = useRouter()
  const params = useSearchParams()
  const id = useParams<{ id?: string }>()?.id ?? null
  const path = usePathname() ?? ''
  const here: Mode | null = id ? null : path.startsWith('/studio/pipeline') ? 'pipeline' : 'leads'
  const [last, setLast] = useState<Mode>(here ?? 'leads')
  useEffect(() => { if (here) setLast(here) }, [here])
  const mode = here ?? last   // under an open lead stays what it was opened from

  const L = useLeads()
  const { data, error, reload, desk, canAssign } = L
  const v = useLeadsView()
  const [passed, setPassed] = useState(() => params?.get('tab') === 'passed')
  const [moving, setMoving] = useState<Moving | null>(null)
  const [adding, setAdding] = useState(false)
  const [added, setAdded] = useState<string | null>(null)
  // the leads an agent ticked to give to a sales person together; null when they are not ticking
  const [ticked, setTicked] = useState<string[] | null>(null)
  // where ✕ goes for a lead opened from the Inbox
  const [toInbox, setToInbox] = useState(false)
  const backTo = params?.get('back')
  useEffect(() => { if (id && backTo === 'inbox') setToInbox(true); else if (!id) setToInbox(false) }, [id, backTo])

  // the clock behind "late", "today" and the order: moves with each read, not with every keystroke
  const now = React.useMemo(() => fixed ?? new Date(), [fixed, data])   // eslint-disable-line react-hooks/exhaustive-deps

  const view = data ? still(v.view, data) : v.view
  const kept = data ? sortLeads(filterLeads(data.leads, view, data.setup, now), view, now) : []
  // the order the arrows follow is the one on the screen: down each open column in turn, or down the List
  const listed = data ? (mode === 'pipeline' ? downTheBoard(kept, data, now, id) : leadsIn(data.leads, view, data.setup, now)) : []
  // a ticked lead that a filter then hides is not moved: only what is on the screen is
  const picked = ticked && mode === 'leads' ? listed.filter((l) => ticked.includes(l.id)).map((l) => l.id) : null
  // held while a lead is open: moving one along must not reshuffle the leads the person is going through
  const order = useRef<string[]>([])
  if (!id) order.current = []
  else if (data && !order.current.includes(id)) order.current = listed.map((l) => l.id)
  const at = id ? order.current.indexOf(id) : -1
  const step = (by: 1 | -1) => (at >= 0 ? order.current[at + by] : undefined)

  const open = (lead: Lead, on: Omit<Moving, 'lead' | 'n'> = {}) => setMoving((m) => ({ lead, ...on, n: (m?.n ?? 0) + 1 }))
  // the desk assigns here; an agent's team is picked on the lead itself
  const onAct = (l: Lead): OnAct | undefined => (what) => (what === 'assign' && !desk ? router.push(leadHref(l.id, 'assign')) : open(l, { start: what }))
  const close = toInbox ? '/studio/inbox' : `/studio/${mode}`
  const name = passed ? 'Passed to agents' : savedNow(view, v.saved)?.name ?? (view.need ? NEED_LABEL[view.need] : 'All open')

  return (
    <div className="space-y-3">
      <header className="flex-wrap items-center gap-x-3 gap-y-2 [display:flex]">
        {v.fromDashboard && <Link href="/studio/dashboard" className="min-h-[44px] items-center rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-[#0f2340] no-underline [display:flex]">← Dashboard</Link>}
        <h1 className="text-2xl font-bold text-gray-900">{t('leads')}</h1>
        <nav aria-label="Leads view" className="gap-0.5 rounded-full border border-gray-300 bg-white p-0.5 [display:flex]">
          {([['pipeline', 'Pipeline'], ['leads', 'List']] as const).map(([m, label]) => (
            <Link key={m} href={`/studio/${m}`} onClick={() => setPassed(false)} aria-current={mode === m ? 'page' : undefined}
              className={`min-h-[40px] items-center rounded-full px-4 text-sm font-semibold no-underline [display:flex] ${mode === m ? 'bg-[#0f2340] text-white' : 'text-gray-700'}`}>{label}</Link>
          ))}
        </nav>
        <span className="ml-auto gap-2 [display:flex]">
          {L.admin && mode === 'leads' && <Link href="/studio/duplicates" className="min-h-[44px] items-center rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-[#0f2340] no-underline [display:flex]">Duplicates</Link>}
          {L.admin && mode === 'pipeline' && <Link href="/studio/pipeline/columns" className="hidden min-h-[44px] items-center rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-[#0f2340] no-underline lg:[display:flex]">Columns</Link>}
          {L.team && mode === 'leads' && !ticked && <button type="button" onClick={() => { setAdded(null); setTicked([]) }} className="min-h-[44px] rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-[#0f2340]">Select</button>}
          <button type="button" onClick={() => setAdding(true)} className="min-h-[44px] whitespace-nowrap rounded-xl bg-[#0f2340] px-3.5 text-sm font-semibold text-white">+ Add buyer</button>
        </span>
      </header>
      {added && <p role="status" className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">{added}</p>}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!data ? !error && <Spinner /> : (
        <>
          {data.leads.length === 0 && <NoLeadsNote />}
          <LeadsBar data={data} byPerson={L.byPerson} view={view} saved={v.saved} canSave={v.canSave} now={now} passed={desk ? passed : null} onPassed={setPassed}
            onChange={v.change} onView={v.setView} onSave={v.save} onForget={v.forget} />
          {picked && <AssignMany listed={listed} picked={picked} onPick={setTicked} onDone={(said) => { setTicked(null); if (said) { setAdded(said); void reload() } }} />}
          {passed ? <PassedPanel /> : mode === 'pipeline' ? (
            <LeadsBoard data={data} leads={kept} filtered={filterCount(view) > 0 || !!view.q.trim() || !!view.need} desk={desk} showWho={L.showWho} canAssign={canAssign} now={now}
              onAct={onAct} onMore={(l) => open(l)} onDrop={(l, to) => open(l, { to })} />
          ) : (
            <LeadsList leads={listed} titles={data.titles} columns={data.columns} selected={id} picked={picked} onPick={setTicked} desk={desk} showWho={L.showWho} canAssign={canAssign} now={now}
              view={view} onChange={v.change} onAct={onAct} onMore={(l) => open(l)} />
          )}
          {data.inInbox > 0 && !passed && (
            <Link href="/studio/inbox?tab=all" className="block rounded-xl bg-blue-50 px-3 py-2 text-sm text-blue-900 no-underline">
              {data.inInbox} {data.inInbox === 1 ? 'person has' : 'people have'} only commented or messaged, with no number yet: they are in the Inbox &rsaquo;
            </Link>
          )}
        </>
      )}
      {adding && <AddBuyerSheet canImport={!L.sales} onDismiss={() => setAdding(false)} onSaved={(buyer, created) => {
        setAdding(false)
        setAdded(created ? 'Buyer added.' : 'This number was already a lead: your note is on it.')
        void reload()
        router.push(leadHref(buyer))
      }} />}
      {moving && data && (
        <MoveLead key={moving.n} lead={moving.lead} to={moving.to} start={moving.start} holder={moving.lead.holder?.name} listings={data.listings} columns={data.columns}
          desk={desk} canAssign={canAssign(moving.lead)} onChanged={() => void reload()} onClose={() => setMoving(null)} />
      )}
      {id && (
        <LeadPanel id={id} doing={params?.get('do') ?? null} columns={data?.columns} onChanged={() => void reload()}
          nav={{ close, prev: step(-1), next: step(1), place: at >= 0 ? `${at + 1} of ${order.current.length}` : null, of: `${name}, ${SORTS[view.sort].toLowerCase()}` }} />
      )}
    </div>
  )
}

