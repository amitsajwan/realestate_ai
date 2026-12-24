/** An agent's sales person sees all the agent's leads and works the ones assigned to them (owner, 25 Dec 2026). */
import { render, screen } from '@testing-library/react'
import React from 'react'
import { LeadCard } from '@/components/app/LeadCard'
import { LeadDetailView } from '@/components/app/LeadDetailView'
import { api } from '@/lib/app/client'
import type { Lead } from '@/lib/app/types'

jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
jest.mock('@/components/app/agents/useIsOwner', () => ({
  useCan: () => false, useManagesLeads: () => false, useRole: () => 'sales',
  useChair: () => ({ team: 'a1', role: 'sales', sales_chair: true, runs_team: false, chairs: [] }),
}))

let theirs: Lead, mine: Lead
beforeEach(async () => {
  localStorage.setItem('app_fixtures', '1')
  localStorage.setItem('app_token', 'fixture-token')
  localStorage.setItem('app_fixture_seat', 'team_sales')
  const leads = await api.listLeads()
  theirs = leads.find((l) => l.read_only)!
  mine = leads.find((l) => !l.read_only && l.stage === 'new')!
})

it("a colleague's card says whose it is and offers nothing to do", () => {
  render(<LeadCard lead={theirs} onMore={() => undefined} />)
  expect(screen.getByText('Sonal Kale')).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
  expect(screen.getAllByRole('link')).toHaveLength(1)   // the lead itself
})

it('a lead nobody has yet says so, and their own keeps its buttons', () => {
  const { unmount } = render(<LeadCard lead={{ ...theirs, assigned: null }} />)
  expect(screen.getByText('Not assigned')).toBeInTheDocument()
  unmount()
  render(<LeadCard lead={mine} onMore={() => undefined} />)
  expect(screen.getByRole('group', { name: `Actions for ${mine.name}` })).toBeInTheDocument()
})

it('opened, it can be read but not worked, and says how to get it', async () => {
  render(<LeadDetailView id={theirs.id} />)
  expect(await screen.findByText('Sonal Kale works this lead. To work it yourself, ask your agent to assign it to you.')).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: theirs.name })).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
  expect(screen.queryByRole('textbox')).toBeNull()
})
