'use client'
import React from 'react'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { Btn } from '@/components/app/ui'

export type CallResult = 'answered' | 'no_answer'

/** "Called them? Answered / No answer", each saved with a note. It sits in Details, and right under the actions once Call was tapped,
 *  whichever tab is open: the agent comes back from the call to it. */
export function CallLog({ pending, busy, error, onPick, onSave, onSaveNext, onCancel, onDismiss, title = 'How did the call go?' }: {
  pending: CallResult | null
  busy: boolean
  error: string | null
  onPick: (r: CallResult) => void
  onSave: (note: string) => void
  onSaveNext?: (note: string) => void
  onCancel: () => void
  /** Given when it shows by itself after Call. */
  onDismiss?: () => void
  title?: string
}) {
  return (
    <section aria-label="Log the call" className={onDismiss ? 'space-y-2 rounded-2xl border border-amber-300 bg-amber-50 p-3' : 'space-y-1'}>
      <div className="items-center justify-between gap-2 [display:flex]">
        <p className="text-sm font-semibold text-gray-800">{onDismiss ? title : 'Called them? Log it'}</p>
        {onDismiss && !pending && <button type="button" onClick={onDismiss} className="min-h-[44px] px-2 text-sm font-semibold text-gray-700 underline">Not called</button>}
      </div>
      {pending ? (
        <NoteConfirm
          title={pending === 'answered' ? 'They picked up: what did they say?' : 'No answer: what happened?'}
          placeholder={pending === 'answered' ? 'e.g. "Wants a 2 BHK, visit on Sunday"' : 'e.g. "Rang twice, switched off"'}
          busy={busy}
          error={error}
          onSave={onSave}
          onSaveNext={onSaveNext}
          onCancel={onCancel}
        />
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3">
            <Btn variant="secondary" disabled={busy} onClick={() => onPick('answered')}>Answered</Btn>
            <Btn variant="secondary" disabled={busy} onClick={() => onPick('no_answer')}>No answer</Btn>
          </div>
          <p className="text-xs text-gray-600">No answer sets a follow-up for tomorrow. Each call is saved with a note.</p>
        </>
      )}
    </section>
  )
}
