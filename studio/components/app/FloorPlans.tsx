'use client'
import React, { useEffect, useState } from 'react'
import type { Configuration, FloorPlan } from '@/lib/app/types'
import { Btn } from './ui'

export const MAX_FLOOR_PLANS = 12 // the backend's limit too (listings.schemas.MAX_FLOOR_PLANS)

/** "2 BHK", "3 BHK"... from the listing's price table, then a master plan: what a plan usually draws. */
export function planLabels(configurations?: Configuration[] | null): string[] {
  const bhk = (configurations ?? []).map((c) => `${c.bhk} BHK`)
  return [...new Set([...bhk, 'Master plan'])]
}

/** The listing's floor plans, apart from its photos (a plan uploaded as a photo showed in the page's gallery, 2026-12-21).
 *  Each one says which home it draws; the owner approves it before it shows in the project page's Floor plans section.
 *  `onAdd` uploads the picked files and saves them; `onSave` saves the plans as edited (labels, a removal). */
export function FloorPlans({ plans, configurations, busy, onAdd, onSave }: {
  plans: FloorPlan[]
  configurations?: Configuration[] | null
  busy: boolean
  onAdd: (files: File[]) => void
  onSave: (plans: FloorPlan[]) => void
}) {
  const [draft, setDraft] = useState<FloorPlan[]>(plans)
  useEffect(() => setDraft(plans), [plans])
  const labels = planLabels(configurations)
  const changed = JSON.stringify(draft) !== JSON.stringify(plans)
  const room = MAX_FLOOR_PLANS - plans.length

  return (
    <section className="space-y-3 rounded-2xl border border-gray-200 bg-white p-4" aria-label="Floor plans" data-testid="floor-plans">
      <p className="font-semibold">Floor plans</p>
      <p className="text-sm text-gray-600">
        The builder&apos;s plan of each home type, as an image (a screenshot from the brochure or WhatsApp is fine). Say which home
        each one shows. We check each plan before it goes in the Floor plans section of the project page, with your name on it.
      </p>
      {draft.length > 0 && (
        <ul className="space-y-3">
          {draft.map((p, i) => (
            <li key={p.url} className="space-y-2 rounded-xl border border-gray-200 p-2" data-testid="floor-plan">
              <a href={p.url} target="_blank" rel="noopener noreferrer">
                <img src={p.url} alt={p.label ? `${p.label} floor plan` : 'Floor plan'} className="max-h-60 w-full bg-white object-contain" />
              </a>
              <label className="block text-sm font-semibold text-gray-800">
                Which home does it show?
                <input list="floor-plan-labels" value={p.label} maxLength={40} placeholder="2 BHK"
                  className="mt-1 block min-h-[44px] w-full rounded-lg border border-gray-300 px-3 text-base font-normal"
                  onChange={(e) => setDraft(draft.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
              </label>
              <Btn variant="secondary" disabled={busy} onClick={() => onSave(draft.filter((_, j) => j !== i).map((x, j) => ({ ...x, order: j })))}>
                Remove plan
              </Btn>
            </li>
          ))}
        </ul>
      )}
      <datalist id="floor-plan-labels">{labels.map((l) => <option key={l} value={l} />)}</datalist>
      {changed && <Btn disabled={busy} onClick={() => onSave(draft)}>Save plan names</Btn>}
      {room > 0 && (
        <label className="flex min-h-[44px] cursor-pointer items-center justify-center rounded-xl border border-dashed border-gray-300 p-3 text-sm font-semibold text-blue-700">
          {busy ? 'Uploading…' : plans.length ? 'Add more floor plans' : 'Add floor plans'}
          <input type="file" accept="image/jpeg,image/png,image/webp" multiple className="sr-only" disabled={busy} data-testid="floor-plan-input"
            onChange={(e) => { const f = Array.from(e.target.files ?? []).slice(0, room); e.target.value = ''; if (f.length) onAdd(f) }} />
        </label>
      )}
    </section>
  )
}
