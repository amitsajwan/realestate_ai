'use client'
import React, { useState } from 'react'
import { LinkOut, StatusPill } from '@/components/app/list'
import type { PillTone } from '@/components/app/list'
import { ErrorBox, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { acceptName, getNames, skipName, undoName } from '@/lib/app/insights'
import type { AcceptedName, NameRow } from '@/lib/app/insights'
import { useAsync } from '@/lib/app/useAsync'

// SEO → Names (backend areastats/names.py): project pages that still carry the name MahaRERA holds while buyers' sites sell the
// project under another. Nothing here is automatic: Accept puts the name on the page, Skip leaves it.
const card = 'list-none rounded-2xl bg-white p-3'
const btn = 'min-h-[44px] rounded-xl border border-gray-300 px-3 text-sm font-semibold text-[#0f2340] active:bg-gray-100 disabled:text-gray-400'
const primary = 'min-h-[44px] rounded-xl bg-[#0f2340] px-3 text-sm font-semibold text-white disabled:opacity-60'
const STATE: Record<NameRow['state'], { label: string; tone: PillTone }> = {
  confirmed: { label: 'Confirmed', tone: 'ok' }, probable: { label: 'Probable', tone: 'info' }, conflict: { label: 'Sites disagree', tone: 'action' },
}

function Row({ r, onDone }: { r: NameRow; onDone: () => void }) {
  const [name, setName] = useState(r.proposed ?? '')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setErr(null)
    try { await fn(); onDone() } catch (e) { setErr(errorMessage(e)) } finally { setBusy(false) }
  }
  return (
    <li className={card} data-testid="name-row">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 break-words text-sm text-gray-700">{r.shown} →</p>
        <StatusPill tone={STATE[r.state].tone}>{STATE[r.state].label}</StatusPill>
      </div>
      <label className="mt-1 block text-xs text-gray-600">Name for the page
        <input value={name} maxLength={80} onChange={(e) => setName(e.target.value)}
          className="mt-1 block min-h-[44px] w-full rounded-lg border border-gray-300 px-2 text-base font-semibold text-gray-900" />
      </label>
      <p className="mt-1 text-xs text-gray-600">
        {r.name_sites != null && r.sites != null ? `${r.name_sites} of ${r.sites} sites` : 'Sites'} use this name · MahaRERA {r.regno}
        {r.impressions ? ` · seen ${r.impressions.toLocaleString('en-IN')} times in Google` : ''}{r.rival ? ` · ${r.rival}` : ''}
      </p>
      <ul className="mt-1 space-y-0.5 p-0">
        {r.evidence.map((e) => (
          <li key={e.url} className="list-none break-words text-xs text-gray-700">
            <LinkOut href={e.url}>{e.title || e.site || e.url}</LinkOut>{e.site ? <span className="text-gray-500"> · {e.site}</span> : null}
          </li>
        ))}
      </ul>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className={primary} disabled={busy || !name.trim()} onClick={() => act(() => acceptName(r.regno, name))}>Accept</button>
        <button type="button" className={btn} disabled={busy} onClick={() => act(() => skipName(r.regno))}>Skip</button>
      </div>
      {err && <p className="mt-1 text-sm text-red-700">{err}</p>}
    </li>
  )
}

function AcceptedRow({ r, onDone }: { r: AcceptedName; onDone: () => void }) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const undo = async () => {
    setBusy(true); setErr(null)
    try { await undoName(r.regno); onDone() } catch (e) { setErr(errorMessage(e)); setBusy(false) }
  }
  return (
    <li className="flex list-none flex-wrap items-center justify-between gap-2 text-sm text-gray-800">
      <span>{r.shown} now reads &quot;{r.name}&quot;</span>
      <button type="button" className={btn} disabled={busy} onClick={undo}>Undo</button>
      {err && <span className="w-full text-sm text-red-700">{err}</span>}
    </li>
  )
}

export default function NamesTab() {
  const q = useAsync(() => getNames(), [])
  if (q.loading && !q.data) return <Spinner />
  if (q.error) return <ErrorBox message={q.error} onRetry={q.reload} />
  const d = q.data!
  return (
    <>
      <p className="text-xs text-gray-600">
        These pages still carry the name MahaRERA holds, while sites that print their number sell the project under another name. Hottest first.
        Accept puts the name on the page; edit it first if you word it differently. Skip leaves the page as it is.
      </p>
      {d.items.length === 0 ? <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">No page waits for a name.</p> :
        <ul className="space-y-2 p-0">{d.items.map((r) => <Row key={r.regno} r={r} onDone={q.reload} />)}</ul>}
      {d.accepted.length > 0 && (
        <div className={card}>
          <p className="font-semibold text-gray-900">Names you accepted</p>
          <ul className="mt-1 space-y-1 p-0">{d.accepted.map((r) => <AcceptedRow key={r.regno} r={r} onDone={q.reload} />)}</ul>
        </div>
      )}
    </>
  )
}
