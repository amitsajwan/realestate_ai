'use client'
import Link from 'next/link'
import React, { useEffect, useState } from 'react'
import { LeadContactButtons, LeadLines, LeadProject } from '@/components/app/LeadLines'
import { NoteConfirm } from '@/components/app/NoteConfirm'
import { PassBox } from '@/components/app/PassBox'
import { useChair, useManagesLeads } from '@/components/app/agents/useIsOwner'
import { BottomSheet, DealClosedSheet, LostReasonSheet, MarkSoldPrompt, OutcomeBadge } from '@/components/app/OutcomeSheets'
import { Btn, ErrorBox, Field, inputCls, PageTitle, STAGES, Spinner, TempChip } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { formatInr, formatPrice, parseInr } from '@/lib/app/format'
import { isConversationOnly } from '@/lib/app/leads'
import { dealListings, reasonLabel } from '@/lib/app/outcomes'
import { MultiPick } from '@/components/app/MultiPick'
import { PipelineOverview } from '@/components/app/PipelineOverview'
import {
  BOARD_STAGES, NO_FILTER, NOT_GIVEN, aboutOf, areaOf, cardValue, columnsOf, filterCount, filterLeads, holdersOf, moveStep, totalLine,
  setupOf, waitingOnUs, zonesOf, type BoardFilter, type OverviewBy, type OverviewRow,
} from '@/lib/app/pipeline'
import { deskApi } from '@/lib/app/desk'
import { useAsync } from '@/lib/app/useAsync'
import type { Lead, LeadPatch, Listing, OutcomeInput, Stage } from '@/lib/app/types'

const label = (s: Stage) => STAGES.find((x) => x.key === s)?.label ?? s

/** List or Pipeline: the two ways to see the same leads, on both screens. */
export function LeadsViewSwitch({ on }: { on: 'list' | 'pipeline' }) {
  const cls = (me: boolean) =>
    `flex min-h-[40px] flex-1 items-center justify-center rounded-full text-sm font-semibold no-underline ${me ? 'bg-[#0f2340] text-white' : 'text-gray-700'}`
  return (
    <nav aria-label="Leads view" className="gap-1 rounded-full border border-gray-300 bg-white p-1 [display:flex] lg:max-w-xs">
      <Link href="/studio/leads" aria-current={on === 'list' ? 'page' : undefined} className={cls(on === 'list')}>List</Link>
      <Link href="/studio/pipeline" aria-current={on === 'pipeline' ? 'page' : undefined} className={cls(on === 'pipeline')}>Pipeline</Link>
    </nav>
  )
}

type Step =
  | { kind: 'pick'; lead: Lead }
  | { kind: 'note'; lead: Lead; to: Stage }
  | { kind: 'won' | 'lost'; lead: Lead }
  | { kind: 'value'; lead: Lead }
  | { kind: 'assign'; lead: Lead }
  | { kind: 'sold'; listingId: string; status: 'sold' | 'rented' }

/**
 * Studio > Leads > Pipeline (docs/plan/studio-crm.md step 4): every buyer in a column per stage, with the column's count and
 * expected worth. On a computer the columns sit side by side and a card is dragged to another; on a phone they scroll sideways and
 * each card has Move. A move asks what the lead page asks: a note, or the Won / Lost sheet. Nothing changes before Save.
 */
export function PipelineBoard({ now = new Date() }: { now?: Date }) {
  const chair = useChair()
  // admin and presales see every buyer of the house, the ones they gave out too, with who holds each (owner, 15 Dec 2026)
  const desk = useManagesLeads()
  const { data, error, loading, reload } = useAsync(async () => {
    const [leads, totals, listings, coverage] = await Promise.all([api.listLeads(undefined, { passed: desk }), api.getPipeline({ passed: desk }),
      api.listListings().catch(() => [] as Listing[]),
      // the desk groups by the zones and areas set up in Coverage; without it, by the zones of the Pune place list
      desk ? deskApi.coverage().catch(() => null) : null])
    return { leads: leads.filter((l) => !isConversationOnly(l)), totals, listings, setup: setupOf(coverage) }
  }, [desk])
  const [f, setF] = useState<BoardFilter>(NO_FILTER)
  const [by, setBy] = useState<OverviewBy>('agent')
  const [step, setStep] = useState<Step | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [dragging, setDragging] = useState<string | null>(null)

  // the cards say "Active now" and who waits, so they are read again every minute like the list
  useEffect(() => {
    const id = setInterval(() => { if (document.visibilityState === 'visible') reload() }, 60_000)
    return () => clearInterval(id)
  }, [reload])

  if (loading && !data) return <Spinner />
  if (error || !data) return <ErrorBox message={error ?? 'Could not load the pipeline.'} onRetry={reload} />

  const holders = holdersOf(data.leads)
  const zones = zonesOf(data.leads, data.setup)
  // a person or area that no longer holds anyone (the last buyer moved on) drops out of the filter
  const who = f.who.filter((w) => w === NOT_GIVEN || holders.some((h) => h.id === w))
  const areas = f.areas.filter((k) => data.leads.some((l) => areaOf(l, data.setup).key === k))
  const shown = desk ? filterLeads(data.leads, { ...f, who, areas }, data.setup) : data.leads
  const filtered = desk && filterCount({ ...f, who, areas }) > 0
  const cols = columnsOf(shown, now)
  const set = (patch: Partial<BoardFilter>) => setF((x) => ({ ...x, ...patch }))
  // the grid's row: a tap on a name filters the board to it; on a number, also brings that column (or waiting) into view
  const onPick = (row: OverviewRow, stage?: Stage | 'waiting') => {
    set({ who: row.who, areas: row.areas, waiting: stage === 'waiting' })
    if (stage && stage !== 'waiting') {
      requestAnimationFrame(() => document.querySelector(`[data-stage="${stage}"]`)?.scrollIntoView?.({ behavior: 'smooth', block: 'start', inline: 'start' }))
    } else {
      requestAnimationFrame(() => document.getElementById('pipeline-board')?.scrollIntoView?.({ behavior: 'smooth', block: 'start' }))
    }
  }
  const rows = Object.fromEntries(data.totals.stages.map((r) => [r.stage, r]))
  const titles = Object.fromEntries(data.listings.map((l) => [l.id, l.title])) as Record<string, string>

  const close = () => { setStep(null); setErr(null) }
  const startMove = (lead: Lead, to?: Stage) => {
    setErr(null)
    if (!to) return setStep({ kind: 'pick', lead })
    const s = moveStep(lead.stage, to)
    if (s === 'none') return setStep(null)
    setStep(s === 'note' ? { kind: 'note', lead, to } : { kind: s, lead })
  }
  async function save(lead: Lead, patch: LeadPatch) {
    setBusy(true)
    setErr(null)
    try {
      const out = await api.updateLead(lead.id, patch)
      const s = out.suggest_listing_status
      const listing = s && data!.listings.find((l) => l.id === s.listing_id)
      setStep(s && listing && listing.status !== s.status ? { kind: 'sold', listingId: s.listing_id, status: s.status } : null)
      reload()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  async function markSold(listingId: string, status: 'sold' | 'rented') {
    setBusy(true)
    try {
      await api.setListingStatus(listingId, status)
      close()
      reload()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const lost = rows.lost
  return (
    <div className="space-y-3">
      <PageTitle>Pipeline</PageTitle>
      <LeadsViewSwitch on="pipeline" />
      {desk && <PipelineOverview leads={data.leads} setup={data.setup} now={now} by={by} onBy={setBy} selected={{ who, areas }} onPick={onPick} />}
      {desk && (
        <div id="pipeline-board" role="group" aria-label="Filters" className="scroll-mt-4 space-y-2 rounded-2xl bg-white p-3 shadow-sm">
          <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
            <MultiPick label="Agent" all={`Everyone (${data.leads.length})`} value={who} onChange={(v) => set({ who: v })}
              groups={[{ options: [{ key: NOT_GIVEN, name: 'Not given yet', count: data.leads.filter((l) => !l.holder).length },
                ...holders.map((h) => ({ key: h.id, name: h.name, count: h.count }))] }]} />
            <MultiPick label="Area" all="All areas" value={areas} onChange={(v) => set({ areas: v })}
              groups={zones.map((z) => ({ name: z.zone, count: z.count, options: z.areas }))} />
            <label className="text-xs font-semibold text-gray-600">Search
              <input type="search" aria-label="Search" value={f.q} onChange={(e) => set({ q: e.target.value })} placeholder="Name, project, area"
                className={`${inputCls} mt-1 !min-h-[44px] !text-sm`} />
            </label>
            <div className="flex items-end gap-1">
              <button type="button" aria-pressed={f.waiting} onClick={() => set({ waiting: !f.waiting })}
                className={`min-h-[44px] flex-1 rounded-xl border px-3 text-sm font-semibold ${f.waiting ? 'border-red-700 bg-red-700 text-white' : 'border-gray-300 bg-white text-red-700'}`}>
                Waiting on us {data.leads.filter(waitingOnUs).length}
              </button>
              {filtered && (
                <button type="button" onClick={() => setF(NO_FILTER)} className="min-h-[44px] rounded-xl px-3 text-sm font-semibold text-[#0f2340] underline">Clear</button>
              )}
            </div>
          </div>
          {filtered && <p className="text-sm text-gray-700" data-testid="filter-line">Showing <b>{shown.length}</b> of {data.leads.length} buyers</p>}
        </div>
      )}
      <p data-testid="pipeline-summary" className="text-sm text-gray-700">
        <b>{data.totals.open.count}</b> open {data.totals.open.count === 1 ? 'buyer' : 'buyers'}
        {data.totals.open.valued > 0 && <> · <b>{formatPrice(data.totals.open.value_inr)}</b> expected from {data.totals.open.valued}</>}
        {lost?.count ? <> · {lost.count} lost in {data.totals.closed_days} days{data.totals.top_lost_reason ? `, mostly ${reasonLabel(data.totals.top_lost_reason).toLowerCase()}` : ''}</> : null}
      </p>
      <div role="list" aria-label="Pipeline" className="-mx-4 snap-x snap-mandatory gap-3 overflow-x-auto px-4 pb-4 [display:flex] lg:mx-0 lg:px-0">
        {BOARD_STAGES.map((s) => {
          const cards = cols[s]
          // a filter shows its own cards; the server's totals are for everyone
          const total = filtered ? cards.length : rows[s]?.count ?? cards.length
          return (
            <section key={s} role="listitem" aria-label={label(s)} data-stage={s}
              onDragOver={(e) => { if (dragging) e.preventDefault() }}
              onDrop={(e) => {
                e.preventDefault()
                const lead = data.leads.find((l) => l.id === (e.dataTransfer?.getData('text/plain') || dragging))
                setDragging(null)
                if (lead) startMove(lead, s)
              }}
              className={`w-[82vw] max-w-[320px] flex-none snap-start space-y-2 rounded-2xl p-2 lg:w-auto lg:min-w-[230px] lg:max-w-none lg:flex-1 ${dragging ? 'bg-blue-50' : 'bg-gray-100'}`}>
              <header className="px-1">
                <h2 className="flex items-baseline justify-between font-semibold text-gray-900">
                  <span>{label(s)}</span><span className="text-sm text-gray-600">{total}</span>
                </h2>
                <p className="min-h-[1rem] text-xs text-gray-600">{filtered ? '' : totalLine(rows[s])}</p>
              </header>
              {cards.map((l) => (
                <Card key={l.id} lead={l} title={l.first_listing_id ? titles[l.first_listing_id] : undefined} desk={desk} now={now} team={!!chair?.runs_team} mine={!!chair?.sales_chair}
                  onMove={() => startMove(l)} onValue={() => { setErr(null); setStep({ kind: 'value', lead: l }) }}
                  onAssign={() => { setErr(null); setStep({ kind: 'assign', lead: l }) }}
                  onDragStart={(e) => { e.dataTransfer?.setData('text/plain', l.id); setDragging(l.id) }}
                  onDragEnd={() => setDragging(null)} />
              ))}
              {total > cards.length && (
                <Link href={`/studio/leads?tab=${s}`} className="block px-1 text-xs text-blue-700">
                  {total - cards.length} more in Leads
                </Link>
              )}
              {total === 0 && <p className="px-1 text-xs text-gray-500">Nobody here.</p>}
            </section>
          )
        })}
      </div>
      <p className="text-xs text-gray-500">Won and Lost show the last {data.totals.closed_days} days. A value is what you expect the deal to be worth; nothing is guessed.</p>

      {step?.kind === 'pick' && (
        <BottomSheet title={`Move ${step.lead.name || 'this buyer'}`} onDismiss={close}>
          <div className="flex flex-wrap gap-2">
            {BOARD_STAGES.filter((s) => s !== step.lead.stage).map((s) => (
              <button key={s} type="button" onClick={() => startMove(step.lead, s)}
                className="min-h-[48px] rounded-full border border-gray-300 bg-white px-5 text-base font-semibold text-gray-800">
                {label(s)}
              </button>
            ))}
          </div>
        </BottomSheet>
      )}
      {step?.kind === 'note' && (
        <NoteSheet lead={step.lead} to={step.to} busy={busy} error={err} onCancel={close}
          onSave={(note, value) => save(step.lead, { stage: step.to, note, ...(value !== undefined ? { deal_value_inr: value } : {}) })} />
      )}
      {step?.kind === 'won' && (
        <DealClosedSheet listings={dealListings(data.listings, step.lead.first_listing_id)} defaultListingId={step.lead.first_listing_id}
          busy={busy} error={err} onDismiss={close}
          onSave={(o: OutcomeInput | undefined) => save(step.lead, { stage: 'won', ...(o ? { outcome: o } : {}) })} />
      )}
      {step?.kind === 'lost' && (
        <LostReasonSheet busy={busy} error={err} onDismiss={close}
          onPick={(o) => save(step.lead, { stage: 'lost', ...(o ? { outcome: o } : {}) })} />
      )}
      {step?.kind === 'assign' && (
        <BottomSheet title={`Assign ${step.lead.name || 'this buyer'}`} onDismiss={close}>
          <PassBox leadId={step.lead.id} startOpen onPassed={() => reload()} />
          <Btn variant="secondary" onClick={close}>Done</Btn>
        </BottomSheet>
      )}
      {step?.kind === 'value' && (
        <ValueSheet lead={step.lead} busy={busy} error={err} onDismiss={close} onSave={(v) => save(step.lead, { deal_value_inr: v })} />
      )}
      {step?.kind === 'sold' && (
        <MarkSoldPrompt label={titles[step.listingId]} status={step.status} busy={busy} error={err}
          onYes={() => markSold(step.listingId, step.status)} onDismiss={close} />
      )}
    </div>
  )
}

function Card({ lead, title, desk, now, team, mine, onMove, onValue, onAssign, onDragStart, onDragEnd }: {
  lead: Lead; title?: string; desk: boolean; now: Date; team: boolean; mine: boolean; onMove: () => void; onValue: () => void; onAssign: () => void
  onDragStart: (e: React.DragEvent) => void; onDragEnd: () => void
}) {
  const value = cardValue(lead)
  const open = lead.stage !== 'won' && lead.stage !== 'lost'
  // a buyer given to an agent or sales is theirs to move; the desk sees it and who has it
  const theirs = !!lead.holder
  // with no project or listing, the buyer's own words are already in the lines below
  const about = lead.project?.name || title || !lead.message ? aboutOf(lead, title) : ''
  return (
    <article draggable={!theirs} onDragStart={theirs ? undefined : onDragStart} onDragEnd={onDragEnd} aria-label={lead.name || 'Buyer'}
      className={`space-y-1 rounded-xl bg-white p-3 shadow-sm ${theirs ? '' : 'lg:cursor-grab'}`}>
      <div className="flex items-start justify-between gap-2">
        <Link href={`/studio/leads/${lead.id}`} className="font-semibold text-gray-900">{lead.name || 'Buyer'}</Link>
        <span className="flex-none whitespace-nowrap">{open ? <TempChip temperature={lead.temperature} score={lead.score} /> : <OutcomeBadge outcome={lead.outcome} />}</span>
      </div>
      {lead.project ? <div data-testid="card-about"><LeadProject lead={lead} /></div>
        : about && <p className="text-sm font-semibold text-gray-900" data-testid="card-about">{about}</p>}
      <LeadLines lead={lead} team={team} stage={false} who={!desk && !mine} card now={now} />
      {lead.stage === 'lost' && lead.outcome?.lost_reason && <p className="text-xs text-gray-600">{reasonLabel(lead.outcome.lost_reason)}</p>}
      {desk && (theirs
        ? <p className="text-xs font-semibold text-sky-800" data-testid="card-holder">With {lead.holder!.name}{lead.assigned?.name ? ` · ${lead.assigned.name}` : ''}</p>
        : open && (
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-semibold text-amber-800" data-testid="card-holder">Not given yet</span>
            <button type="button" onClick={onAssign} className="min-h-[36px] text-sm font-semibold text-blue-700">Assign</button>
          </div>
        ))}
      {!theirs && (
        <div className="flex items-center justify-between gap-2 pt-1">
          {open ? (
            <button type="button" onClick={onValue} className="min-h-[36px] text-sm font-semibold text-blue-700">
              {value ? formatPrice(value) : '+ Value'}
            </button>
          ) : <span className="text-sm font-semibold text-gray-800">{value ? formatPrice(value) : ''}</span>}
          <button type="button" onClick={onMove} className="min-h-[36px] rounded-full border border-gray-300 px-3 text-sm font-semibold text-gray-800">
            Move
          </button>
        </div>
      )}
      {theirs && value ? <p className="text-sm font-semibold text-gray-800">{formatPrice(value)}</p> : null}
      <LeadContactButtons lead={lead} />
    </article>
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
