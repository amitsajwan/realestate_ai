import { render, screen, within } from '@testing-library/react'
import React from 'react'

// A story placed in Talegaon is found from Talegaon's page (docs/plan/newsroom-pune-wide.md step 6): every /pune/<place> page,
// not only a hub, shows the place's news, its trackers and our posts, and leaves the block out when it has none.
jest.mock('@/lib/site/api', () => ({ ...jest.requireActual('@/lib/site/api'), getCatalog: async () => [] }))
jest.mock('@/lib/site/hubs', () => ({ getUpcomingBriefs: async () => [], getActive: async () => [], getAreaMap: async () => null, getListed: async () => new Map() }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, usePathname: () => '/' }))
jest.mock('@/lib/site/facets', () => ({ ...jest.requireActual('@/lib/site/facets'), getFacets: async () => [], getPlacePrices: async () => null }))
jest.mock('@/lib/site/research', () => ({ ...jest.requireActual('@/lib/site/research'), getPlaceResearch: async () => null }))
jest.mock('@/lib/site/compare', () => ({ ...jest.requireActual('@/lib/site/compare'), getAreaPairs: async () => [] }))
const mockPlaces = () => [{ key: 'talegaon', slug: 'talegaon', name: 'Talegaon', zone: 'North Pune and Chakan', projects: 1, indexable: 1 }]
jest.mock('@/lib/site/register', () => ({
  ...jest.requireActual('@/lib/site/register'),
  getRegisterPlaces: async () => mockPlaces(),
  getRegisterPlacesOrThrow: async () => mockPlaces(),
  getRegisterProjects: async () => [
    { slug: 'green-one', regno: 'P1', name: 'GREEN ONE', area: 'talegaon', completion_now: '2028-06-30', indexable: true, stage: null,
      promoter: 'Green Builders', units_total: 100, units_booked: 40, page_updated: '2026-12-10T08:00:00+00:00' },
  ],
}))
const mockNews = jest.fn()
const mockPosts = jest.fn()
const mockTrackers = jest.fn()
jest.mock('@/components/localities/areaFeed', () => ({
  ...jest.requireActual('@/components/localities/areaFeed'),
  getAreaNews: (...a: unknown[]) => mockNews(...a),
  getAreaPosts: (...a: unknown[]) => mockPosts(...a),
}))
jest.mock('@/lib/news/trackers', () => ({ ...jest.requireActual('@/lib/news/trackers'), fetchTrackers: (...a: unknown[]) => mockTrackers(...a) }))

import PlaceProjectsPage from '@/app/projects/area/[place]/page'

const params = Promise.resolve({ place: 'talegaon' })
const STORY = { id: 'talegaon-ring-road-a1b2c3', headline: 'Ring Road land work starts near Talegaon', summary: 'The state has begun buying land.',
  source_name: 'Pune Mirror', published_at: '2026-12-17T05:00:00Z' }

beforeEach(() => {
  mockNews.mockReset().mockResolvedValue([STORY])
  mockPosts.mockReset().mockResolvedValue([])
  mockTrackers.mockReset().mockResolvedValue([])
})

it('shows the place news on a place page that is not a hub, asking for this place by its key', async () => {
  render(await PlaceProjectsPage({ params }))
  const block = screen.getByTestId('place-news')
  expect(within(block).getByRole('heading', { name: 'Talegaon news' })).toBeInTheDocument()
  expect(within(block).getByRole('link', { name: STORY.headline })).toHaveAttribute('href', `/news/${STORY.id}`)
  expect(block).toHaveTextContent('Pune Mirror')
  expect(mockNews).toHaveBeenCalledWith({ key: 'talegaon', slug: 'talegaon' }, 5)
  expect(mockTrackers).toHaveBeenCalledWith('talegaon', expect.any(Number))
})

it('leaves the news block out when the place has no stories, posts or trackers of its own', async () => {
  mockNews.mockResolvedValue([])
  // a city-wide tracker alone (it names no place) is not news about Talegaon
  mockTrackers.mockResolvedValue([{ slug: 'home-loan-rates', title: 'Home loan rates', areas: [] }])
  render(await PlaceProjectsPage({ params }))
  expect(screen.queryByTestId('place-news')).toBeNull()
})

it('shows the trackers when one of them names this place among its places', async () => {
  mockNews.mockResolvedValue([])
  mockTrackers.mockResolvedValue([
    { slug: 'pune-ring-road', name: 'Pune Ring Road', title: 'Pune Ring Road', summary: '', kind: 'project', areas: [], places: [{ slug: 'talegaon', name: 'Talegaon' }],
      stages: [], stage: null, status: 'Land is being bought.', status_date: '2026-12-01', as_of: '2026-12-01', status_sources: [], next: null, means: '',
      updated: '2026-12-01', report_count: 0, newer_reports: 0, latest: null, history: [], timeline: [], reference: null },
  ])
  render(await PlaceProjectsPage({ params }))
  expect(within(screen.getByTestId('place-news')).getByText('Pune Ring Road')).toBeInTheDocument()
})

it('keeps the page when the news cannot be read', async () => {
  mockNews.mockRejectedValue(new Error('down'))
  mockTrackers.mockRejectedValue(new Error('down'))
  render(await PlaceProjectsPage({ params }))
  expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Talegaon')
  expect(screen.queryByTestId('place-news')).toBeNull()
})
