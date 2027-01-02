import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { priceAskMessage } from '@/lib/site/listFilter'

const trackEvent = jest.fn()
jest.mock('@/lib/site/tracking', () => ({ ...jest.requireActual('@/lib/site/tracking'), trackEvent: (...a: unknown[]) => trackEvent(...a) }))
jest.mock('@/lib/site/api', () => ({ getCatalog: async () => [] }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children, liftChat }: { children: React.ReactNode; liftChat?: boolean }) => <div data-testid="shell" data-lift={String(!!liftChat)}>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))
const row = (i: number) => ({
  rank: i, slug: `p-${i}`, path: `/pune/wagholi/p-${i}`, name: `Project ${i}`, legal_name: `Project ${i}`, regno: `P${i}`, promoter: 'B', builder_slug: null,
  registered_on: '2026-06-01', completion_now: '2027-12-31', completion_at_registration: '2027-12-31', units_total: 100, units_booked: 40,
  reason: 'x', source: 'MahaRERA', photo: null, price_from: 4_500_000, price_to: null, price_all_in: true, price_cmp: 4_500_000,
})
const base = {
  place: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, intent: 'all', possession: null, builder: null, builder_name: null, bhk: null, budget: null, budget_label: null,
  title: 't', h1: 'h', answer: 'x', count: 2, changes: [], month: null, page_updated: null, indexable: true, as_of: '2026-12-24', source: 'MahaRERA', rows: [row(1), row(2)],
}
let mockList: Record<string, unknown>
jest.mock('@/lib/site/facets', () => ({ ...jest.requireActual('@/lib/site/facets'), getFacets: async () => [], getFacet: async () => mockList, getFacetQuiet: async () => null }))
jest.mock('@/lib/site/register', () => ({ ...jest.requireActual('@/lib/site/register'), getRegisterPlaces: async () => [] }))
import FacetPageView from '@/app/projects/area/[place]/[...facet]/page'

const show = async () => render(await FacetPageView({ params: Promise.resolve({ place: 'wagholi', facet: ['x'] }) }))
const bar = () => screen.getByTestId('list-ask-bar')
const said = () => decodeURIComponent(bar().querySelector('a')!.getAttribute('href')!)

beforeEach(() => {
  trackEvent.mockClear()
  process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = '919800000000'
  window.history.replaceState(null, '', '/pune/wagholi/2-bhk')
})

it('asks for the listed size\'s prices, follows the filters, and counts the tap', async () => {
  mockList = { ...base, path: '/pune/wagholi/2-bhk', bhk: 2 }
  window.history.replaceState(null, '', '/pune/wagholi/2-bhk?possession=2027')
  await show()
  expect(bar()).toHaveTextContent('Ask for 2 BHK prices on WhatsApp')
  expect(said()).toContain('wa.me/919800000000?text=Hi Avasetu, please send me prices of 2 BHK flats in Wagholi (possession by 2027). ')
  expect(said()).toContain('/pune/wagholi/2-bhk?possession=2027')
  expect(said()).not.toMatch(/floor plan|price sheet/i)   // only what the list holds is promised
  expect(screen.getByTestId('shell').getAttribute('data-lift')).toBe('true')
  fireEvent.click(bar().querySelector('a')!)
  expect(trackEvent).toHaveBeenCalledWith('whatsapp_click', 'avasetu', undefined)
})

it('asks a budget list\'s prices by its budget', async () => {
  mockList = { ...base, path: '/pune/wagholi/under-50-lakh', budget: 'under-50-lakh', budget_label: 'under 50 lakh' }
  await show()
  expect(bar()).toHaveTextContent('Ask for prices on WhatsApp')
  expect(said()).toContain('prices of homes under 50 lakh in Wagholi. ')
})

it('steps aside while the buyer types their number', async () => {
  mockList = { ...base, path: '/pune/wagholi/2-bhk', bhk: 2 }
  await show()
  fireEvent.click(screen.getAllByTestId('callback-open')[0])
  const phone = screen.getByLabelText('Your mobile number')
  fireEvent.focusIn(phone)
  expect(bar().className).toContain('hidden ')
  fireEvent.focusOut(phone)
  expect(bar().className.startsWith('fixed')).toBe(true)
})

it('is not on other lists, on an empty one, or with no WhatsApp number', async () => {
  mockList = { ...base, path: '/pune/wagholi/new-launches', intent: 'new-launches' }
  const other = await show()
  expect(screen.queryByTestId('list-ask-bar')).toBeNull()
  other.unmount()
  mockList = { ...base, path: '/pune/wagholi/2-bhk', bhk: 2, rows: [], count: 0 }
  const empty = await show()
  expect(screen.queryByTestId('list-ask-bar')).toBeNull()
  empty.unmount()
  process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = ''
  mockList = { ...base, path: '/pune/wagholi/2-bhk', bhk: 2 }
  await show()
  expect(screen.queryByTestId('list-ask-bar')).toBeNull()
})

it('names the size, budget and area in words the bot reads', () => {
  expect(priceAskMessage('2 BHK flats in Kharadi', 'U')).toBe('Hi Avasetu, please send me prices of 2 BHK flats in Kharadi. U')
})
