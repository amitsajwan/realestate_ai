'use client'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import React, { useState } from 'react'
import { Btn, ErrorBox, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { CLOSED_STAGES, isClosed, OPEN_STAGES, stageLabel, type Stage } from '@/lib/app/stages'
import type { PipelineColumn } from '@/lib/app/types'
import { useAsync } from '@/lib/app/useAsync'

const MAX = 16
/** `key` stays with a row while it is renamed and moved; a new column has no id until the server gives it one. */
type Row = Omit<PipelineColumn, 'id'> & { id?: string; key: string }

/** Why these cannot be saved, or null. The server checks the same (backend tracking/columns.py). */
export function columnsProblem(rows: Array<Pick<Row, 'name' | 'stage'>>): string | null {
  const names = rows.map((r) => r.name.trim().toLowerCase())
  if (names.some((n) => !n)) return 'Give every column a name.'
  if (new Set(names).size < names.length) return 'Two columns have the same name.'
  const gone = [...OPEN_STAGES, ...CLOSED_STAGES].filter((s) => !rows.some((r) => r.stage === s))
  return gone.length ? `Keep at least one column that counts as ${gone.map(stageLabel).join(', ')}. You can hide it instead.` : null
}

/** Studio > Leads > Columns, for the admin: name, order, hide and add the Pipeline's columns, the same for everyone. Each counts as one of the
 *  seven states, so nothing here changes a number on the Dashboard. */
export function ColumnsScreen() {
  const { data, error, reload } = useAsync(() => api.getColumns(), [])
  if (!data) return error ? <ErrorBox message={error} onRetry={reload} /> : <Spinner />
  return <Editor columns={data} />
}

function Editor({ columns }: { columns: PipelineColumn[] }) {
  const router = useRouter()
  const [rows, setRows] = useState<Row[]>(() => columns.map((c) => ({ ...c, key: c.id })))
  const [drag, setDrag] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const problem = columnsProblem(rows)
  const change = (key: string, patch: Partial<Row>) => setRows((all) => all.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  /** Put `key` where `at` is. Only within Active or Closed: the board always shows the closed ones last. */
  const place = (key: string, at: string) => setRows((all) => {
    const from = all.findIndex((r) => r.key === key), to = all.findIndex((r) => r.key === at)
    if (from < 0 || to < 0 || from === to || isClosed(all[from].stage) !== isClosed(all[to].stage)) return all
    const next = [...all]
    next.splice(to, 0, ...next.splice(from, 1))
    return next
  })
  async function save() {
    setBusy(true)
    setErr(null)
    try {
      const inOrder = [...rows.filter((r) => !isClosed(r.stage)), ...rows.filter((r) => isClosed(r.stage))]
      await api.saveColumns(inOrder.map(({ key: _key, ...c }) => ({ ...c, name: c.name.trim() })))
      router.push('/studio/pipeline')
    } catch (e) {
      setErr(errorMessage(e))
      setBusy(false)
    }
  }
  const small = 'min-h-[44px] rounded-xl border border-gray-300 bg-white px-3 text-sm font-semibold text-[#0f2340] disabled:text-gray-400'
  const group = (title: string, stages: Stage[]) => {
    const mine = rows.filter((r) => stages.includes(r.stage))
    return (
      <section aria-label={title} className="space-y-2">
        <h2 className="font-semibold text-gray-900">{title}</h2>
        <ul className="space-y-2 p-0">
          {mine.map((r, i) => {
            const name = r.name.trim() || 'this column'
            const spare = rows.filter((x) => x.stage === r.stage).length > 1
            return (
              <li key={r.key} onDragOver={(e) => { if (drag) e.preventDefault() }} onDrop={(e) => { e.preventDefault(); if (drag) place(drag, r.key); setDrag(null) }}
                className={`flex-wrap items-center gap-2 rounded-2xl bg-white p-2.5 shadow-sm [display:flex] ${r.hidden ? 'opacity-70' : ''}`}>
                <span aria-hidden draggable onDragStart={() => setDrag(r.key)} onDragEnd={() => setDrag(null)} className="hidden cursor-grab px-1 text-xl text-gray-500 lg:block">≡</span>
                <button type="button" aria-label={`Move ${name} up`} disabled={i === 0} onClick={() => place(r.key, mine[i - 1].key)} className={small}>↑</button>
                <button type="button" aria-label={`Move ${name} down`} disabled={i === mine.length - 1} onClick={() => place(r.key, mine[i + 1].key)} className={small}>↓</button>
                <input aria-label={`Name of ${r.id ? name : 'the new column'}`} maxLength={24} value={r.name} onChange={(e) => change(r.key, { name: e.target.value })} className={`${inputCls} !min-h-[44px] min-w-[160px] flex-1`} />
                <label className="items-center gap-2 text-sm text-gray-700 [display:flex]">Counts as
                  <select value={r.stage} onChange={(e) => change(r.key, { stage: e.target.value as Stage })} className={`${inputCls} !min-h-[44px] !w-auto !text-sm`}>
                    {stages.map((s) => <option key={s} value={s}>{stageLabel(s)}</option>)}
                  </select>
                </label>
                <button type="button" aria-label={`${r.hidden ? 'Show' : 'Hide'} ${name}`} onClick={() => change(r.key, { hidden: !r.hidden })} className={small}>{r.hidden ? 'Show' : 'Hide'}</button>
                {/* its leads go to the first column of the same state, so nobody is lost with it */}
                {spare && <button type="button" aria-label={`Remove ${name}`} onClick={() => setRows((all) => all.filter((x) => x.key !== r.key))} className={`${small} !text-red-700`}>Remove</button>}
              </li>
            )
          })}
        </ul>
        {rows.length < MAX && (
          <button type="button" className={small} onClick={() => setRows((all) => [...all, { key: `new-${Date.now()}-${all.length}`, name: '', stage: stages[stages.length > 1 && !isClosed(stages[0]) ? 1 : 0], hidden: false }])}>
            + Add column
          </button>
        )}
      </section>
    )
  }
  return (
    <div className="space-y-4">
      <PageTitle action={(
        <span className="gap-2 [display:flex]">
          <Link href="/studio/pipeline" className={`${small} items-center no-underline [display:flex]`}>Cancel</Link>
          <Btn block={false} disabled={busy || !!problem} onClick={save} className="!min-h-[44px] !text-sm">{busy ? 'Saving…' : 'Save'}</Btn>
        </span>
      )}>Pipeline columns</PageTitle>
      <p className="text-sm text-gray-700">The same for everyone. The Dashboard counts each column as one of the seven states, so its numbers do not change.</p>
      {problem && <p role="alert" className="rounded-xl bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-950">{problem}</p>}
      {err && <ErrorBox message={err} />}
      {group('Active', OPEN_STAGES)}
      {group('Closed', CLOSED_STAGES)}
    </div>
  )
}
