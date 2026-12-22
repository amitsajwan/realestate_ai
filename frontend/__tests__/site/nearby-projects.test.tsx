// "Projects near <name>" on the public project page (owner, 22 Dec 2026): 2 km in the page itself, 5 km and the rest on a tap.
import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { renderToStaticMarkup } from 'react-dom/server'
import NearbyProjects, { howFar } from '@/components/site/NearbyProjects'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { NearbyList, NearbyProject, RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const near = (n: number, km: number, o: Partial<NearbyProject> = {}): NearbyProject => ({
  slug: `p-${n}`, path: `/pune/kharadi/p-${n}`, name: `Project ${n}`, area: 'Kharadi', km, bhk: '2, 3 BHK', price_from: 8500000, price_all_in: true,
  possession: 'Dec 2028', sold_out: false, ...o,
})
const list = (km: 2 | 5, total: number, have = total): NearbyList => ({ km, total, items: Array.from({ length: have }, (_, i) => near(i, 0.4 + i / 10)) })
const mockFetch = jest.fn()
beforeEach(() => { mockFetch.mockReset(); global.fetch = mockFetch as unknown as typeof fetch })
const answer = (data: unknown) => mockFetch.mockResolvedValueOnce({ ok: true, json: async () => data })

it('says a distance the way a person would', () => {
  expect([0, 0.4, 1, 4.96].map(howFar)).toEqual(['under 100 m', '400 m', '1.0 km', '5.0 km'])
})

it('shows the nearest within 2 km with no request, and marks a sold-out one', () => {
  render(<NearbyProjects slug="mine" name="Mine" first={{ km: 2, total: 2, items: [near(1, 0.4), near(2, 0.2, { sold_out: true })] }} />)
  expect(screen.getByText('2 projects within 2 km in a straight line, nearest first.')).toBeInTheDocument()
  const row = screen.getByRole('link', { name: /Project 1/ })
  expect(row).toHaveAttribute('href', '/pune/kharadi/p-1')
  expect(row).toHaveTextContent(/400 m.*Kharadi · 2, 3 BHK · from ₹85 L all in · possession Dec 2028/)
  expect(screen.getByRole('link', { name: /Project 2/ })).toHaveTextContent('Sold out')
  expect(screen.queryByRole('button', { name: /Show all/ })).toBeNull()
  expect(mockFetch).not.toHaveBeenCalled()
})

it('reads 5 km when it is tapped, once', async () => {
  answer(list(5, 9))
  render(<NearbyProjects slug="mine" name="Mine" first={list(2, 1)} />)
  fireEvent.click(screen.getByRole('button', { name: '5 km' }))
  expect(await screen.findByText('9 projects within 5 km in a straight line, nearest first.')).toBeInTheDocument()
  expect(mockFetch.mock.calls[0][0]).toMatch(/\/api\/v1\/public\/register\/projects\/mine\/nearby\?km=5$/)
  expect(screen.getAllByRole('listitem')).toHaveLength(6)
  fireEvent.click(screen.getByRole('button', { name: 'Show all 9' }))
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(9))
  fireEvent.click(screen.getByRole('button', { name: '2 km' }))
  fireEvent.click(screen.getByRole('button', { name: '5 km' }))
  expect(mockFetch).toHaveBeenCalledTimes(1)
})

it('reads the rest of the 2 km list for "Show all", and offers another try when it fails', async () => {
  mockFetch.mockRejectedValueOnce(new Error('offline'))
  render(<NearbyProjects slug="mine" name="Mine" first={list(2, 20, 12)} />)
  fireEvent.click(screen.getByRole('button', { name: 'Show all 20' }))
  const alert = await screen.findByRole('alert')
  expect(screen.getAllByRole('listitem')).toHaveLength(6)   // what the page had stays
  answer(list(2, 20))
  fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(screen.getAllByRole('listitem')).toHaveLength(20))
})

describe('on the project page', () => {
  const same = (slug: string) => ({ slug, path: `/pune/kharadi/${slug}`, name: `Area ${slug}`, completion_now: '2029-01-01' })
  const P = {
    slug: 'mine', name: 'MINE', regno: 'P52100000001', promoter: 'B', pincode: '411014', area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' },
    completion_now: '2029-12-31', completion_at_registration: '2029-12-31', units_total: 100, units_booked: 40, details: {}, paragraph: '',
    indexable: true, same_area: [same('p-0'), same('other')], source: 'MahaRERA public records', nearby: list(2, 3),
  } as unknown as RegisterProject
  const page = (p: RegisterProject) => new DOMParser().parseFromString(renderToStaticMarkup(
    <RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />), 'text/html')

  it('is in the server HTML with its links, and the area list does not repeat a project', () => {
    const doc = page(P)
    const links = [...doc.querySelectorAll('[data-testid="nearby-projects"] a')].map((a) => a.getAttribute('href'))
    expect(links).toEqual(['/pune/kharadi/p-0', '/pune/kharadi/p-1', '/pune/kharadi/p-2'])
    const area = [...doc.querySelectorAll('[data-testid="compare"] li a')].map((a) => a.getAttribute('href'))
    expect(area).toEqual(['/pune/kharadi/other'])
  })

  it('is left out without a checked position, and the area list is whole', () => {
    const doc = page({ ...P, nearby: null })
    expect(doc.querySelector('[data-testid="nearby-projects"]')).toBeNull()
    expect(doc.querySelectorAll('[data-testid="compare"] li a')).toHaveLength(2)
  })
})
