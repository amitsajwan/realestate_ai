'use client'

import React, { useState } from 'react'
import { MapTypeSwitch, mapsEmbedKey, satelliteSrc, sendFeature, type MapMode } from './mapsEmbed'

/** Map / Satellite tab switch shown when the project has a checked position and the Maps Embed key is set.
 *  The satellite frame is never created until the user first taps Satellite, so non-tappers pay no Google cost. */
export default function LocationMapSwitch({
  lat, lon, shown, osmSrc, osmLink, picture = null,
}: {
  /** the street-map picture of the pin (backend areastats/locmap.py), the first state: a picture, not a frame */
  picture?: { url: string; width?: number | null; height?: number | null } | null
  lat: number
  lon: number
  shown: string
  osmSrc: string
  osmLink: string
}) {
  const embedKey = mapsEmbedKey()
  // null until the visitor taps: the live map is not created before, its frame and tiles were the page's heaviest request
  const [mode, setMode] = useState<MapMode | null>(null)
  const [satCreated, setSatCreated] = useState(false)

  const frame = (title: string, src: string, hide: boolean, testId?: string) => (
    <iframe title={title} src={src} loading="lazy" referrerPolicy="no-referrer-when-downgrade" data-testid={testId}
      className={'mt-3 h-64 w-full rounded-xl border border-slate-200 sm:h-80' + (hide ? ' hidden' : '')} />
  )

  if (!mode) {
    return (
      <button type="button" onClick={() => setMode('map')} data-testid="map-tap"
        // with a picture the label sits at the bottom, clear of the pin in the middle; with none there is no empty grey box to fill
        className={'relative mt-3 flex w-full justify-center overflow-hidden rounded-xl bg-slate-200 ' + (picture ? 'h-40 items-end pb-3 sm:h-56' : 'items-center py-3')}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {picture && <img src={picture.url} alt={`Street map around ${shown}`} width={picture.width ?? 640} height={picture.height ?? 360} className="absolute inset-0 h-full w-full object-cover" />}
        <span className="relative rounded-full bg-white px-4 py-2 text-sm font-bold text-[#0f2340] shadow">Tap to open the map</span>
      </button>
    )
  }

  if (!embedKey) return frame(`Map around ${shown}`, osmSrc, false)

  const satSrc = satelliteSrc(embedKey, lat, lon, 17)

  function switchToSat() {
    if (!satCreated) setSatCreated(true)
    setMode('satellite')
    sendFeature('satellite_open')
  }

  return (
    <>
      <MapTypeSwitch mode={mode} onMap={() => setMode('map')} onSatellite={switchToSat} />
      {frame(`Map around ${shown}`, osmSrc, mode === 'satellite')}
      {satCreated && frame(`Satellite view of ${shown}`, satSrc, mode === 'map', 'satellite-frame')}
      {mode === 'satellite' && (
        <p className="mt-2 text-xs text-slate-500" data-testid="satellite-note">
          {"Google’s satellite picture of the checked position. It can be months or years old, so a site being built may look emptier than it is today."}
        </p>
      )}
    </>
  )
}
