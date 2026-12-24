/** An empty Leads says why (25 Dec 2026): not assigned yet, or sitting at the wrong desk. */
import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { NoLeadsNote } from '@/components/app/team/ChairSwitch'
import { chosenTeam, page } from '@/lib/app/chair'
import type { Chair } from '@/lib/app/team'

let mockChair: Chair | null
jest.mock('@/components/app/agents/useIsOwner', () => ({ useChair: () => mockChair }))
const own = { team: 'own', name: 'Riya Homes', role: 'agent' as const }
const team = { team: 'housedeal1', name: 'House Deal', role: 'sales' as const }

it("tells an agent's sales person that the agent has to assign a lead first", () => {
  mockChair = { team: team.team, role: 'sales', sales_chair: true, runs_team: false, chairs: [team] }
  render(<NoLeadsNote />)
  expect(screen.getByText(/once House Deal assigns them to you/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).toBeNull()
})

it('takes someone at their own empty desk to the team that added them', () => {
  localStorage.setItem('app_token', 'x.y.z')
  const open = jest.spyOn(page, 'open').mockImplementation(() => undefined)
  mockChair = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [own, team] }
  render(<NoLeadsNote />)
  fireEvent.click(screen.getByRole('button', { name: 'Open House Deal · Sales' }))
  expect(chosenTeam()).toBe('housedeal1')
  expect(open).toHaveBeenCalledWith('/studio/leads')
})

it('says nothing to an agent with only their own desk', () => {
  mockChair = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [own] }
  const { container } = render(<NoLeadsNote />)
  expect(container).toBeEmptyDOMElement()
})
