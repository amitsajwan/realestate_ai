import { render, screen, within } from '@testing-library/react'
import React from 'react'
import TrackerReference from '@/components/news/TrackerReference'
import { areaDistances, kmBetween, project } from '@/lib/news/reference'
import { cleanReference } from '@/lib/news/trackers'

const RING = cleanReference({
  heading: 'Villages on the Pune Ring Road (Urse to Solu)', intro: 'MSRDC lists 22 villages.', checked_on: '2026-12-04', unit: 'ha of land taken',
  facts: [{ label: 'Length of this stretch', value: '39.0 km, Urse to Solu', source: 'MSRDC' }],
  points: [
    { name: 'Start of the stretch (Urse, Mumbai-Pune Expressway)', kind: 'end', lat: 18.71161, lng: 73.65088 },
    { name: 'End of the stretch (Solu)', kind: 'end', lat: 18.66156, lng: 73.94135 },
    { name: 'Alandi', kind: 'village', value: 20.5609, lat: 18.67724, lng: 73.89811 },
    { name: 'Moi', kind: 'village', value: 30.248 },
  ],
  centre: null,
  sources: [{ name: 'MSRDC Pre-Feasibility Report', url: 'https://environmentclearance.nic.in/x', read_on: '2026-12-04' }, { name: 'bad', url: 'javascript:alert(1)' }],
})!

test('the villages list says which ones are on our map, and a village without a position is never drawn', () => {
  render(<TrackerReference r={RING} near={[{ slug: 'near-alandi', name: 'Near Alandi', km: 0.6, near: 'Alandi', fact: '120 homes', source: 'MahaRERA' }]} />)
  const rows = within(screen.getByTestId('reference-list')).getAllByRole('row')
  expect(rows.map((r) => r.textContent)).toEqual(expect.arrayContaining(['Alandi20.6Yes', 'Moi30.2Not yet']))
  expect(screen.getByTestId('reference-map').textContent).not.toContain('Moi')
  expect(screen.getByTestId('reference-map').textContent).toContain('the road itself bends between them')
  expect(screen.getByTestId('reference-near').textContent).toContain('0.6 km from Alandi')
  expect(screen.getByText('MSRDC Pre-Feasibility Report').closest('a')?.getAttribute('href')).toMatch(/^https:/)
  expect(screen.queryByText('bad')).toBeNull()   // a source without an https link is not shown
})

test('an airport site lists how far each of our areas is, nearest first, as a straight line', () => {
  const site = cleanReference({ ...RING, heading: 'Where the Purandar airport site is', points: [
    { name: 'Pargaon', kind: 'village', value: 188.07, lat: 18.35881, lng: 74.1221 },
    { name: 'Vanpuri', kind: 'village', value: 154.06, lat: 18.37343, lng: 74.06637 }], centre: { lat: 18.37008, lng: 74.08957 } })!
  render(<TrackerReference r={site} near={[]} />)
  const items = within(screen.getByTestId('reference-distances')).getAllByRole('listitem').map((li) => li.textContent)
  expect(items[0]).toMatch(/Wagholi|Upper Kharadi|Kharadi|Keshav Nagar/)   // the east is nearer than Hinjawadi
  expect(items[items.length - 1]).toMatch(/Hinjawadi|Wakad|Baner/)
  expect(screen.getByText(/not by road/)).toBeTruthy()
})

test('distances and the drawing are to scale and stay inside the frame', () => {
  expect(Math.round(kmBetween({ lat: 18.71161, lng: 73.65088 }, { lat: 18.66156, lng: 73.94135 }))).toBe(31)   // Urse to Solu, straight
  const d = project(RING.points, 640, 360, true)
  expect(d.every((p) => p.x >= 0 && p.x <= 640 && p.y >= 0 && p.y <= 360)).toBe(true)
  expect(areaDistances({ lat: 18.551, lng: 73.948 })[0]).toMatchObject({ slug: 'kharadi', km: 0 })
})
