import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import { DEFAULT_COLUMNS, pipelineTotals } from '@/lib/app/pipeline'
import type { Lead } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

let leads: Lead[]
const AGENT = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [] }
let chair: Record<string, unknown> = AGENT
jest.mock('@/lib/app/client', () => ({
  api: { listListings: async () => [], listLeads: async () => leads, getColumns: async () => DEFAULT_COLUMNS, getPipeline: async () => pipelineTotals(leads, new Date()) },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useManagesLeads: () => false, useChair: () => chair }))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

beforeEach(async () => {
  chair = AGENT
  sessionStorage.clear()
  nav.reset('/studio/leads')
  leads = await createFixtureApi({ getItem: () => null, setItem: () => undefined }).listLeads()
})
const row = async (name: string) => within((await screen.findByText(name)).closest('li')!)

it('a row says the stage, who has it, the next follow-up and the last note', async () => {
  render(<LeadsWorkspace />)
  const sneha = await row('Sneha Kulkarni')
  expect(sneha.getByTestId('row-facts')).toHaveTextContent(/^Sonal Kale · 1d ago/)
  expect(sneha.getByTestId('lead-state')).toHaveTextContent('Contacted')
  expect(sneha.getByTestId('lead-step')).toHaveTextContent(/^Overdue: /)
  expect(sneha.getByTestId('last-note')).toHaveTextContent('Note: Spoke for 5 min.')
  expect((await row('Rohit Deshmukh')).getByTestId('row-facts')).toHaveTextContent('Not assigned')
  expect((await row('Rohit Deshmukh')).getByTestId('lead-state')).toHaveTextContent('New')
})

it('an agent with a team can see only the leads nobody has', async () => {
  render(<LeadsWorkspace />)
  await screen.findByText('Sneha Kulkarni')
  fireEvent.click(screen.getByRole('button', { name: 'Filters' }))
  const sheet = within(screen.getByRole('dialog', { name: 'Filters' }))
  fireEvent.click(sheet.getByRole('button', { name: 'Agent', expanded: false }))
  fireEvent.click(sheet.getByRole('checkbox', { name: /^Not given yet/ }))
  fireEvent.click(sheet.getByRole('button', { name: /^Show \d+ leads?$/ }))
  expect(screen.queryByText('Sneha Kulkarni')).toBeNull()
  expect(screen.getByText('Rohit Deshmukh')).toBeInTheDocument()
})

it('without a team there is no filter and no mark, and rows from an older server still show', async () => {
  chair = { ...AGENT, runs_team: false }
  leads = leads.map(({ assigned: _a, follow_up: _f, reminder_at: _r, last_note: _n, ...l }) => l as Lead)
  render(<LeadsWorkspace />)
  expect((await row('Rohit Deshmukh')).getByTestId('row-facts')).toHaveTextContent(/^\d+[hd] ago$/)
  expect((await row('Rohit Deshmukh')).getByTestId('lead-state')).toHaveTextContent('New')
  fireEvent.click(screen.getByRole('button', { name: 'Filters' }))
  expect(screen.queryByRole('button', { name: 'Agent' })).toBeNull()
  expect(screen.queryByText('Not assigned')).toBeNull()
})

it('sales, ours or an agent’s, have Add buyer but no lead board or import, and are not told they have their own leads', async () => {
  chair = { team: 'u1', role: 'sales', sales_chair: true, runs_team: false, chairs: [] }
  render(<LeadsWorkspace />)
  expect((await row('Sneha Kulkarni')).getByTestId('row-facts')).not.toHaveTextContent('Sonal')
  expect(screen.queryByRole('link', { name: 'Lead board' })).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: '+ Add buyer' }))
  expect(screen.queryByRole('link', { name: /Import them/ })).toBeNull()
})
