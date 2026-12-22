'use client'
import React, { useEffect, useRef, useState } from 'react'
import { API_BASE_URL } from '@/lib/config/api'
import { NEARBY_SHOWN, type NearbyList } from '@/lib/site/register'
import ProjectRow from './ProjectRow'

type Km = 2 | 5
const MORE = 12
/** Where a buyer was in the list, kept on this visit's history entry, so Back from a project returns to the row they opened. */
const KEPT = 'nearbyProjects'
interface Kept { slug: string; km: Km; shown: number; row: number }

const projects = (n: number) => `${n} ${n === 1 ? 'project' : 'projects'}`

/** What the list is, said so it never reads as every project there is: only ones with a checked position can be measured. */
export function listLine(l: NearbyList): string {
  const order = `nearest first${l.sold_out ? ', sold-out ones last' : ''}`
  if (!l.total) return `No project with a checked map position within ${l.km} km.`
  const within = `${projects(l.total)} with a checked map position within ${l.km} km in a straight line`
  if (l.km === 2 || l.count === l.total) return `${within}, ${order}.`
  return l.count ? `${within}. ${l.count === 1 ? 'This one is' : `These ${l.count} are`} 2 to 5 km away, ${order}.` : `${within}, all of them within 2 km.`
}

/**
 * "Projects near <name>": the projects within 2 km of this one, or on a tap the ones 2 to 5 km away (owner, 22 Dec 2026; reviewed for
 * UX, design and SEO the same day). The first rows come with the page, so Google and a reader with no script have them; the rest are
 * read as a buyer asks. What is on screen stays until the next list is here, so the page never jumps on a slow connection.
 */
export default function NearbyProjects({ slug, name, first, gaps = {} }: {
  slug: string; name: string; first: NearbyList
  /** "Starts ₹20 L lower than ..." by slug, for the projects the page compares prices with */
  gaps?: Record<string, string>
}) {
  const [km, setKm] = useState<Km>(first.km)
  // a page opens on 5 km only when nothing is within 2 km
  const [lists, setLists] = useState<Partial<Record<Km, NearbyList>>>(first.km === 5
    ? { 5: first, 2: { km: 2, total: 0, count: 0, sold_out: false, items: [] } } : { 2: first })
  const [shown, setShown] = useState(NEARBY_SHOWN)
  const [asking, setAsking] = useState<Km | null>(null)
  const [failed, setFailed] = useState<{ km: Km; shown: number } | null>(null)
  const latest = useRef(0)
  const section = useRef<HTMLElement>(null)
  const rows = useRef<HTMLUListElement>(null)
  const goTo = useRef<{ row: number; scroll: boolean } | null>(null)
  const list = lists[km] ?? first

  /** Show `n` rows of a list, reading what is not here yet. */
  const show = async (k: Km, n: number, then?: { row: number; scroll: boolean }) => {
    const turn = ++latest.current
    setFailed(null)
    let have = lists[k]
    if (!have || have.items.length < Math.min(n, have.count)) {
      setAsking(k)
      try {
        do {
          const skip: number = have?.items.length ?? 0
          const r = await fetch(`${API_BASE_URL}/api/v1/public/register/projects/${encodeURIComponent(slug)}/nearby?km=${k}&skip=${skip}`,
            { headers: { Accept: 'application/json' } })
          if (!r.ok) throw new Error(String(r.status))
          const got = (await r.json()) as NearbyList
          // the register can change between two reads: a project is never listed twice
          const seen = new Set(have?.items.map((x) => x.slug))
          const fresh = got.items.filter((x) => !seen.has(x.slug))
          have = { ...got, count: fresh.length ? got.count : skip, items: [...(have?.items ?? []), ...fresh] }
        } while (have.items.length < Math.min(n, have.count))
      } catch {
        if (turn === latest.current) { setAsking(null); setFailed({ km: k, shown: n }) }
        return
      }
      const got = have
      setLists((l) => ({ ...l, [k]: got }))
    }
    if (turn !== latest.current) return
    goTo.current = then ?? null
    setAsking(null)
    setKm(k)
    setShown(n)
  }

  // the keyboard goes on from the first new row, and Back to the row that was opened
  useEffect(() => {
    const to = goTo.current
    if (!to) return
    goTo.current = null
    const link = rows.current?.children[to.row]?.querySelector('a')
    if (to.scroll) link?.scrollIntoView({ block: 'center' })
    link?.focus({ preventScroll: true })
  }, [km, shown, lists])

  useEffect(() => {
    const kept = (window.history.state as Record<string, unknown> | null)?.[KEPT] as Kept | undefined
    if (kept?.slug !== slug) return
    window.history.replaceState({ ...window.history.state, [KEPT]: undefined }, '')
    void show(kept.km, kept.shown, { row: kept.row, scroll: true })
    // once, as the page opens
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const keep = (row: number) => {
    try {
      window.history.replaceState({ ...window.history.state, [KEPT]: { slug, km, shown, row } satisfies Kept }, '')
    } catch {
      /* the project still opens */
    }
  }
  const fewer = () => {
    setShown(NEARBY_SHOWN)
    section.current?.scrollIntoView({ block: 'start' })
    section.current?.querySelector('h2')?.focus({ preventScroll: true })
  }

  const items = list.items.slice(0, shown)
  const left = list.count - items.length
  const button = 'min-h-[44px] rounded-xl border bg-white px-4 text-sm font-semibold text-[#0f2340]'
  return (
    <section ref={section} id="project-nearby" aria-labelledby="nearby-title" data-testid="nearby-projects" className="scroll-mt-32">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="nearby-title" tabIndex={-1} className="text-xl font-semibold text-slate-900 outline-none">Projects near {name}</h2>
        <div role="group" aria-label="How far" className="flex rounded-full bg-slate-100 p-0.5">
          {([2, 5] as const).map((k) => {
            const on = (asking ?? km) === k
            return (
              <button key={k} type="button" aria-pressed={on} onClick={() => void show(k, NEARBY_SHOWN)}
                className={`min-h-[44px] rounded-full px-5 text-sm font-semibold focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0f2340] ${on ? 'bg-white text-[#0f2340] shadow-sm ring-1 ring-[#0f2340]' : 'text-slate-700'}`}>
                {k} km
              </button>
            )
          })}
        </div>
      </div>
      <p className="mt-2 text-sm text-slate-600" aria-live="polite">
        {asking && asking !== km ? `Finding projects within ${asking} km…` : listLine(list)}
        {!asking && shown > NEARBY_SHOWN && left > 0 ? ` Showing ${items.length} of ${list.count}.` : ''}
      </p>
      {failed && (
        <p role="alert" className="mt-2 text-slate-800">{failed.km === km ? 'The rest' : `The ${failed.km} km list`} did not load.{' '}
          <button type="button" onClick={() => void show(failed.km, failed.shown)} className="min-h-[44px] font-semibold text-[#0f2340] underline underline-offset-2">Try again</button>
        </p>
      )}
      {items.length > 0 && (
        <ul ref={rows} aria-busy={asking != null || undefined}
          className={`mt-3 grid list-none gap-2 p-0 sm:grid-cols-2 ${asking && asking !== km ? 'opacity-60' : ''}`}>
          {items.map((s, i) => <ProjectRow key={s.slug} s={s} gap={gaps[s.slug]} onOpen={() => keep(i)} />)}
        </ul>
      )}
      {(left > 0 || shown > NEARBY_SHOWN) && (
        <div className="mt-3 flex flex-wrap gap-2">
          {left > 0 && (
            <button type="button" aria-disabled={asking != null || undefined} className={`${button} border-[#0f2340]`}
              onClick={() => { if (asking == null) void show(km, items.length + MORE, { row: items.length, scroll: false }) }}>
              {asking === km ? 'Loading…' : left <= MORE ? `Show ${left} more` : `Show ${MORE} more of ${list.count}`}
            </button>
          )}
          {shown > NEARBY_SHOWN && <button type="button" onClick={fewer} className={`${button} border-slate-300`}>Show fewer</button>}
        </div>
      )}
    </section>
  )
}
