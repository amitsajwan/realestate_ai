'use client'

import React, { useState } from 'react'
import EsriTiles from '@/components/site/EsriTiles'
import { mapsEmbedKey, sendFeature } from '@/components/site/mapsEmbed'
import { metresAcross, tileOf } from '@/lib/site/esriPast'
import { shortMonth } from '@/lib/site/fromAbove'
import type { LaunchSite as Site } from '@/lib/site/launch'

const ZOOM = 17
type Kind = 'roadmap' | 'satellite'

/** The map with no marker on it: the area, for a page that must not point at a sales office. */
export function areaSrc(lat: number, lon: number, kind: Kind, key = mapsEmbedKey()): string {
  if (key) return `https://www.google.com/maps/embed/v1/view?key=${key}&center=${lat},${lon}&zoom=${kind === 'satellite' ? 16 : 14}&maptype=${kind}`
  return googleSrc(lat, lon, kind, '').replace(/&marker=.*$/, '')
}

/** Google's own map with its marker on the place, or the OpenStreetMap one where there is no embed key (local work). */
export function googleSrc(lat: number, lon: number, kind: Kind, key = mapsEmbedKey()): string {
  if (key) return `https://www.google.com/maps/embed/v1/place?key=${key}&q=${lat},${lon}&zoom=${kind === 'satellite' ? 17 : 15}&maptype=${kind}`
  return `https://www.openstreetmap.org/export/embed.html?bbox=${lon - 0.012},${lat - 0.009},${lon + 0.012},${lat + 0.009}&layer=mapnik&marker=${lat},${lon}`
}

/** Where the launch is: the ground from above, one dated picture a year, and Google's map. The pin is the sales office's own
 *  place on Google, so it is called that and no boundary is drawn: nobody has published one. Google's frame waits for a tap, as
 *  on the project pages: its load is billed and heavy. `office` is off before registration: the page then shows
 *  the area alone, with no pin, address or directions, so nobody is sent to the sales office. */
export default function LaunchSite({ site, name, office = true }: { site: Site; name: string; office?: boolean }) {
  const [at, setAt] = useState(site.shots.length - 1)
  const [kind, setKind] = useState<Kind | null>(null)
  const shot = site.shots[at]
  const tile = tileOf(site.lat, site.lon, ZOOM)
  const across = Math.round(metresAcross(site.lat, ZOOM) / 10) * 10
  const pill = (on: boolean) => 'min-h-[44px] rounded-full border px-4 text-sm font-semibold ' + (on ? 'border-[#0f4a3c] bg-[#0f4a3c] text-white' : 'border-slate-300 bg-white text-slate-800')
  const open = (k: Kind) => { setKind(k); if (k === 'satellite') sendFeature('satellite_open') }
  return (
    <div className="mt-8 grid gap-10 lg:grid-cols-2" data-testid="launch-site">
      <div>
        <h3 className="text-xl font-bold">The ground, year by year</h3>
        <div role="group" aria-label="Picture taken" className="mt-3 flex flex-wrap gap-2">
          {site.shots.map((s, i) => (
            <button key={s.release} type="button" aria-pressed={i === at} onClick={() => setAt(i)} className={pill(i === at)}>{shortMonth(s.captured)}</button>
          ))}
        </div>
        <figure className="m-0 mt-3">
          <div className="relative aspect-square overflow-hidden rounded-2xl bg-slate-200">
            <EsriTiles key={shot.release} release={shot.release} zoom={ZOOM} row={tile.row} col={tile.col} fx={tile.fx} fy={tile.fy}
              alt={`Satellite picture ${office ? `around the ${name} experience centre` : 'of Upper Kharadi'}, ${shortMonth(shot.captured)}`} />
            {office && <><span aria-hidden="true" className="absolute left-1/2 top-1/2 h-5 w-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-4 border-white bg-[#d92d20] shadow" />
            <span className="absolute left-1/2 top-1/2 mt-4 -translate-x-1/2 whitespace-nowrap rounded bg-white px-2 py-1 text-sm font-semibold text-[#0b2f26] shadow">Experience centre</span></>}
          </div>
          <figcaption className="mt-2 text-sm text-slate-600">
            About {across} m across. {office ? <>The pin is the sales office, not the edge of the project&apos;s land.</> : 'It shows the area, not the project\'s land.'} Map image is the
            intellectual property of Esri and is used herein under license. Copyright © {new Date().getFullYear()} Esri and its licensors (imagery:{' '}
            {[...new Set(site.shots.map((s) => s.source))].join(', ')}). All rights reserved.
          </figcaption>
        </figure>
      </div>
      <div>
        <h3 className="text-xl font-bold">On the map</h3>
        <div role="group" aria-label="Map type" className="mt-3 flex flex-wrap gap-2">
          <button type="button" aria-pressed={kind === 'roadmap'} onClick={() => open('roadmap')} className={pill(kind === 'roadmap')}>Map</button>
          {mapsEmbedKey() && <button type="button" aria-pressed={kind === 'satellite'} onClick={() => open('satellite')} className={pill(kind === 'satellite')}>Satellite</button>}
        </div>
        {kind ? (
          <iframe key={kind} title={office ? `Map of the ${name} experience centre` : 'Map of Upper Kharadi'} src={(office ? googleSrc : areaSrc)(site.lat, site.lon, kind)} loading="lazy"
            referrerPolicy="no-referrer-when-downgrade" className="mt-3 h-80 w-full rounded-2xl border border-slate-200" />
        ) : (
          <button type="button" onClick={() => open('roadmap')} className="mt-3 flex h-80 w-full items-center justify-center rounded-2xl bg-[#eef4ef] text-lg font-bold text-[#0f4a3c]">
            Tap to open the map
          </button>
        )}
        {office && <a href={site.mapsUrl} target="_blank" rel="noopener noreferrer" className="mt-4 inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#0f4a3c] px-6 font-bold text-white no-underline">
          Directions in Google Maps
        </a>}
        {office && <><p className="mt-4 text-slate-700">{site.near}</p>
        <p className="mt-2 text-sm text-slate-600">Plus code {site.plusCode}. Distances are in a straight line.</p></>}
      </div>
    </div>
  )
}
