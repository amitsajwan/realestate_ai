'use client'

import React, { useEffect, useState } from 'react'
import { API_BASE_URL } from '@/lib/config/api'

/** One photo as the backend passes it on from Google (backend mapphotos): a short-lived picture address, its authors, and its
 *  page on Google Maps. Nothing of it is kept, here or there. */
export interface MapPhoto {
  image: string
  width: number
  height: number
  authors: { name: string; url: string | null }[]
  maps_url: string | null
}

interface Batch {
  photos: MapPhoto[]
  next: number | null
  left: number
}

const SESSION_KEY = 'gmaps_photo_session'
/** Robots and automated browsers never see the button, so they never cost a call; the backend refuses them again. */
const ROBOT = /bot|crawler|spider|preview|facebookexternalhit|whatsapp\/|curl|python-requests|headlesschrome|lighthouse|pagespeed|ptst|gtmetrix|pingdom|uptime|phantomjs|puppeteer|playwright|selenium/i

export function looksLikeRobot(ua: string, webdriver: boolean): boolean {
  return webdriver || !ua || ROBOT.test(ua)
}

/** This visit's id: the backend shows a visit 10 photos at most, across every page. */
function sessionId(): string {
  try {
    const kept = window.sessionStorage.getItem(SESSION_KEY)
    if (kept) return kept
    const id = (crypto.randomUUID?.() ?? `${Date.now()}${Math.random()}`).replace(/[^A-Za-z0-9]/g, '').slice(0, 32)
    window.sessionStorage.setItem(SESSION_KEY, id)
    return id
  } catch {
    return 'nostorage' + Math.floor(Math.random() * 1e9)
  }
}

function query(regnos: string[]): string {
  return regnos.map((r) => 'regno=' + encodeURIComponent(r)).join('&')
}

/** "Photos from Google Maps" (owner 2026-12-14): under our own pictures, for a project the owner turned on in Studio. Nothing is
 *  asked of Google until a person taps, since every photo is billed; Google's terms want each photo credited to its authors,
 *  linked to Google Maps, and kept apart from our own pictures, so it sits in its own box with Google Maps named as the source. */
export default function GoogleMapsPhotos({ regnos, name }: { regnos: string[]; name: string }) {
  const [offered, setOffered] = useState(false)
  const [photos, setPhotos] = useState<MapPhoto[]>([])
  const [next, setNext] = useState<number | null>(0)
  const [busy, setBusy] = useState(false)
  const [spent, setSpent] = useState(false)
  const key = regnos.join(',')

  useEffect(() => {
    if (!regnos.length || looksLikeRobot(navigator.userAgent, !!navigator.webdriver)) return
    let alive = true
    fetch(`${API_BASE_URL}/api/v1/public/map-photos/shown?${query(regnos)}`, { headers: { Accept: 'application/json' } })
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => { if (alive && d?.on) setOffered(true) })
      .catch(() => {})
    return () => { alive = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  async function load() {
    if (busy || next === null) return
    setBusy(true)
    try {
      const r = await fetch(`${API_BASE_URL}/api/v1/public/map-photos?${query(regnos)}&session=${encodeURIComponent(sessionId())}&start=${next}`,
        { headers: { Accept: 'application/json' } })
      const d: Batch | null = r.ok ? await r.json() : null
      if (!d || !d.photos.length) {
        if (!photos.length) setOffered(false)   // Google failed or the visit's photos are spent: no empty box
        else setSpent(true)
        setNext(null)
        return
      }
      setPhotos((have) => [...have, ...d.photos])
      setNext(d.next)
      if (d.next === null && d.left <= 0) setSpent(true)
    } catch {
      if (!photos.length) setOffered(false)
      setNext(null)
    } finally {
      setBusy(false)
    }
  }

  if (!offered) return null
  return (
    <section aria-labelledby="gmaps-photos-title" data-testid="google-maps-photos"
      className="mt-6 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-4">
      <h2 id="gmaps-photos-title" className="text-lg font-bold text-slate-900">Photos from Google Maps</h2>
      <p className="mt-1 text-sm text-slate-600">
        Taken by visitors and shared on Google Maps, not by Avasetu or the builder. They may be old or show the sales office.
      </p>
      {photos.length > 0 && (
        <ul className="mt-3 grid list-none grid-cols-1 gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
          {photos.map((ph, i) => (
            <li key={ph.image} className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={ph.image} alt={`${name}, photo ${i + 1} from Google Maps`} width={ph.width} height={ph.height}
                loading="lazy" decoding="async" referrerPolicy="no-referrer" className="aspect-[4/3] w-full object-cover" />
              <p className="px-3 pt-2 text-xs text-slate-700">
                Photo:{' '}
                {ph.authors.length ? ph.authors.map((a, j) => (
                  <React.Fragment key={a.name + j}>
                    {j > 0 && ', '}
                    {a.url ? <a href={a.url} target="_blank" rel="noopener noreferrer nofollow" className="underline">{a.name}</a> : a.name}
                  </React.Fragment>
                )) : 'a Google Maps user'}
              </p>
              <p className="flex items-center justify-between px-3 pb-2 text-xs">
                <span className="font-semibold text-slate-600">Google Maps</span>
                {ph.maps_url && (
                  <a href={ph.maps_url} target="_blank" rel="noopener noreferrer nofollow"
                    className="inline-flex min-h-[44px] items-center font-semibold text-[var(--site-primary,#0f2340)] underline underline-offset-2">
                    View on Google Maps
                  </a>
                )}
              </p>
            </li>
          ))}
        </ul>
      )}
      {next !== null && (
        <button type="button" onClick={load} disabled={busy} data-testid="google-maps-photos-load"
          className="mt-3 inline-flex min-h-[48px] items-center rounded-full border border-slate-400 bg-white px-5 font-semibold text-slate-900 disabled:opacity-60">
          {busy ? 'Loading…' : photos.length ? 'More photos' : 'See photos from Google Maps'}
        </button>
      )}
      {spent && <p className="mt-2 text-xs text-slate-500">That is all the Google Maps photos for this visit.</p>}
    </section>
  )
}
