'use client'

import React, { useState } from 'react'
import type { FromAboveFrame } from '@/lib/site/fromAbove'

/** A site's first and newest year from space, one over the other, with a slider to wipe between them (audit 2026-12-11).
 *  The pictures are the timeline's own yearly frames (fromAbove.frames); nothing is drawn in. Without script it shows the
 *  newest year with the oldest beside it as the left half. */
export default function ThenNowSlider({ then, now, name }: { then: FromAboveFrame; now: FromAboveFrame; name: string }) {
  const [pos, setPos] = useState(50)
  return (
    <figure className="m-0" data-testid="then-now">
      <div className="relative overflow-hidden rounded-xl border border-slate-200 bg-slate-900" style={{ aspectRatio: `${now.width} / ${now.height}` }}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={now.src} alt={`${name} from space, ${now.year}`} width={now.width} height={now.height} loading="lazy"
          className="absolute inset-0 h-full w-full object-cover" />
        <div className="absolute inset-0" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={then.src} alt={`${name} from space, ${then.year}`} width={then.width} height={then.height} loading="lazy"
            className="h-full w-full object-cover" />
        </div>
        <span aria-hidden className="pointer-events-none absolute inset-y-0 w-0.5 bg-[#5ad1e6]" style={{ left: `${pos}%` }} />
        <span className="absolute left-2 top-2 rounded bg-[#07111f]/80 px-2 py-0.5 font-mono text-xs text-[#5ad1e6]">{then.year}</span>
        <span className="absolute right-2 top-2 rounded bg-[#07111f]/80 px-2 py-0.5 font-mono text-xs text-[#5ad1e6]">{now.year}</span>
      </div>
      <label className="mt-2 flex items-center gap-3 text-sm text-slate-700">
        <span className="shrink-0">Then and now</span>
        <input type="range" min={0} max={100} value={pos} onChange={(e) => setPos(Number(e.target.value))}
          aria-valuetext={`${pos}% ${then.year}`} className="min-h-[44px] flex-1 accent-[#0e7490]" />
      </label>
      <figcaption className="text-xs text-slate-600">
        {then.year} on the left, {now.year} on the right. Sentinel-2 sees about 10 m a pixel: land cleared and buildings rising show,
        floors and finishing do not.
      </figcaption>
    </figure>
  )
}
