import React from 'react'
import EsriTiles from '@/components/site/EsriTiles'
import { metresAcross, tileOf, waybackLink, type EsriPair, type EsriPast } from '@/lib/site/esriPast'
import { shortMonth, type FromAboveFrame } from '@/lib/site/fromAbove'

/** "<name>, satellite and sharp, year by year": each year's Sentinel-2 picture (10 m a pixel, ours) beside Esri's sharp
 *  picture nearest its date (about 0.3 m, drawn from Esri's tiles in the reader's browser, nothing stored), the same square
 *  and the same 100 m ring, both dated (owner 2026-12-11, after sample sheets: the sharp picture shows what the blurred one
 *  is; it is never blended into ours, whose dates it would falsify). A year Esri has no picture near says so. */
export default function EsriPairs({ pairs, past, lat, lon, name }: {
  pairs: EsriPair<FromAboveFrame>[]; past: EsriPast; lat: number; lon: number; name: string
}) {
  const { zoom } = past
  const t = tileOf(lat, lon, zoom)
  const ring = (2 * 100 / metresAcross(lat, zoom)) * 100
  const sources = Array.from(new Set(pairs.map((p) => p.shot?.source).filter(Boolean)))
  const box = 'relative aspect-square w-full overflow-hidden rounded-lg border border-slate-200 bg-slate-200'
  return (
    <div className="mt-4" data-testid="esri-pairs">
      <h3 className="text-base font-semibold text-slate-900">{name}, satellite and sharp, year by year</h3>
      <p className="mt-1 text-sm text-slate-700">
        Left, our picture of each dry season (Sentinel-2, 10 m a pixel); right, the sharp picture taken nearest that date (about
        0.3 m a pixel). Same ground, the ring is 100 m around the map pin.
      </p>
      <ol className="mt-2 list-none space-y-3 p-0">
        {[...pairs].reverse().map(({ frame, shot, apart }) => (
          <li key={frame.year} className="grid grid-cols-2 gap-2" data-testid="esri-pair">
            <figure className="m-0">
              <img src={frame.src} width={frame.width} height={frame.height} loading="lazy" decoding="async"
                alt={`${name} site from space, ${shortMonth(frame.day)}, Sentinel-2: the yellow ring is 100 m around the map pin`}
                className="block aspect-square h-auto w-full rounded-lg border border-slate-200 object-cover" />
              <figcaption className="mt-1 text-xs text-slate-700">
                <span className="font-semibold text-slate-900">Jan–Mar {frame.year}</span> · satellite, 10 m
              </figcaption>
            </figure>
            <figure className="m-0">
              {shot ? (
                <div className={box} data-testid="esri-pair-sharp">
                  <EsriTiles release={shot.release} zoom={zoom} row={t.row} col={t.col} fx={t.fx} fy={t.fy}
                    alt={`${name} from above, sharp satellite picture of ${shortMonth(shot.captured)}`} />
                  <span aria-hidden="true" className="absolute rounded-full border-2 border-[#ffd200]"
                    style={{ width: `${ring}%`, height: `${ring}%`, left: `${50 - ring / 2}%`, top: `${50 - ring / 2}%` }} />
                </div>
              ) : (
                <div className={`${box} flex items-center justify-center p-3 text-center text-xs text-slate-600`}>
                  No sharp picture taken near this date
                </div>
              )}
              {shot && (
                <figcaption className="mt-1 text-xs text-slate-700">
                  <span className="font-semibold text-slate-900">{shortMonth(shot.captured)}</span> · sharp
                  {shot.res ? `, ${shot.res.toFixed(1)} m` : ''}{apart > 3 ? ` (${apart} months apart)` : ''}
                </figcaption>
              )}
            </figure>
          </li>
        ))}
      </ol>
      <p className="mt-1 text-xs text-slate-600">
        Sharp pictures: map image is the intellectual property of Esri and is used herein under license. Copyright ©{' '}
        {new Date().getFullYear()} Esri and its licensors{sources.length ? ` (imagery: ${sources.join(', ')})` : ''}. All rights
        reserved.{' '}
        <a href={waybackLink(lat, lon, zoom)} target="_blank" rel="noopener noreferrer"
          className="inline-flex min-h-[44px] items-center font-semibold underline underline-offset-2">Compare every release ↗</a>
      </p>
    </div>
  )
}
