import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { LeadsList } from '@/components/app/LeadsList'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { Lead } from '@/lib/app/types'

let leads: Lead[]
const AGENT = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [] }
let chair: Record<string, unknown> = AGENT
jest.mock('@/lib/app/client', () => ({
  api: { listListings: async () => [], listLeads: async () => leads, getToday: async () => ({ follow_ups: [] }) },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useManagesLeads: () => false, useChair: () => chair }))
jest.mock('next/navigation', () => ({ useSearchParams: () => new URLSearchParams(), useRouter: () => ({ push: jest.fn() }) }))

beforeEach(async () => {
  chair = AGENT
  window.history.replaceState(null, '', '/studio/leads')
  leads = await createFixtureApi({ getItem: () => null, setItem: () => undefined }).listLeads()
})
const row = async (name: string) => within((await screen.findByText(name)).closest('li')!)

it('a row says the stage, who has it, the next follow-up and the last note', async () => {
  render(<LeadsList />)
  const sneha = await row('Sneha Kulkarni')
  expect(sneha.getByTestId('row-facts')).toHaveTextContent(/^Contacted · With Sonal Kale · /)
  expect(sneha.getByTestId('lead-step')).toHaveTextContent(/^Overdue: /)
  expect(sneha.getByTestId('last-note')).toHaveTextContent('Note: Spoke for 5 min.')
  expect((await row('Rohit Deshmukh')).getByTestId('row-facts')).toHaveTextContent('New · Not assigned')
})

it('an agent with a team can see only the leads nobody has', async () => {
  render(<LeadsList />)
  fireEvent.click(await screen.findByRole('switch', { name: 'Not assigned' }))
  expect(screen.queryByText('Sneha Kulkarni')).toBeNull()
  expect(screen.getByText('Rohit Deshmukh')).toBeInTheDocument()
})

it('without a team there is no filter and no mark, and rows from an older server still show', async () => {
  chair = { ...AGENT, runs_team: false }
  leads = leads.map(({ assigned: _a, follow_up: _f, reminder_at: _r, last_note: _n, ...l }) => l as Lead)
  render(<LeadsList />)
  expect((await row('Rohit Deshmukh')).getByTestId('row-facts')).toHaveTextContent(/^New · Instagram · Came in/)
  expect(screen.queryByRole('switch', { name: 'Not assigned' })).toBeNull()
  expect(screen.queryByText('Not assigned')).toBeNull()
})

it('sales, ours or an agent’s, have Add buyer but no lead board or import, and are not told they have their own leads', async () => {
  chair = { team: 'u1', role: 'sales', sales_chair: true, runs_team: false, chairs: [] }
  render(<LeadsList />)
  expect((await row('Sneha Kulkarni')).getByTestId('row-facts')).not.toHaveTextContent('With')
  expect(screen.queryByRole('link', { name: 'Lead board' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: '+ Add buyer' }))
  expect(screen.queryByRole('link', { name: /Import them/ })).toBeNull()
})
