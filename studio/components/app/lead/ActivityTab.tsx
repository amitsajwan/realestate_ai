'use client'
import React, { useState } from 'react'
import { StepsTrack } from '@/components/app/lead/StepsTrack'
import { VisitTrails } from '@/components/app/lead/VisitTrails'
import { Btn, inputCls } from '@/components/app/ui'
import { timeAgo } from '@/lib/app/format'
import { eventLabel } from '@/lib/app/leads'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** What happened with this lead: write a note, then the notes, their visits to the site and the timeline, newest first. */
export function ActivityTab({ lead, titles, busy, canNote = true, onAddNote }: {
  lead: LeadDetail
  /** False on a lead passed to an agent for someone who cannot move it: the server would refuse the note. */
  canNote?: boolean
  titles: Record<string, string>
  busy: boolean
  /** Resolves true once saved, so what was typed is kept when it was not. */
  onAddNote: (note: string) => Promise<boolean>
}) {
  const [note, setNote] = useState('')
  const add = async () => { if (await onAddNote(note.trim())) setNote('') }
  return (
    <div className="space-y-4">
      <StepsTrack lead={lead} />
      {canNote && (
        <section className="space-y-2">
          <h2 className="font-semibold">{t('addNote')}</h2>
          <textarea aria-label={t('addNote')} className={`${inputCls} min-h-[80px] py-3`} placeholder={t('notePlaceholder')} value={note} onChange={(e) => setNote(e.target.value)} />
          <Btn variant="secondary" disabled={busy || !note.trim()} onClick={add}>{t('save')}</Btn>
        </section>
      )}

      {lead.notes.length > 0 && (
        <section>
          <h2 className="mb-2 font-semibold">{t('notes')}</h2>
          <ul className="space-y-2">
            {[...lead.notes].reverse().map((n, i) => (
              <li key={i} className="rounded-xl bg-white p-3 text-sm">
                <p>{n.text}</p>
                <p className="text-xs text-gray-500">{[timeAgo(n.ts), n.by_name ? `by ${n.by_name}` : ''].filter(Boolean).join(' · ')}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      {lead.visits && lead.visits.length > 0 && <VisitTrails visits={lead.visits} />}

      <section>
        <h2 className="mb-2 font-semibold">{t('timeline')}</h2>
        {lead.timeline.length === 0 && <p className="text-sm text-gray-600">Nothing recorded on the site yet.</p>}
        <ol className="space-y-2 border-l-2 border-blue-200 pl-4">
          {[...lead.timeline].reverse().map((ev, i) => (
            <li key={i} className="text-sm text-gray-800">{eventLabel(ev, ev.listing_id ? titles[ev.listing_id] : null)}</li>
          ))}
        </ol>
      </section>
    </div>
  )
}
