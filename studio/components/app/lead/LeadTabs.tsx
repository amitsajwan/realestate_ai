'use client'
import React from 'react'

export type LeadView = 'chat' | 'details' | 'projects' | 'activity'
export const VIEWS: LeadView[] = ['chat', 'details', 'projects', 'activity']
const LABEL: Record<LeadView, string> = { chat: 'Chat', details: 'Details', projects: 'Projects', activity: 'Activity' }

export const panelId = (v: LeadView) => `lead-panel-${v}`
export const tabId = (v: LeadView) => `lead-tab-${v}`

/** The lead's tabs, sharing the width so all of them fit a 360 px phone. `waiting` marks Chat while the buyer waits for an answer. */
export function LeadTabs({ views, value, onChange, waiting }: { views: LeadView[]; value: LeadView; onChange: (v: LeadView) => void; waiting: number }) {
  const refs = React.useRef<Record<string, HTMLButtonElement | null>>({})
  function onKey(e: React.KeyboardEvent) {
    const step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
    if (!step) return
    e.preventDefault()
    const next = views[(views.indexOf(value) + step + views.length) % views.length]
    onChange(next)
    refs.current[next]?.focus()
  }
  return (
    <div role="tablist" aria-label="Lead" onKeyDown={onKey} className="border-b border-gray-200 [display:flex]">
      {views.map((v) => {
        const on = v === value
        return (
          <button key={v} type="button" role="tab" id={tabId(v)} aria-selected={on} aria-controls={panelId(v)} tabIndex={on ? 0 : -1}
            ref={(el) => { refs.current[v] = el }} onClick={() => onChange(v)}
            className={`relative min-h-[44px] min-w-0 flex-1 items-center !outline-none ring-inset ring-blue-500 focus-visible:ring-2 justify-center gap-1 px-1 text-sm font-semibold [display:flex] ${
              on ? 'text-[#0f2340] after:absolute after:inset-x-2 after:bottom-0 after:h-[3px] after:rounded-full after:bg-[#0f2340]' : 'text-gray-600 active:bg-gray-100'}`}>
            {LABEL[v]}
            {v === 'chat' && waiting > 0 && (
              <span className="min-w-[20px] rounded-full bg-[#f0b440] px-1 text-center text-xs font-bold leading-5 text-[#0f2340]">
                {waiting}<span className="sr-only"> waiting for you</span>
              </span>
            )}
          </button>
        )
      })}
    </div>
  )
}
