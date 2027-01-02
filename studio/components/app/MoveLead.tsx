'use client'
import Link from 'next/link'
import React, { useEffect, useState } from 'react'
import { useChair } from '@/components/app/agents/useIsOwner'
import { ActionButton } from '@/components/app/LeadCard'
import { FollowUpSheet } from '@/components/app/lead/FollowUpSheet'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { BottomSheet, DealClosedSheet, MarkSoldPrompt, NoDealSheet } from '@/components/app/OutcomeSheets'
import { PassBox } from '@/components/app/PassBox'
import { StagePicker } from '@/components/app/StagePicker'
import { Btn, ErrorBox, Field, inputCls } from '@/components/app/ui'
import { VisitSheet } from '@/components/app/VisitSheet'
import { api, errorMessage } from '@/lib/app/client'
import { fromLocalInput, toLocalInput } from '@/lib/app/followUp'
import { formatInr, formatPrice, parseInr } from '@/lib/app/format'
import { cardActions, leadHref } from '@/lib/app/leadCard'
import { deskApi } from '@/lib/app/leadDesk'
import { dealListings } from '@/lib/app/outcomes'
import { columnOf, DEFAULT_COLUMNS, placeIn } from '@/lib/app/pipeline'
import { isClosed, type Stage } from '@/lib/app/stages'
import type { Lead, LeadDetail, LeadPatch, Listing, OutcomeInput, PipelineColumn } from '@/lib/app/types'

type Step =
  | { kind: 'pick' | 'value' | 'assign' | 'back' | 'other' | 'visit' | 'when' | 'next' }
  | { kind: 'note' | 'close'; to: PipelineColumn }
  | { kind: 'sold'; listingId: string; status: 'sold' | 'rented' }

/** What the flow opens on, besides the list of places to move to. */
export type MoveStart = 'assign' | 'visit' | 'when' | 'next'

const moveLink = 'min-h-[48px] w-full items-center justify-center rounded-xl border border-gray-300 bg-white px-4 text-center font-semibold text-gray-800 no-underline [display:flex]'

/**
 * Everything that moves a lead along, for the board, the list and the lead itself, so a move asks the same thing everywhere:
 *
 *   an open stage      a note (and the visit's date for Site visit, the expected value for Negotiating), then "When next?"
 *   Won                the price and property
 *   Lost, Not interested   why
 *   another column of the same stage   nothing: the lead's state does not change
 *   after a site visit   how it went in one tap, then the next step's own question ("Booked": the sale)
 *
 * Nothing changes before Save. `holder`: the agent who has it. The desk may still move it, with a note the agent sees, or take it
 * back (owner, 22 Dec 2026).
 */
export function MoveLead({ lead, to, start, holder, listings, columns = DEFAULT_COLUMNS, desk, canAssign = false, onChanged, onNext, onClose }: {
  lead: Lead
  /** A column already chosen: a drop on it, or a tap in the lead's Details. */
  to?: PipelineColumn
  start?: MoveStart
  holder?: string | null
  /** The account's own listings, for the Won sheet; a lead with an agent is about that agent's, which are not ours to pick or mark sold. */
  listings: Listing[]
  columns?: PipelineColumn[]
  desk: boolean
  canAssign?: boolean
  /** The lead as the server sent it back; null when only where it sits changed (assigned, taken back). */
  onChanged: (lead: LeadDetail | null) => void
  /** Open the next lead of the list being worked through: offered beside Save. */
  onNext?: () => void
  onClose: () => void
}) {
  const stepTo = (c: PipelineColumn): Step => (isClosed(c.stage) ? { kind: 'close', to: c } : { kind: 'note', to: c })
  const sameStage = !!to && to.stage === lead.stage
  const [step, setStep] = useState<Step>(() => (start ? { kind: start } : to && !sameStage ? stepTo(to) : { kind: 'pick' }))
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [cur, setCur] = useState<Lead>(lead)   // as the last save left it: "When next?" shows the follow-up the move already set
  const own = holder ? [] : listings
  const team = !!useChair()?.runs_team   // an agent moves a lead between their own sales people on the lead itself
  const go = (s: Step) => { setErr(null); setStep(s) }

  async function run(work: () => Promise<Step | null>, then?: () => void) {
    setBusy(true)
    setErr(null)
    try {
      const next = await work()
      if (then) then()
      else if (next) setStep(next)
      else onClose()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  /** Saves, then goes to `after`, or asks about the listing a won deal suggests marking sold. */
  const save = (patch: LeadPatch, after: Step | null = null, then?: () => void) => run(async () => {
    const updated = await api.updateLead(lead.id, patch)
    setCur((c) => ({ ...c, ...updated }))
    onChanged(updated)
    const s = updated.suggest_listing_status
    const listing = s && own.find((l) => l.id === s.listing_id)
    return s && listing && listing.status !== s.status ? { kind: 'sold', listingId: s.listing_id, status: s.status } : after
  }, then)
  const markSold = (id: string, status: 'sold' | 'rented') => run(async () => { await api.setListingStatus(id, status); onChanged(null); return null })
  const takeBack = () => run(async () => { await deskApi.takeOver(lead.id); onChanged(null); return null })
  const place = (c: PipelineColumn) => placeIn(c, cur, columns)
  const pick = (c: PipelineColumn) => (c.stage === cur.stage ? void save(place(c)) : go(stepTo(c)))
  const columnFor = (stage: Stage) => columns.find((c) => c.stage === stage) ?? columnOf({ stage }, DEFAULT_COLUMNS)

  // dropped on another column of the stage it is already in: nothing to ask
  useEffect(() => {
    if (to && sameStage) void save(place(to))
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, for the column it was dropped on
  }, [])
  if (sameStage && step.kind === 'pick' && !err) return null

  const name = lead.name || 'this buyer'
  return (
    <>
      {step.kind === 'pick' && (
        <BottomSheet title={lead.name || 'This buyer'} onDismiss={onClose}>
          {holder && <p className="text-sm text-gray-700">With <b>{holder}</b>, who sees your note on the lead.</p>}
          <p className="text-sm font-semibold text-gray-700">Move to</p>
          <StagePicker lead={cur} columns={columns} busy={busy} onPick={pick} />
          {err && <ErrorBox message={err} />}
          {!isClosed(cur.stage) && (
            <Btn variant="secondary" onClick={() => go({ kind: 'value' })}>
              {cur.deal_value_inr ? `Expected deal: ${formatPrice(cur.deal_value_inr)}. Change it` : 'Add the expected deal value'}
            </Btn>
          )}
          {holder ? (
            <>
              <Btn variant="secondary" onClick={() => go({ kind: 'other' })}>Move to another agent</Btn>
              <Btn variant="secondary" onClick={() => go({ kind: 'back' })}>Take back from {holder}</Btn>
            </>
          ) : (
            <>
              {!isClosed(cur.stage) && <Btn variant="secondary" onClick={() => go({ kind: 'next' })}>Set the follow-up</Btn>}
              {team && lead.assigned && <Link href={leadHref(lead.id, 'assign')} onClick={onClose} className={moveLink}>Move from {lead.assigned.name} to someone else</Link>}
              {/* the buttons the card had no room for */}
              <div className="gap-2 empty:hidden [display:flex]">
                {cardActions(cur, { canAssign, desk }).actions.slice(2).map((a) => (
                  <ActionButton key={a.do} a={a} lead={cur} onAct={desk ? (what) => go({ kind: what }) : undefined} />
                ))}
              </div>
            </>
          )}
        </BottomSheet>
      )}
      {step.kind === 'note' && (
        <NoteSheet lead={cur} to={step.to} busy={busy} error={err} onCancel={onClose} canNext={!!onNext}
          onSave={(note, more, next) => save({ ...place(step.to), note, ...more }, holder || more.visit_at ? null : { kind: 'next' }, next ? onNext : undefined)} />
      )}
      {step.kind === 'close' && (step.to.stage === 'won' ? (
        <DealClosedSheet listings={dealListings(own, lead.first_listing_id)} defaultListingId={holder ? null : lead.first_listing_id}
          busy={busy} error={err} onDismiss={onClose}
          onSave={(o: OutcomeInput | undefined) => save({ ...place(step.to), ...(o ? { outcome: o } : {}) })} />
      ) : (
        <NoDealSheet stage={step.to.stage === 'lost' ? 'lost' : 'not_interested'} busy={busy} error={err} onDismiss={onClose}
          onPick={(o) => save({ ...place(step.to), ...(o ? { outcome: o } : {}) })} />
      ))}
      {step.kind === 'visit' && (
        <VisitSheet lead={cur} busy={busy} error={err} onDismiss={onClose}
          onSave={(visit, then) => save({ visit }, then === 'follow_up' ? { kind: 'next' } : stepTo(columnFor(then)))} />
      )}
      {step.kind === 'when' && <VisitTimeSheet busy={busy} error={err} onDismiss={onClose} onSave={(visit_at) => save({ visit_at })} />}
      {step.kind === 'next' && (
        <FollowUpSheet after lead={cur} alertFor={lead.assigned?.name.split(' ')[0]} busy={busy} error={err} onDismiss={onClose} onSave={(iso) => save({ reminder_at: iso })} />
      )}
      {step.kind === 'assign' && (
        <BottomSheet title={`Assign ${name}`} onDismiss={onClose}>
          <PassBox leadId={lead.id} startOpen onPassed={() => onChanged(null)} />
          <Btn variant="secondary" onClick={onClose}>Done</Btn>
        </BottomSheet>
      )}
      {step.kind === 'other' && holder && (
        <BottomSheet title={`Move ${name} to another agent`} onDismiss={onClose}>
          <p className="text-sm text-gray-700">{holder} has this lead now and will no longer see it. Studio does not tell them, so let them know.</p>
          <PassBox leadId={lead.id} from={holder} startOpen onPassed={() => onChanged(null)} />
          <Btn variant="secondary" onClick={onClose}>Done</Btn>
        </BottomSheet>
      )}
      {step.kind === 'value' && (
        <ValueSheet lead={cur} busy={busy} error={err} onDismiss={onClose} onSave={(v) => save({ deal_value_inr: v })} />
      )}
      {step.kind === 'sold' && (
        <MarkSoldPrompt label={own.find((l) => l.id === step.listingId)?.title ?? ''} status={step.status} busy={busy} error={err}
          onYes={() => markSold(step.listingId, step.status)} onDismiss={onClose} />
      )}
      {step.kind === 'back' && (
        <BottomSheet title={`Take ${name} back from ${holder}?`} onDismiss={onClose}>
          <p className="text-sm text-gray-700">The lead and its chats come back to Avasetu, for you to work or give to someone else. {holder} no longer sees it. Studio does not tell them, so let them know.</p>
          {err && <ErrorBox message={err} />}
          <Btn disabled={busy} onClick={takeBack}>{busy ? 'Taking back…' : 'Take back'}</Btn>
          <Btn variant="secondary" disabled={busy} onClick={onClose}>Cancel</Btn>
        </BottomSheet>
      )}
    </>
  )
}

function VisitTimeSheet({ busy, error, onSave, onDismiss }: { busy: boolean; error: string | null; onSave: (iso: string) => void; onDismiss: () => void }) {
  const [at, setAt] = useState('')
  const picked = at ? fromLocalInput(at) : null
  return (
    <BottomSheet title="When is the site visit?" onDismiss={onDismiss}>
      <Field label="Date and time" htmlFor="visit-at" error={picked?.error}>
        <input id="visit-at" type="datetime-local" className={inputCls} min={toLocalInput(new Date())} value={at} onChange={(e) => setAt(e.target.value)} />
      </Field>
      {error && <ErrorBox message={error} />}
      <Btn disabled={busy || !picked?.iso} onClick={() => picked?.iso && onSave(picked.iso)}>{busy ? 'Saving…' : 'Save'}</Btn>
    </BottomSheet>
  )
}

/** Moving to an open stage: the note, and with it when the visit is (Site visit) or the expected value (Negotiating), both optional. */
function NoteSheet({ lead, to, busy, error, canNext, onSave, onCancel }: {
  lead: Lead; to: PipelineColumn; busy: boolean; error: string | null; canNext: boolean
  onSave: (note: string, more: Pick<LeadPatch, 'deal_value_inr' | 'visit_at'>, next: boolean) => void; onCancel: () => void
}) {
  const [value, setValue] = useState(lead.deal_value_inr ? formatInr(lead.deal_value_inr) : '')
  const [visit, setVisit] = useState('')
  const [bad, setBad] = useState<string | undefined>()
  const submit = (next: boolean) => (note: string) => {
    const more: Pick<LeadPatch, 'deal_value_inr' | 'visit_at'> = {}
    if (to.stage === 'negotiating' && value.trim()) {
      const v = parseInr(value)
      if (!v) return setBad('Write it like 92 lakh or 1.1 cr.')
      more.deal_value_inr = v
    }
    if (to.stage === 'site_visit' && visit) {
      const r = fromLocalInput(visit)
      if (!r.iso) return setBad(r.error)
      more.visit_at = r.iso
    }
    onSave(note, more, next)
  }
  return (
    <BottomSheet title={`Move ${lead.name || 'this buyer'} to ${to.name}`} onDismiss={onCancel}>
      {to.stage === 'negotiating' && (
        <Field label="Expected deal value (optional)" htmlFor="pl-value" error={bad}>
          <input id="pl-value" className={inputCls} value={value} onChange={(e) => { setValue(e.target.value); setBad(undefined) }} placeholder="92 lakh" />
        </Field>
      )}
      {to.stage === 'site_visit' && (
        <Field label="When is the visit? (optional)" htmlFor="pl-visit" error={bad}>
          <input id="pl-visit" type="datetime-local" className={inputCls} min={toLocalInput(new Date())} value={visit} onChange={(e) => { setVisit(e.target.value); setBad(undefined) }} />
        </Field>
      )}
      <NoteConfirm title={`${to.name}: why?`} placeholder='e.g. "Spoke to them, visit booked for Sunday"' busy={busy} error={error}
        onCancel={onCancel} onSave={submit(false)} onSaveNext={canNext ? submit(true) : undefined} />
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
