'use client'
import React from 'react'
import type { Mind } from '@/components/app/BuyerBrief'
import { ErrorBox, Spinner } from '@/components/app/ui'
import { timeAgo } from '@/lib/app/format'

const SMALL = 'min-h-[44px] rounded-xl px-4 text-sm font-semibold disabled:opacity-50'

/**
 * The next step and a reply to send, from everything on the lead: the chats, the team's notes and the calls (owner, 30 Dec 2026).
 * It only suggests: the reply goes into the box to be read, changed and sent by hand.
 */
export function Suggestion({ mind, stale, canSend, onUse }: {
  mind: Mind
  /** They wrote, or a note was added, after it was thought. */
  stale: boolean
  /** A chat can be written in now; otherwise only the approved message goes. */
  canSend: boolean
  onUse: (text: string) => void
}) {
  const { view, busy, error, think } = mind
  const b = view?.brief
  return (
    <section aria-label="AI suggestion" className="space-y-2 rounded-2xl border border-indigo-200 bg-indigo-50/60 p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold text-gray-900">AI suggestion{view?.at && b ? <span className="font-normal text-gray-600"> · {timeAgo(view.at)}</span> : null}</h2>
        <button type="button" disabled={busy || !view} onClick={think} className={`${SMALL} flex-none border border-indigo-300 bg-white text-indigo-900`}>
          {b ? 'Update' : 'Suggest next step'}
        </button>
      </div>
      {busy && <Spinner label="Reading the chats and notes (up to a minute)" />}
      {error && <ErrorBox message={error} />}
      {b && !busy && (
        <>
          {stale && <p className="font-semibold text-amber-900">There is a newer message or note. Tap Update.</p>}
          {b.next_step && <p className="text-gray-900"><span className="font-semibold">Next:</span> {b.next_step} ({b.when})</p>}
          {b.flags.length > 0 && <p className="text-amber-900"><span className="font-semibold">Tell them:</span> {b.flags.join(' ')}</p>}
          {b.draft ? (canSend
            // the words themselves are offered at the reply box (one place for them, owner 22 Dec 2026)
            ? <button type="button" onClick={() => onUse(b.draft!)} className={`${SMALL} w-full bg-[#0f2340] text-white`}>Put the suggested reply in the box</button>
            : (
              <>
                <p className="whitespace-pre-wrap break-words rounded-xl bg-white p-3 text-gray-900">{b.draft}</p>
                <p className="text-gray-700">They have not written in 24 hours, so this can&apos;t be sent yet. Only our approved message can.</p>
              </>
            )
          ) : b.by === 'mind' && <p className="text-gray-700">No reply suggested: the checks left it out.</p>}
        </>
      )}
      <p className="text-xs text-gray-600">Nothing is sent until you press Send.</p>
    </section>
  )
}
