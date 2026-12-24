'use client'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, Choice, ErrorBox } from '@/components/app/ui'
import { whenText } from '@/lib/app/followUp'
import { saidWord, STOPPING, VISIT_RESULTS } from '@/lib/app/visit'
import type { Lead, Stopping, VisitResult } from '@/lib/app/types'

export type AfterVisit = 'follow_up' | 'negotiating' | 'lost'

/** After a site visit, in taps: what happened, what stops them, and what comes next. Saving opens the next step's own question. */
export function VisitSheet({ lead, busy, error, onSave, onDismiss }: {
  lead: Lead; busy: boolean; error: string | null; onSave: (visit: { result: VisitResult; stopping?: Stopping }, then: AfterVisit) => void; onDismiss: () => void
}) {
  const [result, setResult] = useState<VisitResult | null>(null)
  const [stopping, setStopping] = useState<Stopping | null>(null)
  const [then, setThen] = useState<AfterVisit | null>('follow_up')
  const came = result !== 'missed'
  return (
    <BottomSheet title="How was the visit?" onDismiss={onDismiss}>
      <p className="text-sm text-gray-600">{[lead.name, lead.project?.name, whenText(lead.visit_at)].filter(Boolean).join(' · ')}</p>
      {lead.visit_said && <p className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900"><b>Buyer said on WhatsApp:</b> {saidWord(lead.visit_said)}</p>}
      <Ask title="What happened"><Choice label="What happened" options={VISIT_RESULTS} value={result} onChange={setResult} /></Ask>
      {came && <Ask title="What is stopping them? (optional)"><Choice label="What is stopping them" options={STOPPING} value={stopping} onChange={setStopping} /></Ask>}
      <Ask title="Next step">
        <Choice<AfterVisit> label="Next step" value={then} onChange={setThen}
          options={[{ key: 'follow_up', label: 'Follow up' }, ...(lead.stage === 'negotiating' ? [] : [{ key: 'negotiating' as const, label: 'Negotiating' }]), { key: 'lost', label: 'Lost' }]} />
      </Ask>
      {error && <ErrorBox message={error} />}
      <Btn disabled={busy || !result} onClick={() => result && onSave({ result, ...(came && stopping ? { stopping } : {}) }, then ?? 'follow_up')}>{busy ? 'Saving…' : 'Save'}</Btn>
    </BottomSheet>
  )
}

function Ask({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="space-y-2"><h3 className="text-sm font-semibold text-gray-900">{title}</h3>{children}</section>
}
