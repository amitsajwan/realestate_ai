'use client'
import React, { useRef, useState } from 'react'
import Link from 'next/link'
import { API_BASE_URL } from '@/lib/config/api'
import { formatPrice } from '@/lib/site/format'
import { projectPath } from '@/lib/site/paths'
import type { NearbyList, NearbyProject } from '@/lib/site/register'

type Km = 2 | 5
const SHOWN = 6

export function howFar(km: number): string {
  return km < 0.1 ? 'under 100 m' : km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`
}

/**
 * "Projects near <name>": every project within 2 km or 5 km of this one, nearest first (owner, 22 Dec 2026). The nearest within
 * 2 km come with the page, so Google and a reader with no script have them; 5 km and the rest are read when a buyer asks. Measured
 * in a straight line between two checked positions (backend areastats/around.py), so a project we could not place is not here:
 * the area's own list under this one still names it.
 */
export default function NearbyProjects({ slug, name, first, gaps = {} }: {
  slug: string; name: string; first: NearbyList
  /** "Starts ₹20 L lower than ..." by slug, for the projects the page compares prices with */
  gaps?: Record<string, string>
}) {
  const [km, setKm] = useState<Km>(2)
  const [lists, setLists] = useState<Partial<Record<Km, NearbyList>>>({ 2: first })
  const [all, setAll] = useState(false)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const wanted = useRef<Km>(2)
  const list = lists[km]

  const read = async (k: Km) => {
    setBusy(true)
    setFailed(false)
    try {
      const r = await fetch(`${API_BASE_URL}/api/v1/public/register/projects/${encodeURIComponent(slug)}/nearby?km=${k}`, { headers: { Accept: 'application/json' } })
      if (!r.ok) throw new Error(String(r.status))
      const got = (await r.json()) as NearbyList
      setLists((l) => ({ ...l, [k]: got }))
      return true
    } catch {
      if (wanted.current === k) setFailed(true)
      return false
    } finally {
      if (wanted.current === k) setBusy(false)
    }
  }
  const pick = (k: Km) => {
    wanted.current = k
    setKm(k)
    setAll(false)
    setBusy(false)
    setFailed(false)
    if (!lists[k]) void read(k)
  }
  const showAll = async () => {
    if (!list || list.items.length >= list.total || (await read(km))) setAll(true)
  }

  const items = list ? (all ? list.items : list.items.slice(0, SHOWN)) : []
  return (
    <section id="project-nearby" aria-labelledby="nearby-title" data-testid="nearby-projects" className="scroll-mt-32">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="nearby-title" className="text-xl font-semibold text-slate-900">Projects near {name}</h2>
        <div role="group" aria-label="How far" className="flex rounded-full border border-slate-300 bg-white p-1">
          {([2, 5] as const).map((k) => (
            <button key={k} type="button" aria-pressed={km === k} onClick={() => pick(k)}
              className={`min-h-[44px] rounded-full px-5 text-sm font-semibold ${km === k ? 'bg-[#0f2340] text-white' : 'text-[#0f2340]'}`}>
              {k} km
            </button>
          ))}
        </div>
      </div>
      <p className="mt-1 text-sm text-slate-600" aria-live="polite">
        {list ? (list.total ? `${list.total} ${list.total === 1 ? 'project' : 'projects'} within ${km} km in a straight line, nearest first.`
          : `No other project we could place on the map within ${km} km.${km === 2 ? ' Try 5 km.' : ''}`)
          : failed ? '' : 'Finding projects…'}
      </p>
      {items.length > 0 && (
        <ul className="mt-3 grid list-none gap-2 p-0 sm:grid-cols-2">
          {items.map((s) => <Row key={s.slug} s={s} gap={gaps[s.slug]} />)}
        </ul>
      )}
      {failed && (
        <p role="alert" className="mt-3 text-slate-800">The list did not load.{' '}
          <button type="button" onClick={() => (list ? void showAll() : void read(km))} className="min-h-[44px] font-semibold text-[#0f2340] underline underline-offset-2">Try again</button>
        </p>
      )}
      {list && !all && !failed && list.total > items.length && (
        <button type="button" disabled={busy} onClick={() => void showAll()}
          className="mt-3 min-h-[44px] rounded-xl border border-[#0f2340] bg-white px-4 text-sm font-semibold text-[#0f2340]">
          {busy ? 'Loading…' : `Show all ${list.total}`}
        </button>
      )}
    </section>
  )
}

function Row({ s, gap }: { s: NearbyProject; gap?: string }) {
  const line = [s.bhk, s.price_from ? `from ${formatPrice(s.price_from)}${s.price_all_in == null ? '' : s.price_all_in ? ' all in' : ' + taxes'}` : null,
    s.possession ? `possession ${s.possession}` : null].filter(Boolean).join(' · ')
  return (
    <li>
      <Link href={projectPath(s)} prefetch={false} className="block min-h-[44px] rounded-xl border border-slate-200 bg-white px-3 py-2 no-underline hover:border-[#0f2340]">
        <span className="flex items-baseline justify-between gap-3">
          <span className="font-semibold text-[#0f2340]">{s.name}</span>
          <span className="shrink-0 text-sm font-semibold text-slate-700">{howFar(s.km)}</span>
        </span>
        <span className="block text-sm text-slate-600">{[s.sold_out ? 'Sold out' : null, s.area, line].filter(Boolean).join(' · ')}</span>
        {gap && !s.sold_out && <span className="block text-xs font-semibold text-slate-700" data-testid="price-gap">{gap}</span>}
      </Link>
    </li>
  )
}
