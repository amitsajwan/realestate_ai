'use client'
import React, { useEffect, useState } from 'react'
import type { PageNoteCheck } from '@/lib/app/types'
import { Btn } from './ui'

export const NOTE_MAX_CHARS = 1200 // the backend's limit too (listings/pagenote.py)

/** The agent's own words for buyers on the project's Avasetu page, under their name (owner, 2026-12-21). The server keeps the
 *  sentences the page may print (no phone, link, price, hype or promise) and says why it left any out: `check` is that answer
 *  for the saved note, shown here so the agent sees exactly what buyers read. */
export function PageNote({ note, check, live, busy, onSave }: {
  note: string | null | undefined
  check: PageNoteCheck | null | undefined
  /** the listing is live: only a live listing's note is on the page */
  live: boolean
  busy: boolean
  onSave: (note: string) => void
}) {
  const [text, setText] = useState(note ?? '')
  useEffect(() => setText(note ?? ''), [note])
  const changed = text.trim() !== (note ?? '').trim()

  return (
    <section className="space-y-3 rounded-2xl border border-gray-200 bg-white p-4" aria-label="Your note on the project page" data-testid="page-note">
      <p className="font-semibold">Your note on the project page</p>
      <p className="text-sm text-gray-600">
        What you would tell a buyer about this project, in your own words: which towers or floors are left, the view, the road,
        what you saw on your last visit. It shows on the project&apos;s Avasetu page under your name. Leave out phone numbers,
        links and prices (the price table says them); a sentence with one, or with words like best or dream, is not shown.
        A change shows on the page within about 20 minutes.
      </p>
      <textarea value={text} maxLength={NOTE_MAX_CHARS} rows={5} placeholder="Tower B faces the hills and has a few 3 BHKs left on high floors."
        className="block w-full rounded-lg border border-gray-300 p-3 text-base" onChange={(e) => setText(e.target.value)} />
      <p className="text-right text-xs text-gray-500">{text.length} / {NOTE_MAX_CHARS}</p>
      {changed && <Btn disabled={busy} onClick={() => onSave(text.trim())}>Save note</Btn>}
      {!changed && check && (
        <div className="space-y-2" data-testid="page-note-check">
          {check.shown
            ? <div className="rounded-xl bg-amber-50 p-3 text-sm">
                <p className="font-semibold text-gray-800">{live ? 'Buyers read' : 'Buyers will read, once the listing is live'}</p>
                <p className="mt-1 whitespace-pre-line text-gray-900">{check.shown}</p>
              </div>
            : <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">Nothing of this note can be shown yet.</p>}
          {check.dropped.length > 0 && (
            <div className="text-sm" data-testid="page-note-dropped">
              <p className="font-semibold text-gray-800">Not shown</p>
              <ul className="mt-1 space-y-1">
                {check.dropped.map((d, i) => <li key={i} className="text-gray-700">“{d.text}”: <span className="text-amber-800">{d.why}</span></li>)}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
