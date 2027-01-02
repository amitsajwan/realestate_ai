'use client'
import Link from 'next/link'
import React, { useCallback, useEffect, useState } from 'react'
import { Btn, ErrorBox, PageTitle, Spinner, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { inboxApi, type PassAgent } from '@/lib/app/inbox'
import { SoundPanel } from '@/components/app/SoundControl'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { FINISHED_NOTE, FinishedAsk } from '@/components/app/FinishedAsk'
import { NumbersToApprove } from '@/components/app/NumberPanels'
import { MaterialsSheet } from '@/components/app/lead/MaterialsSheet'
import { useCan } from '@/components/app/agents/useIsOwner'
import { deskApi, leftText, owedCount, leftTone, OUTCOMES, type DeskOverview, type DeskOwe, type DeskQueue, type DeskRow, type Heat, type Outcome } from '@/lib/app/leadDesk'
import { useAfterLead } from '@/lib/app/leadPop'

/**
 * Act now (spec, 6 Dec 2026): from an alert to the first call in under 30 seconds, one hand on a phone. The leads with a clock
 * running, least time left first (hot ones with a red countdown), each with Claim, Call, Message (from Studio) and Send price sheet (the files shown first). A call
 * opens the dialler; back in Studio, "How did it go?" asks for one tap, and the answer sets the next step (no answer: try again in
 * 2 hours, the next day, day 5, then cold). Pass hands a lead back at once. The owner also sees the overdue strip, each agent's
 * response time, Take over and Reassign (backend inbox/desk.py).
 * On top, since 1 Jan 2027, every buyer whose latest message nobody has answered, newest first.
 * Since 15 Dec 2026 it is each person's one list of what they owe (docs/plan/studio-crm.md step 5): below the first calls, what
 * buyers wait on us for (floor plans, a visit to book, a call back) with Mark done, then every follow-up due, late ones marked; the
 * owner also sees who owes what.
 */
const LIVE_MS = 30_000
const HEAT_CHIP: Record<Heat, string> = { hot: 'bg-red-600 text-white', warm: 'bg-amber-400 text-[#0f2340]', cold: 'bg-sky-100 text-sky-900' }
const TONE: Record<'red' | 'amber' | 'grey', string> = { red: 'text-red-700', amber: 'text-amber-700', grey: 'text-gray-600' }
const PENDING_KEY = 'studio_call_pending'
// "Not yet" is remembered on this device until the next note
const notYetKey = (r: DeskRow) => `studio_not_finished:${r.lead_id}:${r.request?.noted?.at ?? ''}`
const saidNotYet = (r: DeskRow) => { try { return !!window.localStorage.getItem(notYetKey(r)) } catch { return false } }

/** What buyers wait for, as the two jobs a day is made of (the owed list, ranked plan idea 2), then the rest. */
const OWED: { key: string; title: string; short: string; kinds: string[] }[] = [
  { key: 'send', title: 'Plans and prices to send', short: 'to send', kinds: ['floor_plans', 'price_sheet', 'brochure'] },
  { key: 'call', title: 'Calls to make', short: 'to call', kinds: ['callback', 'new_lead'] },
  { key: 'rest', title: 'Also waiting', short: 'other', kinds: [] },
]
const owedGroups = (rows: DeskRow[]) => OWED.map((g) => ({ ...g, rows: rows.filter((r) => {
  const kind = r.request?.kind ?? ''
  return g.kinds.length ? g.kinds.includes(kind) : !OWED.some((o) => o.kinds.includes(kind))
}) })).filter((g) => g.rows.length > 0)

/** The owner's red strip: leads past their time, by heat. Taps open Act now. */
export function DeskStrip({ view, link = true }: { view: DeskOverview | null; link?: boolean }) {
  if (!view?.strip) return null
  const body = (
    <div role="alert" data-testid="overdue-strip" className="rounded-2xl bg-red-600 px-4 py-3 text-base font-semibold text-white">
      {view.strip}{view.mode !== 'on' ? <span className="ml-2 text-sm font-normal opacity-90">(clock in {view.mode} mode: nobody is alerted yet)</span> : null}
    </div>
  )
  return link ? <Link href="/studio/act" className="block">{body}</Link> : body
}

/** Each agent's last N days: median time to first contact, share within the limit, leads moved away. */
export function AgentTimes({ view }: { view: DeskOverview | null }) {
  if (!view || !view.agents.length) return null
  return (
    <section className="rounded-2xl bg-white p-4" aria-label="Response times">
      <h2 className="text-base font-bold text-gray-900">First contact, last {view.days} days</h2>
      <table className="mt-2 w-full text-sm">
        <thead><tr className="text-left text-gray-500"><th className="py-1">Who</th><th>Leads</th><th>Median</th><th>In time</th><th>Moved</th></tr></thead>
        <tbody>
          {view.agents.map((a) => (
            <tr key={a.agent_id} className="border-t border-gray-100">
              <td className="py-2 font-semibold text-gray-900">{a.name}</td>
              <td>{a.leads}</td>
              <td>{a.median_minutes === null ? '–' : `${Math.round(a.median_minutes)} min`}</td>
              <td className={a.within_pct !== null && a.within_pct < 80 ? 'font-semibold text-red-700' : ''}>{a.within_pct === null ? '–' : `${a.within_pct}%`}</td>
              <td>{a.reassigned}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}

function OutcomeSheet({ row, onDone, onCancel }: { row: DeskRow; onDone: (msg: string) => void; onCancel: () => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [visit, setVisit] = useState(false)
  const [when, setWhen] = useState('')
  const [note, setNote] = useState('')
  const send = async (o: Outcome) => {
    if (o === 'visit_booked' && !visit) { setVisit(true); return }
    setBusy(true)
    setError(null)
    try {
      const r = await deskApi.outcome(row.lead_id, o, note, o === 'visit_booked' && when ? new Date(when).toISOString() : undefined)
      onDone(r.cold ? 'Three tries with no answer: the lead is cold now.' : r.next ? `Saved. Next: ${r.next}` : 'Saved.')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="fixed inset-0 z-[60] items-end bg-black/50 [display:flex]" role="dialog" aria-modal="true" aria-label="How did it go?">
      <div className="mx-auto max-h-[92vh] supports-[height:100dvh]:max-h-[92dvh] w-full max-w-md space-y-3 overflow-y-auto rounded-t-3xl bg-white p-5" style={{ paddingBottom: 'calc(1.25rem + env(safe-area-inset-bottom, 0px))' }}>
        <h2 className="text-lg font-bold text-gray-900">How did it go{row.name ? ` with ${row.name.split(' ')[0]}` : ''}?</h2>
        {visit ? (
          <div className="space-y-2">
            <label className="block text-sm font-semibold text-gray-700" htmlFor="visit-at">Visit date and time</label>
            <input id="visit-at" type="datetime-local" className={inputCls} value={when} onChange={(e) => setWhen(e.target.value)} />
            <Btn disabled={busy || !when} onClick={() => send('visit_booked')}>Save the visit</Btn>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-2">
            {OUTCOMES.map((o) => (
              <Btn key={o.key} variant={o.key === 'spoke_interested' || o.key === 'visit_booked' ? 'primary' : 'secondary'} disabled={busy}
                onClick={() => send(o.key)}>{o.label}</Btn>
            ))}
          </div>
        )}
        <input aria-label="A note (optional)" placeholder="A note (optional)" className={inputCls} value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
        {error && <ErrorBox message={error} />}
        <Btn variant="ghost" onClick={onCancel}>Later</Btn>
      </div>
    </div>
  )
}

function Card({ row, owner, agents, onChange, onCalled, onAsk, select }: {
  row: DeskRow; owner: boolean; agents: PassAgent[]; onChange: (msg?: string) => void
  /** The Call button: ask how it went when they come back from the dialler. */
  onCalled: (row: DeskRow) => void
  /** "How did the call go?": ask now. */
  onAsk: (row: DeskRow) => void
  /** Owner, with several overdue: tick leads to move them at once. */
  select?: { checked: boolean; onChange: (on: boolean) => void }
}) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [more, setMore] = useState(false)
  const [doneOpen, setDoneOpen] = useState(false)
  const [notYet, setNotYet] = useState(() => saidNotYet(row))
  const [files, setFiles] = useState(false)
  const [to, setTo] = useState('')
  const act = async (name: string, fn: () => Promise<unknown>, msg?: string) => {
    setBusy(name)
    setError(null)
    try {
      await fn()
      onChange(msg)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }
  const tone = leftTone(row.minutes_left)
  const mine = !owner || row.holder === 'You'
  return (
    <li className={`space-y-3 rounded-2xl border bg-white p-4 ${row.overdue ? 'border-red-400' : 'border-gray-200'}`} data-testid="act-card">
      {select && (
        <label className="flex items-center gap-2 text-sm text-gray-700">
          <input type="checkbox" className="h-5 w-5" checked={select.checked} onChange={(e) => select.onChange(e.target.checked)} /> Move this one
        </label>
      )}
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-full px-2 py-0.5 text-xs font-bold uppercase ${HEAT_CHIP[row.heat]}`}>{row.heat}</span>
            {row.kind === 'checkin' && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Said nobody called</span>}
            {row.high_value && <span className="rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-semibold text-indigo-900">High value</span>}
            {row.claimed_by && <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-700">Claimed by {row.claimed_by}</span>}
          </div>
          <Link href={`/studio/leads/${encodeURIComponent(row.lead_id)}`} className="mt-1 block truncate text-base font-bold text-gray-900 underline decoration-gray-300 underline-offset-4">
            {row.name || 'A buyer'}{row.project ? ` · ${row.project}` : ''}
          </Link>
          {row.request ? (
            <p className={`text-sm font-semibold ${row.request.late ? 'text-red-700' : 'text-gray-800'}`} data-testid="act-request">
              {row.request.broken ? 'Promise broken · ' : ''}Waiting for: {row.request.what || row.request.label} · {row.request.waited}
            </p>
          ) : row.why && <p className="text-sm font-semibold text-gray-800" data-testid="act-why">{row.why}</p>}
          {row.late && row.follow_up_due_at && (
            <p className="text-sm font-semibold text-amber-700" data-testid="act-late">Follow-up was due {new Date(row.follow_up_due_at).toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })}</p>
          )}
          <p className="text-sm text-gray-700">{[row.area, row.wants, row.budget].filter(Boolean).join(' · ')}</p>
          <p className="text-xs text-gray-500">From {row.source}{owner && row.holder ? ` · with ${row.holder}` : ''}</p>
        </div>
        {row.minutes_left !== null && (
          <span className={`shrink-0 text-right text-sm font-bold tabular-nums ${TONE[tone]}`} data-testid="countdown">{leftText(row.minutes_left)}</span>
        )}
      </div>
      {row.phone_locked && (
        <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900" data-testid="act-number-hidden">
          The number is hidden. Open the lead to message them in Studio, or to ask the team for the number.
        </p>
      )}
      {row.wrote ? (
        <p className={`rounded-xl px-3 py-2 text-sm text-gray-900 ${row.wrote.late ? 'bg-red-50' : 'bg-green-50'}`} data-testid="act-wrote">
          &ldquo;{row.wrote.text}&rdquo; <span className={`font-semibold ${row.wrote.late ? 'text-red-700' : 'text-gray-600'}`}>· {row.wrote.waited} ago</span>
        </p>
      ) : row.said && <p className="rounded-xl bg-gray-50 px-3 py-2 text-sm text-gray-800" data-testid="act-said">They wrote: &ldquo;{row.said}&rdquo;</p>}
      {row.signals.length > 0 && <p className="text-xs text-gray-600">{row.signals.join(' · ')}</p>}
      <div className="flex flex-wrap gap-x-4 text-sm font-semibold">
        <Link href={`/studio/leads/${encodeURIComponent(row.lead_id)}`} className="inline-flex min-h-[44px] items-center text-blue-700 underline">
          Open lead: chats, visits, calls
        </Link>
        {row.project_url && (
          <a href={row.project_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center text-blue-700 underline">
            Project page ↗
          </a>
        )}
      </div>
      <div className="grid grid-cols-2 gap-2">
        {!row.claimed_at && (mine || row.phone_locked) && (
          <Btn variant={row.phone_locked ? 'primary' : 'secondary'} disabled={!!busy}
            onClick={() => act('claim', () => deskApi.claim(row.lead_id), row.phone_locked
              ? 'Claimed. The team knows you are on it. Message them from the lead.' : 'Claimed. The clock runs until your first call.')}>
            Claim
          </Btn>
        )}
        {row.tel && (
          <a href={row.tel} onClick={() => onCalled(row)}
            className="flex min-h-[52px] items-center justify-center rounded-xl bg-[#0f2340] px-4 text-base font-semibold text-white">📞 Call</a>
        )}
        <Link href={`/studio/leads/${encodeURIComponent(row.lead_id)}?do=reply`}
          className="flex min-h-[52px] items-center justify-center rounded-xl bg-green-700 px-4 text-base font-semibold text-white">Message</Link>
        {row.has_project && (
          <Btn variant="secondary" disabled={!!busy} onClick={() => setFiles(true)}>Send price sheet</Btn>
        )}
      </div>
      {row.request?.noted && !notYet && !doneOpen && (
        <FinishedAsk label={row.request.label} note={row.request.noted.text} busy={!!busy}
          onYes={() => act('done', () => deskApi.done(row.lead_id, FINISHED_NOTE), 'Marked done.')}
          onNotYet={() => { try { window.localStorage.setItem(notYetKey(row), '1') } catch { /* asked again next time */ } setNotYet(true) }} />
      )}
      {(row.request || row.wrote) && (doneOpen ? (
        <NoteConfirm title={`${row.request?.label ?? 'Their message'}: what did you do?`} placeholder='e.g. "Sent the floor plans on WhatsApp"' saveLabel="Mark done"
          busy={busy === 'done'}
          onCancel={() => { setDoneOpen(false); setError(null) }}
          onSave={(text) => act('done', () => deskApi.done(row.lead_id, text), 'Marked done. It is on the lead as a note.')} />
      ) : (
        <Btn variant="secondary" disabled={!!busy} onClick={() => setDoneOpen(true)}>Mark done</Btn>
      ))}
      <button type="button" className="min-h-[44px] text-sm font-semibold text-blue-700 underline" onClick={() => setMore((m) => !m)}>
        {more ? 'Less' : 'Log a call, pass'}
      </button>
      {more && (
        <div className="space-y-3">
          <Btn variant="secondary" onClick={() => onAsk(row)}>How did the call go?</Btn>
          {!owner && <Btn variant="danger" disabled={!!busy} onClick={() => act('pass', () => deskApi.pass(row.lead_id), 'Passed back. It is no longer yours.')}>Pass: I can't take this one</Btn>}
          {owner && row.holder_id && row.holder !== 'You' && (
            <Btn variant="secondary" disabled={!!busy} onClick={() => act('take', () => deskApi.takeOver(row.lead_id), 'Taken over: it is yours now.')}>Take over</Btn>
          )}
          {owner && agents.length > 0 && (
            <div className="flex gap-2">
              <select aria-label="Reassign to" className={inputCls} value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">Reassign to…</option>
                {agents.map((a) => <option key={a.agent_id} value={a.agent_id}>{a.name}</option>)}
              </select>
              <Btn block={false} disabled={!to || !!busy} onClick={() => act('re', () => deskApi.reassign([row.lead_id], to), 'Reassigned.')}>Move</Btn>
            </div>
          )}
          {row.steps.length > 0 && (
            <ol className="space-y-1 border-l-2 border-gray-200 pl-3 text-xs text-gray-600" aria-label="Timeline">
              {row.steps.map((s, i) => (
                <li key={i}><b className="text-gray-800">{s.word}</b> {s.when}{s.shadow ? ' (would have: ' + (s.would || 'done') + ')' : ''}</li>
              ))}
            </ol>
          )}
        </div>
      )}
      {error && <ErrorBox message={error} />}
      {files && <MaterialsSheet leadId={row.lead_id} name={(row.name || 'the buyer').split(' ')[0]} onDismiss={() => setFiles(false)}
        onSent={(said) => { setFiles(false); onChange(said) }} />}
    </li>
  )
}

/** The owner's "who owes what": per person holding leads, the late first calls, promises and follow-ups (backend desk.owes). */
export function OwesTable({ owes }: { owes?: DeskOwe[] }) {
  if (!owes) return null
  return (
    <section className="rounded-2xl bg-white p-4" aria-label="Who owes what">
      <h2 className="text-base font-bold text-gray-900">Who owes what</h2>
      {owes.length === 0 ? (
        <p className="mt-1 text-sm text-gray-600">Nobody is late on anything.</p>
      ) : (
        <table className="mt-2 w-full text-sm">
          <thead><tr className="text-left text-gray-500"><th className="py-1">Who</th><th>First calls</th><th>Waiting</th><th>Follow-ups</th></tr></thead>
          <tbody>
            {owes.map((o) => (
              <tr key={o.agent_id} className="border-t border-gray-100">
                <td className="py-2 font-semibold text-gray-900">{o.name}</td>
                <td className={o.first_calls ? 'font-semibold text-red-700' : 'text-gray-500'}>{o.first_calls}</td>
                <td className={o.waiting ? 'font-semibold text-red-700' : 'text-gray-500'}>{o.waiting}</td>
                <td className={o.follow_ups ? 'font-semibold text-amber-700' : 'text-gray-500'}>{o.follow_ups}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className="mt-2 text-xs text-gray-500">Late only: first calls past their time, buyers waiting over 12 hours, follow-ups past their date.</p>
    </section>
  )
}

/** The sound settings, also here at the end of Act now; the sidebar and the phone's More sheet open the same ones. */
function SoundSettings() {
  return (
    <details className="rounded-2xl bg-white p-4 text-sm">
      <summary className="min-h-[32px] cursor-pointer font-semibold text-gray-900">Sounds on this device</summary>
      <div className="mt-2"><SoundPanel /></div>
    </details>
  )
}

export function ActNow() {
  const [data, setData] = useState<DeskQueue | null>(null)
  const [view, setView] = useState<DeskOverview | null>(null)
  const [agents, setAgents] = useState<PassAgent[]>([])
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [asking, setAsking] = useState<DeskRow | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  // the tick boxes to move several overdue leads show only after "Move several" (owner review, 18 Dec 2026: a box on every card)
  const [picking, setPicking] = useState(false)
  const [bulkTo, setBulkTo] = useState('')
  const approves = useCan('approve_numbers')
  const load = useCallback(async () => {
    try {
      const q = await deskApi.queue()
      setData(q)
      setError(null)
      if (q.owner) {
        deskApi.overview().then(setView, () => undefined)
        if (!agents.length) inboxApi.agents().then(setAgents, () => undefined)
      }
    } catch (e) {
      setError(errorMessage(e))
    }
  }, [agents.length])
  useAfterLead(load)
  useEffect(() => {
    void load()
    const id = window.setInterval(load, LIVE_MS)
    // back from the dialler: ask how the call went
    const back = () => {
      if (document.visibilityState !== 'visible') return
      try {
        const pending = JSON.parse(window.sessionStorage.getItem(PENDING_KEY) || 'null') as DeskRow | null
        if (pending) { window.sessionStorage.removeItem(PENDING_KEY); setAsking(pending) }
      } catch { /* ignore */ }
      void load()
    }
    document.addEventListener('visibilitychange', back)
    return () => { window.clearInterval(id); document.removeEventListener('visibilitychange', back) }
  }, [load])
  const changed = (msg?: string) => { if (msg) setNote(msg); void load() }
  const called = (row: DeskRow) => {
    try { window.sessionStorage.setItem(PENDING_KEY, JSON.stringify(row)) } catch { setAsking(row) }
  }
  if (!data && !error) return <Spinner />
  if (error && !data) return <ErrorBox message={error} onRetry={load} />
  const q = data!
  const wrote = q.wrote ?? []
  const late = [...wrote, ...q.items].filter((r) => r.overdue)
  const selectFor = (r: DeskRow) => q.owner && picking && late.length > 1 && r.overdue ? {
    checked: selected.includes(r.lead_id),
    onChange: (on: boolean) => setSelected((s) => on ? [...s, r.lead_id] : s.filter((x) => x !== r.lead_id)),
  } : undefined
  return (
    <div className="space-y-4">
      <PageTitle>Act now</PageTitle>
      {q.owner && <DeskStrip view={view} link={false} />}
      {approves && <NumbersToApprove />}
      {!q.owner && (
        <div className="flex items-center justify-between rounded-2xl bg-white p-4">
          <div>
            <p className="font-semibold text-gray-900">{q.available ? 'Available' : 'Away'}</p>
            <p className="text-sm text-gray-600">{q.available ? 'New leads can come to you.' : 'Your hot leads go back to the owner.'}</p>
          </div>
          <Btn block={false} variant="secondary" onClick={async () => { await deskApi.setAvailable(!q.available); void load() }}>
            {q.available ? 'Go away' : "I'm back"}
          </Btn>
        </div>
      )}
      {q.mode !== 'on' && (
        <p className="rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
          The response clock is in {q.mode} mode: it times every lead and writes down what it would do, but nobody is reminded and no lead moves yet.
        </p>
      )}
      {!q.in_hours && <p className="text-sm text-gray-600">Outside working hours (9 am to 9 pm): the clocks are paused until 9 am.</p>}
      {note && <p role="status" className="rounded-xl bg-green-50 p-3 text-sm font-semibold text-green-900">{note}</p>}
      {q.owner && late.length > 1 && (
        <div className="flex justify-end">
          <Btn block={false} variant="secondary" onClick={() => { setPicking((p) => !p); setSelected([]) }}>
            {picking ? 'Done moving' : `Move several (${late.length} overdue)`}
          </Btn>
        </div>
      )}
      {wrote.length > 0 && (
        <section className="space-y-2" aria-label="Buyer wrote">
          <h2 className="text-base font-bold text-gray-900">Buyer wrote ({wrote.length})</h2>
          <p className="text-sm text-gray-600">Messages nobody on the team has answered, newest first. The bot&apos;s replies don&apos;t count.</p>
          <ul className="space-y-3">{wrote.map((r) => <Card key={r.lead_id} row={r} owner={q.owner} agents={agents} onChange={changed} onCalled={called} onAsk={setAsking} select={selectFor(r)} />)}</ul>
        </section>
      )}
      {q.items.length === 0 ? (
        <p className="rounded-2xl bg-white p-6 text-center text-gray-600">
          {owedCount(q) === 0 ? 'Nothing waits on you. New leads show here with a countdown.' : 'Nobody is waiting for a first call. New leads show here with a countdown.'}
        </p>
      ) : (
        <ul className="space-y-3">
          {q.items.map((r) => (
            <Card key={r.lead_id} row={r} owner={q.owner} agents={agents} onChange={changed} onCalled={called} onAsk={setAsking} select={selectFor(r)} />
          ))}
        </ul>
      )}
      {q.owner && selected.length > 0 && (
        <div className="sticky bottom-24 flex gap-2 rounded-2xl bg-white p-3 shadow-lg lg:bottom-4">
          <select aria-label="Move the selected leads to" className={inputCls} value={bulkTo} onChange={(e) => setBulkTo(e.target.value)}>
            <option value="">Back to me</option>
            {agents.map((a) => <option key={a.agent_id} value={a.agent_id}>{a.name}</option>)}
          </select>
          <Btn block={false} onClick={async () => {
            const r = await deskApi.reassign(selected, bulkTo)
            setSelected([])
            changed(`Moved ${r.moved.length}${r.failed.length ? `, ${r.failed.length} could not move` : ''}.`)
          }}>Move {selected.length}</Btn>
        </div>
      )}
      {(q.waiting?.length ?? 0) > 0 && (
        <section className="space-y-2" aria-label="Waiting on us">
          <h2 className="text-base font-bold text-gray-900">Waiting on us ({q.waiting!.length})</h2>
          <p className="text-sm text-gray-600">What buyers asked for that nobody has done yet, broken promises first, then the newest.</p>
          <p className="text-sm font-semibold text-gray-900" data-testid="owed-count">{owedGroups(q.waiting!).map((g) => `${g.rows.length} ${g.short}`).join(' · ')}</p>
          {owedGroups(q.waiting!).map((g) => (
            <div key={g.key} className="space-y-2">
              <h3 className="text-sm font-bold text-gray-700">{g.title} ({g.rows.length})</h3>
              <ul className="space-y-3">{g.rows.map((r) => <Card key={r.lead_id} row={r} owner={q.owner} agents={agents} onChange={changed} onCalled={called} onAsk={setAsking} />)}</ul>
            </div>
          ))}
        </section>
      )}
      {q.follow_ups.length > 0 && (
        <section className="space-y-2" aria-label="Follow-ups">
          <h2 className="text-base font-bold text-gray-900">Follow-ups due ({q.follow_ups.length}{q.follow_ups.some((r) => r.late) ? `, ${q.follow_ups.filter((r) => r.late).length} late` : ''})</h2>
          <ul className="space-y-3">{q.follow_ups.map((r) => <Card key={r.lead_id} row={r} owner={q.owner} agents={agents} onChange={changed} onCalled={called} onAsk={setAsking} />)}</ul>
        </section>
      )}
      {q.owner && <OwesTable owes={q.owes} />}
      {q.owner && <AgentTimes view={view} />}
      <SoundSettings />
      {asking && <OutcomeSheet row={asking} onCancel={() => setAsking(null)} onDone={(m) => { setAsking(null); changed(m) }} />}
    </div>
  )
}
