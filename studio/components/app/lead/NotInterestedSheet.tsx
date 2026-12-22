'use client'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, ErrorBox, inputCls } from '@/components/app/ui'

/** One tap from the header, one to confirm. A note is welcome, never asked for: the reason is already said. */
export function NotInterestedSheet({ name, busy, error, onSave, onDismiss }: {
  name: string
  busy: boolean
  error: string | null
  onSave: (note: string) => void
  onDismiss: () => void
}) {
  const [note, setNote] = useState('')
  return (
    <BottomSheet title={`${name} is not interested?`} onDismiss={onDismiss}>
      <p className="text-sm text-gray-700">The lead moves to Lost and its follow-ups stop. You can reopen it any time.</p>
      <input aria-label="Note (optional)" className={inputCls} maxLength={300} placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
      {error && <ErrorBox message={error} />}
      <div className="grid grid-cols-2 gap-3">
        <Btn variant="secondary" disabled={busy} onClick={onDismiss}>Cancel</Btn>
        <Btn disabled={busy} onClick={() => onSave(note.trim())} className="!px-2">{busy ? 'Saving…' : 'Not interested'}</Btn>
      </div>
    </BottomSheet>
  )
}
