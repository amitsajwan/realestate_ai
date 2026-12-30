import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import ListingDetailPage from '@/app/studio/listings/[id]/page'
import ListingsPage from '@/app/studio/listings/page'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { AppApi, Listing } from '@/lib/app/types'

/** Pre-sales add and update any agent's listings (owner, 30 Dec 2026); sales and agents get no switch. */
let mockRole = 'presales'
const listListings = jest.fn()
let theirs: Listing
let fx: AppApi
jest.mock('@/lib/app/client', () => ({
  api: new Proxy({}, {
    get: (_t, name: string) => (...a: unknown[]) => {
      if (name === 'listingAccounts') {
        return Promise.resolve({ house: 'house', items: [{ agent_id: 'house', name: 'Avasetu', listings: 0 }, { agent_id: 'deal', name: 'House Deal', listings: 1 }] })
      }
      if (name === 'listListings') { listListings(...a); return Promise.resolve(a[1] === 'deal' ? [theirs] : []) }
      if (name === 'getListing') return Promise.resolve(theirs)
      return (fx[name as keyof AppApi] as (...x: unknown[]) => unknown)(...a)
    },
  }),
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/concierge', () => ({ conciergeApi: { list: () => Promise.reject(new Error('403')) } }))
jest.mock('@/lib/app/session', () => ({ getSiteUrl: () => 'https://example.test' }))
jest.mock('@/components/app/SellersCard', () => ({ SellersCard: () => null }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useRole: () => mockRole }))
jest.mock('next/navigation', () => ({
  useParams: () => ({ id: 'l1' }), useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ replace: () => undefined }), usePathname: () => '/studio/listings',
}))

beforeEach(async () => {
  mockRole = 'presales'
  listListings.mockReset()
  window.history.replaceState(null, '', '/studio/listings')
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  theirs = { ...(await fx.getListing('l1')), agent_id: 'deal', status: 'live' }
})

it('switches to another agent, opens their listings for editing and adds one for them', async () => {
  render(<ListingsPage />)
  const whose = await screen.findByLabelText('Listings of')
  fireEvent.change(whose, { target: { value: 'deal' } })
  expect(await screen.findByRole('link', { name: 'Add a listing for House Deal' })).toHaveAttribute('href', '/studio/listings/new?agent=deal')
  await waitFor(() => expect(listListings).toHaveBeenCalledWith(undefined, 'deal'))
  expect(await screen.findByRole('link', { name: new RegExp(theirs.title!) })).toHaveAttribute('href', '/studio/listings/l1')
  expect(screen.queryByRole('link', { name: /^Activity/ })).toBeNull()
})

it("says whose an agent's listing is, and shows none of its views or activity", async () => {
  render(<ListingDetailPage />)
  expect(await screen.findByTestId('whose-listing')).toHaveTextContent("House Deal's listing")
  expect(screen.queryByRole('link', { name: 'Activity' })).toBeNull()
  expect(screen.queryByTestId('overview-numbers')).toBeNull()
  expect(screen.getByRole('button', { name: 'Mark sold' })).toBeInTheDocument()
})

it('gives sales no switch', async () => {
  mockRole = 'sales'
  render(<ListingsPage />)
  await waitFor(() => expect(listListings).toHaveBeenCalled())
  expect(screen.queryByLabelText('Listings of')).toBeNull()
})
