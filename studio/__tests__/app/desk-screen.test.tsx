import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { DeskScreen } from '@/components/app/desk/DeskScreen'
import { cellTone, ruleLine, type Coverage, type Summary } from '@/lib/app/desk'

let mockAdmin = true
let mockManages = true
const mockSummary = jest.fn()
const mockCell = jest.fn()
const mockCoverage = jest.fn()
const mockSetRule = jest.fn()
const mockChangeArea = jest.fn()
const mockAddZone = jest.fn()
const mockPass = jest.fn()
jest.mock('next/link', () => ({ __esModule: true, default: ({ href, children, ...r }: { href: string; children: React.ReactNode }) => <a href={href} {...r}>{children}</a> }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockAdmin, useManagesLeads: () => mockManages }))
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { passLead: (...a: unknown[]) => mockPass(...a) } }))
jest.mock('@/lib/app/desk', () => {
  const real = jest.requireActual('@/lib/app/desk')
  return { ...real, deskApi: {
    summary: (...a: unknown[]) => mockSummary(...a), cell: (...a: unknown[]) => mockCell(...a), coverage: () => mockCoverage(),
    setRule: (...a: unknown[]) => mockSetRule(...a), changeArea: (...a: unknown[]) => mockChangeArea(...a), addZone: (...a: unknown[]) => mockAddZone(...a),
  } }
})

const row = (key: string, name: string, v: object = {}) => ({ key, name, us: 0, buyer: 0, moving: 0, won: 0, lost: 0, late: 0, total: 0, oldest: null, oldest_hours: 0, ...v })
const SUMMARY: Summary = {
  days: 30, group_by: 'agent', selected_areas: [], areas: [{ id: 'wagholi', name: 'Wagholi' }, { id: 'baner', name: 'Baner' }],
  totals: { us: 4, buyer: 1, moving: 1, won: 1, lost: 0, late: 2, total: 7, unassigned: 3 },
  rows: [row('house', 'Unassigned (with the house)', { us: 3, late: 2, total: 3, oldest: '3 days' }),
    row('hd', 'House Deal', { us: 1, buyer: 1, moving: 1, won: 1, total: 4, first_call: '55 h' })],
  definitions: { us: 'Waiting on us.', late: 'Late.', buyer: 'Buyer turn.', moving: 'Moving.', closed: 'Closed.' },
}
const NONE = { mode: 'inherit', agents: [], cursor: 0, agent_names: [] }
const COVERAGE: Coverage = {
  zones: [{ id: 'east-pune', name: 'East Pune', builtin: true, rule: NONE as never, buyers_30d: 9, areas: [
    { id: 'wagholi', name: 'Wagholi', rule: { mode: 'partner', agents: ['hd'], cursor: 0, agent_names: ['House Deal'] }, inherits: false,
      places: [{ key: 'wagholi', name: 'Wagholi', buyers_30d: 9 }], buyers_30d: 9, next: { agent_id: 'hd', name: 'House Deal' }, gap: false, presales: false },
    { id: 'baner', name: 'Baner', rule: NONE as never, inherits: true, places: [{ key: 'baner', name: 'Baner', buyers_30d: 4 }], buyers_30d: 4, next: null, gap: true, presales: false }] }],
  unsorted: [{ key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', buyers_30d: 2 }],
  places: [{ key: 'wagholi', name: 'Wagholi', zone_id: 'east-pune', area_id: 'wagholi' }, { key: 'baner', name: 'Baner', zone_id: 'east-pune', area_id: 'baner' },
    { key: 'hadapsar', name: 'Hadapsar', zone_id: 'east-pune', area_id: null }],
  agents: [{ agent_id: 'hd', name: 'House Deal', has_whatsapp: true, available: true }, { agent_id: 'b', name: 'Second Agent', has_whatsapp: true, available: true }],
  gaps: 1, history: [],
}

beforeEach(() => {
  mockAdmin = true
  mockManages = true
  mockSummary.mockReset().mockResolvedValue(SUMMARY)
  mockCoverage.mockReset().mockResolvedValue(COVERAGE)
  mockCell.mockReset().mockResolvedValue({ key: 'house', bucket: 'us', total: 1, items: [{ lead_id: 'L1', name: 'Asha', project: 'Mansha', area: 'Wagholi', holder: 'Unassigned (with the house)',
    holder_id: 'house', bucket: 'us', late: true, waited: '3 days', suggested: { agent_id: 'hd', name: 'House Deal', why: 'Wagholi (one partner)' } }] })
  mockSetRule.mockReset().mockResolvedValue({ id: 'x' })
  mockChangeArea.mockReset().mockResolvedValue({ id: 'x' })
  mockAddZone.mockReset().mockResolvedValue({ id: 'hills' })
  mockPass.mockReset().mockResolvedValue({})
})

describe('pure helpers', () => {
  it('shade a row by waiting, never by size', () => {
    expect(cellTone({ us: 9, late: 1 })).toBe('late')
    expect(cellTone({ us: 1, late: 0 })).toBe('waiting')
    expect(cellTone({ us: 0, late: 0 })).toBe('none')
  })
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
    expect(mockSummary).not.toHaveBeenCalled()
  })

  it('leads with five numbers, the late one first, and the agents with the most waiting on top', async () => {
    render(<DeskScreen />)
    const totals = await screen.findByRole('region', { name: 'Totals' })
    expect(within(totals).getByText('Waiting on us').closest('button')).toHaveTextContent('4')
    expect(within(totals).getByText('2 late')).toBeInTheDocument()
    expect(within(totals).getByText('3 with nobody')).toBeInTheDocument()
    expect(mockSummary).toHaveBeenCalledWith('agent', 30, [])
    const table = screen.getByRole('table')
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows[0]).toHaveTextContent('Unassigned (with the house)')
    expect(rows[0]).toHaveTextContent('3 days')
    expect(rows[1]).toHaveTextContent('55 h')
  })

  it('groups by area, filters by area chips and by days, and asks the server each time', async () => {
    render(<DeskScreen />)
    await screen.findByRole('region', { name: 'Totals' })
    fireEvent.click(screen.getByRole('button', { name: 'Area' }))
    await waitFor(() => expect(mockSummary).toHaveBeenLastCalledWith('area', 30, []))
    fireEvent.click(within(screen.getByRole('group', { name: 'Areas' })).getByRole('button', { name: 'Wagholi' }))
    await waitFor(() => expect(mockSummary).toHaveBeenLastCalledWith('area', 30, ['wagholi']))
    fireEvent.change(screen.getByLabelText('Days'), { target: { value: '7' } })
    await waitFor(() => expect(mockSummary).toHaveBeenLastCalledWith('area', 7, ['wagholi']))
    fireEvent.click(screen.getByRole('button', { name: 'All areas' }))
    await waitFor(() => expect(mockSummary).toHaveBeenLastCalledWith('area', 7, []))
  })

  it('opens the leads behind a number and passes one to the agent a rule names', async () => {
    render(<DeskScreen />)
    await screen.findByRole('table')
    fireEvent.click(screen.getByRole('button', { name: 'Unassigned (with the house), Waiting on us: 3' }))
    const panel = await screen.findByRole('dialog')
    expect(mockCell).toHaveBeenCalledWith('agent', 'house', 'us', 30, [])
    expect(within(panel).getByRole('link', { name: 'Asha' })).toHaveAttribute('href', '/studio/leads/L1')
    expect(within(panel).getByText(/Late · waiting 3 days/)).toBeInTheDocument()
    await act(async () => { fireEvent.click(within(panel).getByRole('button', { name: 'Pass' })) })
    expect(mockPass).toHaveBeenCalledWith('L1', 'hd')
    expect(await within(panel).findByRole('status')).toHaveTextContent('Asha went to House Deal.')
  })

  it('says so when a week brought no leads', async () => {
    mockSummary.mockResolvedValue({ ...SUMMARY, rows: [], totals: { ...SUMMARY.totals, total: 0, us: 0, late: 0, unassigned: 0 } })
    render(<DeskScreen />)
    expect(await screen.findByText(/No leads in these days/)).toBeInTheDocument()
  })
})

describe('Coverage', () => {
  const open = async () => {
    render(<DeskScreen />)
    fireEvent.click(screen.getByRole('tab', { name: 'Coverage' }))
    await screen.findByTestId('desk-coverage')
  }

  it('shows every area with who is next, the areas with buyers and no agent, and the places nobody grouped', async () => {
    await open()
    expect(screen.getByRole('status')).toHaveTextContent('1 area had buyers this month and no agent')
    expect(screen.getByText('One partner: House Deal')).toBeInTheDocument()
    expect(screen.getByText('House Deal', { selector: 'b' })).toBeInTheDocument()
    expect(screen.getByText('no agent')).toBeInTheDocument()
    expect(within(screen.getByRole('region', { name: 'Unsorted places' })).getByText(/Hadapsar/)).toBeInTheDocument()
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

  it('files an unsorted place into an area and adds a zone', async () => {
    await open()
    await act(async () => { fireEvent.change(screen.getByLabelText('File Hadapsar in an area'), { target: { value: 'baner' } }) })
    expect(mockChangeArea).toHaveBeenCalledWith('baner', { places: ['baner', 'hadapsar'] })
    fireEvent.change(screen.getByLabelText('New zone name'), { target: { value: 'Hills' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add zone' })) })
    expect(mockAddZone).toHaveBeenCalledWith('Hills')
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
    expect(screen.queryByLabelText('File Hadapsar in an area')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Add zone' })).toBeNull()
    expect(within(editor).getByText(/the next lead goes to House Deal/)).toBeInTheDocument()
  })
})
