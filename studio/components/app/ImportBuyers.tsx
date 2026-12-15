'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { Choice, HAND_SOURCES } from '@/components/app/AddBuyerSheet'
import { Btn, ErrorBox, Field, PageTitle, inputCls } from '@/components/app/ui'
import { api } from '@/lib/app/client'
import { displayPhone } from '@/lib/app/format'
import { IMPORT_MAX, STATUS_LABEL, countsLine, parseList } from '@/lib/app/importBuyers'
import type { HandSource, ImportResult, ImportRow } from '@/lib/app/types'

const STAGES: Array<{ key: 'contacted' | 'new'; label: string }> = [
  { key: 'contacted', label: 'Already talked to them' },
  { key: 'new', label: 'Not called yet' },
]
const TONE = { add: 'text-green-800', exists: 'text-gray-600', repeat: 'text-gray-600', invalid: 'text-red-700' }

/** Import buyers: paste a list or pick a CSV, check it (nothing is saved), then add the new ones. A number already in Leads is left
 * as it is. Imported buyers start no first-call clock and are not counted as new enquiries (backend tracking/importing.py). */
export function ImportBuyers() {
  const [text, setText] = useState('')
  const [source, setSource] = useState<HandSource>('old_client')
  const [stage, setStage] = useState<'contacted' | 'new'>('contacted')
  const [rows, setRows] = useState<ImportRow[]>([])
  const [preview, setPreview] = useState<ImportResult | null>(null)
  const [done, setDone] = useState<ImportResult | null>(null)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const readFile = async (f: File | undefined) => {
    if (!f) return
    setText(await f.text())
    setPreview(null)
  }

  const send = async (save: boolean, list: ImportRow[]) => {
    setBusy(true)
    setError(null)
    try {
      const out = await api.importLeads({ rows: list, source, stage, consent, save })
      if (save) setDone(out)
      else setPreview(out)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not check the list. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const check = () => {
    const list = parseList(text)
    if (!list.length) return setError('Paste at least one buyer: a name and a mobile number on each line.')
    if (list.length > IMPORT_MAX) return setError(`That is ${list.length} buyers. Import up to ${IMPORT_MAX} at a time.`)
    setRows(list)
    void send(false, list)
  }

  if (done) {
    return (
      <div className="space-y-4">
        <PageTitle>Import buyers</PageTitle>
        <p role="status" className="rounded-xl bg-green-50 px-4 py-3 text-base text-green-900">
          {done.added === 1 ? '1 buyer added' : `${done.added} buyers added`} to your leads.
          {done.counts.exists ? ` ${done.counts.exists} already there were left as they were.` : ''}
        </p>
        <Link href="/studio/leads" className="block min-h-[52px] rounded-xl bg-[#0f2340] px-5 py-3.5 text-center text-base font-semibold text-white">Go to leads</Link>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <PageTitle action={<Link href="/studio/leads" className="min-h-[44px] rounded-full border border-gray-300 px-3 py-2 text-sm font-semibold text-gray-800">Back to leads</Link>}>
        Import buyers
      </PageTitle>
      {!preview && (
        <>
          <p className="text-sm text-gray-700">
            Bring in the buyers you already have. One buyer per line, with a name and a mobile number; a note can follow. A sheet
            copied from Excel or Google Sheets works too, and so does a CSV with columns like Name, Mobile, Area, Budget, BHK, Notes.
          </p>
          <Field label="Your list" htmlFor="ib-text">
            <textarea id="ib-text" className={`${inputCls} min-h-[180px] py-3 font-mono text-sm`} value={text}
              onChange={(e) => { setText(e.target.value); setPreview(null) }}
              placeholder={'Sunita Kulkarni, 98220 11223, wants 2BHK in Baner\nRavi Patil, 98220 99887'} />
          </Field>
          <Field label="Or pick a CSV file" htmlFor="ib-file">
            <input id="ib-file" type="file" accept=".csv,.txt,text/csv,text/plain" className="block w-full text-sm"
              onChange={(e) => void readFile(e.target.files?.[0])} />
          </Field>
          <Field label="Where they came from">
            <Choice label="Where they came from" options={HAND_SOURCES} value={source} onChange={(k) => k && setSource(k)} />
          </Field>
          <Field label="Have you talked to them?">
            <Choice label="Have you talked to them?" options={STAGES} value={stage} onChange={(k) => k && setStage(k)} />
          </Field>
          {error && <ErrorBox message={error} />}
          <Btn onClick={check} disabled={busy || !text.trim()}>{busy ? 'Checking…' : 'Check list'}</Btn>
        </>
      )}
      {preview && (
        <>
          <p className="rounded-xl bg-gray-50 px-4 py-3 text-base font-semibold text-gray-900" data-testid="import-counts">{countsLine(preview.counts)}</p>
          <ol aria-label="Your list, checked" className="divide-y divide-gray-100 rounded-xl border border-gray-200 bg-white">
            {preview.rows.map((r) => (
              <li key={r.line} className="flex items-start justify-between gap-3 px-3 py-2 text-sm">
                <span className="min-w-0">
                  <span className="font-semibold text-gray-900">{r.name || '(no name)'}</span>
                  <span className="ml-2 text-gray-600">{r.phone.startsWith('+91') ? displayPhone(r.phone) : r.phone}</span>
                  {r.reason && r.status !== 'exists' && <span className="block text-xs text-gray-600">{r.reason}</span>}
                  {r.status === 'exists' && r.lead_id && (
                    <Link href={`/studio/leads/${r.lead_id}`} className="block text-xs text-[#0f2340] underline">Already a lead: {r.lead_name || 'open it'}</Link>
                  )}
                </span>
                <span className={`shrink-0 text-xs font-semibold ${TONE[r.status]}`}>{STATUS_LABEL[r.status]}</span>
              </li>
            ))}
          </ol>
          {preview.counts.add > 0 && (
            <label className="flex min-h-[44px] items-start gap-3 text-sm text-gray-800">
              <input type="checkbox" className="mt-1 h-5 w-5" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              <span>These buyers agreed to hear from me about homes on these numbers.</span>
            </label>
          )}
          {error && <ErrorBox message={error} />}
          <div className="grid grid-cols-2 gap-2">
            <Btn variant="secondary" onClick={() => { setPreview(null); setConsent(false) }} disabled={busy}>Change list</Btn>
            <Btn onClick={() => void send(true, rows)} disabled={busy || !consent || preview.counts.add === 0}>
              {busy ? 'Adding…' : preview.counts.add === 1 ? 'Add 1 buyer' : `Add ${preview.counts.add} buyers`}
            </Btn>
          </div>
        </>
      )}
    </div>
  )
}
