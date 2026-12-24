'use client'
import React, { useState } from 'react'
import { errorMessage } from '@/lib/app/client'
import { countOf, firstName, MAX_ASSIGN, teamApi } from '@/lib/app/team'
import type { Lead } from '@/lib/app/types'
import { useAsync } from '@/lib/app/useAsync'
import { Btn, inputCls } from '../ui'

/** Over the List while an agent ticks leads (owner, 25 Dec 2026: bulk transfer to a sales person): everyone the filters show can be ticked
 *  at once, so "all of Rahul's" is his filter, Select all, and the new person. */
export function AssignMany({ listed, picked, onPick, onDone }: {
  /** The leads on the screen, in order. */
  listed: Lead[]
  picked: string[]
  onPick: (ids: string[]) => void
  /** Finished, with what happened; without it, cancelled. */
  onDone: (said?: string) => void
}) {
  const { data: people } = useAsync(() => teamApi.mine(), [])
  const [to, setTo] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const all = listed.slice(0, MAX_ASSIGN).map((l) => l.id)
  const everyone = all.length > 0 && all.every((id) => picked.includes(id))
  const give = async () => {
    setBusy(true)
    setErr(null)
    try {
      const r = await teamApi.assignMany(picked, to)
      const who = firstName(people?.find((p) => p.user_id === to)?.name)
      onDone(`${countOf(r.assigned, 'lead')} moved to ${who}.${r.skipped ? ` ${r.skipped} did not move: already with ${who}, or no longer yours.` : ''}`)
    } catch (e) {
      setErr(errorMessage(e))
      setBusy(false)
    }
  }
  return (
    <section aria-label="Give several leads" className="sticky top-2 z-20 space-y-2 rounded-2xl border border-[#0f2340] bg-white p-3 shadow-md">
      <div className="flex-wrap items-center gap-2 [display:flex]">
        <p role="status" className="mr-auto text-sm font-semibold text-gray-900">{picked.length ? `${countOf(picked.length, 'lead')} ticked` : 'Tick the leads to move'}</p>
        <button type="button" onClick={() => onPick(everyone ? [] : all)} className="min-h-[44px] px-2 text-sm font-semibold text-blue-700 underline">{everyone ? 'Clear' : `Select all ${all.length}`}</button>
        <button type="button" onClick={() => onDone()} className="min-h-[44px] px-2 text-sm font-semibold text-gray-700 underline">Cancel</button>
      </div>
      <div className="gap-2 [display:flex]">
        <select aria-label="Give them to" className={inputCls} value={to} disabled={busy} onChange={(e) => setTo(e.target.value)}>
          <option value="">Give to…</option>
          {(people ?? []).filter((p) => p.active).map((p) => <option key={p.user_id} value={p.user_id}>{p.name || 'No name'} ({countOf(p.open_leads, 'open lead')})</option>)}
        </select>
        <Btn block={false} disabled={busy || !to || !picked.length || picked.length > MAX_ASSIGN} onClick={() => void give()}>{busy ? 'Moving…' : 'Move'}</Btn>
      </div>
      <p className="text-xs text-gray-600">They do not see a buyer&apos;s number until you show it on the lead.</p>
      {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
    </section>
  )
}
