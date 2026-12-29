'use client'
import React, { useState } from 'react'
import { Trail } from '@/components/app/LiveNow'
import { dayOf } from '@/components/app/ChatBubble'
import { sourceLabel } from '@/lib/app/leads'
import { aboutLine, type LiveStory } from '@/lib/app/live'

function VisitEntry({ s }: { s: LiveStory }) {
  const [open, setOpen] = useState(false)
  const time = s.start === s.end ? s.start : `${s.start}–${s.end}`
  const from = sourceLabel(s.came_from) || 'Direct'
  const about = aboutLine(s)
  return (
    <li className="rounded-xl border border-gray-200 bg-white">
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}
        className="flex min-h-[44px] w-full items-start gap-2 px-3 py-2 text-left">
        <span className="w-[5.5rem] shrink-0 pt-0.5 text-sm tabular-nums text-gray-600">{s.at && <b className="block font-semibold text-gray-900">{dayOf(s.at)}</b>}{time}</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold text-gray-900">
            From {from}{s.here_now && <span className="ml-1 text-xs font-semibold text-green-700">here now</span>}
          </span>
          <span className="block text-sm text-gray-600">
            {s.pages} page{s.pages === 1 ? '' : 's'}{s.read_s ? ` · read ${Math.round(s.read_s / 60)} min` : ''} · first: {s.landing}
          </span>
          {about && <span className="block text-xs text-gray-500">{about}</span>}
          {s.did.length > 0 && (
            <span className="mt-1 flex flex-wrap gap-1">
              {s.did.map((d, i) => <span key={i} className="rounded-full bg-green-50 px-2 py-0.5 text-xs font-semibold text-green-800">{d.what}</span>)}
            </span>
          )}
        </span>
        <span aria-hidden className="mt-1 text-gray-400">{open ? '▴' : '▾'}</span>
      </button>
      {open && (
        <div className="border-t border-gray-100 px-3 py-2">
          <Trail cameFrom={s.came_from} outside={s.outside} searched={s.searched} steps={s.steps} did={s.did} hereNow={s.here_now} pages={s.pages} />
        </div>
      )}
    </li>
  )
}

/** Their visits to our website, newest first, each opening to the pages they read. Never called "site visits": that is a visit to the
 *  project itself (owner, 29 Dec 2026). */
export function VisitTrails({ visits }: { visits: LiveStory[] }) {
  return (
    <section className="space-y-2">
      <h2 className="font-semibold">Opened our website</h2>
      <ul className="space-y-2">
        {visits.map((s, i) => <VisitEntry key={i} s={s} />)}
      </ul>
    </section>
  )
}

