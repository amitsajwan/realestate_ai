import { render, screen } from '@testing-library/react'
import React from 'react'
import { TodayScreen } from '@/components/app/home/TodayScreen'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { Lead } from '@/lib/app/types'

let mockRole = 'presales'
const listLeads = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: { getToday: async () => null, listLeads: (...a: unknown[]) => listLeads(...a) },
  errorMessage: (e: Error) => e.message, isFixtureMode: () => false,
}))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { threads: async () => [], waiting: async () => [] } }))
jest.mock('@/lib/app/whatsapp', () => ({ getNotifications: async () => ({ items: [] }) }))
jest.mock('@/lib/app/session', () => ({ getSiteUrl: () => null }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => false, useRole: () => mockRole, useManagesLeads: () => mockRole === 'presales', useChair: () => null }))
jest.mock('@/components/app/AppShell', () => ({ countWaitingPosts: () => 0 }))
jest.mock('@/components/app/PhoneApp', () => ({ PhoneAppCard: () => null }))

beforeEach(async () => {
  const [one] = (await createFixtureApi().listLeads()).filter((l) => l.stage === 'new')
  const given: Lead = { ...one, id: 'given', name: 'Given Buyer', holder: { id: 's1', name: 'Riya Shah' } }
  const open: Lead = { ...one, id: 'open', name: 'Open Buyer', holder: null }
  listLeads.mockReset().mockImplementation(async (_s: unknown, o?: { passed?: boolean }) => (o?.passed ? [given, open] : [open]))
})

it('keeps a lead on pre-sales Home after it is given out, with who has it, below the ones nobody has', async () => {
  mockRole = 'presales'
  render(<TodayScreen />)
  const given = await screen.findByText('Given Buyer')
  expect(screen.getByText('Riya Shah')).toBeInTheDocument()
  expect(screen.getByText('Open Buyer').compareDocumentPosition(given) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

it('asks only for their own leads for a sales person', async () => {
  mockRole = 'sales'
  render(<TodayScreen />)
  await screen.findByText('Open Buyer')
  expect(screen.queryByText('Given Buyer')).toBeNull()
})
