'use client'
import React from 'react'
import { columnOf } from '@/lib/app/pipeline'
import { isClosed, STAGES } from '@/lib/app/stages'
import type { Lead, PipelineColumn } from '@/lib/app/types'

/** Where a lead can be moved: the pipeline's columns, the open ones first. Lost and Not interested say what each means, because the
 *  two are counted apart. The one place this choice is drawn: the lead's Details and the board's ⋯ both show it. */
export function StagePicker({ lead, columns, busy = false, onPick }: {
  lead: Pick<Lead, 'stage' | 'column'>; columns: PipelineColumn[]; busy?: boolean; onPick: (c: PipelineColumn) => void
}) {
  const at = columnOf(lead, columns).id
  const shown = columns.filter((c) => !c.hidden || c.id === at)
  const row = (label: string, list: PipelineColumn[]) => (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {list.map((c) => (
        <button key={c.id} type="button" aria-pressed={c.id === at} disabled={busy} onClick={() => c.id !== at && onPick(c)}
          className={`min-h-[44px] rounded-full border px-4 text-sm font-semibold ${c.id === at ? 'border-[#0f2340] bg-[#e7ebf2] text-[#0f2340]' : 'border-gray-300 bg-white text-gray-800 active:bg-gray-100'}`}>
          {c.name}
        </button>
      ))}
    </div>
  )
  return (
    <div className="space-y-2">
      {row('Active', shown.filter((c) => !isClosed(c.stage)))}
      {row('Closed', shown.filter((c) => isClosed(c.stage)))}
      <p className="text-xs text-gray-600">
        {STAGES.filter((s) => s.key === 'lost' || s.key === 'not_interested').map((s) => <React.Fragment key={s.key}><b>{s.label}</b>: {s.meaning}. </React.Fragment>)}
      </p>
    </div>
  )
}
