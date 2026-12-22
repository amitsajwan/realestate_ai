'use client'
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Btn, ErrorBox, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { distanceText, sizesText } from '@/lib/app/nearby'
import type { Nearby, NearbyKm, NearbyProject } from '@/lib/app/types'

const RANGES: NearbyKm[] = [2, 5]

function ProjectRow({ p, onSend }: { p: NearbyProject; onSend: (p: NearbyProject) => void }) {
  const facts = [sizesText(p.bhk), p.possession, p.area].filter(Boolean).join(' · ')
  return (
    <li data-testid="nearby-row" className={`rounded-2xl border border-gray-200 p-3 ${p.sold_out ? 'bg-gray-50' : 'bg-white'}`}>
      <div className="items-start justify-between gap-2 [display:flex]">
        <div className="min-w-0">
          {/* a page of the public site: a plain link, never Next's Link (CLAUDE.md rule 10) */}
          <a href={p.url} target="_blank" rel="noopener noreferrer" className="break-words font-semibold text-blue-700 underline">{p.name}</a>
          {p.sold_out && <span className="ml-2 whitespace-nowrap rounded-full bg-gray-200 px-2 py-0.5 text-xs font-semibold text-gray-800">Sold out</span>}
        </div>
        {p.km != null && <span className="flex-none text-sm font-semibold tabular-nums text-gray-800">{distanceText(p.km)}</span>}
      </div>
      <p className="mt-0.5 text-sm font-medium text-emerald-800">{p.price_label || <span className="font-normal text-gray-600">Price not on the page</span>}</p>
      {facts && <p className="text-sm text-gray-700">{facts}</p>}
      {!p.sold_out && (
        <button type="button" onClick={() => onSend(p)} aria-label={`Send ${p.name} to buyer`}
          className="mt-1 min-h-[44px] rounded-full border border-green-700 px-4 text-sm font-semibold text-green-800 active:bg-green-50">
          Send to buyer
        </button>
      )}
    </li>
  )
}

/** Every project around the one they asked about, 2 or 5 km. Read only once the tab is opened, and once for each distance. */
export function NearbyProjects({ leadId, active, onSend }: { leadId: string; active: boolean; onSend: (p: NearbyProject) => void }) {
  const [km, setKm] = useState<NearbyKm>(2)
  const [got, setGot] = useState<Partial<Record<NearbyKm, Nearby>>>({})
  const [failed, setFailed] = useState<{ range: NearbyKm; message: string } | null>(null)
  const alive = useRef(true)
  useEffect(() => { alive.current = true; return () => { alive.current = false } }, [])

  const load = useCallback(async (range: NearbyKm) => {
    setFailed(null)
    try {
      const r = await api.getNearby(leadId, range)
      if (alive.current) setGot((g) => ({ ...g, [range]: r }))
    } catch (e) {
      if (alive.current) setFailed({ range, message: errorMessage(e) })
    }
  }, [leadId])
  const data = got[km]
  const error = failed?.range === km ? failed.message : null
  useEffect(() => {
    if (active && !data) void load(km)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [active, km, load])

  return (
    <section aria-label="Projects nearby" className="space-y-3">
      <div className="items-center justify-between gap-2 [display:flex]">
        <h2 className="min-w-0 font-semibold">Projects nearby</h2>
        <div role="group" aria-label="How far" className="flex-none rounded-full border border-gray-300 bg-white p-0.5 [display:flex]">
          {RANGES.map((r) => (
            <button key={r} type="button" aria-pressed={km === r} onClick={() => setKm(r)}
              className={`min-h-[44px] rounded-full px-4 text-sm font-semibold ${km === r ? 'bg-[#0f2340] text-white' : 'text-gray-700'}`}>{r} km</button>
          ))}
        </div>
      </div>
      {error && !data ? <ErrorBox message={error} onRetry={() => load(km)} /> : !data ? <Spinner label="Looking around" /> : !data.from ? (
        <p className="rounded-xl bg-white p-3 text-sm text-gray-700">We do not know which project or area they want yet. Add an area with Edit, and the projects around it show here.</p>
      ) : (
        <>
          <p className="text-sm text-gray-600">
            {data.items.length} within {data.km} km of {data.from.kind === 'area' ? `the middle of ${data.from.name}` : data.from.name}{data.items.length > 1 ? ', nearest first' : ''}.
          </p>
          {data.items.length === 0 && (
            <div className="space-y-2 rounded-xl bg-white p-3">
              <p className="text-sm text-gray-700">No other project {data.same_area.length ? 'whose place we have checked' : 'we know of'} within {data.km} km.</p>
              {km === 2 && <Btn variant="secondary" onClick={() => setKm(5)}>Look within 5 km</Btn>}
            </div>
          )}
          {data.items.length > 0 && <ul aria-label={`Within ${data.km} km`} className="space-y-2">{data.items.map((p) => <ProjectRow key={p.slug} p={p} onSend={onSend} />)}</ul>}
          {data.same_area.length > 0 && (
            <div className="space-y-2 pt-1">
              <h3 className="font-semibold">Also in this area</h3>
              <p className="text-sm text-gray-600">Same area, but we have not checked their exact place, so the distance is not known.</p>
              <ul aria-label="Also in this area" className="space-y-2">{data.same_area.map((p) => <ProjectRow key={p.slug} p={p} onSend={onSend} />)}</ul>
            </div>
          )}
        </>
      )}
    </section>
  )
}
