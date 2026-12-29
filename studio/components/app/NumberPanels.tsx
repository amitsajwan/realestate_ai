'use client'
/** A buyer's hidden number on the lead page (backend tracking/numbers.py, docs/plan/studio-numbers.md; owner, 18 Dec 2026).
 *  NumberHiddenPanel: the person holding the lead, who can't see the number: why, and asking for it.
 *  NumberApprovePanel: someone who approves numbers, on a lead the team gave out: show it, keep it hidden or hide it again, and
 *  the record of who asked, who decided and who saw it. */
import React, { useState } from 'react'
import { Btn, ErrorBox, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { inboxApi, type NumberAction, type NumberDetail, type NumberLogRow, type NumberState } from '@/lib/app/inbox'
import { useAsync } from '@/lib/app/useAsync'

export const BUYER_ASKED_TEXT = { buyer_call: 'The buyer asked to be called.', buyer_visit: 'The buyer asked for a site visit.' } as const

/** The line that says where a request stands, for the person who asked. */
export function requestLine(state: NumberState): string | null {
  const r = state.request
  if (!r) return null
  if (r.status === 'waiting') return `You asked for the number ${r.asked_at ? timeAgo(r.asked_at) : ''}. The team will decide soon.`.replace(' .', '.')
  if (r.status === 'declined') return `The team kept the number hidden for now${r.decided_note ? `: ${r.decided_note}` : '.'} You can ask again.`
  if (r.status === 'hidden') return `The team hid the number again${r.decided_note ? `: ${r.decided_note}` : '.'}`
  return null
}

export function NumberHiddenPanel({ leadId, state, onChanged }: { leadId: string; state: NumberState; onChanged: (s: NumberState) => void }) {
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const waiting = state.request?.status === 'waiting'
  const ask = async () => {
    setBusy(true)
    setErr(null)
    try {
      onChanged(await inboxApi.askNumber(leadId, note.trim()))
      setNote('')
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  const line = requestLine(state)
  return (
    <section aria-label="Buyer's number" data-testid="number-hidden" className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-4">
      <p className="font-semibold text-amber-900">The buyer&apos;s number is hidden. Message them from Studio.</p>
      <p className="text-sm text-amber-900">
        The team shows it to you when the buyer wants a call or a site visit, or when you ask for it.
        {state.buyer_asked ? ` ${BUYER_ASKED_TEXT[state.buyer_asked]} The team has been told.` : ''}
      </p>
      {line && <p role="status" className="rounded-xl bg-white px-3 py-2 text-sm text-gray-900">{line}</p>}
      <textarea aria-label="Why you need the number" className={`${inputCls} min-h-[64px] py-2`} maxLength={300}
        placeholder={waiting ? 'Add to your request (optional)' : 'Why you need it, e.g. "They asked me to call after 6 pm"'}
        value={note} onChange={(e) => setNote(e.target.value)} />
      <Btn variant="secondary" disabled={busy} onClick={ask}>{busy ? 'Asking…' : waiting ? 'Update my request' : 'Ask for the number'}</Btn>
      {err && <ErrorBox message={err} />}
    </section>
  )
}

const WHAT_TEXT: Record<NumberLogRow['what'], string> = {
  asked: 'asked for it', approved: 'showed it', declined: 'kept it hidden', hidden: 'hid it again', shown: 'opened the lead with the number',
}

/** One line of the record: "Priya showed it to Rahul, 2h ago". */
export function logLine(row: NumberLogRow, names: Record<string, string>): string {
  const who = names[row.who] ?? 'Someone'
  const to = row.for && row.what !== 'asked' && row.what !== 'shown' ? ` to ${names[row.for] ?? 'the agent'}` : ''
  const note = row.note ? ` (“${row.note}”)` : ''
  return `${who} ${WHAT_TEXT[row.what] ?? row.what}${to}${note}, ${timeAgo(row.at)}`
}

export function NumberApprovePanel({ leadId }: { leadId: string }) {
  const { data, error, loading, setData, reload } = useAsync<NumberDetail>(() => inboxApi.numberDetail(leadId), [leadId])
  const [open, setOpen] = useState(false)   // nothing to decide: one line until it is tapped
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  if (loading && !data) return null
  if (error || !data) return null   // an older server, or not a lead the team gave out: nothing to decide here
  const decide = async (action: NumberAction) => {
    setBusy(true)
    setErr(null)
    try {
      await inboxApi.decideNumber(leadId, action, note.trim())
      setNote('')
      setData(await inboxApi.numberDetail(leadId))
    } catch (e) {
      setErr(errorMessage(e))
      reload()
    } finally {
      setBusy(false)
    }
  }
  const holder = data.holder_name || 'the agent'
  const hidden = !!data.hidden_from
  const req = data.request
  const waits = hidden && (req?.status === 'waiting' || !!data.buyer_asked)
  if (!waits && !open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className="min-h-[44px] text-left text-sm font-semibold text-blue-700 underline">
        {hidden ? `The number is hidden from ${holder}. Change` : `${holder} can see the number. Change`}
      </button>
    )
  }
  return (
    <section aria-label="Buyer's number" data-testid="number-approve" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
      <h2 className="font-semibold">{hidden ? `The number is hidden from ${holder}` : `${holder} can see the number`}</h2>
      {hidden && data.buyer_asked && <p className="text-sm text-gray-800">{BUYER_ASKED_TEXT[data.buyer_asked]}</p>}
      {hidden && req?.status === 'waiting' && (
        <p className="text-sm text-gray-800">{holder} asked for it{req.asked_at ? ` ${timeAgo(req.asked_at)}` : ''}{req.note ? `: “${req.note}”` : '.'}</p>
      )}
      {hidden && req?.status === 'declined' && <p className="text-sm text-gray-600">Kept hidden{req.decided_note ? `: ${req.decided_note}` : '.'}</p>}
      <textarea aria-label="Note for the agent" className={`${inputCls} min-h-[56px] py-2`} maxLength={300}
        placeholder="Note for them (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
      {hidden ? (
        <div className="grid grid-cols-2 gap-3">
          <Btn disabled={busy} onClick={() => decide('approve')}>Show it to {holder.split(' ')[0]}</Btn>
          <Btn variant="secondary" disabled={busy} onClick={() => decide('decline')}>Keep hidden</Btn>
        </div>
      ) : (
        <Btn variant="secondary" disabled={busy} onClick={() => decide('hide')}>Hide it from {holder.split(' ')[0]}</Btn>
      )}
      {err && <ErrorBox message={err} />}
      {data.history.length > 0 && (
        <details className="text-sm text-gray-700">
          <summary className="cursor-pointer font-semibold">Who asked, decided and saw it</summary>
          <ul className="mt-1 space-y-1" data-testid="number-log">
            {data.history.map((r, i) => <li key={i}>{logLine(r, data.names)}</li>)}
          </ul>
        </details>
      )}
    </section>
  )
}

/** For someone who approves numbers, on Act now: every hidden number the holder asked for, or whose buyer asked for a call or a
 *  visit, newest first, decided in one tap (backend GET /conversations/numbers). Shows nothing when nothing waits. */
export function NumbersToApprove() {
  const { data, setData } = useAsync(() => inboxApi.numbersWaiting(), [])
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [done, setDone] = useState<string | null>(null)
  if (!data || data.length === 0) return done ? <p role="status" className="rounded-xl bg-green-50 p-3 text-sm text-green-900">{done}</p> : null
  const decide = async (leadId: string, action: NumberAction, holder: string) => {
    setBusy(leadId)
    setErr(null)
    try {
      await inboxApi.decideNumber(leadId, action, '')
      setData(data.filter((r) => r.lead_id !== leadId))
      setDone(action === 'approve' ? `${holder} can now see the number.` : `The number stays hidden from ${holder}.`)
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }
  return (
    <section aria-label="Numbers to approve" data-testid="numbers-to-approve" className="space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-3">
      <h2 className="font-semibold text-amber-900">{data.length === 1 ? '1 buyer number waits for you' : `${data.length} buyer numbers wait for you`}</h2>
      {done && <p role="status" className="text-sm text-green-900">{done}</p>}
      {err && <ErrorBox message={err} />}
      <ul className="space-y-2">
        {data.map((r) => {
          const first = r.for_name.split(' ')[0]
          return (
            <li key={r.lead_id} className="space-y-2 rounded-xl bg-white p-3" data-testid="number-row">
              <a href={`/studio/leads/${encodeURIComponent(r.lead_id)}`} className="font-semibold text-blue-700 underline">{r.name || 'A buyer'}</a>
              <p className="text-sm text-gray-800">
                With {r.for_name}. {r.why === 'asked' ? `${first} asked for the number` : r.why_text}{r.asked_at ? ` ${timeAgo(r.asked_at)}` : ''}{r.note ? `: “${r.note}”` : '.'}
              </p>
              <div className="grid grid-cols-2 gap-2">
                <Btn disabled={busy === r.lead_id} onClick={() => decide(r.lead_id, 'approve', r.for_name)}>Show it to {first}</Btn>
                <Btn variant="secondary" disabled={busy === r.lead_id} onClick={() => decide(r.lead_id, 'decline', r.for_name)}>Keep hidden</Btn>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
