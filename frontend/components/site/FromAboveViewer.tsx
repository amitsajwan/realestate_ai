'use client'

import React, { useState } from 'react'
import EsriTiles from '@/components/site/EsriTiles'
import { metresAcross, tileOf, waybackLink, type EsriPair, type EsriPast } from '@/lib/site/esriPast'
import { shortMonth, type FromAboveFrame } from '@/lib/site/fromAbove'

type Tab = 'sharp' | 'google' | 'ours'

/** One picture box for a site from above, instead of a long list of them (owner 2026-12-11: "make satellite full block look
 *  good ... you decide best for users"). Three tabs over the same square and 100 m ring:
 *  - Sharp (the default): Esri's picture nearest the chosen year, about 0.3 m a pixel, dated, drawn from Esri's tiles in the
 *    reader's browser; our 10 m picture of the same year sits small in its corner, where its blur does not jar.
 *  - Google live: Google's embed, made on the first tap only (it has no date, and a blank frame cost a screen of page).
 *  - Satellite 10 m: our own Sentinel-2 picture of the year, shown no wider than it reads well.
 *  Year chips switch both pictures. Nothing is blended: each picture keeps its own date (a sharp picture painted onto ours
 *  would show another year's ground). The server's HTML carries the newest year's pictures and their alt text. */
export default function FromAboveViewer({ pairs, past, lat, lon, name, googleSrc }: {
  pairs: EsriPair<FromAboveFrame>[]; past: EsriPast; lat: number; lon: number; name: string; googleSrc: string | null
}) {
  const years = pairs.map((p) => p.frame.year)
  const [year, setYear] = useState(years[years.length - 1])
  const [tab, setTab] = useState<Tab>('sharp')
  const [googleOpened, setGoogleOpened] = useState(false)
  const pair = pairs.find((p) => p.frame.year === year) ?? pairs[pairs.length - 1]
  const { frame, shot, apart } = pair
  const { zoom } = past
  const t = tileOf(lat, lon, zoom)
  const ring = (2 * 100 / metresAcross(lat, zoom)) * 100
  const tabs: Array<[Tab, string]> = [['sharp', 'Sharp'], ...(googleSrc ? [['google', 'Google live'] as [Tab, string]] : []),
    ['ours', 'Satellite 10 m']]
  const pick = (next: Tab) => {
    if (next === 'google') setGoogleOpened(true)
    setTab(next)
  }
  const sources = Array.from(new Set(pairs.map((p) => p.shot?.source).filter(Boolean)))
  const ringMark = (
    <span aria-hidden="true" className="pointer-events-none absolute rounded-full border-2 border-[#ffd200]"
      style={{ width: `${ring}%`, height: `${ring}%`, left: `${50 - ring / 2}%`, top: `${50 - ring / 2}%` }} />
  )
  const said = tab === 'sharp'
    ? shot
      ? `Sharp picture of ${shortMonth(shot.captured)}${shot.res ? `, about ${shot.res.toFixed(1)} m a pixel` : ''}${apart > 3 ? `, ${apart} months from our Jan–Mar ${year} picture` : ''}. Inset: our satellite picture of Jan–Mar ${year}, 10 m a pixel.`
      : `No sharp picture was taken near Jan–Mar ${year}. Choose another year, or see our satellite picture of it.`
    : tab === 'google'
      ? 'Google satellite, centred on the map pin. Google does not date its picture, and it can be a year or more old.'
      : `Our satellite picture of Jan–Mar ${year} (Sentinel-2, 10 m a pixel): it shows the ground changing, not the towers themselves.`

  return (
    <div className="mt-3" data-testid="from-above-viewer" data-dock-clear="">
      <div role="tablist" aria-label={`${name} from above: picture`} className="flex gap-1 rounded-lg bg-slate-100 p-1">
        {tabs.map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => pick(id)} data-testid={`viewer-tab-${id}`}
            className={`min-h-[40px] flex-1 rounded-md px-2 text-sm font-semibold ${tab === id ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-600'}`}>
            {label}
          </button>
        ))}
      </div>
      <div className="mx-auto mt-2 max-w-xl">
        {tab === 'sharp' && (
          <div className="relative aspect-square w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-200" data-testid="viewer-sharp">
            {shot ? (
              <EsriTiles key={shot.release} release={shot.release} zoom={zoom} row={t.row} col={t.col} fx={t.fx} fy={t.fy}
                alt={`${name} from above, sharp satellite picture of ${shortMonth(shot.captured)}`} />
            ) : (
              <div className="flex h-full items-center justify-center p-6 text-center text-sm text-slate-600">
                No sharp picture taken near Jan–Mar {year}
              </div>
            )}
            {shot && ringMark}
            <span className="absolute left-2 top-2 rounded bg-black/65 px-2 py-0.5 text-xs font-semibold text-white">
              {shot ? shortMonth(shot.captured) : `Jan–Mar ${year}`}
            </span>
            {/* our 10 m picture of the same year, small, so the two can be read together */}
            <figure className="absolute bottom-2 right-2 m-0 w-[30%] overflow-hidden rounded-md border-2 border-white shadow-lg" data-testid="viewer-inset">
              <img src={frame.src} width={frame.width} height={frame.height} loading="lazy" decoding="async"
                alt={`${name} site from space, Jan–Mar ${year}, Sentinel-2: the yellow ring is 100 m around the map pin`}
                className="block h-auto w-full" />
              <figcaption className="bg-black/65 px-1 py-0.5 text-center text-[10px] font-semibold text-white">10 m · {year}</figcaption>
            </figure>
          </div>
        )}
        {tab === 'google' && googleSrc && googleOpened && (
          <iframe title={`${name} today, Google satellite view`} src={googleSrc} loading="lazy" referrerPolicy="no-referrer-when-downgrade"
            allowFullScreen className="aspect-square w-full rounded-lg border border-slate-200" data-testid="viewer-google" />
        )}
        {tab === 'ours' && (
          <figure className="relative m-0 mx-auto max-w-xs" data-testid="viewer-ours">
            <img src={frame.src} width={frame.width} height={frame.height} loading="lazy" decoding="async"
              alt={`${name} site from space, Jan–Mar ${year}, Sentinel-2: the yellow ring is 100 m around the map pin`}
              className="block h-auto w-full rounded-lg border border-slate-200" />
            <span className="absolute left-2 top-2 rounded bg-black/65 px-2 py-0.5 text-xs font-semibold text-white">Jan–Mar {year}</span>
          </figure>
        )}
        {tab !== 'google' && (
          <div className="mt-2 flex flex-wrap justify-center gap-1.5" role="group" aria-label="Year">
            {years.map((y) => (
              <button key={y} type="button" onClick={() => setYear(y)} aria-pressed={y === year} data-testid={`viewer-year-${y}`}
                className={`min-h-[40px] min-w-[64px] rounded-full border px-3 text-sm font-semibold ${y === year ? 'border-slate-900 bg-slate-900 text-white' : 'border-slate-300 bg-white text-slate-700'}`}>
                {y}
              </button>
            ))}
          </div>
        )}
        <p className="mt-2 text-xs text-slate-600" data-testid="viewer-said">{said}</p>
        {tab === 'sharp' && (
          <p className="mt-1 text-[11px] leading-snug text-slate-500">
            Sharp pictures: map image is the intellectual property of Esri and is used herein under license. Copyright ©{' '}
            {new Date().getFullYear()} Esri and its licensors{sources.length ? ` (imagery: ${sources.join(', ')})` : ''}. All rights
            reserved.{' '}
            <a href={waybackLink(lat, lon, zoom)} target="_blank" rel="noopener noreferrer"
              className="inline-flex min-h-[44px] items-center font-semibold underline underline-offset-2">Compare every release ↗</a>
          </p>
        )}
      </div>
    </div>
  )
}
