'use client'
import React from 'react'
import { Btn } from '@/components/app/ui'

/** "Is this request finished?" after a team note on a buyer still waiting (2 Jan 2027: 53 requests sat open and late, many with a
 *  later note that closed nothing). Only "Yes" marks it done; a note alone may say "rang, no answer". */
export function FinishedAsk({ label, note, busy = false, onYes, onNotYet }: {
  label: string
  /** the team's note written since the buyer asked; left out right after writing it */
  note?: string
  busy?: boolean
  onYes: () => void
  onNotYet: () => void
}) {
  return (
    <div role="group" aria-label="Is this request finished?" data-testid="finished-ask" className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-3">
      <p className="text-sm font-semibold text-amber-950">Is this request finished? {label}</p>
      {note && <p className="text-sm text-amber-950">Note since they asked: &ldquo;{note}&rdquo;</p>}
      <div className="grid grid-cols-2 gap-2">
        <Btn variant="secondary" disabled={busy} onClick={onNotYet}>Not yet</Btn>
        <Btn disabled={busy} onClick={onYes}>Yes, it&apos;s finished</Btn>
      </div>
    </div>
  )
}

/** The words kept on the lead when a person answers "Yes". */
export const FINISHED_NOTE = 'Confirmed finished'
