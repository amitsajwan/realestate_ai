import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { DeskScreen } from '@/components/app/desk/DeskScreen'
import { ruleLine, type Coverage } from '@/lib/app/desk'

let mockAdmin = true
let mockManages = true
const mockCoverage = jest.fn()
const mockSetRule = jest.fn()
const mockMoveArea = jest.fn()
const mockAddZone = jest.fn()
jest.mock('next/link', () => ({ __esModule: true, default: ({ href, children, ...r }: { href: string; children: React.ReactNode }) => <a href={href} {...r}>{children}</a> }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockAdmin, useManagesLeads: () => mockManages }))
jest.mock('@/lib/app/desk', () => {
  const real = jest.requireActual('@/lib/app/desk')
  return { ...real, deskApi: {
    coverage: () => mockCoverage(),
    setRule: (...a: unknown[]) => mockSetRule(...a), moveArea: (...a: unknown[]) => mockMoveArea(...a), addZone: (...a: unknown[]) => mockAddZone(...a),
  } }
})

const NONE = { mode: 'inherit', agents: [], cursor: 0, agent_names: [] }
const COVERAGE: Coverage = {
  zones: [{ id: 'east-pune', name: 'East Pune', builtin: true, rule: NONE as never, buyers_30d: 13, areas: [
    { id: 'baner', name: 'Baner', rule: NONE as never, buyers_30d: 4, next: null, gap: true },
    { id: 'hadapsar', name: 'Hadapsar', rule: NONE as never, buyers_30d: 0, next: null, gap: false },
    { id: 'wagholi', name: 'Wagholi', rule: { mode: 'partner', agents: ['hd'], cursor: 0, agent_names: ['House Deal'] }, buyers_30d: 9,
      next: { agent_id: 'hd', name: 'House Deal' }, gap: false }] },
    { id: 'others', name: 'Others', builtin: true, rule: { mode: 'partner', agents: ['b'], cursor: 0, agent_names: ['Second Agent'] }, buyers_30d: 0, areas: [] }],
  agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }, { agent_id: 'b', name: 'Second Agent', has_whatsapp: true, available: true }],
  gaps: 1, history: [],
}

beforeEach(() => {
  mockAdmin = true
  mockManages = true
  mockCoverage.mockReset().mockResolvedValue(COVERAGE)
  mockSetRule.mockReset().mockResolvedValue({ id: 'x' })
  mockMoveArea.mockReset().mockResolvedValue({ id: 'x' })
  mockAddZone.mockReset().mockResolvedValue({ id: 'hills' })
})

describe('pure helpers', () => {
  it('say a rule in one line', () => {
    expect(ruleLine({ mode: 'partner', agents: ['a'], cursor: 0, agent_names: ['House Deal'] })).toBe('Agent: House Deal')
    expect(ruleLine({ mode: 'turns', agents: ['a', 'b'], cursor: 0, agent_names: ['A', 'B'] })).toBe('Agents in turns: A, B')
    expect(ruleLine(NONE as never)).toBe('Agent: not set')
    const others = { name: 'Others', rule: { mode: 'partner', agents: ['b'], cursor: 0, agent_names: ['Second Agent'] } }
    expect(ruleLine(NONE as never, others as never)).toBe('Agent: Second Agent (from Others)')
  })
})

describe('Desk', () => {
  it('is for admin and pre-sales only', () => {
    mockManages = false
    render(<DeskScreen />)
    expect(screen.getByText('The Desk is for admin and pre-sales.')).toBeInTheDocument()
    expect(mockCoverage).not.toHaveBeenCalled()
  })

  it('opens on Coverage and sends the lead overview to Pipeline', async () => {
    render(<DeskScreen />)
    await screen.findByTestId('desk-coverage')
    expect(screen.getByRole('link', { name: 'open Pipeline' })).toHaveAttribute('href', '/studio/pipeline')
    expect(screen.queryByRole('tab', { name: 'Summary' })).not.toBeInTheDocument()
  })
})

describe('Coverage', () => {
  const open = async () => {
    render(<DeskScreen />)
    await screen.findByTestId('desk-coverage')
  }

  it('shows every area with who is next, the areas with buyers and no agent, and the quiet ones folded away', async () => {
    await open()
    expect(screen.getByRole('status')).toHaveTextContent('1 area had buyers this month and no agent set')
    expect(screen.getByText('Agent: House Deal')).toBeInTheDocument()
    expect(screen.getByText('House Deal', { selector: 'b' })).toBeInTheDocument()
    expect(within(screen.getByRole('button', { name: /^Baner/ })).getByText('Agent: not set')).toBeInTheDocument()
    const east = within(screen.getByRole('region', { name: 'East Pune' }))
    expect(east.getAllByRole('button', { name: /buyers?/ }).map((b) => b.textContent!.split('Agent')[0])).toEqual(['Wagholi', 'Baner', 'Hadapsar'])
    expect(east.getByText('1 more area, no buyers this month')).toBeInTheDocument()
  })

  it('lets an admin pick the agents in turn and saves the rule', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: /^Baner/ }))
    const editor = screen.getByRole('region', { name: 'Area Baner' })
    fireEvent.click(within(editor).getByLabelText(/Take turns/))
    fireEvent.click(within(editor).getByLabelText('House Deal'))
    fireEvent.click(within(editor).getByLabelText('Second Agent'))
    fireEvent.click(within(editor).getByRole('button', { name: 'Move Second Agent up' }))
    await act(async () => { fireEvent.click(within(editor).getByRole('button', { name: 'Save rule' })) })
    expect(mockSetRule).toHaveBeenCalledWith('area', 'baner', 'turns', ['b', 'hd'])
    await waitFor(() => expect(mockCoverage).toHaveBeenCalledTimes(2))
  })

  it('cannot save a pool with nobody in it', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: /^Baner/ }))
    const editor = screen.getByRole('region', { name: 'Area Baner' })
    fireEvent.click(within(editor).getByLabelText(/One partner/))
    expect(within(editor).getByRole('button', { name: 'Save rule' })).toBeDisabled()
  })

  it('moves an area to another zone from the list, and says when that zone sends its leads to someone', async () => {
    await open()
    const move = (name: string) => act(async () => { fireEvent.change(screen.getByLabelText(`Zone of ${name}`), { target: { value: 'others' } }) })
    await move('Baner')
    expect(mockMoveArea).toHaveBeenCalledWith('baner', 'others')
    expect(screen.getByText('Baner is in Others now. Its new leads follow Others. Agent: Second Agent.')).toBeInTheDocument()
    await move('Wagholi')                                       // has its own agent, who keeps its leads
    expect(screen.getByText('Wagholi is in Others now.')).toBeInTheDocument()
  })

  it('gives an agent to one area, and an area goes only into a zone: nothing puts it inside another area', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: 'Pick an agent for Hadapsar' }))
    const sheet = within(screen.getByRole('dialog', { name: 'Who gets the leads' }))
    fireEvent.click(sheet.getByLabelText('House Deal'))
    await act(async () => { fireEvent.click(sheet.getByRole('button', { name: 'Save rule' })) })
    expect(mockSetRule).toHaveBeenCalledWith('area', 'hadapsar', 'partner', ['hd'])
    expect(screen.queryByLabelText('Add a place')).toBeNull()
    expect(screen.queryByLabelText('New area name')).toBeNull()
    expect(screen.queryByText(/Merge/)).toBeNull()
  })

  it('adds a zone', async () => {
    await open()
    fireEvent.change(screen.getByLabelText('New zone name'), { target: { value: 'Hills' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add zone' })) })
    expect(mockAddZone).toHaveBeenCalledWith('Hills')
  })

  it('on a phone, Pick agent opens the agents over the list, and one tap and Save gives a whole zone to one', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: 'Pick an agent for all of East Pune' }))
    const sheet = within(screen.getByRole('dialog', { name: 'Who gets the leads' }))
    fireEvent.click(sheet.getByLabelText('House Deal'))
    await act(async () => { fireEvent.click(sheet.getByRole('button', { name: 'Save rule' })) })
    expect(mockSetRule).toHaveBeenCalledWith('zone', 'east-pune', 'partner', ['hd'])
  })

  it('shows the server\'s reason when a change is refused', async () => {
    mockSetRule.mockRejectedValue(new Error('An agent in that list is retired or has no WhatsApp number'))
    await open()
    fireEvent.click(screen.getByRole('button', { name: /^Wagholi/ }))
    const editor = screen.getByRole('region', { name: 'Area Wagholi' })
    await act(async () => { fireEvent.click(within(editor).getByRole('button', { name: 'Save rule' })) })
    expect(await within(editor).findByRole('alert')).toHaveTextContent('retired')
  })

  it('is read-only for pre-sales: they see where the next lead goes and change nothing', async () => {
    mockAdmin = false
    await open()
    fireEvent.click(screen.getByRole('button', { name: /^Wagholi/ }))
    const editor = screen.getByRole('region', { name: 'Area Wagholi' })
    expect(within(editor).queryByRole('button', { name: 'Save rule' })).toBeNull()
    expect(screen.queryByLabelText('Zone of Hadapsar')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Add zone' })).toBeNull()
    expect(within(editor).getByText(/the next lead goes to House Deal/)).toBeInTheDocument()
  })
})
