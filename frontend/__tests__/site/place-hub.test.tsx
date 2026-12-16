import { render, screen, within } from '@testing-library/react'
import React from 'react'

// A place hub (lib/site/placeHub.ts, owner's "Upper Kharadi hub merge plan" 2026-12-16): /pune/upper-kharadi is the one page for
// "upper kharadi", with every project on sale first and the sections of the pages folded into it; the guide stays beside it.
jest.mock('@/lib/site/api', () => ({ ...jest.requireActual('@/lib/site/api'), getCatalog: async () => [] }))
jest.mock('@/lib/site/hubs', () => ({ getActive: async () => [], getAreaMap: async () => null, getListed: async () => new Map(),
  getBuilders: async () => [{ slug: 'gera-developments', name: 'GERA DEVELOPMENTS PRIVATE LIMITED', projects: 9, indexable: true, page_updated: null }] }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, usePathname: () => '/' }))
jest.mock('@/lib/news/trackers', () => ({ fetchTrackers: async () => [], trackerPath: (s: string) => s }))
jest.mock('@/components/localities/areaFeed', () => ({ ...jest.requireActual('@/components/localities/areaFeed'), getAreaNews: async () => [], getAreaPosts: async () => [] }))
jest.mock('@/components/localities/communities', () => ({ getCommunities: async () => [] }))
jest.mock('@/lib/site/compare', () => ({ ...jest.requireActual('@/lib/site/compare'), getAreaPairs: async () => [
  { slug: 'kharadi-vs-upper-kharadi', a: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, b: { key: 'upper_kharadi', slug: 'upper-kharadi', name: 'Upper Kharadi' }, apart_km: 3 },
] }))
jest.mock('@/lib/site/research', () => ({ ...jest.requireActual('@/lib/site/research'), getPlaceResearch: async () => ({ ok: true, data: {
  place: 'upper-kharadi', changes: [], pages: { schools: false, commute: true, rent: false },
  blocks: { commute: { rows: [{ hub: 'EON IT Park', km: 6.2, am: [18, 26], pm: [20, 30] }], sources: [], updated: '2026-12-01', from: 'from the Upper Kharadi centre' } },
} }) }))

const UK = 'upper_kharadi'
const facet = (path: string, intent: string, extra: Record<string, unknown> = {}) => ({ key: path, path, place: UK, place_slug: 'upper-kharadi', intent,
  possession: null, builder: null, label: 'x', count: 10, indexable: true, page_updated: null, ...extra })
const FACETS = [
  facet('/pune/upper-kharadi/top', 'top', { count: 12 }),
  facet('/pune/upper-kharadi/2-bhk', 'all', { bhk: 2, label: '2 BHK flats' }),
  facet('/pune/upper-kharadi/3-bhk', 'all', { bhk: 3, label: '3 BHK flats', count: 15 }),
  facet('/pune/upper-kharadi/1-to-2-crore', 'all', { budget: '1-to-2-crore', count: 11 }),
  // folded into the hub: getFacets marks it out of search (tested below with the real getFacets)
  facet('/pune/upper-kharadi#new-launches', 'new-launches', { indexable: false, count: 3 }),
]
const PRICES = { place: 'upper-kharadi', as_of: '2026-12-10', sizes: [
  { bhk: 2, projects: 4, low: 8_500_000, high: 9_900_000, cheapest: { name: 'Sky One', slug: 'sky-one' }, path: '/pune/upper-kharadi/2-bhk' }] }
jest.mock('@/lib/site/facets', () => ({
  ...jest.requireActual('@/lib/site/facets'),
  getFacets: async () => FACETS,
  getPlacePrices: async () => PRICES,
  getFacetQuiet: async (_p: string, seg: string[]) => (seg[0] === 'new-launches'
    ? { rows: [{ slug: 'new-one', name: 'NEW ONE', registered_on: '2026-08-01', completion_now: '2030-06-30', price: { bhk: 2, from_inr: 9_000_000, to_inr: null } }] }
    : null),
}))
const mockPlaces = () => [{ key: UK, slug: 'upper-kharadi', name: 'Upper Kharadi', zone: 'East Pune', projects: 25, indexable: 19 }]
jest.mock('@/lib/site/register', () => ({
  ...jest.requireActual('@/lib/site/register'),
  getRegisterPlaces: async () => mockPlaces(),
  getRegisterPlacesOrThrow: async () => mockPlaces(),
  getRegisterProjects: async () => [
    { slug: 'sky-one', regno: 'P1', name: 'SKY ONE', marketed_name: 'Sky One', area: UK, path: '/pune/upper-kharadi/sky-one', completion_now: '2028-06-30',
      indexable: true, stage: 'mid', promoter: 'GERA DEVELOPMENTS PRIVATE LIMITED', units_total: 200, units_booked: 50, price_from: 8_500_000,
      homes: [{ bhk: '2', from_inr: 8_500_000 }, { bhk: '3', from_inr: 12_000_000 }], months_later: 0, page_updated: '2026-12-14T08:00:00+00:00' },
    { slug: 'river-two', regno: 'P2', name: 'RIVER TWO', area: UK, path: '/pune/upper-kharadi/river-two', completion_now: '2025-03-31', registrations: 3,
      indexable: true, stage: 'passed', promoter: 'River Homes', units_total: 300, units_booked: 280, price_from: 15_000_000, months_later: 6 },
    { slug: 'new-one', regno: 'P3', name: 'NEW ONE', area: UK, path: '/pune/upper-kharadi/new-one', completion_now: '2030-06-30', indexable: true,
      stage: 'new', promoter: 'GERA DEVELOPMENTS PRIVATE LIMITED', units_total: 120, units_booked: 4, months_later: 4 },
    { slug: 'done', regno: 'P4', name: 'DONE', area: UK, path: '/pune/upper-kharadi/done', completion_now: '2026-01-31', indexable: true, sold_out: true, units_total: 80, units_booked: 80 },
  ],
}))

import PlaceProjectsPage, { generateMetadata } from '@/app/projects/area/[place]/page'
import { builderRecords, childLabel, hubTitle } from '@/components/area/PlaceHub'

const params = Promise.resolve({ place: 'upper-kharadi' })

describe('the Upper Kharadi hub', () => {
  it('owns the bare place name in its title, with the live count, and names itself canonical', async () => {
    const meta = await generateMetadata({ params })
    expect(meta.title).toBe('Upper Kharadi, Pune: 3 Projects, Flat Prices & MahaRERA Dates')
    expect(String(meta.alternates?.canonical)).toMatch(/\/pune\/upper-kharadi$/)
    expect(meta.description).toMatch(/^3 residential projects on sale in Upper Kharadi, Pune; 2 BHK from ₹85/)
    expect(meta.robots).toBeUndefined()
  })

  it('opens on the name, the facts and every project on sale, with possession, MahaRERA number and homes booked', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Upper Kharadi, Pune')
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toHaveTextContent(/^Pune\s*\/\s*Upper Kharadi$/)
    const facts = screen.getByTestId('hub-facts')
    expect(facts).toHaveTextContent('Projects on sale3')
    expect(facts).toHaveTextContent('Starting prices₹85 L to ₹1.5 Cr')
    expect(facts).toHaveTextContent('Past their filed completion date')
    const table = screen.getByTestId('hub-projects')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(3)   // the sold-out project is folded away below
    expect(rows[0]).toHaveTextContent('NEW ONE')
    expect(within(table).getByRole('link', { name: 'RIVER TWO' })).toHaveAttribute('href', '/pune/upper-kharadi/river-two')
    expect(table).toHaveTextContent('P2 and 2 more')
    expect(table).toHaveTextContent('280 of 300')
    // the order a buyer reads: the list comes before the area's own sections
    const text = container.textContent ?? ''
    expect(text.indexOf('Projects in Upper Kharadi')).toBeLessThan(text.indexOf('Living in Upper Kharadi'))
  })

  it('carries the folded New launches and commute pages as sections, at the ids their redirects name', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    const launches = container.querySelector('#new-launches')
    expect(launches).toHaveTextContent('New launch projects in Upper Kharadi')
    expect(within(launches as HTMLElement).getByRole('link', { name: 'NEW ONE' })).toHaveAttribute('href', '/pune/upper-kharadi/new-one')
    const connectivity = container.querySelector('#connectivity')
    expect(connectivity).toHaveTextContent('EON IT Park')
    expect(connectivity).toHaveTextContent('metro')   // the old locality page's getting-around notes
    expect(screen.getByTestId('hub-ready')).toHaveTextContent('Ready to move flats: filed date passed (1)')
  })

  it('links down to its child pages by what they add, and to the guide, the comparison and the insight', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    expect(screen.getByRole('link', { name: '2 BHK flats in Upper Kharadi (10)' })).toHaveAttribute('href', '/pune/upper-kharadi/2-bhk')
    expect(screen.getByRole('link', { name: 'Flats from 1 to 2 crore in Upper Kharadi (11)' })).toHaveAttribute('href', '/pune/upper-kharadi/1-to-2-crore')
    expect(screen.getByRole('link', { name: 'Top projects in Upper Kharadi (12)' })).toHaveAttribute('href', '/pune/upper-kharadi/top')
    expect(screen.getByRole('link', { name: 'Read the Upper Kharadi area guide' })).toHaveAttribute('href', '/guides/upper-kharadi')
    expect(screen.getByRole('link', { name: 'Kharadi vs Upper Kharadi' })).toHaveAttribute('href', '/localities/compare/kharadi-vs-upper-kharadi')
    expect(container.querySelector('a[href="/insights/kharadi-upper-kharadi-wagholi"]')).not.toBeNull()
    // no link on the page goes through a redirect to a folded page
    const hrefs = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href') ?? '')
    expect(hrefs.filter((h) => /\/(new-launches|commute)$|^\/localities\/upper-kharadi$|^\/projects\//.test(h))).toEqual([])
  })

  it('says the place and its list as structured data: breadcrumb, ItemList of what is on sale, FAQ', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    expect(ld.find((x) => x['@type'] === 'BreadcrumbList').itemListElement.map((i: { name: string }) => i.name)).toEqual(['Pune', 'Upper Kharadi'])
    expect(ld.find((x) => x['@type'] === 'ItemList').itemListElement).toHaveLength(3)
    expect(ld.find((x) => x['@type'] === 'FAQPage').mainEntity.length).toBeGreaterThan(2)
  })

  it('names each builder\'s date record here, linking its page when it has one', async () => {
    render(await PlaceProjectsPage({ params }))
    const b = screen.getByTestId('hub-builders')
    expect(within(b).getByRole('link', { name: 'Gera Developments' })).toHaveAttribute('href', '/builders/gera-developments')
    expect(b).toHaveTextContent('Gera Developments: 1 of 2 moved')
    expect(b).toHaveTextContent('River Homes: 1 of 1 moved')
  })
})

describe('the hub\'s words', () => {
  it('keeps the title within what Google shows, the place first', () => {
    expect(hubTitle('Upper Kharadi', 19).length).toBeLessThanOrEqual(70)
    expect(hubTitle('Upper Kharadi', 19)).toMatch(/^Upper Kharadi, Pune: 19 Projects/)
  })

  it('names a child page by the search it answers', () => {
    expect(childLabel({ bhk: 3, budget: null, label: '' }, 'Upper Kharadi')).toBe('3 BHK flats in Upper Kharadi')
    expect(childLabel({ bhk: null, budget: 'above-2-crore', label: '' }, 'Upper Kharadi')).toBe('Flats above 2 crore in Upper Kharadi')
  })

  it('counts a builder\'s moved dates only among projects whose dates were read', () => {
    const r = (promoter: string, months_later: number | null) => ({ promoter, months_later }) as never
    expect(builderRecords([r('A Co', 0), r('A Co', null), r('B Co', 5)], [])).toEqual([
      { name: 'A Co', href: null, projects: 2, read: 1, moved: 0 }, { name: 'B Co', href: null, projects: 1, read: 1, moved: 1 }])
  })
})

describe('other places keep their own page', () => {
  it('a place that is not a hub keeps its list title', async () => {
    const { isPlaceHub } = await import('@/lib/site/placeHub')
    expect(isPlaceHub('kharadi')).toBe(false)
    expect(isPlaceHub('upper-kharadi')).toBe(true)
  })
})
