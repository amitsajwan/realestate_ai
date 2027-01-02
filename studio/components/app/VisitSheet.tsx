'use client'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, Choice, ErrorBox } from '@/components/app/ui'
import { whenText } from '@/lib/app/followUp'
import { saidWord, STOPPING, VISIT_RESULTS } from '@/lib/app/visit'
import type { Lead, Stopping, VisitResult } from '@/lib/app/types'

export type AfterVisit = 'follow_up' | 'negotiating' | 'lost' | 'won'

/** After a site visit, one tap saves what happened (the ranked plan of 2 Jan 2027, idea 9: a booking took several screens to
 *  record, so few were). What stops them and another next step are optional and picked first. "Booked" goes on to the Won sheet,
 *  so the sale is counted against where the lead came from; any other result goes on to the next step's own question. */
export function VisitSheet({ lead, busy, error, onSave, onDismiss }: {
  lead: Lead; busy: boolean; error: string | null; onSave: (visit: { result: VisitResult; stopping?: Stopping }, then: AfterVisit) => void; onDismiss: () => void
}) {
  const [stopping, setStopping] = useState<Stopping | null>(null)
  const [then, setThen] = useState<AfterVisit | null>('follow_up')
  const save = (result: VisitResult, next: AfterVisit = then ?? 'follow_up') =>
    onSave({ result, ...(result !== 'missed' && stopping ? { stopping } : {}) }, next)
  return (
    <BottomSheet title="How was the visit?" onDismiss={onDismiss}>
      <p className="text-sm text-gray-600">{[lead.name, lead.project?.name, whenText(lead.visit_at)].filter(Boolean).join(' · ')}</p>
      {lead.visit_said && <p className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900"><b>Buyer said on WhatsApp:</b> {saidWord(lead.visit_said)}</p>}
      <details className="rounded-xl border border-gray-200 px-3">
        <summary className="flex min-h-[44px] cursor-pointer items-center text-sm font-semibold text-gray-800">Add what is stopping them, or another next step (optional)</summary>
        <div className="space-y-3 pb-3">
          <Ask title="What is stopping them?"><Choice label="What is stopping them" options={STOPPING} value={stopping} onChange={setStopping} /></Ask>
          <Ask title="Next step">
            <Choice<AfterVisit> label="Next step" value={then} onChange={setThen}
              options={[{ key: 'follow_up', label: 'Follow up' }, ...(lead.stage === 'negotiating' ? [] : [{ key: 'negotiating' as const, label: 'Negotiating' }]), { key: 'lost', label: 'Lost' }]} />
          </Ask>
        </div>
      </details>
      {error && <ErrorBox message={error} />}
      <Ask title="What happened? One tap saves it.">
        <div className="grid gap-2" role="group" aria-label="What happened">
          <Btn disabled={busy} onClick={() => save('liked', 'won')}>Booked</Btn>
          {VISIT_RESULTS.map((r) => <Btn key={r.key} variant="secondary" disabled={busy} onClick={() => save(r.key)}>{r.label}</Btn>)}
        </div>
      </Ask>
    </BottomSheet>
  )
}

function Ask({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-2"><h3 className="text-sm font-semibold text-gray-900">{title}</h3>{children}</section>
}
