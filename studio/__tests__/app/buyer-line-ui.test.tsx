import { render, screen, within } from '@testing-library/react'
import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { AppApi, Lead } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

let fx: AppApi
let leads: () => Promise<Lead[]>
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: () => fx.listListings(),
    listLeads: () => leads(),
    getPipeline: () => fx.getPipeline(),
    getColumns: () => fx.getColumns(),
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/session', () => ({ useSession: () => ({ siteUrl: null, logout: jest.fn() }) }))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

beforeEach(() => {
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  sessionStorage.clear()
  nav.reset('/studio/leads')
})

// 19 Dec 2026: the card said only "last word from you 1h ago"; the owner asked when the buyer was last active, and who is on now
// 24 Dec 2026: the card got shorter, so it says only who is on the site now; when they were last active is on the lead
it('a lead card marks a buyer who is on the site now, and only them', async () => {
  const all = await fx.listLeads()
  const fresh = new Date(Date.now() - 60_000).toISOString()
  leads = async () => [
    { ...all[0], buyer: { wrote_at: null, wrote_on: null, viewed_at: fresh, page: 'Alapshree Kothrud', active_now: true } },
    { ...all[1], buyer: { wrote_at: '2026-12-18T13:58:24', wrote_on: 'whatsapp', viewed_at: null, page: null, active_now: false } },
    ...all.slice(2).map((l) => ({ ...l, buyer: null })),
  ]
  render(<LeadsWorkspace />)
  const lines = await screen.findAllByTestId('buyer-line')
  expect(lines).toHaveLength(1)
  const live = screen.getByText('Active now · on Alapshree Kothrud')
  const card = live.closest('li')!
  expect(within(card).getByText(all[0].name)).toBeInTheDocument()
  expect(screen.queryByText(/^Buyer wrote/)).toBeNull()
})
