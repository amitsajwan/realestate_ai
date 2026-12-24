import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import { DEFAULT_COLUMNS, pipelineTotals } from '@/lib/app/pipeline'
import type { Lead } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

// An agent moves several leads to a sales person at once (owner, 25 Dec 2026).
let leads: Lead[]
let chair: Record<string, unknown>
const mockGive = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: { listListings: async () => [], listLeads: async () => leads, getColumns: async () => DEFAULT_COLUMNS, getPipeline: async () => pipelineTotals(leads, new Date()) },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: {
  mine: async () => [{ user_id: 'r', name: 'Rahul Patil', phone: '', active: true, added_at: null, open_leads: 3 }, { user_id: 'v', name: 'Vikas More', phone: '', active: false, added_at: null, open_leads: 0 }],
  assignMany: (...a: unknown[]) => mockGive(...a),
} }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useManagesLeads: () => false, useChair: () => chair }))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

beforeEach(async () => {
  chair = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [] }
  mockGive.mockReset().mockResolvedValue({ assigned: 1, skipped: 1 })
  sessionStorage.clear()
  nav.reset('/studio/leads')
  leads = await createFixtureApi({ getItem: () => null, setItem: () => undefined }).listLeads()
})
const id = (name: string) => leads.find((l) => l.name === name)!.id

it('ticks leads, gives them to someone switched on, and says what moved', async () => {
  render(<LeadsWorkspace />)
  fireEvent.click(await screen.findByRole('button', { name: 'Select' }))
  const bar = within(screen.getByRole('region', { name: 'Give several leads' }))
  await bar.findByRole('option', { name: 'Rahul Patil (3 open leads)' })
  expect(bar.queryByRole('option', { name: /Vikas/ })).toBeNull()
  fireEvent.click(screen.getByLabelText('Select Sneha Kulkarni'))
  fireEvent.click(screen.getByLabelText('Select Rohit Deshmukh'))
  expect(bar.getByRole('status')).toHaveTextContent('2 leads ticked')
  fireEvent.change(bar.getByLabelText('Give them to'), { target: { value: 'r' } })
  await act(async () => { fireEvent.click(bar.getByRole('button', { name: 'Move' })) })
  expect(mockGive.mock.calls[0][1]).toBe('r')
  expect([...mockGive.mock.calls[0][0]].sort()).toEqual([id('Sneha Kulkarni'), id('Rohit Deshmukh')].sort())
  await waitFor(() => expect(screen.getByText('1 lead moved to Rahul. 1 did not move: already with Rahul, or no longer yours.')).toBeInTheDocument())
  expect(screen.queryByRole('region', { name: 'Give several leads' })).toBeNull()
})

it('a ticked lead that a search then hides is not moved', async () => {
  render(<LeadsWorkspace />)
  fireEvent.click(await screen.findByRole('button', { name: 'Select' }))
  fireEvent.click(screen.getByRole('button', { name: /^Select all \d+$/ }))
  fireEvent.change(screen.getByRole('searchbox'), { target: { value: 'Sneha' } })
  expect(screen.getByText('1 lead ticked')).toBeInTheDocument()
})

it('only an agent with a team can select', async () => {
  chair = { ...chair, runs_team: false }
  render(<LeadsWorkspace />)
  await screen.findByText('Sneha Kulkarni')
  expect(screen.queryByRole('button', { name: 'Select' })).toBeNull()
})
