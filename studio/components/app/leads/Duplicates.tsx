'use client'
import Link from 'next/link'
import React, { useCallback, useEffect, useState } from 'react'
import { Btn, ErrorBox, PageTitle, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { displayPhone } from '@/lib/app/format'
import { STAGES } from '@/lib/app/stages'
import type { DuplicateGroup, Duplicates as Found } from '@/lib/app/types'

/**
 * Leads that share a phone number (owner, 1 Jan 2027: "Duplicate leads that are from same number needs to be same. Merge older if
 * there"). New enquiries join the lead the number already has; these are the older ones. Nothing is merged until Merge is pressed,
 * and each merge can be undone below. The first row of a group is the one that stays (backend tracking/duplicates.py).
 */
const day = (iso: string | null) => (iso ? new Date(/Z|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : '')
const stageLabel = (key: string) => STAGES.find((s) => s.key === key)?.label ?? key

export function Duplicates() {
  const [data, setData] = useState<Found | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const [asking, setAsking] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(async () => {
    try {
      setData(await api.duplicates())
      setError(null)
    } catch (e) {
      setError(errorMessage(e))
    }
  }, [])
  useEffect(() => { void load() }, [load])
  const run = async (work: () => Promise<string>) => {
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      const said = await work()
      setNote(said)
    } catch (e) {
      setError(errorMessage(e))
    }
    setAsking(null)
    await load()
    setBusy(false)
  }
  const merge = async (g: DuplicateGroup) => api.mergeDuplicates(g.keep_id, g.leads.filter((l) => l.id !== g.keep_id).map((l) => l.id))

  if (!data) return error ? <ErrorBox message={error} onRetry={load} /> : <Spinner />
  // a group two different people are working is left for a look of its own
  const plain = data.groups.filter((g) => !g.two_people)
  return (
    <div className="space-y-4">
      <PageTitle>Duplicate leads</PageTitle>
      <p className="text-sm text-gray-600">
        Leads with the same phone number. Merging keeps the first one in each box and moves the others&apos; notes, calls and chats onto it.
        Nothing changes until you press Merge, and you can undo it.
      </p>
      <Link href="/studio/leads" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-blue-700 underline">← Leads</Link>
      {note && <p role="status" className="rounded-xl bg-green-50 p-3 text-sm font-semibold text-green-900">{note}</p>}
      {error && <ErrorBox message={error} />}
      {data.groups.length === 0 && <p className="rounded-2xl bg-white p-6 text-center text-gray-600">No two leads share a number.</p>}
      {plain.length > 1 && (asking === 'all' ? (
        <div className="space-y-2 rounded-2xl bg-white p-4">
          <p className="text-base text-gray-900">Merge all {plain.length} groups? Each can be undone afterwards.</p>
          <div className="grid grid-cols-2 gap-2">
            <Btn variant="secondary" disabled={busy} onClick={() => setAsking(null)}>Back</Btn>
            <Btn disabled={busy} onClick={() => run(async () => {
              for (const g of plain) await merge(g)
              return `Merged ${plain.length} groups.`
            })}>{busy ? 'Merging…' : 'Yes, merge all'}</Btn>
          </div>
        </div>
      ) : (
        <Btn variant="secondary" disabled={busy} onClick={() => setAsking('all')}>Merge all {plain.length}</Btn>
      ))}
      {data.groups.map((g) => (
        <section key={g.keep_id} className="space-y-3 rounded-2xl bg-white p-4" aria-label={displayPhone(g.leads[0].phone)}>
          <h2 className="text-base font-bold text-gray-900">{displayPhone(g.leads[0].phone)} · {g.leads.length} leads</h2>
          {g.two_people && <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900">Two different people are working these. Merging takes the buyer away from one of them.</p>}
          <ul className="divide-y divide-gray-100">
            {g.leads.map((l) => (
              <li key={l.id} className="py-2">
                <Link href={`/studio/leads/${encodeURIComponent(l.id)}`} className="font-semibold text-gray-900 underline decoration-gray-300 underline-offset-4">{l.name || 'A buyer'}</Link>
                {l.id === g.keep_id && <span className="ml-2 rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-900">Stays</span>}
                <span className="block text-sm text-gray-600">
                  {[stageLabel(l.stage), l.holder && `with ${l.holder}`, day(l.created_at) && `came ${day(l.created_at)}`, l.source, `${l.notes} notes, ${l.calls} calls`].filter(Boolean).join(' · ')}
                </span>
              </li>
            ))}
          </ul>
          {asking === g.keep_id ? (
            <div className="grid grid-cols-2 gap-2">
              <Btn variant="secondary" disabled={busy} onClick={() => setAsking(null)}>Back</Btn>
              <Btn disabled={busy} onClick={() => run(async () => { await merge(g); return `Merged into ${g.leads[0].name || 'the first lead'}.` })}>
                {busy ? 'Merging…' : 'Yes, merge'}
              </Btn>
            </div>
          ) : (
            <Btn disabled={busy} onClick={() => setAsking(g.keep_id)}>Merge</Btn>
          )}
        </section>
      ))}
      {data.merged.length > 0 && (
        <section className="space-y-2 rounded-2xl bg-white p-4" aria-label="Merged">
          <h2 className="text-base font-bold text-gray-900">Merged ({data.merged.length})</h2>
          <ul className="divide-y divide-gray-100">
            {data.merged.map((m) => (
              <li key={m.removed_id} className="flex items-center justify-between gap-3 py-2">
                <span className="min-w-0 text-sm text-gray-800">
                  {m.name || 'A buyer'}{m.phone ? ` · ${displayPhone(m.phone)}` : ''} · {day(m.at)}
                </span>
                <Btn block={false} variant="secondary" disabled={busy} onClick={() => run(async () => { await api.undoMerge(m.removed_id); return `${m.name || 'The lead'} is back.` })}>Undo</Btn>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
