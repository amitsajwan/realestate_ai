'use client'

import React, { useEffect, useRef, useState } from 'react'
import { formatDay } from '@/lib/site/projects'
import type { ProfilePicture } from '@/lib/site/profile'
import { isSiteGroup, planGroup, type PlanGroup } from '@/lib/site/floorPlans'
import { DrawingCard, type Drawing } from '@/components/site/Plans3D'

/** A project's floor plans: a chip per home type, one card a screen on a phone (swiped, CSS scroll-snap) and two a row on a desktop,
 *  each home's plans together with our 3D drawing after them, the master and site plans last and wide. Tapping a plan opens it full
 *  screen with zoom. Every card is in the HTML, so the plans are readable and searchable without a script; the full-size picture
 *  loads only when a plan is opened (docs/plan/project-pages.md, "Floor plans"). */
type Card = { group: PlanGroup; key: string } & ({ plan: ProfilePicture; drawing?: undefined } | { drawing: Drawing; plan?: undefined })

/** "Sample Homes 2 BHK floor plan, 680 sq ft, Tower A": what image search reads, from what the plan itself says. */
export function altOf(p: ProfilePicture, name: string): string {
  const said = p.alt?.trim()
  if (!said) return `${name} floor plan`
  return said.toLowerCase().includes(name.toLowerCase()) ? said : `${name} ${/^[A-Z][a-z]/.test(said) ? said[0].toLowerCase() + said.slice(1) : said}`
}

export default function FloorPlans({ plans, drawings = [], name }: { plans: ProfilePicture[]; drawings?: Drawing[]; name: string }) {
  const [only, setOnly] = useState<string | null>(null)
  const [open, setOpen] = useState<ProfilePicture | null>(null)
  const row = useRef<HTMLUListElement>(null)
  const cards: Card[] = [
    ...plans.map((plan) => ({ plan, group: planGroup(plan), key: plan.url })),
    // a drawing says the plan it was made from in its label, so it lands after the plans of the same home
    ...drawings.map((drawing) => ({ drawing, group: planGroup({ alt: drawing.label, photo_kind: 'floor_plan' }), key: drawing.url })),
  ].map((c, i) => ({ c, i })).sort((a, b) => a.c.group.order - b.c.group.order || a.i - b.i).map((x) => x.c as Card)
  const groups = cards.map((c) => c.group).filter((g, i, all) => all.findIndex((x) => x.key === g.key) === i)
  const shown = cards.filter((c) => !only || c.group.key === only)
  const pick = (key: string | null) => {
    setOnly(key)
    if (row.current) row.current.scrollLeft = 0
  }
  const chip = (key: string | null, label: string) => (
    <button key={key ?? 'all'} type="button" aria-pressed={only === key} onClick={() => pick(key)}
      className={`min-h-[44px] shrink-0 rounded-full border px-4 text-sm font-semibold ${only === key
        ? 'border-[var(--site-primary,#0f2340)] bg-[var(--site-primary,#0f2340)] text-white' : 'border-slate-300 bg-white text-slate-800'}`}>{label}</button>
  )
  return (
    <>
      {groups.length > 1 && (
        <div role="group" aria-label="Show plans of" className="-mx-4 mt-3 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0" data-testid="plan-chips">
          {chip(null, 'All')}
          {groups.map((g) => chip(g.key, g.label))}
        </div>
      )}
      <ul ref={row} data-testid="plan-cards"
        className="-mx-4 mt-3 flex list-none snap-x snap-mandatory items-start gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:grid sm:grid-cols-2 sm:gap-4 sm:overflow-visible sm:px-0">
        {shown.map((c) => (
          <li key={c.key} className={`${shown.length > 1 ? 'w-[92%]' : 'w-full'} shrink-0 snap-start sm:w-auto ${isSiteGroup(c.group) ? 'sm:col-span-2' : ''}`}>
            {c.drawing ? <DrawingCard i={c.drawing} name={name} /> : <PlanCard p={c.plan} name={name} wide={isSiteGroup(c.group)} onOpen={() => setOpen(c.plan)} />}
          </li>
        ))}
      </ul>
      {open && <Viewer p={open} name={name} onClose={() => setOpen(null)} />}
    </>
  )
}

function PlanCard({ p, name, wide, onOpen }: { p: ProfilePicture; name: string; wide: boolean; onOpen: () => void }) {
  const label = p.label?.trim() || p.alt?.trim() || `${name} floor plan`
  return (
    <figure className="m-0 overflow-hidden rounded-2xl border border-slate-200 bg-white" data-testid="plan-card">
      {/* a link to the full picture until the script is ready, the viewer after */}
      <a href={p.url} onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onOpen() } }} aria-label={`Open full screen: ${label}`}
        className={`relative block bg-white ${wide ? 'aspect-[16/10]' : 'aspect-[4/3]'}`}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={p.small_url || p.url} alt={altOf(p, name)} width={p.width ?? undefined} height={p.height ?? undefined}
          loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-contain" />
        <span aria-hidden className="absolute bottom-2 right-2 rounded-full bg-slate-900/80 px-3 py-1 text-xs font-semibold text-white">Tap to zoom</span>
      </a>
      <figcaption className="border-t border-slate-100 p-3">
        <p className="font-semibold text-slate-900">{label}</p>
        {p.regno_part && <p className="mt-0.5 text-xs text-slate-600">For MahaRERA registration {p.regno_part}, one part of this project.</p>}
        {p.credit && <p className="mt-0.5 text-xs text-slate-600">{p.source_url
          ? <a href={p.source_url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2">Plan: {p.credit}</a> : `Plan: ${p.credit}`}</p>}
        {p.found_at && <p className="mt-0.5 text-xs text-slate-600">Source checked {formatDay(p.found_at)}{p.site ? ` · ${p.site}` : ''}</p>}
      </figcaption>
    </figure>
  )
}

const MAX_ZOOM = 4

/** One plan full screen: pinch or the buttons zoom it, a finger pans it, Esc or Close shuts it. */
export function Viewer({ p, name, onClose }: { p: ProfilePicture; name: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const area = useRef<HTMLDivElement>(null)
  const [zoom, setZoom] = useState(1)
  const now = useRef(1)
  now.current = zoom
  useEffect(() => {
    const d = dialog.current
    if (d && !d.open) {
      if (d.showModal) d.showModal()
      else d.setAttribute('open', '')
    }
  }, [])
  useEffect(() => {
    const el = area.current
    if (!el) return
    let from: { gap: number; zoom: number } | null = null
    const gap = (t: TouchList) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY)
    const start = (e: TouchEvent) => { from = e.touches.length === 2 ? { gap: gap(e.touches) || 1, zoom: now.current } : null }
    const move = (e: TouchEvent) => {
      if (!from || e.touches.length !== 2) return
      e.preventDefault()   // else the browser zooms the whole page, which stays zoomed after the plan is closed
      setZoom(Math.min(MAX_ZOOM, Math.max(1, from.zoom * (gap(e.touches) / from.gap))))
    }
    el.addEventListener('touchstart', start, { passive: true })
    el.addEventListener('touchmove', move, { passive: false })
    return () => { el.removeEventListener('touchstart', start); el.removeEventListener('touchmove', move) }
  }, [])
  // zooming grows the picture from what is in the middle of the screen, not from its corner
  const last = useRef(1)
  useEffect(() => {
    const el = area.current
    if (!el) return
    const by = zoom / last.current
    last.current = zoom
    el.scrollLeft = (el.scrollLeft + el.clientWidth / 2) * by - el.clientWidth / 2
    el.scrollTop = (el.scrollTop + el.clientHeight / 2) * by - el.clientHeight / 2
  }, [zoom])
  const label = p.label?.trim() || p.alt?.trim() || 'Floor plan'
  const button = 'min-h-[44px] min-w-[44px] rounded-full border border-slate-300 bg-white px-4 text-base font-semibold text-slate-900 disabled:opacity-40'
  return (
    // not `inset-0`: the phone CSS pads every "fixed inset-0" box by 16 px
    <dialog ref={dialog} onClose={onClose} aria-label={`${label}, ${name}`} data-testid="plan-viewer"
      className="fixed left-0 top-0 m-0 h-dvh max-h-none w-screen max-w-none flex-col bg-white p-0 open:flex">
      <div className="flex items-center gap-2 border-b border-slate-200 p-2">
        <p className="min-w-0 flex-1 truncate pl-2 font-semibold text-slate-900">{label}</p>
        <button type="button" className={button} aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom((z) => Math.max(1, z - 1))}>−</button>
        <button type="button" className={button} aria-label="Zoom in" disabled={zoom >= MAX_ZOOM} onClick={() => setZoom((z) => Math.min(MAX_ZOOM, z + 1))}>+</button>
        <button type="button" className={button} autoFocus onClick={onClose}>Close</button>
      </div>
      <div ref={area} className="min-h-0 flex-1 overflow-auto overscroll-contain" style={{ touchAction: 'pan-x pan-y' }}>
        {/* the site's phone CSS animates every change (0.2 s): the picture must be its new size at once, or it cannot be kept centred */}
        <div style={{ width: `${zoom * 100}%`, height: `${zoom * 100}%`, transition: 'none' }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={p.url} alt={altOf(p, name)} className="h-full w-full object-contain" />
        </div>
      </div>
    </dialog>
  )
}
