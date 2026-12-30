import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { TodayScreen } from '@/components/app/home/TodayScreen'
import { createFixtureApi } from '@/lib/app/fixtures'
import { setupSteps, todoRows } from '@/lib/app/home'
import type { AppApi, BusinessToday } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

let fx: AppApi
const getToday = jest.fn()
const listListings = jest.fn()
const threads = jest.fn()
const getNotifications = jest.fn()
const getUpcoming = jest.fn()
const loadBrand = jest.fn()
const updateLead = jest.fn()
let mockOwner = false
jest.mock('@/lib/app/client', () => ({
  api: {
    getToday: () => getToday(),
    listLeads: () => fx.listLeads(),
    listListings: () => listListings(),
    getWeeklyReport: () => fx.getWeeklyReport(),
    updateLead: (...a: unknown[]) => updateLead(...a),
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { threads: () => threads() } }))
jest.mock('@/lib/app/whatsapp', () => ({ getNotifications: () => getNotifications() }))
jest.mock('@/lib/app/content', () => ({ contentApi: { getUpcoming: () => getUpcoming() } }))
jest.mock('@/lib/app/branding', () => ({ brandingApi: { load: () => loadBrand() }, assetUrl: (u: string) => u }))
let mockSite: string | null = 'https://example.test/agent/amit'
jest.mock('@/lib/app/session', () => ({ getSiteUrl: () => mockSite }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockOwner, useRole: () => (mockOwner ? 'admin' : 'agent'), useManagesLeads: () => mockOwner, useChair: () => null }))
jest.mock('@/components/app/AppShell', () => ({ countWaitingPosts: (x: unknown[]) => x.length }))

const brand = (over: Record<string, unknown> = {}) => ({
  slug: 'amit', agent_name: 'Amit Sajwan', branding_data: { logo: '/l.png', rera_agent_no: 'A5210001' }, rera_due_at: null, ...over,
})
const note = (kind: string) => ({ id: kind + Math.random(), kind, summary: '', ref: {}, created_at: '', read: false })

beforeEach(() => {
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  mockOwner = false
  mockSite = 'https://example.test/agent/amit'
  getToday.mockReset().mockImplementation(() => fx.getToday())
  listListings.mockReset().mockImplementation(() => fx.listListings())
  threads.mockReset().mockResolvedValue([])
  getNotifications.mockReset().mockResolvedValue({ items: [], unread: 0 })
  getUpcoming.mockReset().mockResolvedValue([])
  loadBrand.mockReset().mockResolvedValue(brand())
  updateLead.mockReset().mockResolvedValue({})
  nav.reset('/studio')
  try { window.localStorage.clear() } catch { /* ignore */ }
})

describe('Studio home', () => {
  it('greets the agent by first name and puts Add listing and Share my website on top', async () => {
    render(<TodayScreen />)
    expect(await screen.findByRole('heading', { level: 1, name: /, Amit$/ })).toBeInTheDocument()
    expect(screen.getByTestId('quick-add-listing')).toHaveAttribute('href', '/studio/listings/new')
    const copied = jest.fn(async () => undefined)
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: copied } })
    fireEvent.click(screen.getByTestId('quick-share-site'))
    await waitFor(() => expect(copied).toHaveBeenCalledWith(expect.stringContaining('https://example.test/agent/amit')))
    expect(screen.getByRole('link', { name: 'My brand and website' })).toHaveAttribute('href', '/studio/profile')
  })

  it('shows who needs them in four groups with their counts, each person in one group only', async () => {
    render(<TodayScreen />)
    const buyers = within(await screen.findByRole('region', { name: 'Your buyers' }))
    const seen: string[] = []
    for (const [label, who] of [['New lead', ['Rohit Deshmukh']], ['Need attention', []], ['Overdue', ['Sneha Kulkarni']], ['Scheduled today', ['Priya Nair']]] as const) {
      const pick = buyers.getByRole('button', { name: new RegExp(label) })
      fireEvent.click(pick)
      const cards = within(buyers.getByRole('region', { name: label })).queryAllByRole('listitem')
      expect(pick).toHaveTextContent(String(cards.length))
      const names = cards.map((c) => within(c).getAllByRole('link')[0].textContent!)
      expect(names).toEqual(expect.arrayContaining([...who]))
      seen.push(...names)
    }
    expect(new Set(seen).size).toBe(seen.length)
  })

  it('says All leads once: under the buyers, or on top when there is no website to share yet', async () => {
    const { unmount } = render(<TodayScreen />)
    const list = await screen.findByRole('region', { name: 'Your buyers' })
    expect(screen.getAllByRole('link', { name: 'All leads' })).toHaveLength(1)
    expect(within(list).getByRole('link', { name: 'All leads' })).toHaveAttribute('href', '/studio/leads')
    unmount()
    mockSite = null
    render(<TodayScreen />)
    const again = await screen.findByRole('region', { name: 'Your buyers' })
    expect(screen.getAllByRole('link', { name: 'All leads' })).toHaveLength(1)
    expect(within(again).queryByRole('link', { name: 'All leads' })).toBeNull()
  })

  it('Call dials and opens the lead, which asks how it went', async () => {
    render(<TodayScreen />)
    const buyers = within(await screen.findByRole('region', { name: 'Your buyers' }))
    fireEvent.click(buyers.getByRole('button', { name: /New lead/ }))
    const call = buyers.getByRole('link', { name: 'Call Rohit Deshmukh' })
    expect(call).toHaveAttribute('href', 'tel:+919822012345')
    fireEvent.click(call)
    expect(nav.router.push).toHaveBeenCalledWith('/studio?lead=c1&do=call', { scroll: false })   // over Home, not the lead's page
    expect(updateLead).not.toHaveBeenCalled()
  })

  it('folds listings to confirm and marketing nudges into single to-do rows, each opening its list', async () => {
    render(<TodayScreen />)
    const confirm = await screen.findByTestId('todo-freshness')
    expect(confirm).toHaveTextContent('2listings to confirm as still available (1 hidden from buyers)')
    expect(confirm).toHaveAttribute('href', '/studio/listings?tab=needs')
    expect(screen.getAllByTestId('todo-marketing')).toHaveLength(1)
    expect(screen.queryByText(/AI recommends/)).toBeNull()
    expect(screen.queryByRole('button', { name: /Create marketing/ })).toBeNull()
  })

  it('agents never ask for posts; the owner sees posts, join requests and passed buyers', async () => {
    const { unmount } = render(<TodayScreen />)
    await screen.findByRole('region', { name: 'Your buyers' })
    expect(getUpcoming).not.toHaveBeenCalled()
    unmount()

    mockOwner = true
    getUpcoming.mockResolvedValue([{}, {}, {}])
    getNotifications.mockResolvedValue({ items: [note('invite_request'), note('buyer_passed'), note('new_chat_lead')], unread: 3 })
    threads.mockResolvedValue([{ needs_you: true }, { needs_you: false }])
    render(<TodayScreen />)
    expect(await screen.findByTestId('todo-posts')).toHaveTextContent('3posts waiting for your OK')
    expect(screen.getByTestId('todo-invites')).toHaveAttribute('href', '/studio/admin')
    expect(screen.getByTestId('todo-passed')).toHaveTextContent('1buyer was passed to you')
    expect(screen.getByTestId('todo-inbox')).toHaveAttribute('href', '/studio/inbox?tab=needs')
  })

  it('a new agent gets the setup steps and an all-caught-up note instead of empty lists', async () => {
    getToday.mockResolvedValue({ counts: { new_enquiries_24h: 0, hot: 0, site_visits: 0, follow_ups_due: 0, uncontacted: 0 }, hot_buyers: [], follow_ups: [], headline: '' })
    listListings.mockResolvedValue([])
    jest.spyOn(fx, 'listLeads').mockResolvedValue([])
    loadBrand.mockResolvedValue(brand({ branding_data: {} }))
    render(<TodayScreen />)
    const setup = await screen.findByRole('region', { name: 'Get set up' })
    expect(setup).toHaveTextContent('0 of 4 done')
    expect(within(setup).getByTestId('setup-listing')).toHaveAttribute('href', '/studio/listings/new')
    expect(screen.getByRole('region', { name: 'All caught up' })).toHaveTextContent('Add your first listing')
    expect(screen.queryByRole('region', { name: 'Your buyers' })).toBeNull()
  })

  it('with a RERA date set, the dated reminder shows and the setup list leaves that step out', async () => {
    loadBrand.mockResolvedValue(brand({ branding_data: {}, rera_due_at: '2099-01-10T00:00:00Z' }))
    render(<TodayScreen />)
    expect(await screen.findByTestId('rera-reminder')).toHaveTextContent('Add your MahaRERA agent number by')
    expect(screen.queryByTestId('setup-rera')).toBeNull()
  })

  it('the day summary failing shows a retry, and the rest of home still shows', async () => {
    getToday.mockRejectedValue(new Error('Cannot reach the server'))
    render(<TodayScreen />)
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Cannot reach the server'))
    expect(screen.getByTestId('todo-freshness')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('listings that cannot be loaded leave the confirm row out, never an error', async () => {
    listListings.mockRejectedValue(new Error('boom'))
    render(<TodayScreen />)
    await screen.findByRole('region', { name: 'Your buyers' })
    expect(screen.queryByTestId('todo-freshness')).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})

describe('home rules', () => {
  it('todoRows folds one marketing nudge to its listing and several to the live listings', () => {
    const zero = { inbox: 0, passed: 0, posts: 0, invites: 0, trials: 0, seo: 0, photos: 0, freshness: 0 }
    const m = (id: string) => ({ type: 'create_marketing' as const, title: `Start marketing for ${id}`, detail: '', priority: 3 as const, listing_id: id })
    expect(todoRows(zero, [m('x')])).toEqual([{ key: 'marketing', href: '/studio/listings/x/marketing', n: 1, text: 'Start marketing for x' }])
    expect(todoRows(zero, [m('x'), m('y')])[0]).toMatchObject({ href: '/studio/listings?tab=live', n: 2 })
    expect(todoRows({ ...zero, seo: 3 })[0].n).toBe(1)
    expect(todoRows(zero)).toEqual([])
  })

  it('todoRows puts buyers waiting for a person first, then agents asking to boost or remove posts', () => {
    const zero = { inbox: 2, passed: 0, posts: 0, invites: 0, trials: 0, seo: 0, photos: 0, freshness: 0 }
    const rows = todoRows({ ...zero, waiting: 3, postAsks: 1 })
    expect(rows.map((r) => r.key)).toEqual(['waiting', 'post-asks', 'inbox'])
    expect(rows[0]).toEqual({ key: 'waiting', href: '/studio/inbox?tab=needs', n: 3, text: 'buyers waiting for a person' })
    expect(rows[1].text).toBe('agent asked to boost or remove their posts')
  })

  it('setupSteps leaves the RERA and first-listing steps out for the owner', () => {
    const s = { hasLogo: true, hasRera: false, listings: 0, shared: false }
    expect(setupSteps({ ...s, owner: false }).map((x) => x.key)).toEqual(['brand', 'rera', 'listing', 'share'])
    expect(setupSteps({ ...s, owner: true }).map((x) => x.key)).toEqual(['brand', 'share'])
  })
})

describe('demo data', () => {
  it('a logged call takes the person off the overdue list, like the server', async () => {
    const api = createFixtureApi({ getItem: () => null, setItem: () => undefined })
    await api.updateLead('c2', { call: 'answered' })
    expect((await api.getToday()).follow_ups.find((f) => f.id === 'c2')).toBeUndefined()
    await api.updateLead('c1', { call: 'no_answer' })
    expect((await api.getLead('c1')).stage).toBe('contacted')
  })
})
