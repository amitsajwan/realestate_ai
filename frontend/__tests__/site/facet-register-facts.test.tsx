import { render, screen } from '@testing-library/react'
import React from 'react'

// Bavdhan's 3 BHK page (owner 2026-12-28: "entry pages like these needs to be have more data"): the land and court cases MahaRERA
// holds on each card, the whole list in figures, and no priced project listed again as having no price.
jest.mock('@/lib/site/api', () => ({ getCatalog: async () => [] }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))

const row = (i: number, more: Record<string, unknown> = {}) => ({
  rank: i, slug: `p-${i}`, name: `Project ${i}`, legal_name: `PROJECT ${i}`, regno: `P${i}`, promoter: `Builder ${i}`, builder_slug: null,
  registered_on: '2026-06-01', completion_now: '2030-12-31', completion_at_registration: '2030-12-31', units_total: 100, units_booked: 40,
  units_open: 60, reason: '3 BHK from ₹1 crore all in', source: 'MahaRERA', price: null, photo: null, price_from: 10_000_000, ...more,
})
const PAGE = {
  key: 'bavdhan|all|bhk=3', path: '/pune/bavdhan/3-bhk', place: { key: 'bavdhan', slug: 'bavdhan', name: 'Bavdhan' },
  intent: 'all', possession: null, builder: null, builder_name: null, bhk: 3, title: '3 BHK Flats in Bavdhan, Pune', h1: '3 BHK flats in new projects in Bavdhan, Pune',
  answer: 'x', count: 2, changes: [], month: null, page_updated: null, indexable: true, as_of: '2026-12-28', source: 'MahaRERA public records',
  glance: { projects: 2, carpet: { low: 900, high: 1200, projects: 1 }, possession: [{ year: 2025, projects: 1 }, { year: 2029, projects: 1 }], court: { read: 1, listed: 1 }, pace_median: 'The middle Bavdhan project: 11% a year' },
  rows: [
    row(1, { sizes: [{ bhk: 2, from_inr: 8_000_000 }, { bhk: 3, from_inr: 10_000_000 }],
      land: { acres: 2.5, open_space_pct: 30, homes_per_acre: 80, regno: 'P1' },
      court: { text: 'MahaRERA lists 1 court case for this project: 1 ongoing.', listed: true },
      selling_pace: '20% of its homes booked a year (302 of 465 so far)', builder_record: '4 of 5 of its Pune projects kept their date' }),
    row(2),
  ],
}
const TOP = { ...PAGE, intent: 'top', bhk: null, rows: [row(7, { name: 'Priced Phase', sizes: [{ bhk: 3, from_inr: 16_000_000 }] }), row(8, { name: 'Unpriced One' })] }
jest.mock('@/lib/site/facets', () => ({
  ...jest.requireActual('@/lib/site/facets'),
  getFacets: async () => [],
  getFacet: async () => PAGE,
  getFacetQuiet: async () => TOP,
}))
jest.mock('@/lib/site/register', () => ({
  ...jest.requireActual('@/lib/site/register'),
  getRegisterPlaces: async () => [{ key: 'bavdhan', slug: 'bavdhan', name: 'Bavdhan', zone: 'West Pune', projects: 68, indexable: 68 }],
}))

import FacetPageView from '@/app/projects/area/[place]/[...facet]/page'

const params = Promise.resolve({ place: 'bavdhan', facet: ['3-bhk'] })

describe('a size list with what MahaRERA holds', () => {
  it('says the land, court cases and other sizes on a card, naming the registration the land is for', async () => {
    render(await FacetPageView({ params }))
    const [first, second] = screen.getAllByTestId('facet-row')
    expect(first).toHaveTextContent('Land filed on MahaRERA for registration P1: 2.5 acres · 30% open space for residents · 80 homes an acre.')
    expect(first).toHaveTextContent('MahaRERA lists 1 court case for this project: 1 ongoing.')
    expect(first).toHaveTextContent('Also 2 BHK from')
    expect(first).toHaveTextContent('Selling pace: 20% of its homes booked a year (302 of 465 so far).')
    expect(first).toHaveTextContent("Builder's record on MahaRERA: 4 of 5 of its Pune projects kept their date.")
    expect(second).not.toHaveTextContent('Land filed')
    expect(second).not.toHaveTextContent(/court|litigation/i)
  })

  it('sets the list out in figures, saying how many it could not read', async () => {
    render(await FacetPageView({ params }))
    const glance = screen.getByTestId('list-glance')
    expect(glance).toHaveTextContent('900 to 1,200 sq ft, where published (1 of 2).')
    expect(glance).toHaveTextContent('2025 (passed): 1 · 2029: 1')
    expect(glance).toHaveTextContent('The middle Bavdhan project books 11% of its homes a year.')
    expect(glance).toHaveTextContent('The one project whose MahaRERA page we have read for this lists litigation.')
    expect(glance).toHaveTextContent('We have not read it for the other 1.')
  })

  it('lists no project as having no checked price when it has one for this size', async () => {
    render(await FacetPageView({ params }))
    const others = screen.getByTestId('facet-others')
    expect(others).toHaveTextContent('Unpriced One')
    expect(others).not.toHaveTextContent('Priced Phase')
  })
})
