import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import ProfilePage from '@/app/studio/profile/page'
import { JoinFlow } from '@/components/app/JoinFlow'
import { TodayScreen } from '@/components/app/home/TodayScreen'
import { ApiError } from '@/lib/app/api'

/** A sales chair (ours, or in an agent's team): leads only, nothing asked or said about listings, a website or MahaRERA. */
let mockRole: string | null = 'sales'
const mockChair = () => (mockRole ? { team: 'agent123', role: mockRole, sales_chair: mockRole === 'sales', runs_team: false, chairs: [{ team: 'agent123', name: 'House Deal', role: 'sales' }] } : null)
jest.mock('@/components/app/agents/useIsOwner', () => ({ useRole: () => mockRole, useChair: () => mockChair() }))
const mockReplace = jest.fn()
jest.mock('next/navigation', () => { const router = { replace: (h: string) => mockReplace(h) }; return { useRouter: () => router, usePathname: () => '/studio' } })
const mockApi: Record<string, jest.Mock> = { getToday: jest.fn(), listLeads: jest.fn(), listListings: jest.fn(), getWeeklyReport: jest.fn(), requestOtp: jest.fn(), verifyOtp: jest.fn() }
jest.mock('@/lib/app/client', () => ({
  api: new Proxy({}, { get: (_t, k: string) => (...a: unknown[]) => mockApi[k](...a) }), isFixtureMode: () => false, errorMessage: (e: Error) => e.message,
}))
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { threads: async () => [], waiting: async () => [] } }))
jest.mock('@/lib/app/whatsapp', () => ({ getNotifications: async () => ({ items: [], unread: 0 }) }))
jest.mock('@/lib/app/content', () => ({ contentApi: { getUpcoming: async () => [] } }))
const mockBrand = jest.fn()
jest.mock('@/lib/app/branding', () => ({ brandingApi: { load: () => mockBrand() }, assetUrl: (u: string) => u }))
const mockMe = jest.fn()
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: { me: () => mockMe() } }))

beforeEach(() => {
  mockRole = 'sales'
  window.localStorage.clear()
  mockReplace.mockReset()
  Object.values(mockApi).forEach((f) => f.mockReset())
  mockApi.listLeads.mockResolvedValue([])
  mockApi.getToday.mockResolvedValue({ actions: [{ type: 'create_marketing', title: 'Market the Baner flat', detail: '' }], follow_ups: [], hot_buyers: [] })
  mockBrand.mockReset().mockResolvedValue({ agent_name: 'House Deal', branding_data: {}, rera_due_at: '2026-01-01' })
  mockMe.mockReset()
})

describe('Home for sales', () => {
  it('neither asks for nor nags about listings, the website or MahaRERA', async () => {
    render(<TodayScreen />)
    expect(await screen.findByText('Nobody is waiting for you. New leads given to you show up here.')).toBeInTheDocument()
    expect(mockApi.listListings).not.toHaveBeenCalled()
    expect(mockApi.getWeeklyReport).not.toHaveBeenCalled()
    expect(mockBrand).not.toHaveBeenCalled()
    expect(document.body.textContent).not.toMatch(/listing|website|RERA|marketing|Market/i)
    expect(screen.getByRole('link', { name: 'My profile' })).toBeInTheDocument()
  })

  it('is about leads for pre-sales too, with adding a listing as the one other thing (30 Dec 2026)', async () => {
    mockRole = 'presales'
    render(<TodayScreen />)
    expect(await screen.findByText('Nobody is waiting. New leads show up here.')).toBeInTheDocument()
    expect(mockApi.listListings).not.toHaveBeenCalled()
    expect(mockBrand).not.toHaveBeenCalled()
    expect(screen.getByTestId('quick-add-listing')).toHaveAttribute('href', '/studio/listings/new')
    expect(document.body.textContent?.replace('+ Add listing', '')).not.toMatch(/listing|website|RERA|marketing|Market/i)
  })

  it('leaves out a day summary their role does not open, and still offers a retry when the server is down', async () => {
    mockApi.getToday.mockRejectedValue(new ApiError(403, 'Your role works the leads given to you.'))
    const { unmount } = render(<TodayScreen />)
    await screen.findByText(/New leads given to you/)
    expect(screen.queryByRole('alert')).toBeNull()
    unmount()
    mockApi.getToday.mockRejectedValue(new ApiError(503, 'Server is down'))
    render(<TodayScreen />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Server is down')
  })

  it('asks nothing until it knows who is signed in', async () => {
    mockRole = null
    render(<TodayScreen />)
    await act(async () => { await Promise.resolve() })
    expect(mockApi.listListings).not.toHaveBeenCalled()
    expect(mockApi.getToday).not.toHaveBeenCalled()
    expect(screen.getByRole('status')).toBeInTheDocument()
  })
})

it('My profile for sales: who they are here and signing out, no brand editor', () => {
  window.localStorage.setItem('app_phone', '+919822011223')
  render(<ProfilePage />)
  expect(screen.getByRole('heading', { name: 'My profile' })).toBeInTheDocument()
  expect(screen.getByText('House Deal · Sales')).toBeInTheDocument()
  expect(screen.getByText(/\+91 98220 11223/)).toBeInTheDocument()
  expect(mockBrand).not.toHaveBeenCalled()
  expect(document.body.textContent).not.toMatch(/RERA|website/i)
})

describe('signing in at /join', () => {
  const signIn = async () => {
    mockApi.requestOtp.mockResolvedValue({})
    mockApi.verifyOtp.mockResolvedValue({ access_token: 't', has_site: false, staff: false })
    render(<JoinFlow />)
    fireEvent.change(screen.getByRole('textbox'), { target: { value: '9822011223' } })
    await act(async () => { fireEvent.submit(screen.getByRole('textbox').closest('form')!) })
    await act(async () => { fireEvent.change(screen.getByRole('textbox'), { target: { value: '482913' } }) })
  }

  it("an agent's sales person goes straight to Studio, with no website step", async () => {
    mockMe.mockResolvedValue({ role: 'sales', sales_chair: true })
    await signIn()
    await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/studio'))
    expect(screen.queryByText('Tell us about you')).toBeNull()
  })

  it('a new agent still makes their website', async () => {
    mockMe.mockResolvedValue({ role: 'agent', sales_chair: false })
    await signIn()
    expect(await screen.findByText('Tell us about you')).toBeInTheDocument()
    expect(mockReplace).not.toHaveBeenCalled()
  })
})
