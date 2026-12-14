'use client'
import React, { useState } from 'react'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { NEEDS_YOU, STATUS_LABEL, partnersApi } from '@/lib/app/partners'
import type { PartnerProspect, PartnersOverview } from '@/lib/app/partners'
import { Btn, inputCls } from '../ui'

/**
 * Studio > Agents > Partners (owner only; inbox/partners.py). Agents we invite from our WhatsApp number to be our one partner
 * agent for an area, with that area's buyers as proof (never a buyer's name or number). Paste agents here; the follow-ups loop
 * sends the invitation, then one message per new buyer, at most one a day. Their taps (Join / Thinking / Not interested) show
 * here, and anyone who needs a call is at the top.
 */
export function Partners({ data, onChange }: { data: PartnersOverview; onChange: () => void }) {
  const [rows, setRows] = useState('')
  const [busy, setBusy] = useState(false)
  const [note, setNote] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function add() {
    setBusy(true)
    setError(null)
    setNote(null)
    try {
      const r = await partnersApi.add(rows)
      setNote(`${r.added} added, ${r.updated} updated` + (r.skipped.length ? `. Not read: ${r.skipped.map((s) => s.line).join('; ')}` : ''))
      setRows('')
      onChange()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const needs = data.prospects.filter((p) => NEEDS_YOU.includes(p.status))
  const rest = data.prospects.filter((p) => !NEEDS_YOU.includes(p.status))
  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-600">
        Agents we invite on WhatsApp to be our partner for their area, with the area&apos;s buyers as proof. Sending is{' '}
        <strong>{data.switch === 'on' ? 'on' : 'off'}</strong> (up to {data.invites_per_day} new agents a day).
        Areas with a partner already: {data.taken.join(', ') || 'none'}.
      </p>

      {needs.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-900">Call these agents</h2>
          <ul className="space-y-2">{needs.map((p) => <ProspectRow key={p.id} p={p} onChange={onChange} />)}</ul>
        </section>
      )}

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-900">Buyers by area (last 30 days)</h2>
        <ul className="space-y-1 text-sm">
          {data.areas.length === 0 ? <li className="text-gray-600">No buyers with an area yet.</li> : data.areas.map((a) => (
            <li key={a.area} className="flex justify-between gap-2 rounded-xl bg-white px-3 py-2">
              <a href={a.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-blue-700 underline">{a.area}</a>
              <span className="text-gray-700">{a.buyers_14d} in 14 days · {a.buyers_30d} in 30{a.taken ? ' · has a partner' : ''}</span>
            </li>
          ))}
        </ul>
      </section>

      {data.next.length > 0 && (
        <section className="space-y-2">
          <h2 className="font-semibold text-gray-900">Would go out next ({data.next.length})</h2>
          <ul className="space-y-2">
            {data.next.slice(0, 5).map((n) => (
              <li key={n.id} className="rounded-xl border border-gray-200 bg-white p-3 text-sm">
                <p className="font-semibold text-gray-900">{n.name || n.id} · {n.kind === 'invite' ? 'invitation' : 'new buyer'} · {n.area}</p>
                <p className="mt-1 whitespace-pre-line text-gray-700">{n.text}</p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-900">Add agents</h2>
        <textarea value={rows} onChange={(e) => setRows(e.target.value)} rows={4} className={`${inputCls} py-3`}
          placeholder={'One agent a line: Name, mobile, area; area\nSharad Patil, 98220 12345, Wagholi; Lohegaon'} />
        {note && <p className="text-sm text-green-800">{note}</p>}
        {error && <p className="text-sm text-red-700">{error}</p>}
        <Btn onClick={add} disabled={busy || !rows.trim()}>{busy ? 'Adding…' : 'Add agents'}</Btn>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold text-gray-900">All agents ({data.prospects.length})</h2>
        {rest.length === 0 ? <p className="rounded-2xl bg-white p-6 text-center text-gray-600">No agents added yet.</p>
          : <ul className="space-y-2">{rest.map((p) => <ProspectRow key={p.id} p={p} onChange={onChange} />)}</ul>}
      </section>
    </div>
  )
}

function ProspectRow({ p, onChange }: { p: PartnerProspect; onChange: () => void }) {
  const [busy, setBusy] = useState(false)
  async function mark(status: 'partner' | 'do_not_contact') {
    setBusy(true)
    try {
      await partnersApi.setStatus(p.id, status)
      onChange()
    } finally {
      setBusy(false)
    }
  }
  const digits = p.phone.replace(/\D/g, '')
  return (
    <li data-testid="partner-row" className="space-y-1 rounded-2xl border border-gray-200 bg-white p-3">
      <p className="font-semibold text-gray-900">{p.name || p.phone} <span className="font-normal text-gray-600">· {p.areas.join(', ')}</span></p>
      <p className="text-sm text-gray-700">
        {STATUS_LABEL[p.status]}{p.rera_no ? ` · MahaRERA ${p.rera_no}` : ''}
        {p.sent ? ` · ${p.sent} sent${p.last_sent_at ? `, last ${timeAgo(p.last_sent_at)}` : ''}` : ''}
      </p>
      {p.last_answer && <p className="text-xs text-gray-500">Last: &ldquo;{p.last_answer.text}&rdquo; {timeAgo(p.last_answer.at)}</p>}
      <div className="flex flex-wrap gap-2 pt-1">
        <a href={`tel:+${digits}`} className="rounded-lg border border-gray-300 px-3 py-1.5 text-sm font-semibold text-[#0f2340]">Call</a>
        {p.status !== 'partner' && <button type="button" disabled={busy} onClick={() => mark('partner')}
          className="rounded-lg border border-green-300 px-3 py-1.5 text-sm font-semibold text-green-800">Make partner</button>}
        {p.status !== 'do_not_contact' && <button type="button" disabled={busy} onClick={() => mark('do_not_contact')}
          className="rounded-lg border border-red-200 px-3 py-1.5 text-sm font-semibold text-red-700">Do not contact</button>}
      </div>
    </li>
  )
}
