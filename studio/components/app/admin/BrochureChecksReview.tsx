'use client'
import React, { useEffect, useState } from 'react'
import { brochureChecksApi, type BrochureCheckItem, type BrochureChecksApi } from '@/lib/app/brochureChecks'
import { errorMessage } from '@/lib/app/client'
import { Btn, ErrorBox, Spinner } from '../ui'

/** Studio > Site > Brochures (owner only, 2026-12-25: "what if agent don't tick"): every plan, render, carpet area, amenity list
 *  and specification a verified brochure would put on a project page, waiting for a tick. Nothing here is on a page until it is
 *  ticked; every tick is logged and the last one can be undone. */
const KIND: Record<string, string> = {
  floor_plan: 'Floor plan', master_plan: 'Master plan', render: "Artist's impression",
  carpet_area: 'Carpet area', amenities: 'Amenities', specifications: 'Specifications',
}
const key = (x: BrochureCheckItem) => `${x.kit_id}:${x.item}:${x.id}`

function valueText(x: BrochureCheckItem): string {
  const v = Array.isArray(x.value) ? x.value.join(', ') : String(x.value ?? '')
  return x.kind === 'carpet_area' && x.config ? `${x.config}: ${v}` : v
}

function Picture({ item, client }: { item: BrochureCheckItem; client: BrochureChecksApi }) {
  const [src, setSrc] = useState<string | null>(null)
  useEffect(() => {
    let live = true
    client.image(item).then((u) => { if (live && u) setSrc(u) }).catch(() => undefined)
    return () => { live = false }
  }, [client, item])
  return src ? <img src={src} alt={`${KIND[item.kind] ?? item.kind}, page ${item.page}`} className="max-h-72 w-full bg-white object-contain" />
    : <div className="h-32 rounded-lg bg-gray-100" />
}

export function BrochureChecksReview({ client = brochureChecksApi }: { client?: BrochureChecksApi }) {
  const [items, setItems] = useState<BrochureCheckItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [notes, setNotes] = useState<Record<string, string>>({})
  const [last, setLast] = useState<{ changeId: string; label: string } | null>(null)

  async function load() {
    try { setItems(await client.list()) } catch (e) { setError(errorMessage(e)) }
  }
  useEffect(() => { void load() }, [client]) // eslint-disable-line react-hooks/exhaustive-deps

  async function decide(x: BrochureCheckItem, state: 'confirmed' | 'dropped') {
    setBusy(key(x)); setError(null)
    try {
      const r = await client.check(x.kit_id, { item: x.item, id: x.id, state, note: notes[key(x)] ?? '' })
      setLast({ changeId: r.change_id, label: `${KIND[x.kind] ?? x.kind}, ${x.project || x.regno}, ${state === 'confirmed' ? 'put on the page' : 'kept off'}` })
      await load()
    } catch (e) { setError(errorMessage(e)) } finally { setBusy(null) }
  }
  async function undo() {
    if (!last) return
    setBusy('undo'); setError(null)
    try { await client.undo(last.changeId); setLast(null); await load() } catch (e) { setError(errorMessage(e)) } finally { setBusy(null) }
  }

  if (items === null && !error) return <Spinner />
  return <div data-testid="brochure-checks-review" className="space-y-3">
    <p className="text-sm text-gray-600">What brochures would put on project pages. Nothing here is on a page yet. Open the brochure, look at the page, and say in the note what it prints before you approve.</p>
    {error && <ErrorBox message={error} />}
    {last && <p role="status" className="flex items-center justify-between gap-2 rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">
      <span>{last.label}.</span><Btn block={false} variant="secondary" disabled={busy === 'undo'} onClick={() => void undo()}>Undo</Btn></p>}
    {!items?.length ? <p className="rounded-xl bg-gray-50 px-3 py-2 text-sm text-gray-600">Nothing waiting.</p> :
      <ul className="space-y-3">{items.map((x) => <li key={key(x)} className="rounded-xl border border-gray-200 bg-white p-3">
        <p className="font-semibold">{x.project || x.regno}</p>
        <p className="text-xs text-gray-500">{x.regno} · {KIND[x.kind] ?? x.kind} · page {x.page} · {x.from === 'agent' ? 'uploaded by an agent' : "from the builder's site"}</p>
        {x.pdf_url && <a className="text-sm text-blue-700 underline" href={x.pdf_url} target="_blank" rel="noreferrer">Open the brochure</a>}
        {x.from === 'agent' && <a className="ml-3 text-sm text-blue-700 underline" href={`/studio/listings/${x.listing_id}?tab=files`}>Open the listing</a>}
        {x.item === 'image' ? <div className="mt-2"><Picture item={x} client={client} /></div>
          : <p className="mt-2 text-sm text-gray-800">{valueText(x)}{x.quote ? <span className="block text-xs text-gray-500">Printed: {x.quote}</span> : null}</p>}
        <label className="mt-2 block text-xs text-gray-600">What the page prints
          <input className="mt-1 w-full rounded-lg border border-gray-300 px-2 py-1 text-sm" value={notes[key(x)] ?? ''}
            onChange={(e) => setNotes({ ...notes, [key(x)]: e.target.value })} aria-label={`What page ${x.page} prints`} />
        </label>
        <div className="mt-2 grid grid-cols-2 gap-2">
          <Btn onClick={() => void decide(x, 'confirmed')} disabled={busy === key(x) || (notes[key(x)] ?? '').trim().length < 3}>Approve for the page</Btn>
          <Btn variant="secondary" onClick={() => void decide(x, 'dropped')} disabled={busy === key(x)}>Keep off</Btn>
        </div>
      </li>)}</ul>}
  </div>
}
