import React from 'react'
import { stepsOf } from '@/lib/app/leadSteps'
import type { Lead } from '@/lib/app/types'

const DOT = { done: 'bg-green-700 text-white', next: 'bg-[#f0b440]', ahead: 'border-2 border-gray-300 bg-white' }
const SAID = { done: 'done', next: 'next', ahead: 'not yet' }

/** Where this lead is on its way: green is done, yellow is next. */
export function StepsTrack({ lead }: { lead: Lead }) {
  const steps = stepsOf(lead)
  return (
    <ol aria-label="Steps" className="rounded-2xl border border-gray-200 bg-white p-3 lg:border-0 lg:bg-transparent lg:px-0 lg:py-1 [display:flex]">
      {steps.map((s, i) => (
        <li key={s.label} className="min-w-0 flex-1 pr-1">
          <div className="items-center [display:flex]">
            <span aria-hidden className={`h-5 w-5 flex-none rounded-full text-center text-xs font-bold leading-5 ${DOT[s.state]}`}>{s.state === 'done' ? '✓' : ''}</span>
            {i < steps.length - 1 && <span aria-hidden className={`ml-1 h-[3px] flex-1 rounded-full ${s.state === 'done' ? 'bg-green-700' : 'bg-gray-200'}`} />}
          </div>
          <p className={`mt-1 text-[11px] font-semibold leading-tight sm:text-xs lg:mr-1.5 lg:inline ${s.state === 'ahead' ? 'text-gray-500' : 'text-[#0f2340]'}`}>{s.label}<span className="sr-only">: {SAID[s.state]}</span></p>
          {s.detail && <p className="text-[11px] leading-tight text-gray-600 sm:text-xs lg:inline">{s.detail}</p>}
        </li>
      ))}
    </ol>
  )
}
