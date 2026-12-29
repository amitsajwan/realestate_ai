'use client'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, Choice, ErrorBox, Field, inputCls } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { displayPhone, formatInr, normalizeBuyerPhone, parseInr } from '@/lib/app/format'
import { matchesSearch } from '@/lib/app/leadsView'
import { unitLabel } from '@/lib/app/projectLink'
import { UNIT_KINDS } from '@/components/app/AddBuyerSheet'
import type { Lead, LeadDetail, LeadEdit, Timeline, UnitKind } from '@/lib/app/types'

const BHKS = [1, 2, 3, 4]
const WHEN: Array<{ key: Timeline; label: string }> = [
  { key: 'now', label: 'Right away' },
  { key: '1_3_months', label: '1-3 months' },
  { key: '3_6_months', label: '3-6 months' },
  { key: 'exploring', label: 'Just looking' },
]
const lakhs = (inr: number | null | undefined) => (inr ? formatInr(inr) : '')

/** What changed, as the API's body, or the first thing to fix. Only changed fields are sent, so an edit never overwrites what
 * the agent did not touch. */
export function editFrom(lead: Pick<LeadDetail, 'name' | 'phone' | 'other_phones' | 'requirement'>, f: { name: string; phone: string;
  other: string; bhk: number | null; budget: string; areas: string; when: Timeline | null; kind?: UnitKind | null }): { edit?: LeadEdit; error?: string } {
  const e: LeadEdit = {}
  const name = f.name.trim().replace(/\s+/g, ' ')
  if (name.length < 2) return { error: 'Write the buyer’s name.' }
  if (name !== lead.name) e.name = name
  const phone = normalizeBuyerPhone(f.phone)
  if (!phone) return { error: 'Write a 10-digit Indian mobile number, or + and the country code.' }
  if (phone !== lead.phone) e.phone = phone
  const others = f.other.split(/[,;]/).map((p) => p.trim()).filter(Boolean).map(normalizeBuyerPhone)
  if (others.some((p) => !p)) return { error: 'Write the other number as a 10-digit Indian mobile, or + and the country code.' }
  const otherPhones = others.filter((p): p is string => !!p)
  if (otherPhones.join() !== (lead.other_phones ?? []).join()) e.other_phones = otherPhones
  const r = lead.requirement
  if (f.kind !== undefined && f.kind !== (r?.unit_kind ?? null)) e.unit_kind = f.kind
  const size = unitLabel(f.kind) ? null : f.bhk   // a shop or office has no BHK
  if (size !== (r?.bhk ?? null)) e.bhk = size
  const budget = f.budget.trim() ? parseInr(f.budget) : null
  if (f.budget.trim() && !budget) return { error: 'Write the budget like 85 lakh or 1.2 cr.' }
  if (budget !== (r?.budget_max_inr ?? null)) e.budget_max_inr = budget
  const areas = f.areas.split(',').map((a) => a.trim()).filter(Boolean).slice(0, 5)
  if (areas.join('|') !== (r?.localities ?? []).join('|')) e.localities = areas
  if (f.when !== (r?.timeline ?? null)) e.timeline = f.when
  return { edit: e }
}

/** Edit buyer: correct the name or number, add a second number, set what they want; and fold a lead that is the same buyer into
 * this one (backend tracking/merging.py). */
export function EditBuyerSheet({ lead, onDismiss, onSaved }: { lead: LeadDetail; onDismiss: () => void; onSaved: (note: string) => void }) {
  const r = lead.requirement
  const [name, setName] = useState(lead.name)
  const [phone, setPhone] = useState(displayPhone(lead.phone))
  const [other, setOther] = useState((lead.other_phones ?? []).map(displayPhone).join(', '))
  const [bhk, setBhk] = useState<number | null>(r?.bhk ?? null)
  const [kind, setKind] = useState<UnitKind | null>(r?.unit_kind ?? null)
  const [budget, setBudget] = useState(lakhs(r?.budget_max_inr))
  const [areas, setAreas] = useState((r?.localities ?? []).join(', '))
  const [when, setWhen] = useState<Timeline | null>(r?.timeline ?? null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [same, setSame] = useState<{ id: string; name: string } | null>(null)
  const [finding, setFinding] = useState(false)

  const save = async () => {
    const { edit, error: bad } = editFrom(lead, { name, phone, other, bhk, budget, areas, when, kind })
    if (!edit) return setError(bad ?? null)
    if (!Object.keys(edit).length) return onDismiss()
    setBusy(true)
    setError(null)
    try {
      const out = await api.editLead(lead.id, edit)
      if (out.same_number) setSame(out.same_number)
      else onSaved('Buyer details saved.')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (same) {
    return <MergeConfirm lead={lead} other={same} onBack={() => setSame(null)} onDismiss={onDismiss} onMerged={onSaved}
      why={`${displayPhone(normalizeBuyerPhone(phone) ?? phone)} is already the number of ${same.name || 'another lead'}.`} />
  }
  if (finding) return <FindSame lead={lead} onBack={() => setFinding(false)} onDismiss={onDismiss} onMerged={onSaved} />

  return (
    <BottomSheet title="Edit buyer" onDismiss={onDismiss}>
      <Field label="Name" htmlFor="eb-name">
        <input id="eb-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="Mobile" htmlFor="eb-phone">
        <input id="eb-phone" className={inputCls} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="Other number (optional)" htmlFor="eb-other">
        <input id="eb-other" className={inputCls} type="tel" inputMode="tel" value={other} onChange={(e) => setOther(e.target.value)}
          placeholder="Their wife’s or office number" autoComplete="off" />
      </Field>
      <Field label="Looking for">
        <div className="space-y-2">
          <Choice label="Home, shop or office" options={UNIT_KINDS} value={kind} onChange={setKind} />
          {!unitLabel(kind) && <Choice label="BHK" options={BHKS.map((n) => ({ key: n, label: `${n} BHK` }))} value={bhk} onChange={setBhk} />}
        </div>
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Budget up to" htmlFor="eb-budget">
          <input id="eb-budget" className={inputCls} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="85 lakh" />
        </Field>
        <Field label="Areas" htmlFor="eb-areas">
          <input id="eb-areas" className={inputCls} value={areas} onChange={(e) => setAreas(e.target.value)} placeholder="Baner, Wakad" />
        </Field>
      </div>
      <Field label="When they want to buy">
        <Choice label="When they want to buy" options={WHEN} value={when} onChange={setWhen} />
      </Field>
      {error && <ErrorBox message={error} />}
      <Btn onClick={save} disabled={busy}>{busy ? 'Saving…' : 'Save'}</Btn>
      <button type="button" onClick={() => setFinding(true)} className="min-h-[44px] w-full text-sm font-semibold text-[#0f2340] underline">
        Same buyer as another lead? Merge them
      </button>
    </BottomSheet>
  )
}

/** Pick the other lead: this account's leads, searched by name or number. */
function FindSame({ lead, onBack, onDismiss, onMerged }: { lead: LeadDetail; onBack: () => void; onDismiss: () => void; onMerged: (note: string) => void }) {
  const [q, setQ] = useState('')
  const [leads, setLeads] = useState<Lead[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pick, setPick] = useState<Lead | null>(null)
  React.useEffect(() => {
    api.listLeads().then(setLeads).catch((e) => setError(errorMessage(e)))
  }, [])
  if (pick) return <MergeConfirm lead={lead} other={pick} onBack={() => setPick(null)} onDismiss={onDismiss} onMerged={onMerged} />
  const first = lead.name.split(' ')[0].toLowerCase()
  const others = (leads ?? []).filter((l) => l.id !== lead.id)
  const shown = q.trim() ? others.filter((l) => matchesSearch(l, q)) : others.filter((l) => l.name.toLowerCase().includes(first))
  return (
    <BottomSheet title="Same buyer as…" onDismiss={onDismiss}>
      <input aria-label="Search leads" className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name or number" autoFocus />
      {!q.trim() && shown.length > 0 && <p className="text-sm text-gray-600">Leads with a name like {lead.name.split(' ')[0]}:</p>}
      {error && <ErrorBox message={error} />}
      {leads && !shown.length && <p className="text-sm text-gray-600">{q.trim() ? 'No lead matches that.' : 'Search for the other lead by name or number.'}</p>}
      <ul aria-label="Other leads" className="divide-y divide-gray-100">
        {shown.slice(0, 20).map((l) => (
          <li key={l.id}>
            <button type="button" onClick={() => setPick(l)} className="flex min-h-[52px] w-full items-center justify-between gap-3 py-2 text-left">
              <span className="min-w-0">
                <span className="block truncate font-semibold text-gray-900">{l.name}</span>
                <span className="block text-sm text-gray-600">{l.phone ? displayPhone(l.phone) : 'Number hidden'}</span>
              </span>
              <span className="shrink-0 text-sm text-gray-600">{l.stage.replace('_', ' ')}</span>
            </button>
          </li>
        ))}
      </ul>
      <Btn variant="secondary" onClick={onBack}>Back</Btn>
    </BottomSheet>
  )
}

function MergeConfirm({ lead, other, why, onBack, onDismiss, onMerged }: { lead: LeadDetail; other: { id: string; name: string }; why?: string
  onBack: () => void; onDismiss: () => void; onMerged: (note: string) => void }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const merge = async () => {
    setBusy(true)
    setError(null)
    try {
      await api.mergeLeads(lead.id, other.id)
      onMerged(`Merged: ${other.name || 'the other lead'}’s notes, calls and chats are on this lead now.`)
    } catch (e) {
      setError(errorMessage(e))
      setBusy(false)
    }
  }
  return (
    <BottomSheet title="Merge into this lead?" onDismiss={onDismiss}>
      {why && <p className="text-base text-gray-900">{why}</p>}
      <p className="text-base text-gray-900">
        If {other.name || 'that lead'} and {lead.name} are the same buyer, keep this lead and move the other’s notes, calls, chats
        and number here. {other.name || 'The other lead'} then leaves your leads.
      </p>
      {error && <ErrorBox message={error} />}
      <div className="grid grid-cols-2 gap-2">
        <Btn variant="secondary" onClick={onBack} disabled={busy}>Back</Btn>
        <Btn onClick={merge} disabled={busy}>{busy ? 'Merging…' : 'Merge'}</Btn>
      </div>
    </BottomSheet>
  )
}
