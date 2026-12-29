import React from 'react'
import type { Abroad } from '@/lib/app/types'

/** "3:40 pm in Dubai", for each place the buyer may be in; a zone this browser does not know is left out. */
export function timesThere(a: Abroad, now: Date = new Date()): string {
  return a.zones.map((z) => {
    try {
      return `${new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true, timeZone: z.tz }).format(now)} in ${z.place}`
    } catch {
      return ''
    }
  }).filter(Boolean).join(', ')
}

/** The buyer seems to live outside India (backend tracking/abroad.py): where, what time it is there, and how we know. */
export function AbroadTag({ abroad, why = false }: { abroad?: Abroad | null; /** say how we know, where there is room */ why?: boolean }) {
  if (!abroad) return null
  const place = abroad.country === 'Abroad' ? 'Abroad' : `${abroad.sure ? 'Abroad' : 'Maybe abroad'}: ${abroad.country}`
  const times = timesThere(abroad)
  return (
    <p data-testid="abroad" title={abroad.why} className="text-xs text-gray-700">
      <span className="rounded-md bg-purple-100 px-1.5 py-0.5 font-semibold text-purple-800">{place}</span>
      {times && ` Now ${times}`}{why && ` · ${abroad.why}`}
    </p>
  )
}
