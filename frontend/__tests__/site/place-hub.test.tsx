import { render, screen, within } from '@testing-library/react'
import React from 'react'

// A place hub (lib/site/placeHub.ts, owner's "Upper Kharadi hub merge plan" 2026-12-16): /pune/upper-kharadi is the one page for
// "upper kharadi", with every project on sale first and the sections of the pages folded into it. Stage 2 folds the guide in too:
// its text is the hub's "Living in Upper Kharadi", its questions lead the FAQ, and its title words stay in the hub's.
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

jest.mock('@/components/localities/areaPictures', () => ({ ...jest.requireActual('@/components/localities/areaPictures'), readAreaPictures: async () => [] }))
jest.mock('@/components/localities/areaPhotoData', () => ({ ...jest.requireActual('@/components/localities/areaPhotoData'), getAreaPhotos: async () => [] }))
jest.mock('@/components/site/PostsGrid', () => ({ __esModule: true, default: () => null }))
const en = (x: string) => ({ en: x })
const TOPIC = {
  slug: 'upper-kharadi', lang: 'en', status: null, checked_on: '2026-12-15',
  title: en('Upper Kharadi'), summary: en('Upper Kharadi is the stretch east of Kharadi towards Wagholi. Here is every big project and what to ask.'), status_line: en('Checked against MahaRERA'), dates: [],
  sections: [
    { id: 'where', heading: en('Where is Upper Kharadi?'), items: { en: ['**PIN code reality:** Most projects carry 412207.'] } },
    { id: 'projects', heading: en('The big projects and how much is already booked'), items: { en: ['Booked as of October.'] },
      table: { columns: ['Project', 'Booked'], rows: [{ cells: ['Old Table Tower', '588 (96%)'], href: '/projects/old-table-tower' }] } },
    { id: 'prices', heading: en('What does it cost?'), items: { en: ['Portals disagree.'] }, tables: [
      { title: en('Locality averages'), columns: ['What', 'Figure', 'Source'], rows: [{ cells: ['Upper Kharadi Main Road', 'about ₹10,350 per sq ft', 'Homebazaar'] }] },
      { title: en('Project specifics'), columns: ['Project', 'Price', 'Source'], rows: [{ cells: ['Old Table Tower 3 BHK', '₹2.2 crore', 'Portal'], href: '/projects/old-table-tower' }] },
    ] },
    { id: 'fit', heading: en('Who it suits, and who should look elsewhere'), items: { en: ['Suits: families working in Kharadi.'] } },
    { id: 'check', heading: en('Seven questions to ask'), items: { en: ['What is the MahaRERA number?'] } },
  ],
  results: null,
  faq: [{ q: en('What is the difference between Kharadi and Upper Kharadi?'), a: en('Upper Kharadi lies further east.') }],
  links: [{ label: en('MahaRERA search'), url: 'https://maharera.maharashtra.gov.in' }], warning: en('Check the papers yourself'),
  sources: [{ name: 'Square Yards', url: 'https://example.com/sy', read_on: '2026-12-01' }], updates: [],
}
const mockTopic = jest.fn(async (_slug: string) => ({ ok: true, topic: TOPIC }) as unknown)
jest.mock('@/lib/site/topics', () => ({ ...jest.requireActual('@/lib/site/topics'), fetchTopic: (slug: string) => mockTopic(slug) }))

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
const used = (slug: string, name: string, per: number) => ({ name, slug, read_at: '2026-12-10', per_sqft: per, before_taxes: Math.round(per / 1.13),
  sizes: [{ bhk: '2 BHK', sqft: 760, from_inr: per * 760, per_sqft: per, before_taxes: Math.round(per / 1.13) }] })
const RATE = { per_sqft: 11_914, before_taxes: 10_610, q1: 11_500, q3: 12_400, low: 11_000, high: 16_000, projects: 6, priced: 8,
  other_kind: 1, no_size: 1, min_projects: 5, unusual: ['river-two'], read_from: '2026-11-20', read_to: '2026-12-12',
  sizes: [{ bhk: '2 BHK', projects: 5, per_sqft: 11_800, low: 11_000, high: 12_500, before_taxes: 10_500 }],
  used: [used('sky-one', 'Sky One', 11_000), used('a', 'A', 11_500), used('b', 'B', 11_829), used('c', 'C', 12_000), used('d', 'D', 12_400), used('river-two', 'River Two', 16_000)] }
const mockRate = { now: RATE as unknown }
const PRICES = { place: 'upper-kharadi', as_of: '2026-12-10', sizes: [
  { bhk: 2, projects: 4, low: 8_500_000, high: 9_900_000, cheapest: { name: 'Sky One', slug: 'sky-one' }, path: '/pune/upper-kharadi/2-bhk' }],
  get rate() { return mockRate.now } }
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
import { builderRecords, childLabel, firstSentence, hubTitle } from '@/components/area/PlaceHub'

const params = Promise.resolve({ place: 'upper-kharadi' })

describe('the Upper Kharadi hub', () => {
  it('owns the bare place name in its title, with the live count, and names itself canonical', async () => {
    const meta = await generateMetadata({ params })
    expect(meta.title).toBe('Upper Kharadi, Pune: 3 Projects, Prices, Metro & Area Guide')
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
    // a picture card is two rows tall and a short one one, so a short card is never stretched beside a picture (2026-12-27)
    for (const li of Array.from(table.children)) expect(li).toHaveClass('sm:row-span-2', 'sm:has-[[data-short]]:row-span-1')
    const rows = within(table).getAllByRole('article')
    expect(rows).toHaveLength(3)   // the sold-out project is folded away below
    expect(rows[0]).toHaveTextContent('NEW ONE')
    expect(within(table).getByRole('link', { name: 'RIVER TWO' })).toHaveAttribute('href', '/pune/upper-kharadi/river-two')
    expect(table).toHaveTextContent('P2 and 2 more')
    expect(table).toHaveTextContent('20 of 300 open')   // 280 of 300 booked
    expect(table).toHaveTextContent('MahaRERA P2 and 2 more')
    // the order a buyer reads: the list comes before the area's own sections
    expect(table.compareDocumentPosition(container.querySelector('#living')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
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

  it('links down to its child pages by what they add, to the comparison, and holds the folded insight, never to the folded guide', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    expect(screen.getByRole('link', { name: '2 BHK flats in Upper Kharadi (10)' })).toHaveAttribute('href', '/pune/upper-kharadi/2-bhk')
    expect(screen.getByRole('link', { name: 'Flats from 1 to 2 crore in Upper Kharadi (11)' })).toHaveAttribute('href', '/pune/upper-kharadi/1-to-2-crore')
    expect(screen.getByRole('link', { name: 'Top projects in Upper Kharadi (12)' })).toHaveAttribute('href', '/pune/upper-kharadi/top')
    expect(screen.getByRole('link', { name: 'Living in Upper Kharadi' })).toHaveAttribute('href', '#living')
    expect(screen.getByRole('link', { name: 'Kharadi vs Upper Kharadi' })).toHaveAttribute('href', '/localities/compare/kharadi-vs-upper-kharadi')
    // the insight that only helped choose the area is a section here, with its own words, and no link leads to its old address
    expect(screen.getByTestId('corridor-choice')).toHaveTextContent('Your commute decides more than you think')
    expect(container.querySelector('a[href="/insights/kharadi-upper-kharadi-wagholi"]')).toBeNull()
    // no link on the page goes through a redirect to a folded page
    const hrefs = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href') ?? '')
    expect(hrefs.filter((h) => /\/(new-launches|commute)$|^\/(localities|guides)\/upper-kharadi$|^\/projects\//.test(h))).toEqual([])
  })

  it('says the place and its list as structured data: breadcrumb, ItemList of what is on sale, FAQ', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    expect(ld.find((x) => x['@type'] === 'BreadcrumbList').itemListElement.map((i: { name: string }) => i.name)).toEqual(['Pune', 'Upper Kharadi'])
    expect(ld.find((x) => x['@type'] === 'ItemList').itemListElement).toHaveLength(3)
    expect(ld.find((x) => x['@type'] === 'FAQPage').mainEntity.length).toBeGreaterThan(2)
  })

  it('carries the guide as its "Living in" section: its headings and words, its questions first in the FAQ, its sources', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    expect(mockTopic).toHaveBeenCalledWith('upper-kharadi')
    const living = container.querySelector('#living') as HTMLElement
    const guide = within(living).getByTestId('hub-guide')
    expect(within(guide).getByRole('heading', { name: 'Where is Upper Kharadi?' })).toBeInTheDocument()
    expect(within(guide).getByText('PIN code reality:').tagName).toBe('STRONG')
    expect(within(guide).getByRole('heading', { name: 'Seven questions to ask' })).toBeInTheDocument()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    // the guide's whole summary opens the section; the intro under the name is its first sentence only
    expect(living).toHaveTextContent('Upper Kharadi is the stretch east of Kharadi towards Wagholi. Here is every big project and what to ask.')
    expect(screen.getByTestId('hub-intro')).not.toHaveTextContent('Here is every big project')
    // the guide's own project table (its day's figures) is the live table's; its prices are in Property rates; its "who it suits"
    // replaces the short list
    expect(container.textContent).not.toContain('Old Table Tower')
    expect(within(living).queryByRole('heading', { name: 'What does it cost?' })).toBeNull()
    const rates = screen.getByTestId('hub-guide-rates')
    expect(within(rates).getByRole('heading', { level: 3, name: 'What portals say per sq ft' })).toBeInTheDocument()
    expect(rates).toHaveTextContent('about ₹10,350 per sq ft')
    expect(rates).toHaveTextContent('Portals disagree.')
    expect(within(living).getByRole('heading', { name: 'Who it suits, and who should look elsewhere' })).toBeInTheDocument()
    expect(within(living).queryByRole('heading', { name: /^Who Upper Kharadi suits$/ })).toBeNull()
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((x) => JSON.parse(x.textContent || '{}'))
    const asked = ld.find((x) => x['@type'] === 'FAQPage').mainEntity.map((q: { name: string }) => q.name)
    expect(asked[0]).toBe('What is the difference between Kharadi and Upper Kharadi?')
    expect(new Set(asked).size).toBe(asked.length)
    expect(within(screen.getByTestId('hub-sources')).getByRole('link', { name: 'Square Yards' })).toHaveAttribute('href', 'https://example.com/sy')
  })

  it('states the carpet-area rate per sq ft with its working, each project linked, and answers it in the FAQ', async () => {
    const { container } = render(await PlaceProjectsPage({ params }))
    expect(screen.getByTestId('hub-facts')).toHaveTextContent('Per sq ft, carpet, all in₹11,914')
    const rate = screen.getByTestId('place-rate')
    expect(rate).toHaveTextContent('₹11,914 per sq ft, carpet area, all inclusive (median of 6 projects)')
    expect(screen.getByTestId('place-rate-sentence')).toHaveTextContent(
      'New flats in Upper Kharadi cost a median ₹11,914 per sq ft of carpet area all inclusive (about ₹10,610 before GST, stamp duty and registration), worked out from the published prices of 6 projects being sold, each counted once. Half of them are between ₹11,500 and ₹12,400.')
    expect(within(within(rate).getAllByRole('table')[0]).getByRole('row', { name: /2 BHK/ })).toHaveTextContent('2 BHK₹11,800₹10,500₹11,000 to ₹12,5005')
    const working = screen.getByTestId('place-rate-working')
    expect(working).toHaveTextContent('Of 8 projects with a published price, 2 gave no carpet area (1 another kind of area, 1 no size) and are not counted.')
    const rows = within(screen.getByTestId('place-rate-projects')).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(6)
    expect(within(rows[0]).getByRole('link', { name: 'Sky One' })).toHaveAttribute('href', '/pune/upper-kharadi/sky-one')
    expect(rows[0]).toHaveTextContent('2 BHK 760 sq ft: ₹83.6 L (₹11,000/sq ft)')
    expect(rows[5]).toHaveTextContent('far from the rest')
    expect(within(rows[2]).queryByRole('link')).toBeNull()      // not on the list (no page here): named, not linked
    // its place among the rates: our figure first, the portals' asking rates after it
    expect(rate.compareDocumentPosition(screen.getByTestId('hub-guide-rates')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((x) => JSON.parse(x.textContent || '{}'))
    const faq = ld.find((x) => x['@type'] === 'FAQPage').mainEntity
    expect(faq.find((q: { name: string }) => q.name === 'What is the price per sq ft in Upper Kharadi?').acceptedAnswer.text).toMatch(/^New flats in Upper Kharadi cost a median ₹11,914/)
  })

  it('says no rate when too few projects give a carpet area, and keeps "2 BHK from" in the facts', async () => {
    mockRate.now = { ...RATE, per_sqft: null, projects: 3 }
    try {
      render(await PlaceProjectsPage({ params }))
      expect(screen.queryByTestId('place-rate')).toBeNull()
      expect(screen.getByTestId('hub-facts')).not.toHaveTextContent('Per sq ft')
      expect(screen.getByTestId('hub-facts')).toHaveTextContent('2 BHK from')
    } finally {
      mockRate.now = RATE
    }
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
  it('keeps the title within what Google shows, the place first, and the guide\'s "area guide" once the guide is folded in', () => {
    expect(hubTitle('Upper Kharadi', 19).length).toBeLessThanOrEqual(70)
    expect(hubTitle('Upper Kharadi', 19)).toMatch(/^Upper Kharadi, Pune: 19 Projects/)
    expect(hubTitle('Upper Kharadi', 19, true)).toBe('Upper Kharadi, Pune: 19 Projects, Prices, Metro & Area Guide')
    expect(hubTitle('Upper Kharadi', 19, true).length).toBeLessThanOrEqual(70)
  })

  it('cuts the guide\'s summary to its first sentence for the line under the name', () => {
    expect(firstSentence("Upper Kharadi is the newer stretch between Kharadi's IT parks and Wagholi. Here is every big project.")).toBe(
      "Upper Kharadi is the newer stretch between Kharadi's IT parks and Wagholi.")
    expect(firstSentence('Prices from ₹79 L. to ₹2.4 Cr are listed')).toBe('Prices from ₹79 L. to ₹2.4 Cr are listed')
    expect(firstSentence('One sentence only.')).toBe('One sentence only.')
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
