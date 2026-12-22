// "Projects near <name>" on the public project page (owner, 22 Dec 2026): the first rows in the page itself, 5 km and the rest on a tap.
import React from 'react'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { renderToStaticMarkup } from 'react-dom/server'
import NearbyProjects from '@/components/site/NearbyProjects'
import { howFar } from '@/components/site/ProjectRow'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { NearbyList, NearbyProject, RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const near = (n: number, km: number, o: Partial<NearbyProject> = {}): NearbyProject => ({
  slug: `p-${n}`, path: `/pune/kharadi/p-${n}`, name: `Project ${n}`, area: 'Kharadi', km, bhk: '2, 3 BHK', price_from: 8500000, price_all_in: true,
  possession: 'Dec 2028', sold_out: false, ...o,
})
const some = (from: number, n: number, km = 0.4) => Array.from({ length: n }, (_, i) => near(from + i, km + (from + i) / 100))
const list = (o: Partial<NearbyList> & Pick<NearbyList, 'items'>): NearbyList => ({ km: 2, total: o.items.length, count: o.items.length, sold_out: false, ...o })
const mockFetch = jest.fn()
beforeEach(() => { mockFetch.mockReset(); global.fetch = mockFetch as unknown as typeof fetch; Element.prototype.scrollIntoView = jest.fn(); window.history.replaceState(null, '') })
const answer = (data: unknown) => mockFetch.mockResolvedValueOnce({ ok: true, json: async () => data })

it('says a distance the way a person would', () => {
  expect([0, 0.4, 1, 4.96].map(howFar)).toEqual(['under 100 m', '400 m', '1.0 km', '5.0 km'])
})

const rows = () => screen.getAllByRole('listitem')
const tap = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))

it('shows the nearest within 2 km with no request, and a sold-out one with its tag and no price', () => {
  render(<NearbyProjects slug="mine" name="Mine" first={list({ sold_out: true, items: [near(1, 0.4), near(2, 0.2, { sold_out: true }), near(3, 1, { price_from: null })] })} />)
  expect(screen.getByText('3 projects with a checked map position within 2 km in a straight line, nearest first, sold-out ones last.')).toBeInTheDocument()
  const row = screen.getByRole('link', { name: /Project 1/ })
  expect(row).toHaveAttribute('href', '/pune/kharadi/p-1')
  expect(row).toHaveTextContent('Project 1 400 m from ₹85 L all in Kharadi 2, 3 BHK · possession Dec 2028')
  expect(screen.getByRole('link', { name: /Project 2/ })).toHaveTextContent('Sold out')
  expect(screen.getByRole('link', { name: /Project 2/ })).not.toHaveTextContent('₹')
  expect(screen.getByRole('link', { name: /Project 3/ })).toHaveTextContent('Price on request')
  expect(screen.queryByRole('button', { name: /Show/ })).toBeNull()
  expect(mockFetch).not.toHaveBeenCalled()
})

it('5 km shows the projects farther than 2 km, and the first list stays on screen until they are here', async () => {
  let give: (v: unknown) => void = () => undefined
  mockFetch.mockReturnValueOnce(new Promise((r) => { give = r }))
  render(<NearbyProjects slug="mine" name="Mine" first={list({ items: some(0, 3) })} />)
  tap('5 km')
  expect(mockFetch.mock.calls[0][0]).toMatch(/\/api\/v1\/public\/register\/projects\/mine\/nearby\?km=5&skip=0$/)
  expect(screen.getByText('Finding projects within 5 km…')).toBeInTheDocument()
  expect(rows()).toHaveLength(3)
  give({ ok: true, json: async () => list({ km: 5, total: 5, items: some(50, 2, 2.5) }) })
  expect(await screen.findByText('5 projects with a checked map position within 5 km in a straight line. These 2 are 2 to 5 km away, nearest first.')).toBeInTheDocument()
  expect(rows().map((r) => r.textContent)).toEqual([expect.stringContaining('Project 50'), expect.stringContaining('Project 51')])
  tap('2 km')
  await waitFor(() => expect(rows()).toHaveLength(3))
  tap('5 km')
  await waitFor(() => expect(rows()).toHaveLength(2))
  expect(mockFetch).toHaveBeenCalledTimes(1)
})

it('a failed 5 km keeps the 2 km list and its button, and can be tried again', async () => {
  mockFetch.mockRejectedValueOnce(new Error('offline'))
  render(<NearbyProjects slug="mine" name="Mine" first={list({ items: some(0, 3) })} />)
  tap('5 km')
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent('The 5 km list did not load.')
  expect(rows()).toHaveLength(3)
  expect(screen.getByRole('button', { name: '2 km' })).toHaveAttribute('aria-pressed', 'true')
  answer(list({ km: 5, total: 4, items: some(50, 1, 3) }))
  fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }))
  await waitFor(() => expect(rows()).toHaveLength(1))
  expect(screen.queryByRole('alert')).toBeNull()
})

it('a long list comes twelve at a time, goes on from the first new row, and folds again', async () => {
  answer(list({ count: 30, total: 30, items: some(12, 18) }))
  render(<NearbyProjects slug="mine" name="Mine" first={list({ count: 30, total: 30, items: some(0, 12) })} />)
  expect(rows()).toHaveLength(6)
  tap('Show 12 more of 30')
  await waitFor(() => expect(rows()).toHaveLength(18))
  expect(mockFetch.mock.calls[0][0]).toMatch(/km=2&skip=12$/)
  expect(screen.getByText(/Showing 18 of 30\./)).toBeInTheDocument()
  expect(document.activeElement).toBe(within(rows()[6]).getByRole('link'))
  tap('Show 12 more')
  await waitFor(() => expect(rows()).toHaveLength(30))
  expect(screen.queryByRole('button', { name: /more/ })).toBeNull()
  tap('Show fewer')
  expect(rows()).toHaveLength(6)
  expect(mockFetch).toHaveBeenCalledTimes(1)
})

it('Back from a project returns to the list and the row it was opened from; a fresh visit starts at the top', async () => {
  const first = list({ items: some(0, 12) })
  const one = render(<NearbyProjects slug="mine" name="Mine" first={first} />)
  tap('Show 6 more')
  await waitFor(() => expect(rows()).toHaveLength(12))
  const link = within(rows()[9]).getByRole('link')
  link.addEventListener('click', (e) => e.preventDefault())
  fireEvent.click(link)
  one.unmount()
  const back = render(<NearbyProjects slug="mine" name="Mine" first={first} />)
  await waitFor(() => expect(rows()).toHaveLength(12))
  expect(document.activeElement).toBe(within(rows()[9]).getByRole('link'))
  back.unmount()
  render(<NearbyProjects slug="mine" name="Mine" first={first} />)
  expect(rows()).toHaveLength(6)
})

it('a page with nothing within 2 km opens on 5 km, and 2 km says there is none', async () => {
  render(<NearbyProjects slug="mine" name="Mine" first={list({ km: 5, items: some(0, 1, 3) })} />)
  expect(screen.getByText('1 project with a checked map position within 5 km in a straight line, nearest first.')).toBeInTheDocument()
  tap('2 km')
  expect(await screen.findByText('No project with a checked map position within 2 km.')).toBeInTheDocument()
  expect(mockFetch).not.toHaveBeenCalled()
})

describe('on the project page', () => {
  const same = (slug: string) => ({ slug, path: `/pune/kharadi/${slug}`, name: `Area ${slug}`, completion_now: '2029-01-01' })
  const P = {
    slug: 'mine', name: 'MINE', regno: 'P52100000001', promoter: 'B', pincode: '411014', area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' },
    completion_now: '2029-12-31', completion_at_registration: '2029-12-31', units_total: 100, units_booked: 40, details: {}, paragraph: '',
    indexable: true, same_area: [same('p-0'), same('p-7'), same('other')], source: 'MahaRERA public records', nearby: list({ items: some(0, 12) }),
  } as unknown as RegisterProject
  const page = (p: RegisterProject) => new DOMParser().parseFromString(renderToStaticMarkup(
    <RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />), 'text/html')

  it('is in the server HTML with its links, and the area list does not repeat a project', () => {
    const doc = page(P)
    const links = [...doc.querySelectorAll('[data-testid="nearby-projects"] a')].map((a) => a.getAttribute('href'))
    expect(links).toEqual([0, 1, 2, 3, 4, 5].map((n) => `/pune/kharadi/p-${n}`))
    const area = [...doc.querySelectorAll('[data-testid="compare"] li a')].map((a) => a.getAttribute('href'))
    // p-7 is in the nearby list but not among the rows shown: its link stays here, so no page loses a link
    expect(area).toEqual(['/pune/kharadi/p-7', '/pune/kharadi/other'])
    expect(doc.querySelector('[data-testid="nearby-link"]')?.getAttribute('href')).toBe('#project-nearby')
    expect([...doc.querySelectorAll('nav a')].map((a) => a.getAttribute('href'))).toContain('#project-nearby')
  })

  it('is left out without a checked position, and the area list is whole', () => {
    const doc = page({ ...P, nearby: null })
    expect(doc.querySelector('[data-testid="nearby-projects"]')).toBeNull()
    expect(doc.querySelectorAll('[data-testid="compare"] li a')).toHaveLength(3)
    expect(doc.body.innerHTML).not.toContain('#project-nearby')
  })
})
