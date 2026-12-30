import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { AppShell, countWaitingPosts } from '@/components/app/AppShell'

let mockOwner = true
let mockUnknown = false
let mockRole: string | null = null   // set to see the shell as pre-sales or sales
let mockChair: unknown = null       // the chair in use, for teams (docs/plan/agent-teams.md)
let mockShut: string | null = null
let mockPath = '/studio/admin'
const mockUpcoming = jest.fn()
const mockStatus = jest.fn()
const mockRouter = { replace: jest.fn() }
jest.mock('next/navigation', () => ({ usePathname: () => mockPath, useRouter: () => mockRouter }))
const mockLeads = jest.fn()
jest.mock('@/lib/app/client', () => ({ isFixtureMode: () => false, api: { listLeads: () => mockLeads() } }))
jest.mock('@/components/app/agents/useIsOwner', () => ({
  useIsOwner: () => mockOwner,
  useOwnerState: () => (mockUnknown ? null : mockOwner ? 'owner' : 'agent'),
  useChair: () => mockChair,
  useNoChair: () => mockShut,
  useRole: () => (mockUnknown ? null : mockRole ?? (mockOwner ? 'admin' : 'agent')),
}))
jest.mock('@/lib/app/content', () => ({ contentApi: { getUpcoming: (...a: unknown[]) => mockUpcoming(...a) } }))
jest.mock('@/lib/app/newsroom', () => ({ newsroomApi: { getStatus: (...a: unknown[]) => mockStatus(...a) } }))
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { threads: async () => [] }, isExpired: () => false }))
const mockQueue = jest.fn()
jest.mock('@/lib/app/leadDesk', () => ({ ...jest.requireActual('@/lib/app/leadDesk'), deskApi: { queue: () => mockQueue() } }))
const mockNotes = jest.fn()
jest.mock('@/lib/app/whatsapp', () => ({ getNotifications: () => mockNotes() }))

const planned = (slug: string, channel = 'instagram') => ({ id: `${slug}-${channel}`, slug, channel, status: 'planned' })
const nav = () => within(screen.getByRole('navigation', { name: 'Main' }))
// Newsroom moved under More on 2026-12-05 (Leads took its place on the bar), Content on 2026-12-06 (Act now took its place);
// the computer's sidebar lists every place with its count
const side = () => within(screen.getByRole('navigation', { name: 'All sections' }))
const contentLink = () => side().getByRole('link', { name: /Content/, hidden: true })
const newsroomLink = () => side().getByRole('link', { name: /Newsroom/, hidden: true })

beforeEach(() => {
  mockOwner = true
  mockUnknown = false
  mockRole = null
  mockChair = null
  mockShut = null
  mockPath = '/studio/admin'
  mockUpcoming.mockReset().mockResolvedValue([])
  mockLeads.mockReset().mockResolvedValue([])
  mockQueue.mockReset().mockResolvedValue({ items: [], follow_ups: [] })
  mockNotes.mockReset().mockResolvedValue({ items: [], unread: 0 })
  mockStatus.mockReset().mockResolvedValue({ enabled: true, counts: { pending_review: 0 }, last_run_at: null, last_error: null })
})

describe('AppShell tabs', () => {
  it('owners get five items: Home, Act now, Inbox, Leads, More, with 12 px labels', async () => {
    render(<AppShell><p>x</p></AppShell>)
    const links = nav().getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/studio', '/studio/act', '/studio/inbox', '/studio/leads'])
    const more = nav().getByRole('button', { name: 'More' })
    expect(nav().getAllByRole('listitem')).toHaveLength(5)
    for (const el of [...links, more]) {
      expect(el.className).toContain('text-xs')
      expect(el.className).toContain('min-h-[60px]')
      expect(el.className).not.toContain('text-[10px]')
    }
    await waitFor(() => expect(mockStatus).toHaveBeenCalled())
  })

  it('More opens a sheet with the rest; a page inside More lights up the More tab', async () => {
    render(<AppShell><p>x</p></AppShell>)
    const more = nav().getByRole('button', { name: 'More' })
    expect(more).toHaveAttribute('aria-current', 'page')
    expect(more.className).toContain('text-[#0f2340]')
    expect(nav().getAllByRole('link').every((l) => !l.hasAttribute('aria-current'))).toBe(true)
    fireEvent.click(more)
    const sheet = screen.getByRole('dialog', { name: 'More' })
    const rows = within(sheet).getAllByRole('link')
    expect(rows.map((l) => l.getAttribute('href'))).toEqual(['/studio/dashboard', '/studio/content', '/studio/desk', '/studio/lead-board', '/studio/newsroom', '/studio/seo', '/studio/listings', '/studio/results', '/studio/radar', '/studio/agents', '/studio/site', '/studio/admin', '/studio/team', '/studio/press', '/studio/profile'])
    expect(rows[11]).toHaveAttribute('aria-current', 'page')
    expect(rows[0].className).toContain('min-h-[56px]')
    fireEvent.click(within(sheet).getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('dialog')).toBeNull()
    await waitFor(() => expect(mockStatus).toHaveBeenCalled())
  })

  it('a daily page lights its own tab, not More', async () => {
    mockPath = '/studio/act'
    render(<AppShell><p>x</p></AppShell>)
    expect(nav().getByRole('link', { name: /Act now/ })).toHaveAttribute('aria-current', 'page')
    expect(nav().getByRole('button', { name: 'More' })).not.toHaveAttribute('aria-current')
    await waitFor(() => expect(mockStatus).toHaveBeenCalled())
  })

  it('everyone else gets Home, Act now, Inbox, Leads and More (Dashboard, Listings, Lead board, Results, Content, Buyer radar, Area photos, My brand); Act now, Inbox and Leads count', async () => {
    mockOwner = false
    mockPath = '/studio/leads'
    mockLeads.mockResolvedValue([{ contact: { state: 'not_contacted' } }, { contact: { state: 'waiting_you' } }, { contact: { state: 'in_touch' } }])
    mockQueue.mockResolvedValue({ items: [{ lead_id: 'a' }, { lead_id: 'b' }, { lead_id: 'c' }], follow_ups: [] })
    render(<AppShell><p>x</p></AppShell>)
    const links = nav().getAllByRole('link')
    expect(links.map((l) => l.getAttribute('href'))).toEqual(['/studio', '/studio/act', '/studio/inbox', '/studio/leads'])
    await waitFor(() => expect(within(nav().getByRole('link', { name: /Act now/ })).getByTestId('nav-badge')).toHaveTextContent('3'))
    expect(nav().getAllByRole('listitem')).toHaveLength(5)
    expect(links[0].className).toContain('text-xs')
    expect(links[3]).toHaveAttribute('aria-current', 'page')
    await waitFor(() => expect(within(nav().getByRole('link', { name: /Leads/ })).getByTestId('nav-badge')).toHaveTextContent('2'))
    fireEvent.click(nav().getByRole('button', { name: 'More' }))
    const rows = within(screen.getByRole('dialog', { name: 'More' })).getAllByRole('link')
    expect(rows.map((l) => l.getAttribute('href'))).toEqual(['/studio/dashboard', '/studio/listings', '/studio/lead-board', '/studio/results', '/studio/content', '/studio/radar', '/studio/area-photos', '/studio/profile'])
    expect(mockUpcoming).not.toHaveBeenCalled()
    expect(mockStatus).not.toHaveBeenCalled()
  })

  it('an agent page inside More lights up More', async () => {
    mockOwner = false
    mockPath = '/studio/profile'
    render(<AppShell><p>x</p></AppShell>)
    expect(nav().getByRole('button', { name: 'More' })).toHaveAttribute('aria-current', 'page')
    await waitFor(() => expect(mockLeads).toHaveBeenCalled())
  })

  it("the owner's More carries the count of what waits inside it, and the sheet shows it on the row", async () => {
    mockStatus.mockResolvedValue({ enabled: true, counts: { pending_review: 2 }, last_run_at: null, last_error: null })
    mockLeads.mockResolvedValue([{ contact: { state: 'not_contacted' } }])
    render(<AppShell><p>x</p></AppShell>)
    const more = nav().getByRole('button', { name: /More/ })
    await waitFor(() => expect(within(more).getByTestId('nav-badge')).toHaveTextContent('2'))
    // Leads is on the bar now, with its own count
    await waitFor(() => expect(within(nav().getByRole('link', { name: /Leads/ })).getByTestId('nav-badge')).toHaveTextContent('1'))
    fireEvent.click(more)
    expect(within(screen.getByRole('dialog', { name: 'More' })).getByRole('link', { name: /Newsroom/, hidden: true })).toHaveTextContent('2')
  })
})

describe('AppShell badges', () => {
  it('Content counts waiting posts once per slug; Newsroom shows drafts waiting for review', async () => {
    mockUpcoming.mockResolvedValue([planned('a'), planned('a', 'facebook_page'), planned('b'), { ...planned('c'), status: 'approved' }])
    mockStatus.mockResolvedValue({ enabled: true, counts: { pending_review: 3 }, last_run_at: null, last_error: null })
    render(<AppShell><p>x</p></AppShell>)
    await waitFor(() => expect(within(contentLink()).getByTestId('nav-badge')).toHaveTextContent('2'))
    expect(within(newsroomLink()).getByTestId('nav-badge')).toHaveTextContent('3')
    expect(within(contentLink()).getByTestId('nav-badge').className).toContain('bg-[#f0b440]')
  })

  it('caps at 9+ and hides at 0', async () => {
    mockUpcoming.mockResolvedValue(Array.from({ length: 12 }, (_, i) => planned(`p${i}`)))
    mockStatus.mockResolvedValue({ enabled: true, counts: { pending_review: 0 }, last_run_at: null, last_error: null })
    render(<AppShell><p>x</p></AppShell>)
    // the phone bar caps at 9+ (Content's count is on More since 6 Dec 2026); the computer's sidebar shows the number
    await waitFor(() => expect(within(nav().getByRole('button', { name: /More/ })).getByTestId('nav-badge')).toHaveTextContent('9+'))
    expect(within(contentLink()).getByTestId('nav-badge')).toHaveTextContent('12')
    expect(within(newsroomLink()).queryByTestId('nav-badge')).toBeNull()
  })

  it('a failed call shows no badge and the bar still renders', async () => {
    mockUpcoming.mockRejectedValue(new Error('down'))
    mockStatus.mockResolvedValue({ enabled: true, counts: { pending_review: 4 }, last_run_at: null, last_error: null })
    render(<AppShell><p>x</p></AppShell>)
    await waitFor(() => expect(within(newsroomLink()).getByTestId('nav-badge')).toHaveTextContent('4'))
    expect(within(contentLink()).queryByTestId('nav-badge')).toBeNull()
    expect(nav().getAllByRole('listitem')).toHaveLength(5)
  })

  it('asks again when the app comes back to the front', async () => {
    render(<AppShell><p>x</p></AppShell>)
    await waitFor(() => expect(mockUpcoming).toHaveBeenCalledTimes(1))
    mockStatus.mockResolvedValue({ enabled: true, counts: { pending_review: 1 }, last_run_at: null, last_error: null })
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
    await waitFor(() => expect(within(newsroomLink()).getByTestId('nav-badge')).toHaveTextContent('1'))
    expect(mockUpcoming).toHaveBeenCalledTimes(2)
  })

  it('countWaitingPosts counts distinct planned slugs', () => {
    expect(countWaitingPosts([planned('a'), planned('a', 'facebook_page'), { ...planned('b'), status: 'published' }])).toBe(1)
    expect(countWaitingPosts([])).toBe(0)
  })
})

describe('owner-only screens', () => {
  it('tell an agent the screen is the owner\'s, with the way back, instead of a server error', () => {
    mockOwner = false
    for (const path of ['/studio/admin', '/studio/seo', '/studio/newsroom/projects', '/studio/site', '/studio/agents/a1', '/studio/press']) {
      mockPath = path
      const { unmount } = render(<AppShell><p>owner screen</p></AppShell>)
      expect(screen.getByTestId('owner-only')).toHaveTextContent('This screen is for the owner')
      expect(screen.getByRole('link', { name: 'Back to Home' })).toHaveAttribute('href', '/studio')
      expect(screen.queryByText('owner screen')).toBeNull()
      unmount()
    }
  })

  it('show the owner the screen, and an agent every screen that is theirs', () => {
    render(<AppShell><p>owner screen</p></AppShell>)
    expect(screen.getByText('owner screen')).toBeInTheDocument()
    mockOwner = false
    mockPath = '/studio/leads'
    render(<AppShell><p>agent screen</p></AppShell>)
    expect(screen.getByText('agent screen')).toBeInTheDocument()
  })

  it('wait without a flash of the note while it is not yet known who is signed in', () => {
    mockUnknown = true
    render(<AppShell><p>owner screen</p></AppShell>)
    expect(screen.queryByTestId('owner-only')).toBeNull()
    expect(screen.queryByText('owner screen')).toBeNull()
  })

  it("shows only the places every role shares until it knows who is signed in, never an agent's More", () => {
    mockUnknown = true
    mockPath = '/studio'
    render(<AppShell><p>x</p></AppShell>)
    expect(nav().getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual(['/studio', '/studio/act', '/studio/inbox', '/studio/leads'])
    expect(screen.queryByRole('link', { name: /Area photos/ })).toBeNull()
    expect(screen.queryByRole('link', { name: /Listings/ })).toBeNull()
  })
})

describe('pre-sales and sales (Studio roles, 15 Dec 2026)', () => {
  it('get the lead places and listings: Home, Act now, Inbox, Leads; under More the Dashboard, Listings, Desk, Lead board and My brand for pre-sales, the Dashboard, Listings and My profile for sales', async () => {
    for (const role of ['presales', 'sales']) {
      mockRole = role
      mockOwner = false
      mockPath = '/studio/leads'
      const { unmount } = render(<AppShell><p>x</p></AppShell>)
      expect(nav().getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual(['/studio', '/studio/act', '/studio/inbox', '/studio/leads'])
      fireEvent.click(nav().getByRole('button', { name: 'More' }))
      const rows = within(screen.getByRole('dialog', { name: 'More' })).getAllByRole('link')
      // pre-sales also open the Desk (team summary and Coverage); sales do not, nor the Lead board since 22 Dec 2026
      expect(rows.map((l) => l.getAttribute('href'))).toEqual(role === 'presales' ? ['/studio/dashboard', '/studio/listings', '/studio/desk', '/studio/lead-board', '/studio/profile'] : ['/studio/dashboard', '/studio/listings', '/studio/profile'])
      expect(rows[rows.length - 1]).toHaveTextContent(role === 'presales' ? 'My brand and website' : 'My profile')
      expect(side().queryByRole('link', { name: /SEO/ })).toBeNull()
      expect(side().queryByRole('link', { name: /Content/ })).toBeNull()
      unmount()
    }
    expect(mockUpcoming).not.toHaveBeenCalled()   // content and newsroom counts are the admin's
  })

  it("are told a screen is not part of their role: the owner's screens, an agent's posts and marketing a listing", () => {
    mockRole = 'presales'
    mockOwner = false
    for (const path of ['/studio/seo', '/studio/site', '/studio/team', '/studio/listings/abc/marketing', '/studio/content', '/studio/results']) {
      mockPath = path
      const { unmount } = render(<AppShell><p>screen</p></AppShell>)
      expect(screen.getByTestId('owner-only')).toHaveTextContent('This screen is not part of your role')
      expect(screen.queryByText('screen')).toBeNull()
      unmount()
    }
    for (const path of ['/studio/leads', '/studio/inbox', '/studio/act', '/studio/lead-board', '/studio/desk', '/studio/listings', '/studio/listings/new', '/studio/listings/abc']) {
      mockPath = path
      const { unmount } = render(<AppShell><p>lead screen</p></AppShell>)
      expect(screen.getByText('lead screen')).toBeInTheDocument()
      unmount()
    }
  })

  it('an agent still opens their listings', () => {
    mockOwner = false
    mockPath = '/studio/listings'
    render(<AppShell><p>listings</p></AppShell>)
    expect(screen.getByText('listings')).toBeInTheDocument()
  })
})

describe('AppShell sounds (18 Dec 2026: say what rang, and a switch to stop it)', () => {
  const note = (id: string, kind: string, summary: string) => ({ id, kind, summary, ref: { lead_id: 'L1' }, created_at: '', read: false })

  it('a new alert after the first read shows what rang, with the way to turn sounds off', async () => {
    jest.useFakeTimers()
    jest.setSystemTime(new Date('2026-12-18T06:30:00Z'))  // noon in India, outside quiet hours
    window.localStorage.clear()
    mockNotes.mockResolvedValueOnce({ items: [note('n1', 'lead_overdue', 'Old alert')], unread: 1 })
      .mockResolvedValue({ items: [note('n1', 'lead_overdue', 'Old alert'), note('n2', 'lead_overdue', 'Asha has waited 2 days for a call')], unread: 2 })
    render(<AppShell><p>x</p></AppShell>)
    await act(async () => { await Promise.resolve() })
    expect(screen.queryByTestId('sound-toast')).toBeNull()   // opening Studio never rings
    await act(async () => { jest.advanceTimersByTime(30_000) })
    await act(async () => { await Promise.resolve() })
    expect(screen.getByTestId('sound-toast')).toHaveTextContent('Asha has waited 2 days for a call')
    expect(screen.getByRole('link', { name: 'Asha has waited 2 days for a call' })).toHaveAttribute('href', '/studio/leads/L1')
    jest.useRealTimers()
  })

  it('the sidebar and the More sheet both have the sound switch', async () => {
    mockPath = '/studio'
    render(<AppShell><p>x</p></AppShell>)
    expect(side().getByRole('button', { name: /Sounds on/ })).toBeInTheDocument()
    fireEvent.click(nav().getByRole('button', { name: 'More' }))
    const sheet = within(screen.getByRole('dialog', { name: 'More' }))
    expect(sheet.getByRole('button', { name: /Sounds on/ })).toBeInTheDocument()
    await waitFor(() => expect(mockStatus).toHaveBeenCalled())
  })
})

describe('the Desk is for admin and pre-sales only', () => {
  it('is shut to sales and agents, who are told so', () => {
    mockPath = '/studio/desk'
    for (const [role, owner] of [['sales', false], ['agent', false]] as const) {
      mockRole = role
      mockOwner = owner
      const { unmount } = render(<AppShell><p>desk screen</p></AppShell>)
      expect(screen.getByTestId('owner-only')).toBeInTheDocument()
      expect(screen.queryByText('desk screen')).toBeNull()
      unmount()
    }
  })
})

describe('chairs (22 Dec 2026, docs/plan/agent-teams.md)', () => {
  const HOUSE = { team: 'own', name: 'Avasetu', role: 'presales' }
  const DEAL = { team: 'agent123', name: 'House Deal', role: 'sales' }
  const chair = (over: Record<string, unknown>) => ({ team: 'own', role: 'agent', sales_chair: false, runs_team: false, chairs: [HOUSE], ...over })
  const hrefs = () => side().getAllByRole('link').map((l) => l.getAttribute('href')).slice(1)   // the first is the Studio name

  it('an agent who runs a team has My team under More; one on an older server does not', () => {
    mockOwner = false
    mockPath = '/studio'
    mockChair = chair({ runs_team: true })
    const { unmount } = render(<AppShell><p>x</p></AppShell>)
    expect(side().getByRole('link', { name: 'My team' })).toHaveAttribute('href', '/studio/my-team')
    unmount()
    mockChair = chair({})
    render(<AppShell><p>x</p></AppShell>)
    expect(side().queryByRole('link', { name: 'My team' })).toBeNull()
  })

  it("an agent's sales person sees the four lead places and My profile, nothing of the agent's business", () => {
    mockRole = 'sales'
    mockOwner = false
    mockPath = '/studio'
    mockChair = chair({ team: 'agent123', role: 'sales', sales_chair: true, chairs: [DEAL] })
    render(<AppShell><p>x</p></AppShell>)
    expect(hrefs()).toEqual(['/studio', '/studio/act', '/studio/inbox', '/studio/leads', '/studio/dashboard', '/studio/profile'])
  })

  it.each(['/studio/lead-board', '/studio/import', '/studio/listings', '/studio/content', '/studio/radar', '/studio/desk', '/studio/team'])(
    'a direct link to %s tells sales it is not part of their role', (path) => {
      mockRole = 'sales'
      mockOwner = false
      mockPath = path
      mockChair = chair({ team: 'agent123', role: 'sales', sales_chair: true, chairs: [DEAL] })
      render(<AppShell><p>screen</p></AppShell>)
      expect(screen.getByTestId('owner-only')).toHaveTextContent('This screen is not part of your role')
      expect(screen.getByTestId('owner-only')).not.toHaveTextContent(/Lead board|owner/)
      expect(screen.queryByText('screen')).toBeNull()
    })

  it('someone with no chair left is told so instead of seeing an empty Studio', () => {
    mockOwner = false
    mockShut = 'You are not in a team any more. Ask the agent you work with to add you.'
    render(<AppShell><p>screen</p></AppShell>)
    expect(screen.getByTestId('no-chair')).toHaveTextContent('Ask the agent you work with to add you.')
    expect(screen.queryByText('screen')).toBeNull()
  })
})
