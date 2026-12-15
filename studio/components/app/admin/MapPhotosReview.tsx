'use client'
import React, { useState } from 'react'
import { mapPhotosApi, type MapPhoto, type MapPhotoList, type MapPhotoPlace } from '@/lib/app/mapPhotos'
import { errorMessage } from '@/lib/app/client'
import { useAsync } from '@/lib/app/useAsync'
import { Btn, ErrorBox, inputCls, Spinner } from '../ui'

/** Studio > Site > Google photos (backend mapphotos): every project with a found Google Maps pin offers "Photos from Google
 *  Maps" by itself (owner 2026-12-15), except a place Google calls a sales office. Here the owner looks at a project's photos and
 *  turns it off (Google's are visitors' uploads, often blurred), or shows an "office" anyway. Each visitor sees at most
 *  `session_cap` photos, the site at most `day_cap` a day (the free allowance), and robots none. */
export function MapPhotosReview() {
  const [q, setQ] = useState('')
  const [asked, setAsked] = useState('')
  const { data, error, loading, reload } = useAsync(() => mapPhotosApi.list(asked), [asked])
  const [busy, setBusy] = useState<string | null>(null)
  const [actError, setActError] = useState<string | null>(null)
  const [shown, setShown] = useState<{ regno: string; photos: MapPhoto[] } | null>(null)
  const list = data as MapPhotoList | null

  async function run(regno: string, fn: () => Promise<unknown>) {
    setBusy(regno)
    setActError(null)
    try {
      await fn()
    } catch (e) {
      setActError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }
  const look = (regno: string) => run(regno, async () => setShown({ regno, photos: await mapPhotosApi.preview(regno) }))
  const turn = (regno: string, on: boolean, force = false) => run(regno, async () => {
    await mapPhotosApi.set(regno, on, force)
    reload()
  })
  const state = (p: MapPhotoPlace) => p.on ? (p.auto ? 'On by itself' : 'On (you turned it on)')
    : p.why ? `Off by itself: ${p.why}` : 'Off (you turned it off)'

  const row = (p: MapPhotoPlace) => (
    <li key={p.regno} className="rounded-xl border border-gray-200 bg-white p-3" data-testid="map-photo-place">
      <p className="font-semibold text-gray-900">{p.project || p.place}</p>
      <p className="text-xs text-gray-500">{p.regno} · Google&apos;s place: {p.place}{p.address ? `, ${p.address}` : ''}</p>
      <p className={`mt-1 text-sm font-semibold ${p.on ? 'text-green-800' : 'text-gray-600'}`} data-testid="map-photo-state">{state(p)}</p>
      {p.place_id && (
        <a href={p.maps_url ?? `https://www.google.com/maps/place/?q=place_id:${p.place_id}`} target="_blank" rel="noopener noreferrer"
          className="inline-flex min-h-[44px] items-center text-sm font-semibold text-blue-700 underline underline-offset-2">See it on Google Maps</a>
      )}
      <div className="mt-1 grid grid-cols-2 gap-2">
        <Btn variant="secondary" onClick={() => look(p.regno)} disabled={busy === p.regno} data-testid="map-photo-look">Look at the photos</Btn>
        {p.on
          ? <Btn variant="secondary" onClick={() => turn(p.regno, false)} disabled={busy === p.regno} data-testid="map-photo-off">Turn off</Btn>
          : <Btn onClick={() => turn(p.regno, true, !!p.why)} disabled={busy === p.regno} data-testid="map-photo-on">{p.why ? 'Show anyway' : 'Show on the page'}</Btn>}
      </div>
      {shown?.regno === p.regno && (
        shown.photos.length ? (
          <ul className="mt-2 grid grid-cols-3 gap-1" data-testid="map-photo-preview">
            {shown.photos.map((ph) => (
              <li key={ph.image}>
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={ph.image} alt="" width={ph.width} height={ph.height} className="aspect-square w-full rounded object-cover" />
                <p className="truncate text-[10px] text-gray-500">{ph.authors.map((a) => a.name).join(', ')}</p>
              </li>
            ))}
          </ul>
        ) : <p className="mt-2 text-sm text-gray-600">Google has no photos of this place.</p>
      )}
    </li>
  )

  return (
    <div className="space-y-3" data-testid="map-photos">
      <p className="text-sm text-gray-600">
        Photos visitors uploaded to Google Maps, shown on a project&apos;s page below our own, with Google&apos;s credits, only when a
        visitor taps for them. Every project with a found pin shows them by itself, except a place Google calls a sales office.
        Find a project to look at its photos, and turn it off if they are poor.
      </p>
      {list && (
        <p className="text-xs text-gray-500" data-testid="map-photos-today">
          Today: {list.today} of {list.day_cap} photos from Google · each visitor sees {list.session_cap} at most · robots none
        </p>
      )}
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setAsked(q.trim()) }}>
        <input className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Project name or MahaRERA number"
          data-testid="map-photos-search" />
        <Btn type="submit" block={false}>Find</Btn>
      </form>
      {actError && <ErrorBox message={actError} />}
      {loading && !data ? <Spinner /> : error && !data ? <ErrorBox message={error} onRetry={reload} /> : (
        <>
          {asked && (
            <section>
              <h2 className="text-sm font-bold text-[#102340]">Found with a Google Maps pin</h2>
              {list?.found.length ? <ul className="mt-2 space-y-2">{list.found.map(row)}</ul>
                : <p className="mt-2 text-sm text-gray-600">No project with a pin matches &ldquo;{asked}&rdquo;.</p>}
            </section>
          )}
          <section>
            <h2 className="text-sm font-bold text-[#102340]">Decided so far</h2>
            <p className="text-xs text-gray-500">Your own on or off, and the office checks visitors&apos; first taps made.</p>
            {list?.decided.length ? <ul className="mt-2 space-y-2">{list.decided.map(row)}</ul>
              : <p className="mt-2 text-sm text-gray-600">Nothing decided yet: every project with a pin shows its photos.</p>}
          </section>
        </>
      )}
    </div>
  )
}
