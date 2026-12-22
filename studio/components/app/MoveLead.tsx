'use client'
import React, { useState } from 'react'
import { ActionButton } from '@/components/app/LeadCard'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { BottomSheet, DealClosedSheet, LostReasonSheet, MarkSoldPrompt } from '@/components/app/OutcomeSheets'
import { PassBox } from '@/components/app/PassBox'
import { Btn, ErrorBox, Field, inputCls, STAGES } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { formatInr, formatPrice, parseInr } from '@/lib/app/format'
import { cardActions } from '@/lib/app/leadCard'
import { deskApi } from '@/lib/app/leadDesk'
import { dealListings } from '@/lib/app/outcomes'
import { BOARD_STAGES, moveStep } from '@/lib/app/pipeline'
import type { Lead, LeadPatch, Listing, OutcomeInput, Stage } from '@/lib/app/types'

const label = (s: Stage) => STAGES.find((x) => x.key === s)?.label ?? s

type Step =
  | { kind: 'pick' | 'won' | 'lost' | 'value' | 'assign' | 'back' }
  | { kind: 'note'; to: Stage }
  | { kind: 'sold'; listingId: string; status: 'sold' | 'rented' }

/**
 * Everything a lead's stage can change to, and what that asks: a note, or the Won / Lost sheet. Nothing changes before Save. The
 * Pipeline opens it from a card's More or a drop on a column (`to`), and the page of a lead that is with an agent opens it too.
 * `holder`: the agent who has it. The desk may still move it, with a note the agent sees, or take it back (owner, 22 Dec 2026).
 */
export function MoveLead({ lead, to, assign = false, holder, listings, desk, canAssign = false, back, onChanged, onClose }: {
  lead: Lead
  to?: Stage
  assign?: boolean
  holder?: string | null
  /** The account's own listings, for the Won sheet; a lead with an agent is about that agent's, which are not ours to pick or mark sold. */
  listings: Listing[]
  desk: boolean
  canAssign?: boolean
  back?: 'pipeline'
  onChanged: () => void
  onClose: () => void
}) {
  const stepTo = (s: Stage): Step => {
    const m = moveStep(lead.stage, s)
    return m === 'won' || m === 'lost' ? { kind: m } : m === 'note' ? { kind: 'note', to: s } : { kind: 'pick' }
  }
  const [step, setStep] = useState<Step>(() => (assign ? { kind: 'assign' } : to ? stepTo(to) : { kind: 'pick' }))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const own = holder ? [] : listings
  const pick = (s: Stage) => { setErr(null); setStep(stepTo(s)) }

  async function run(work: () => Promise<Step | null>) {
    setBusy(true)
    setErr(null)
    try {
      const next = await work()
      onChanged()
      if (next) setStep(next)
      else onClose()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  const save = (patch: LeadPatch) => run(async () => {
    const s = (await api.updateLead(lead.id, patch)).suggest_listing_status
    const listing = s && own.find((l) => l.id === s.listing_id)
    return s && listing && listing.status !== s.status ? { kind: 'sold', listingId: s.listing_id, status: s.status } : null
  })
  const markSold = (id: string, status: 'sold' | 'rented') => run(async () => { await api.setListingStatus(id, status); return null })
  const takeBack = () => run(async () => { await deskApi.takeOver(lead.id); return null })

  return (
    <>
      {step.kind === 'pick' && (
        <BottomSheet title={lead.name || 'This buyer'} onDismiss={onClose}>
          {holder && <p className="text-sm text-gray-700">With <b>{holder}</b>, who sees your note on the lead.</p>}
          <p className="text-sm font-semibold text-gray-700">Move to</p>
          <div className="flex flex-wrap gap-2">
            {BOARD_STAGES.filter((s) => s !== lead.stage).map((s) => (
              <button key={s} type="button" onClick={() => pick(s)}
                className="min-h-[48px] rounded-full border border-gray-300 bg-white px-5 text-base font-semibold text-gray-800">
                {label(s)}
              </button>
            ))}
          </div>
          {lead.stage !== 'won' && lead.stage !== 'lost' && (
            <Btn variant="secondary" onClick={() => { setErr(null); setStep({ kind: 'value' }) }}>
              {lead.deal_value_inr ? `Expected deal: ${formatPrice(lead.deal_value_inr)}. Change it` : 'Add the expected deal value'}
            </Btn>
          )}
          {holder ? (
            <Btn variant="secondary" onClick={() => { setErr(null); setStep({ kind: 'back' }) }}>Take back from {holder}</Btn>
          ) : (
            // the buttons the card had no room for
            <div className="gap-2 empty:hidden [display:flex]">
              {cardActions(lead, { canAssign, desk }).actions.slice(2).map((a) => (
                <ActionButton key={a.do} a={a} lead={lead} back={back} onAssign={desk ? () => setStep({ kind: 'assign' }) : undefined} />
              ))}
            </div>
          )}
        </BottomSheet>
      )}
      {step.kind === 'note' && (
        <NoteSheet lead={lead} to={step.to} busy={busy} error={err} onCancel={onClose}
          onSave={(note, value) => save({ stage: step.to, note, ...(value !== undefined ? { deal_value_inr: value } : {}) })} />
      )}
      {step.kind === 'won' && (
        <DealClosedSheet listings={dealListings(own, lead.first_listing_id)} defaultListingId={holder ? null : lead.first_listing_id}
          busy={busy} error={err} onDismiss={onClose}
          onSave={(o: OutcomeInput | undefined) => save({ stage: 'won', ...(o ? { outcome: o } : {}) })} />
      )}
      {step.kind === 'lost' && (
        <LostReasonSheet busy={busy} error={err} onDismiss={onClose}
          onPick={(o) => save({ stage: 'lost', ...(o ? { outcome: o } : {}) })} />
      )}
      {step.kind === 'assign' && (
        <BottomSheet title={`Assign ${lead.name || 'this buyer'}`} onDismiss={onClose}>
          <PassBox leadId={lead.id} startOpen onPassed={() => onChanged()} />
          <Btn variant="secondary" onClick={onClose}>Done</Btn>
        </BottomSheet>
      )}
      {step.kind === 'value' && (
        <ValueSheet lead={lead} busy={busy} error={err} onDismiss={onClose} onSave={(v) => save({ deal_value_inr: v })} />
      )}
      {step.kind === 'sold' && (
        <MarkSoldPrompt label={own.find((l) => l.id === step.listingId)?.title ?? ''} status={step.status} busy={busy} error={err}
          onYes={() => markSold(step.listingId, step.status)} onDismiss={onClose} />
      )}
      {step.kind === 'back' && (
        <BottomSheet title={`Take ${lead.name || 'this buyer'} back from ${holder}?`} onDismiss={onClose}>
          <p className="text-sm text-gray-700">The lead and its chats come back to Avasetu, for you to work or give to someone else. {holder} no longer sees it. Studio does not tell them, so let them know.</p>
          {err && <ErrorBox message={err} />}
          <Btn disabled={busy} onClick={takeBack}>{busy ? 'Taking back…' : 'Take back'}</Btn>
          <Btn variant="secondary" disabled={busy} onClick={onClose}>Cancel</Btn>
        </BottomSheet>
      )}
    </>
  )
}

/** Moving to an open stage: the note the lead page asks for, and on Negotiating the expected value too. */
function NoteSheet({ lead, to, busy, error, onSave, onCancel }: {
  lead: Lead; to: Stage; busy: boolean; error: string | null; onSave: (note: string, value?: number) => void; onCancel: () => void
}) {
  const [value, setValue] = useState(lead.deal_value_inr ? formatInr(lead.deal_value_inr) : '')
  const [bad, setBad] = useState(false)
  const asksValue = to === 'negotiating'
  return (
    <BottomSheet title={`Move ${lead.name || 'this buyer'} to ${label(to)}`} onDismiss={onCancel}>
      {asksValue && (
        <Field label="Expected deal value (optional)" htmlFor="pl-value" error={bad ? 'Write it like 92 lakh or 1.1 cr.' : undefined}>
          <input id="pl-value" className={inputCls} value={value} onChange={(e) => { setValue(e.target.value); setBad(false) }} placeholder="92 lakh" />
        </Field>
      )}
      <NoteConfirm title={`${label(to)}: why?`} placeholder='e.g. "Visit done, asking for 2% off"' busy={busy} error={error}
        onCancel={onCancel}
        onSave={(note) => {
          if (!asksValue || !value.trim()) return onSave(note)
          const v = parseInr(value)
          if (!v) return setBad(true)
          onSave(note, v)
        }} />
    </BottomSheet>
  )
}

function ValueSheet({ lead, busy, error, onSave, onDismiss }: {
  lead: Lead; busy: boolean; error: string | null; onSave: (v: number) => void; onDismiss: () => void
}) {
  const [value, setValue] = useState(lead.deal_value_inr ? formatInr(lead.deal_value_inr) : '')
  const [bad, setBad] = useState(false)
  const submit = () => {
    const v = parseInr(value)
    if (!v) return setBad(true)
    onSave(v)
  }
  return (
    <BottomSheet title="Expected deal value" onDismiss={onDismiss}>
      <p className="text-sm text-gray-600">What you expect the deal with {lead.name || 'this buyer'} to be worth. It adds up on the board.</p>
      <Field label="Value" htmlFor="pl-worth" error={bad ? 'Write it like 92 lakh or 1.1 cr.' : undefined}>
        <input id="pl-worth" className={inputCls} value={value} autoFocus onChange={(e) => { setValue(e.target.value); setBad(false) }} placeholder="92 lakh" />
      </Field>
      {error && <ErrorBox message={error} />}
      <Btn disabled={busy} onClick={submit}>{busy ? 'Saving…' : 'Save value'}</Btn>
      {lead.deal_value_inr ? <Btn variant="ghost" disabled={busy} onClick={() => onSave(0)}>Take the value off</Btn> : null}
    </BottomSheet>
  )
}
