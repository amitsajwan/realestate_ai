import { render, screen, within } from '@testing-library/react'
import React from 'react'

// Google quoted the Kharadi New launches cards as its snippet (2026-12-01): "Rank 1New launch. Dnyan Tej Residency by DNYAN
// VENTURES · Rank 2New launch...". The page's own text is what it quotes, so the text has to read right on its own.
jest.mock('@/lib/site/api', () => ({ getCatalog: async () => [] }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))

const row = (i: number, more: Record<string, unknown> = {}) => ({
  rank: i, slug: `p-${i}`, name: `Project ${i}`, legal_name: `PROJECT ${i}`, regno: `P${i}`, promoter: `Builder ${i}`, builder_slug: null,
  registered_on: '2026-06-01', completion_now: '2030-12-31', completion_at_registration: '2030-12-31', units_total: 100, units_booked: 40,
  units_open: 60, reason: 'registered with MahaRERA on 1 Jun 2026', source: 'MahaRERA', stage: 'new-launch', price: null, photo: null, ...more,
})
const LAUNCHES = {
  key: 'kharadi|new-launches', path: '/projects/area/kharadi/new-launches', place: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' },
  intent: 'new-launches', possession: null, builder: null, builder_name: null, bhk: null, title: 'New Projects & Launches in Kharadi, Pune: 3 on MahaRERA',
  h1: 'New projects and launches in Kharadi, Pune', answer: 'x', count: 3, changes: [], month: null, page_updated: null, indexable: true,
  as_of: '2026-12-01', source: 'MahaRERA public records',
  rows: [
    row(1, { name: 'Dnyan Tej Residency', promoter: 'DNYAN VENTURES', registered_on: '2026-11-27', completion_now: '2033-01-31', units_total: 32, units_booked: 0 }),
    row(2, { name: 'Primus Elite', promoter: 'CHOUGULE ASSOCIATES LLP', registered_on: '2026-11-25' }),
    row(3, { completion_now: '2028-04-30', registered_on: '2026-02-10' }),
  ],
}
jest.mock('@/lib/site/facets', () => ({
  ...jest.requireActual('@/lib/site/facets'),
  getFacets: async () => [],
  getFacet: async () => LAUNCHES,
  getFacetQuiet: async () => null,
}))
jest.mock('@/lib/site/register', () => ({
  ...jest.requireActual('@/lib/site/register'),
  getRegisterPlaces: async () => [{ key: 'kharadi', slug: 'kharadi', name: 'Kharadi', zone: 'East Pune', projects: 68, indexable: 68 }],
}))

import FacetPageView, { generateMetadata } from '@/app/projects/area/[place]/[...facet]/page'
import CardPicture from '@/components/site/CardPicture'

const params = Promise.resolve({ place: 'kharadi', facet: ['new-launches'] })

describe('an area list read as text, the way a search snippet quotes it', () => {
  it('keeps the rank apart from the tag next to it', () => {
    const { container } = render(<CardPicture m={{}} name="P" href="/projects/p" rank={1} tag="New launch" />)
    expect(container.textContent).toContain('Rank 1.New launch')
    expect(container.textContent).not.toMatch(/Rank 1New/)
  })

  it('numbers no card on a list ordered by date, so the newest launch is not "Rank 1"', async () => {
    const { container } = render(await FacetPageView({ params }))
    expect(container.textContent).not.toMatch(/Rank \d/)
  })

  it('names the builder as people write it, not in the capitals MahaRERA files it in', async () => {
    render(await FacetPageView({ params }))
    const rows = screen.getAllByTestId('facet-row')
    expect(rows[0]).toHaveTextContent('Dnyan Tej Residency by Dnyan Ventures')
    expect(rows[1]).toHaveTextContent('by Chougule Associates LLP')
    expect(rows[0]).not.toHaveTextContent('DNYAN VENTURES')
  })

  it('says booking just opened rather than 0 booked for a launch with nothing booked yet', async () => {
    render(await FacetPageView({ params }))
    const first = screen.getAllByTestId('facet-row')[0]
    expect(within(first).getByTestId('booked-line')).toHaveTextContent(/homes · booking just opened/)
    expect(first).not.toHaveTextContent('0 (0%)')
  })

  it('describes the New launches list in a sentence: count, the newest, the earliest possession date', async () => {
    const d = String((await generateMetadata({ params })).description)
    expect(d.length).toBeLessThanOrEqual(160)
    expect(d).toBe('3 new projects in Kharadi, Pune, registered with MahaRERA in the last 12 months; newest Dnyan Tej Residency. Possession from Apr 2028 and homes booked.')
  })
})

describe('titles and descriptions that fit what Google shows', () => {
  it('cuts a long guide title at a whole list item, not mid-phrase', () => {
    const { guideTitle } = jest.requireActual('@/lib/site/topics')
    expect(guideTitle('Upper Kharadi, Pune (2026): projects, booking numbers, prices, metro and what to check before you buy'))
      .toBe('Upper Kharadi, Pune (2026): projects, booking numbers, prices, metro')
    expect(guideTitle('Kharadi, Pune: a short title')).toBe('Kharadi, Pune: a short title')
  })
})
