import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { choices, fits, readFilters, shortlistMessage } from '@/lib/site/listFilter'

jest.mock('@/lib/site/api', () => ({ getCatalog: async () => [] }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <div>{children}</div> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))
const row = (i: number, more: Record<string, unknown> = {}) => ({
  rank: i, slug: `p-${i}`, path: `/pune/kharadi/p-${i}`, name: `Project ${i}`, legal_name: `Project ${i}`, regno: `P${i}`, promoter: 'B', builder_slug: null,
  registered_on: '2026-06-01', completion_now: '2027-12-31', completion_at_registration: '2027-12-31', units_total: 100, units_booked: 40,
  reason: 'x', source: 'MahaRERA', photo: null, price_from: 7_800_000, price_to: null, price_all_in: true, price_cmp: 7_800_000, ...more,
})
const LIST = {
  key: 'kharadi|all|2bhk', path: '/pune/kharadi/2-bhk', place: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, intent: 'all', possession: null, builder: null,
  builder_name: null, bhk: 2, title: '2 BHK Flats in Kharadi', h1: '2 BHK flats in Kharadi', answer: 'x', count: 3, changes: [], month: null, page_updated: null,
  indexable: true, as_of: '2026-12-24', source: 'MahaRERA', possession_range: { from: '2027-12-31', to: '2030-06-30' },
  rows: [row(1, { size_area: { low: 650, high: 720, kind: 'carpet area' } }), row(2, { completion_now: '2030-06-30', price_from: 15_000_000, price_cmp: 16_800_000, price_all_in: false }), row(3, { completion_now: '2028-06-30' })],
}
jest.mock('@/lib/site/facets', () => ({ ...jest.requireActual('@/lib/site/facets'), getFacets: async () => [], getFacet: async () => LIST, getFacetQuiet: async () => null }))
jest.mock('@/lib/site/register', () => ({ ...jest.requireActual('@/lib/site/register'), getRegisterPlaces: async () => [] }))
import FacetPageView, { generateMetadata } from '@/app/projects/area/[place]/[...facet]/page'

const params = Promise.resolve({ place: 'kharadi', facet: ['2-bhk'] })
beforeEach(() => { process.env.NEXT_PUBLIC_WHATSAPP_NUMBER = '919800000000'; window.history.replaceState(null, '', '/pune/kharadi/2-bhk') })

it('says the listed size\'s own line on every card, and says when no source gives its area', async () => {
  render(await FacetPageView({ params }))
  const lines = screen.getAllByTestId('size-line').map((x) => x.textContent)
  expect(lines).toEqual(['2 BHK · 650-720 sq ft carpet · from ₹78 L', '2 BHK · size not published · from ₹1.5 Cr + taxes', '2 BHK · size not published · from ₹78 L'])
  expect(screen.getByTestId('possession-range')).toHaveTextContent('from Dec 2027 to Jun 2030')
})

it('filters by an address\'s budget and possession, on the plain list\'s canonical', async () => {
  window.history.replaceState(null, '', '/pune/kharadi/2-bhk?budget=1cr')
  render(await FacetPageView({ params }))
  expect(screen.getAllByTestId('facet-row')).toHaveLength(2)
  expect(screen.getByTestId('filter-count')).toHaveTextContent('2 of 3 projects match')
  const wa = () => decodeURIComponent(screen.getByTestId('shortlist-whatsapp').getAttribute('href')!)
  expect(wa()).toContain('2 BHK in Kharadi, Pune (budget up to ₹1 Cr all inclusive). Project 1, Project 3.')
  fireEvent.change(screen.getByLabelText('Possession filed'), { target: { value: '2027' } })
  expect(screen.getAllByTestId('facet-row')).toHaveLength(1)
  expect(window.location.search).toBe('?budget=1cr&possession=2027')
  fireEvent.click(screen.getByRole('button', { name: 'Show all' }))
  expect(screen.getAllByTestId('facet-row')).toHaveLength(3)
  expect(window.location.search).toBe('')
  expect((await generateMetadata({ params })).alternates?.canonical).toMatch(/\/pune\/kharadi\/2-bhk$/)
})

it('reads only filters it knows, and leaves out a row that lacks the fact asked about', () => {
  expect(readFilters('?budget=<x>&possession=soon')).toEqual({ budget: '', possession: '' })
  const r = { name: 'A', price: null, from: null, to: null }
  expect(fits(r, { budget: '1cr', possession: '' })).toBe(false)
  expect(fits(r, { budget: '', possession: '' })).toBe(true)
  expect(choices([{ ...r, price: 4_000_000, from: '2027-01-01' }, { ...r, price: 9_000_000, from: '2028-01-01' }])).toEqual({ budgets: ['50l', '75l'], years: ['2027'] })
  expect(shortlistMessage('L', 'U', { budget: '', possession: '' }, ['a', 'b', 'c', 'd', 'e', 'f'])).toBe('Hi Avasetu, please send me this shortlist: L. a, b, c, d, e and 1 more. U')
})

it('on a list that leads with price, cards say the day checked and the search description says the all-inclusive price', async () => {
  const before = { ...LIST, rows: LIST.rows }
  Object.assign(LIST, { tuned: true, rows: [row(1, { price_from: 7_000_000, price_all_in: false, price_cmp: 7_800_000, price_checked: '2026-12-28' })] })
  render(await FacetPageView({ params }))
  expect(screen.getByTestId('size-line')).toHaveTextContent('from ₹70 L + taxes · checked 28 Dec 2026')
  expect((await generateMetadata({ params })).description).toContain('from ₹78 L')
  Object.assign(LIST, { tuned: false, rows: before.rows })
})
