'use client'

import React, { useEffect, useState } from 'react'
import { tileSrc } from '@/lib/site/esriPast'

/** One Esri picture: a 3 x 3 block of its tiles, moved so the point sits in the middle. The middle tile, the one with the alt
 *  text, comes with the page; the eight around it are drawn in the browser. Sent from the server, the nine tiles of every
 *  picture were 43 KB of each project page's HTML (VJ IndiLife Wakad, 2026-12-05), and eight of them carried no text a search
 *  engine reads. */
export default function EsriTiles({ release, zoom, row, col, fx, fy, alt }: {
  release: number; zoom: number; row: number; col: number; fx: number; fy: number; alt: string
}) {
  const [all, setAll] = useState(false)
  useEffect(() => setAll(true), [])
  return (
    <div className="absolute grid grid-cols-3" style={{ width: '150%', height: '150%', left: `${-fx * 50}%`, top: `${-fy * 50}%` }}>
      {[-1, 0, 1].flatMap((dy) => [-1, 0, 1].map((dx) => {
        const middle = dx === 0 && dy === 0
        if (!middle && !all) return <span key={`${dx}${dy}`} className="block h-full w-full" />
        return (
          // eslint-disable-next-line @next/next/no-img-element
          <img key={`${dx}${dy}`} src={tileSrc(release, zoom, row + dy, col + dx)} loading="lazy" decoding="async"
            width={256} height={256} className="block h-full w-full" referrerPolicy="no-referrer-when-downgrade" alt={middle ? alt : ''} />
        )
      }))}
    </div>
  )
}
