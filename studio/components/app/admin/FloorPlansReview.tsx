'use client'
import React, { useEffect, useState } from 'react'
import { adminApi, type FloorPlanWaiting } from '@/lib/app/admin'
import { errorMessage } from '@/lib/app/client'
import { useAsync } from '@/lib/app/useAsync'
import { Btn, ErrorBox, Spinner } from '../ui'

/** Owner review for discovered plans. Approval adds a plan to the project's public page and buyer-chat library. */
export function FloorPlansReview() {
  const { data, error, loading } = useAsync(() => adminApi.floorPlans(), [])
  const [items, setItems] = useState<FloorPlanWaiting[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [saveError, setSaveError] = useState<string | null>(null)
  useEffect(() => { if (data) setItems(data) }, [data])

  async function decide(p: FloorPlanWaiting, approve: boolean) {
    setBusy(p.path); setSaveError(null)
    try { setItems(await adminApi.decideFloorPlan({ regno: p.regno, path: p.path, approve })) }
    catch (e) { setSaveError(errorMessage(e)) }
    finally { setBusy(null) }
  }
  if (loading) return <Spinner />
  if (error) return <ErrorBox message={errorMessage(error)} />
  return <div data-testid="floor-plans-review">
    <p className="text-sm text-gray-600">Approve a builder-site or brochure plan to save it to the project page and make it available in buyer chats. Check its source before approving.</p>
    {saveError && <div className="mt-2"><ErrorBox message={saveError} /></div>}
    {!items.length ? <p className="mt-3 rounded-xl bg-gray-50 px-3 py-2 text-sm text-gray-600">Nothing to review.</p> :
      <ul className="mt-3 space-y-3">{items.map((p) => <li key={`${p.regno}:${p.path}`} className="rounded-xl border border-gray-200 bg-white p-3">
        <p className="font-semibold">{p.name}</p><p className="text-xs text-gray-500">{p.regno} · {p.label} · {p.source || 'unknown source'}</p>
        {p.site && <p className="text-sm text-gray-600">Source: {p.site}</p>}
        {p.source_url && <a className="text-sm text-blue-700 underline" href={p.source_url} target="_blank" rel="noreferrer">Open source page</a>}
        <a className="mt-2 block" href={p.url} target="_blank" rel="noreferrer"><img src={p.url} alt={p.label} className="max-h-72 w-full bg-white object-contain" /></a>
        {p.source !== 'builder' && p.source !== 'brochure' && <p className="mt-2 text-xs text-amber-800">This source can help locate the official plan, but cannot be published. Only builder-site or builder-brochure plans can be approved.</p>}
        <div className="mt-2 grid grid-cols-2 gap-2"><Btn onClick={() => decide(p, true)} disabled={busy === p.path || (p.source !== 'builder' && p.source !== 'brochure')}>Approve for page and chat</Btn>
          <Btn variant="secondary" onClick={() => decide(p, false)} disabled={busy === p.path}>Reject</Btn></div>
      </li>)}</ul>}
  </div>
}
