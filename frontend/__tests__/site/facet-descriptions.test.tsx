// The area lists other than New launches and Top described themselves as a run of labels ("7 ready to move flats and projects in
// Kharadi, Pune from MahaRERA's records: Majestique Marbella. Possession filed and whether it moved, homes booked."), which
// Google passed over for the cards' text (2026-12-01). Each now ends in a sentence, and names read in normal case.
jest.mock('@/lib/site/api', () => ({ getCatalog: async () => [] }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))
let FACET: Record<string, unknown> = {}
jest.mock('@/lib/site/facets', () => ({ ...jest.requireActual('@/lib/site/facets'), getFacet: async () => FACET }))

import { generateMetadata } from '@/app/projects/area/[place]/[...facet]/page'

const base = {
  key: 'kharadi|ready-to-move', path: '/projects/area/kharadi/ready-to-move', place: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' },
  possession: null, builder: null, builder_name: null, bhk: null, title: 't', h1: 'h', answer: 'a', changes: [], month: null,
  page_updated: null, indexable: true, as_of: '2026-12-01', source: 'MahaRERA',
}
const params = Promise.resolve({ place: 'kharadi', facet: ['x'] })

describe('an area list describes itself in sentences', () => {
  it('ready to move: says the filed date passed and what to ask for, never that the homes are ready', async () => {
    FACET = { ...base, intent: 'ready-to-move', count: 7, rows: [{ name: 'MAJESTIQUE MARBELLA' }, { name: 'Ved Vihar' }] }
    const d = String((await generateMetadata({ params })).description)
    expect(d.length).toBeLessThanOrEqual(160)
    expect(d).toMatch(/^Ready to move in Kharadi\? 7 projects are past the completion date filed with MahaRERA: Majestique Marbella/)
    expect(d).toMatch(/Ask the builder for the occupancy certificate \(OC\)\.$/)
  })

  it('ready to move with one project and a home size reads as one', async () => {
    FACET = { ...base, intent: 'ready-to-move', bhk: 2, count: 1, rows: [{ name: 'Zen Elite', price_from: 7_000_000 }] }
    const d = String((await generateMetadata({ params })).description)
    expect(d).toMatch(/^Ready to move in Kharadi\? 1 project with 2 BHK flats is past the completion date/)
  })

  it('a size list ends in a sentence about each project', async () => {
    FACET = { ...base, intent: 'all', bhk: 2, count: 25, rows: [{ name: 'Shubh Shagun', price_from: 6_294_000 }, { name: 'Zen Elite', price_from: 7_000_000 }] }
    const d = String((await generateMetadata({ params })).description)
    expect(d.length).toBeLessThanOrEqual(160)
    expect(d).toMatch(/^25 new projects in Kharadi, Pune with 2 BHK flats from ₹62\.94 L/)
    expect(d).toMatch(/Each with .*MahaRERA possession date and homes booked\.$/)
  })
})
