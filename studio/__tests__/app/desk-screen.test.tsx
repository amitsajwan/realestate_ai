import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { DeskScreen } from '@/components/app/desk/DeskScreen'
import { ruleLine, type Coverage } from '@/lib/app/desk'

let mockAdmin = true
let mockManages = true
const mockCoverage = jest.fn()
const mockSetRule = jest.fn()
const mockChangeArea = jest.fn()
const mockAddZone = jest.fn()
const mockAddArea = jest.fn()
jest.mock('next/link', () => ({ __esModule: true, default: ({ href, children, ...r }: { href: string; children: React.ReactNode }) => <a href={href} {...r}>{children}</a> }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockAdmin, useManagesLeads: () => mockManages }))
jest.mock('@/lib/app/desk', () => {
  const real = jest.requireActual('@/lib/app/desk')
  return { ...real, deskApi: {
    coverage: () => mockCoverage(),
    setRule: (...a: unknown[]) => mockSetRule(...a), changeArea: (...a: unknown[]) => mockChangeArea(...a), addZone: (...a: unknown[]) => mockAddZone(...a), addArea: (...a: unknown[]) => mockAddArea(...a),
  } }
})

const NONE = { mode: 'inherit', agents: [], cursor: 0, agent_names: [] }
const COVERAGE: Coverage = {
  zones: [{ id: 'east-pune', name: 'East Pune', builtin: true, rule: NONE as never, buyers_30d: 9, areas: [
    { id: 'wagholi', name: 'Wagholi', rule: { mode: 'partner', agents: ['hd'], cursor: 0, agent_names: ['House Deal'] }, inherits: false,
      places: [{ key: 'wagholi', name: 'Wagholi', buyers_30d: 9 }], buyers_30d: 9, next: { agent_id: 'hd', name: 'House Deal' }, gap: false, presales: false },
    { id: 'baner', name: 'Baner', rule: NONE as never, inherits: true, places: [{ key: 'baner', name: 'Baner', buyers_30d: 4 }], buyers_30d: 4, next: null, gap: true, presales: false }] },
    { id: 'others', name: 'Others', builtin: true, rule: { mode: 'partner', agents: ['b'], cursor: 0, agent_names: ['Second Agent'] }, buyers_30d: 0, areas: [] }],
  unsorted: [{ key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', buyers_30d: 2 }],
  places: [{ key: 'wagholi', name: 'Wagholi', zone_id: 'east-pune', area_id: 'wagholi' }, { key: 'baner', name: 'Baner', zone_id: 'east-pune', area_id: 'baner' },
    { key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', area_id: null }],
  agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }, { agent_id: 'b', name: 'Second Agent', has_whatsapp: true, available: true }],
  gaps: 1, history: [],
}

beforeEach(() => {
  mockAdmin = true
  mockManages = true
  mockCoverage.mockReset().mockResolvedValue(COVERAGE)
  mockSetRule.mockReset().mockResolvedValue({ id: 'x' })
  mockChangeArea.mockReset().mockResolvedValue({ id: 'x' })
  mockAddZone.mockReset().mockResolvedValue({ id: 'hills' })
  mockAddArea.mockReset().mockResolvedValue({ id: 'hadapsar' })
})

describe('pure helpers', () => {
  it('say a rule in one line', () => {
    expect(ruleLine({ mode: 'partner', agents: ['a'], cursor: 0, agent_names: ['House Deal'] })).toBe('One partner: House Deal')
    expect(ruleLine({ mode: 'turns', agents: ['a', 'b'], cursor: 0, agent_names: ['A', 'B'] })).toBe('In turns: A, B')
    expect(ruleLine(NONE as never)).toBe('Same as the zone')
    expect(ruleLine(NONE as never, true)).toBe('No rule')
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

  it('shows every area with who is next, the areas with buyers and no agent, and the places nobody grouped', async () => {
    await open()
    expect(screen.getByRole('status')).toHaveTextContent('1 area had buyers this month and no agent set')
    expect(screen.getByText('One partner: House Deal')).toBeInTheDocument()
    expect(screen.getByText('House Deal', { selector: 'b' })).toBeInTheDocument()
    expect(screen.getByText('no agent set')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'East Pune' })).getByText('Hadapsar')).toHaveTextContent('Hadapsar · 2 buyers')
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
    expect(mockChangeArea).toHaveBeenCalledWith('baner', { zone_id: 'others' })
    expect(screen.getByText('Baner is in Others now. Its new leads follow Others: One partner: Second Agent.')).toBeInTheDocument()
    await move('Wagholi')                                       // has its own agent, who keeps its leads
    expect(screen.getByText('Wagholi is in Others now.')).toBeInTheDocument()
    await move('Hadapsar')                                      // nobody grouped it yet: it gets an area of its own there
    expect(mockAddArea).toHaveBeenCalledWith('Hadapsar', 'others', ['hadapsar'])
  })

  it('gives an agent to an area that had none of its own, and adds a zone', async () => {
    await open()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Pick an agent for Hadapsar' })) })
    expect(mockAddArea).toHaveBeenCalledWith('Hadapsar', 'east-pune', ['hadapsar'])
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

  it('says when an area is counted in another one, and takes it out again', async () => {
    const [east, others] = COVERAGE.zones
    const [wagholi, baner] = east.areas
    mockCoverage.mockResolvedValue({ ...COVERAGE, zones: [{ ...east, areas: [{ ...wagholi, places: [] }, { ...baner, places: [...baner.places, ...wagholi.places] }] }, others] })
    await open()
    expect(screen.getByText('with Wagholi')).toBeInTheDocument()
    expect(screen.getByText('Counted in Baner now')).toBeInTheDocument()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Take Wagholi out of Baner' })) })
    expect(mockChangeArea).toHaveBeenCalledWith('wagholi', { places: ['wagholi'] })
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
    expect(within(editor).queryByLabelText('Name')).toBeNull()
    expect(screen.queryByLabelText('Zone of Hadapsar')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Add zone' })).toBeNull()
    expect(within(editor).getByText(/the next lead goes to House Deal/)).toBeInTheDocument()
  })
})
