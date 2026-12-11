import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import EsriPastPictures from '@/components/site/EsriPastPictures'
import ProjectFromAbove from '@/components/site/ProjectFromAbove'
import { esriPastFrom, metresAcross, pairUp, tileOf } from '@/lib/site/esriPast'
import { fromRecord } from '@/lib/site/fromAbove'

const PIN = { lat: 18.5447756, lon: 73.9685329 }
const raw = { zoom: 17, shots: [
  { release: 39767, captured: '2022-11-12', source: 'Maxar', res: 0.31 },
  { release: 27982, captured: '2024-01-11', source: 'Maxar', res: 0.31 },
  { release: 64001, captured: '2025-02-02', source: 'Vantor', res: 0.31 },
  { release: 3692, captured: '2026-04-04', source: 'Vantor', res: 0.34 },
] }

describe("Esri's sharp past pictures", () => {
  it('keeps only real releases and dates, oldest first, and needs two', () => {
    const got = esriPastFrom({ ...raw, shots: [...raw.shots].reverse().concat([{ release: -1, captured: '2020-01-01', source: '', res: 1 },
      { release: 5, captured: 'yesterday', source: '', res: 1 }] as never) })
    expect(got?.shots.map((s) => s.captured)).toEqual(['2022-11-12', '2024-01-11', '2025-02-02', '2026-04-04'])
    expect(esriPastFrom({ ...raw, shots: raw.shots.slice(0, 1) })).toBeNull()
    expect(esriPastFrom({ ...raw, zoom: 25 })).toBeNull()
    expect(esriPastFrom(null)).toBeNull()
  })

  it("finds the pin in Esri's tile grid as its own tile service numbers it", () => {
    const t = tileOf(PIN.lat, PIN.lon, 18)
    expect([t.col, t.row]).toEqual([184934, 117325])      // the tile Esri served for Kohinoor Riverdale's pin, 2026-11-21
    expect(Math.round(metresAcross(PIN.lat, 17))).toBe(580)            // the Sentinel frame's 600 m, near enough
    expect(Math.round(metresAcross(PIN.lat, 18))).toBe(290)
  })

  it('shows each dated picture from Esri, centred on the pin with the ring, the dates said in the text', () => {
    render(<EsriPastPictures past={esriPastFrom(raw)!} lat={PIN.lat} lon={PIN.lon} name="Kohinoor Riverdale" centredOn="the project's map pin" ringM={100} />)
    expect(screen.getByText(/Sharp satellite pictures taken in Nov 2022, Jan 2024, Feb 2025 and Apr 2026, centred on the project's map pin/)).toBeTruthy()
    expect(screen.getAllByTestId('esri-past-picture')).toHaveLength(4)
    const middle = screen.getByAltText('Kohinoor Riverdale from above, satellite picture of Apr 2026') as HTMLImageElement
    expect(middle.getAttribute('src')).toBe('https://wayback.maptiles.arcgis.com/arcgis/rest/services/World_Imagery/WMTS/1.0.0/default028mm/MapServer/tile/3692/17/58662/92467')
    expect(middle.getAttribute('loading')).toBe('lazy')
    expect(screen.getByTestId('esri-past').textContent).toMatch(/Map image is the intellectual property of Esri and is used herein under license\. Copyright © \d{4} Esri and its licensors \(imagery: Maxar, Vantor\)\. All rights reserved\./)
    expect(screen.getByRole('link', { name: /Compare every release/ }).getAttribute('href')).toContain('mapCenter=73.968533%2C18.544776%2C17')
  })

  it("takes the framed Wayback viewer's place in the project section", () => {
    const DIR = '/uploads/from_above/p1'
    const frame = (year: number) => ({ year, day: `${year}-02-15`, src: `${DIR}/${year}.webp`, width: 600, height: 600 })
    const view = fromRecord({ pin: PIN, story: 'The ground around the pin.', where: 'w', credit: 'c',
      frames: [frame(2018), frame(2019), frame(2020)], seasons: [], video: null }, 'p1')!   // no sharp picture near these years
    const { rerender } = render(<ProjectFromAbove view={view} shown="Kohinoor Riverdale" siteUrl="https://avasetu.in" esriPast={esriPastFrom(raw)} />)
    expect(screen.getByTestId('esri-past')).toBeTruthy()
    expect(screen.queryByTestId('esri-pairs')).toBeNull()
    expect(screen.queryByTestId('esri-wayback')).toBeNull()
    rerender(<ProjectFromAbove view={view} shown="Kohinoor Riverdale" siteUrl="https://avasetu.in" />)
    expect(screen.getByTestId('esri-wayback')).toBeTruthy()      // until the pictures are looked up
  })

  it('puts each year of ours beside the sharp picture nearest it, each sharp picture once (Godrej Ivara, 2026-12-11)', () => {
    const frame = (year: number) => ({ year, day: `${year}-02-15` })
    const got = pairUp([frame(2024), frame(2025), frame(2026)], esriPastFrom(raw)!.shots)!
    expect(got.map((p) => [p.frame.year, p.shot?.captured, p.apart])).toEqual([
      [2024, '2024-01-11', 1], [2025, '2025-02-02', 0], [2026, '2026-04-04', 2]])
  })

  it('leaves a year Esri missed without a sharp picture instead of repeating one from another year (VJ IndiLife Wakad)', () => {
    const wakad = [{ release: 39767, captured: '2022-11-12', source: 'Maxar', res: 0.31 },
      { release: 27982, captured: '2024-01-11', source: 'Maxar', res: 0.31 },
      { release: 26334, captured: '2025-10-13', source: 'Vantor', res: 0.46 }]
    const got = pairUp([2022, 2023, 2024, 2025, 2026].map((y) => ({ day: `${y}-02-15` })), wakad)!
    expect(got.map((p) => p.shot?.captured ?? null)).toEqual([null, '2022-11-12', '2024-01-11', null, '2025-10-13'])   // each to its nearest year
    expect(new Set(got.map((p) => p.shot?.release).filter(Boolean)).size).toBe(3)   // none used twice
    expect(pairUp([{ day: '2019-02-15' }], wakad)).toBeNull()                         // nothing within a year
  })

  const ivara = (years: number[]) => {
    const DIR = '/uploads/from_above/p1'
    const frame = (year: number) => ({ year, day: `${year}-02-15`, src: `${DIR}/${year}.webp`, width: 600, height: 600 })
    return fromRecord({ pin: PIN, story: 'The ground around the pin.', where: 'w', credit: 'c', frames: years.map(frame),
      seasons: [{ label: 'Oct-Dec 2025', day: '2025-10-01', line: 'Site sheds along the southern edge.' }], video: null }, 'p1')!
  }

  it('shows one picture box: the latest reading first, the newest year sharp by default with our 10 m picture inset', () => {
    render(<ProjectFromAbove view={ivara([2023, 2024, 2025])} shown="Godrej Ivara" siteUrl="https://avasetu.in" esriPast={esriPastFrom(raw)} />)
    const viewer = screen.getByTestId('from-above-viewer')
    expect(screen.getByTestId('from-above-latest').compareDocumentPosition(viewer) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByTestId('esri-past')).toBeNull()                         // not the long list of pictures
    expect(screen.getByTestId('viewer-tab-sharp').getAttribute('aria-selected')).toBe('true')
    expect(screen.getByTestId('viewer-sharp').textContent).toContain('Feb 2025')
    expect(screen.getByRole('img', { name: 'Godrej Ivara from above, sharp satellite picture of Feb 2025' })).toBeTruthy()
    expect(screen.getByTestId('viewer-inset').querySelector('img')!.getAttribute('src')).toBe('/uploads/from_above/p1/2025.webp')
    expect(screen.getByTestId('viewer-said').textContent).toContain('Inset: our satellite picture of Jan–Mar 2025, 10 m a pixel')
    expect(viewer.textContent).toMatch(/intellectual property of Esri.*\(imagery: Maxar, Vantor\)/)
    expect(viewer.hasAttribute('data-dock-clear')).toBe(true)                     // the launching-soon card steps aside here
  })

  it('switches both pictures with the year chips and says when Esri took nothing near a year', () => {
    render(<ProjectFromAbove view={ivara([2020, 2024, 2025])} shown="Godrej Ivara" siteUrl="https://avasetu.in" esriPast={esriPastFrom(raw)} />)
    fireEvent.click(screen.getByTestId('viewer-year-2024'))
    expect(screen.getByTestId('viewer-sharp').textContent).toContain('Jan 2024')
    expect(screen.getByTestId('viewer-inset').querySelector('img')!.getAttribute('src')).toBe('/uploads/from_above/p1/2024.webp')
    fireEvent.click(screen.getByTestId('viewer-year-2020'))
    expect(screen.getByTestId('viewer-sharp').textContent).toContain('No sharp picture taken near Jan–Mar 2020')
    fireEvent.click(screen.getByTestId('viewer-tab-ours'))
    expect(screen.getByTestId('viewer-ours').className).toContain('max-w-xs')    // our 10 m picture never shown large
    expect(screen.getByTestId('viewer-ours').querySelector('img')!.getAttribute('src')).toBe('/uploads/from_above/p1/2020.webp')
  })

  it('asks Google for nothing until the reader taps its tab', () => {
    const before = process.env.NEXT_PUBLIC_MAPS_EMBED_KEY
    process.env.NEXT_PUBLIC_MAPS_EMBED_KEY = 'test-key'
    try {
      render(<ProjectFromAbove view={ivara([2023, 2024, 2025])} shown="Godrej Ivara" siteUrl="https://avasetu.in" esriPast={esriPastFrom(raw)} />)
      expect(screen.queryByTestId('viewer-google')).toBeNull()
      expect(screen.queryByTestId('from-above-today')).toBeNull()
      fireEvent.click(screen.getByTestId('viewer-tab-google'))
      expect(screen.getByTestId('viewer-google').getAttribute('src')).toContain('maptype=satellite')
      expect(screen.getByTestId('viewer-said').textContent).toContain('Google does not date its picture')
    } finally {
      process.env.NEXT_PUBLIC_MAPS_EMBED_KEY = before
    }
  })
})
