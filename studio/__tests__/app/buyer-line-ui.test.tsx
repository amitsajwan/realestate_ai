import { render, screen, within } from '@testing-library/react'
import React from 'react'
import { LeadsList as LeadsPage } from '@/components/app/LeadsList'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { AppApi, Lead } from '@/lib/app/types'

let fx: AppApi
let leads: () => Promise<Lead[]>
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: () => fx.listListings(),
    listLeads: () => leads(),
    getToday: () => Promise.resolve({ follow_ups: [] }),
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/session', () => ({ useSession: () => ({ siteUrl: null, logout: jest.fn() }) }))
jest.mock('next/navigation', () => ({ useSearchParams: () => new URLSearchParams(), useRouter: () => ({ push: jest.fn() }) }))

beforeEach(() => {
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
})

// 19 Dec 2026: the card said only "last word from you 1h ago"; the owner asked when the buyer was last active, and who is on now
it('a lead card marks a buyer who is on the site now, and says when the others were last active', async () => {
  const all = await fx.listLeads()
  const fresh = new Date(Date.now() - 60_000).toISOString()
  leads = async () => [
    { ...all[0], buyer: { wrote_at: null, wrote_on: null, viewed_at: fresh, page: 'Alapshree Kothrud', active_now: true } },
    { ...all[1], buyer: { wrote_at: '2026-12-18T13:58:24', wrote_on: 'whatsapp', viewed_at: null, page: null, active_now: false } },
    ...all.slice(2).map((l) => ({ ...l, buyer: null })),
  ]
  render(<LeadsPage />)
  const lines = await screen.findAllByTestId('buyer-line')
  expect(lines).toHaveLength(2)
  const live = screen.getByText('Active now · on Alapshree Kothrud')
  const card = live.closest('li')!
  expect(within(card).getByText(all[0].name)).toBeInTheDocument()
  expect(screen.getByText(/^Buyer last active .*(PM|AM).* · wrote on WhatsApp$/)).toBeInTheDocument()
})
