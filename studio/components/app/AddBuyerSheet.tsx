'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, ErrorBox, Field, inputCls } from '@/components/app/ui'
import { api } from '@/lib/app/client'
import { parseInr } from '@/lib/app/format'
import type { HandSource, NewLead, Timeline } from '@/lib/app/types'

/** Where they came from, in the order agents meet buyers outside the website (docs/plan/studio-crm.md step 1). */
export const HAND_SOURCES: Array<{ key: HandSource; label: string }> = [
  { key: 'walk_in', label: 'Walk-in' },
  { key: 'phone_call', label: 'Phone call' },
  { key: 'referral', label: 'Referral' },
  { key: 'old_client', label: 'Past client' },
  { key: 'site_board', label: 'Site board' },
  { key: 'other', label: 'Other' },
]
const BHKS = [1, 2, 3, 4]
const WHEN: Array<{ key: Timeline; label: string }> = [
  { key: 'now', label: 'Right away' },
  { key: '1_3_months', label: '1-3 months' },
  { key: '3_6_months', label: '3-6 months' },
  { key: 'exploring', label: 'Just looking' },
]

const MOBILE = /^(?:\+?91)?[6-9]\d{9}$/

/** The form's answers as the API's body, or the first thing to fix. */
export function newLeadFrom(f: { name: string; phone: string; source: HandSource; bhk: number | null; budget: string; area: string;
  when: Timeline | null; note: string; consent: boolean }): { lead?: NewLead; error?: string } {
  const name = f.name.trim()
  const phone = f.phone.replace(/[\s-]/g, '')
  if (name.length < 2) return { error: 'Write the buyer’s name.' }
  if (!MOBILE.test(phone)) return { error: 'Write a 10-digit Indian mobile number.' }
  const budget = f.budget.trim() ? parseInr(f.budget) : null
  if (f.budget.trim() && !budget) return { error: 'Write the budget like 85 lakh or 1.2 cr.' }
  if (!f.consent) return { error: 'Tick that the buyer agreed to be contacted.' }
  const lead: NewLead = { name, phone, source: f.source, consent: true }
  if (f.bhk) lead.bhk = f.bhk
  if (budget) lead.budget_max_inr = budget
  if (f.area.trim()) lead.locality = f.area.trim()
  if (f.when) lead.timeline = f.when
  if (f.note.trim()) lead.note = f.note.trim()
  return { lead }
}

export function Choice<K extends string | number>({ label, options, value, onChange }: {
  label: string; options: Array<{ key: K; label: string }>; value: K | null; onChange: (k: K | null) => void
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button key={String(o.key)} type="button" aria-pressed={value === o.key} onClick={() => onChange(value === o.key ? null : o.key)}
          className={`min-h-[44px] rounded-full border px-4 text-sm ${value === o.key ? 'border-[#0f2340] bg-[#0f2340] font-semibold text-white' : 'border-gray-300 bg-white text-gray-700'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

/** Add buyer: a walk-in, a call to the agent's own phone or a referral goes into Leads like a website enquiry. Only the name, the
 * number and the buyer's consent are needed; the rest can be filled on the lead later. */
export function AddBuyerSheet({ canImport = true, onDismiss, onSaved }: { /** Sales add one buyer at a time: the import screen is shut for them (salesShutPath). */ canImport?: boolean; onDismiss: () => void; onSaved: (id: string, created: boolean) => void }) {
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [source, setSource] = useState<HandSource>('walk_in')
  const [bhk, setBhk] = useState<number | null>(null)
  const [budget, setBudget] = useState('')
  const [area, setArea] = useState('')
  const [when, setWhen] = useState<Timeline | null>(null)
  const [note, setNote] = useState('')
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async () => {
    const { lead, error: bad } = newLeadFrom({ name, phone, source, bhk, budget, area, when, note, consent })
    if (!lead) return setError(bad ?? null)
    setBusy(true)
    setError(null)
    try {
      const out = await api.addLead(lead)
      onSaved(out.id, out.created)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <BottomSheet title="Add buyer" onDismiss={onDismiss}>
      {canImport && (
        <p className="text-sm text-gray-700">
          Have a list of buyers already? <Link href="/studio/import" className="font-semibold text-[#0f2340] underline">Import them all at once</Link>
        </p>
      )}
      <Field label="Name" htmlFor="ab-name">
        <input id="ab-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
      </Field>
      <Field label="Mobile" htmlFor="ab-phone">
        <input id="ab-phone" className={inputCls} type="tel" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)}
          placeholder="98765 43210" autoComplete="off" />
      </Field>
      <Field label="How you met them">
        <Choice label="How you met them" options={HAND_SOURCES} value={source} onChange={(k) => k && setSource(k)} />
      </Field>
      <Field label="Looking for (optional)">
        <Choice label="BHK" options={BHKS.map((n) => ({ key: n, label: `${n} BHK` }))} value={bhk} onChange={setBhk} />
      </Field>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Budget up to" htmlFor="ab-budget">
          <input id="ab-budget" className={inputCls} value={budget} onChange={(e) => setBudget(e.target.value)} placeholder="85 lakh" />
        </Field>
        <Field label="Area" htmlFor="ab-area">
          <input id="ab-area" className={inputCls} value={area} onChange={(e) => setArea(e.target.value)} placeholder="Baner" />
        </Field>
      </div>
      <Field label="When they want to buy">
        <Choice label="When they want to buy" options={WHEN} value={when} onChange={setWhen} />
      </Field>
      <Field label="Note" htmlFor="ab-note">
        <textarea id="ab-note" className={`${inputCls} min-h-[80px] py-3`} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)}
          placeholder="Met at the Baner site office, wants a Sunday visit" />
      </Field>
      <label className="flex min-h-[44px] items-start gap-3 text-sm text-gray-800">
        <input type="checkbox" className="mt-1 h-5 w-5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
        <span>The buyer agreed to be contacted about homes on this number.</span>
      </label>
      {error && <ErrorBox message={error} />}
      <Btn type="button" onClick={save} disabled={busy}>{busy ? 'Saving…' : 'Save buyer'}</Btn>
    </BottomSheet>
  )
}
