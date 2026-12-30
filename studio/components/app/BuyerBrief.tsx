'use client'
import React, { useEffect, useRef, useState } from 'react'
import { Btn, ErrorBox, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { buyerMindApi, CAN_ANSWER_LABEL, TEMPERATURE_LABEL, type BriefView } from '@/lib/app/buyerMind'

/** The mind's reading of one lead, read once and thought again on a tap. The lead page holds one, so the suggestion beside the chat
 *  and the brief on Details say the same. `off`: the caller was handed one already. */
export function useBuyerBrief(leadId: string, onView?: (v: BriefView) => void, off = false) {
  const [view, setView] = useState<BriefView | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)

  function show(v: BriefView) {
    setView(v)
    onView?.(v)
  }

  useEffect(() => {
    if (off) return
    const mine = ++seq.current
    buyerMindApi.brief(leadId).then((v) => { if (mine === seq.current) show(v) }, (e) => { if (mine === seq.current) setError(errorMessage(e)) })
    return () => { seq.current++ }
    // the page's callback is new on every draw; the brief is read once a lead
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [leadId])

  async function think() {
    const mine = ++seq.current
    setBusy(true)
    setError(null)
    try {
      const v = await buyerMindApi.think(leadId)
      if (mine === seq.current) show(v)
    } catch (e) {
      if (mine === seq.current) setError(errorMessage(e))
    } finally {
      if (mine === seq.current) setBusy(false)
    }
  }
  return { view, busy, error, think }
}

export type Mind = ReturnType<typeof useBuyerBrief>

/** The buyer mind's reading of this lead (docs/plan/buyer-mind.md): who they are, what to tell them and what to do next.
 * Its suggested reply is only read here: the page's one message box offers it, to edit and send (owner, 22 Dec 2026: this panel had a
 * box of its own, with other words than the WhatsApp one). */
export function BuyerBrief({ leadId, stale = false, onView, onUse, mind }: {
  leadId: string
  /** They wrote after it was thought. */
  stale?: boolean
  /** What the page now has to offer in the message box. */
  onView?: (v: BriefView) => void
  /** Opens the message box with the suggested reply. */
  onUse: (text: string) => void
  /** The page's own reading of the lead, when it holds one. */
  mind?: Mind
}) {
  const own = useBuyerBrief(leadId, onView, !!mind)
  const { view, busy, error, think } = mind ?? own

  const b = view?.brief
  return (
    <section aria-label="Buyer brief" className="space-y-3 rounded-2xl border border-indigo-200 bg-indigo-50/40 p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">Buyer brief</h2>
        {b && <span className="text-sm font-semibold text-gray-700">{TEMPERATURE_LABEL[b.temperature]}</span>}
      </div>
      {!view && !error && <Spinner label="Loading" />}
      {view && !b && !busy && <p className="text-sm text-gray-700">Not thought about yet. The assistant reads this lead, looks up the project and the area, and prepares what to say.</p>}
      {busy && <Spinner label="Thinking it through (up to a minute)" />}
      {error && <ErrorBox message={error} />}

      {b && !busy && (
        <div className="space-y-3 text-sm">
          {b.buyer && <p className="text-base font-semibold text-gray-900">{b.buyer}</p>}
          {b.flags.length > 0 && (
            <div role="note" aria-label="Tell them" className="rounded-xl border border-amber-300 bg-amber-50 p-3">
              <p className="font-semibold text-amber-900">Tell them</p>
              <ul className="list-disc pl-5 text-amber-900">{b.flags.map((f) => <li key={f}>{f}</li>)}</ul>
            </div>
          )}
          {b.asked_for && <p><span className="font-semibold">Asked for:</span> {b.asked_for} · {CAN_ANSWER_LABEL[b.can_answer]}</p>}
          {b.price_idea && <p><span className="font-semibold">Price idea:</span> {b.price_idea} <span className="text-gray-500">(indicative, not a quote)</span></p>}
          {b.implied.length > 0 && (
            <div>
              <p className="font-semibold">What it suggests</p>
              <ul className="list-disc pl-5 text-gray-800">{b.implied.map((x) => <li key={x}>{x}</li>)}</ul>
            </div>
          )}
          {b.unknown.length > 0 && <p><span className="font-semibold">Ask them:</span> {b.unknown.join(', ')}</p>}
          {b.alternatives.length > 0 && (
            <div>
              <p className="font-semibold">Also show them</p>
              <ul className="space-y-1">
                {b.alternatives.map((a) => (
                  <li key={a.slug}>
                    {/* a page of the public site: a plain link, never Next's Link (CLAUDE.md rule 10) */}
                    <a className="font-semibold text-indigo-800 underline" href={`/projects/${a.slug}`} target="_blank" rel="noopener noreferrer">{a.name || a.slug}</a>
                    {a.why && <span className="text-gray-700">: {a.why}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {b.next_step && <p className="rounded-xl bg-white p-3 font-semibold text-gray-900">Next: {b.next_step} ({b.when})</p>}

          {b.draft ? (
            <div className="space-y-2">
              <h3 className="font-semibold">Suggested reply</h3>
              <p className="whitespace-pre-wrap break-words rounded-xl bg-white p-3 text-gray-900">{b.draft}</p>
              {stale && <p className="font-semibold text-amber-900">They wrote after this. Tap Think again for a fresh one.</p>}
              <Btn onClick={() => onUse(b.draft!)}>Edit and send</Btn>
              <p className="text-xs text-gray-500">Opens your message box with this in it. Nothing is sent until you tap Send.</p>
            </div>
          ) : (
            b.by === 'mind' && <p className="text-gray-700">No reply suggested: the checks left it out. Call them instead.</p>
          )}
          {b.why && <p className="text-gray-700"><span className="font-semibold">Why:</span> {b.why}</p>}
          <p className="text-xs text-gray-500">
            {b.by === 'rules' ? 'From the lead’s details only (the assistant could not think it through).' : `Confidence: ${b.confidence}.`}
            {view?.at ? ` Thought ${timeAgo(view.at)}.` : ''}
            {b.problems.length > 0 ? ` Left out by the checks: ${b.problems.join('; ')}.` : ''}
          </p>
        </div>
      )}
      <Btn variant="secondary" disabled={busy} onClick={think}>{b ? 'Think again' : 'Think about this lead'}</Btn>
    </section>
  )
}
