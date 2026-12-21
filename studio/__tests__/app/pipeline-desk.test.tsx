import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { PipelineBoard } from '@/components/app/PipelineBoard'
import { aboutOf, areasOf, byHolder, filterLeads, holdersOf, NO_FILTER, overviewOf, pipelineTotals, waitingOnUs, wantsLine } from '@/lib/app/pipeline'
import type { Lead } from '@/lib/app/types'

const NOW = new Date('2026-12-15T12:00:00Z')
const days = (n: number) => new Date(NOW.getTime() - n * 86_400_000).toISOString()
const lead = (over: Partial<Lead>): Lead => ({
  id: 'x', name: 'A', phone: '+919800000000', stage: 'new', score: 10, temperature: 'warm', created_at: days(2), last_activity_at: days(1), ...over,
})

const LEADS: Lead[] = [
  lead({ id: 'a', name: 'Ganga buyer', project: { name: 'Ganga Pavitra', url: 'https://avasetu.in/p/ganga', area: 'Wagholi' }, area: 'Wagholi',
    requirement_line: '2 BHK · 60L-70L · Wagholi', source: 'whatsapp', contact: { state: 'not_contacted', at: null, by: null, channel: null } }),
  lead({ id: 'b', name: 'Ravi Patil', message: 'Website chat: Need a 3 BHK near Hinjewadi phase 1 for my parents, ready to move', area: 'Hinjewadi',
    stage: 'site_visit', holder: { id: 'AG2', name: 'House Deal' } }),
  lead({ id: 'c', name: 'Sunita K', channel: 'studio', stage: 'contacted', holder: { id: 'AG3', name: 'Royal Estate' } }),
  lead({ id: 'd', name: 'Asha', stage: 'contacted', area: 'Wagholi', holder: { id: 'AG2', name: 'House Deal' },
    contact: { state: 'waiting_you', at: null, by: 'them', channel: 'whatsapp' } }),
]

let desk = true
const calls = { listLeads: jest.fn(), getPipeline: jest.fn() }
jest.mock('@/components/app/agents/useIsOwner', () => ({ useManagesLeads: () => desk }))
jest.mock('@/components/app/PassBox', () => ({
  PassBox: ({ leadId, startOpen }: { leadId: string; startOpen?: boolean }) => <p>Pass box for {leadId}{startOpen ? ', open' : ''}</p>,
}))
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: async () => [],
    listLeads: async (...a: unknown[]) => { calls.listLeads(...a); return LEADS },
    getPipeline: async (...a: unknown[]) => { calls.getPipeline(...a); return pipelineTotals(LEADS, new Date('2026-12-15T12:00:00Z')) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))

beforeEach(() => {
  desk = true
  calls.listLeads.mockClear()
  calls.getPipeline.mockClear()
})

describe('what a card says', () => {
  it('names the project, else the listing, else the buyer’s own words, shortened', () => {
    expect(aboutOf(LEADS[0])).toBe('Ganga Pavitra')
    expect(aboutOf(lead({}), '2 BHK in Baner Greens')).toBe('2 BHK in Baner Greens')
    expect(aboutOf(LEADS[1])).toBe('“Need a 3 BHK near Hinjewadi phase 1 for my parents, ready to move”')
    expect(aboutOf(lead({ message: 'x'.repeat(100) }))).toMatch(/^“x{68}…”$/)
    expect(aboutOf(LEADS[2])).toBe('Added by hand')
  })

  it('says the area once, then the rest of what they want', () => {
    expect(wantsLine(LEADS[0])).toBe('📍 Wagholi · 2 BHK · 60L-70L')
    expect(wantsLine(lead({ requirement_line: '3 BHK · 1Cr-1.2Cr' }))).toBe('3 BHK · 1Cr-1.2Cr')
  })

  it('filters by who holds the buyer and counts each person', () => {
    expect(byHolder(LEADS, 'unassigned').map((l) => l.id)).toEqual(['a'])
    expect(byHolder(LEADS, 'AG2').map((l) => l.id)).toEqual(['b', 'd'])
    expect(holdersOf(LEADS)).toEqual([{ id: 'AG2', name: 'House Deal', count: 2 }, { id: 'AG3', name: 'Royal Estate', count: 1 }])
  })
})

it('shows the desk every buyer with what they asked, their area and who has them, and assigns one nobody has', async () => {
  render(<PipelineBoard now={NOW} />)
  const ganga = await screen.findByRole('article', { name: 'Ganga buyer' })
  expect(calls.listLeads).toHaveBeenCalledWith(undefined, { passed: true })
  expect(calls.getPipeline).toHaveBeenCalledWith({ passed: true })
  expect(within(ganga).getByTestId('card-about')).toHaveTextContent('Ganga Pavitra')
  expect(within(ganga).getByTestId('card-wants')).toHaveTextContent('📍 Wagholi · 2 BHK · 60L-70L')
  expect(within(ganga).getByText('WhatsApp · Came in 2d ago')).toBeInTheDocument()
  expect(within(ganga).getByTestId('card-holder')).toHaveTextContent('Not given yet')

  const ravi = screen.getByRole('article', { name: 'Ravi Patil' })
  expect(within(ravi).getByTestId('card-holder')).toHaveTextContent('With House Deal')
  expect(within(ravi).queryByRole('button', { name: 'Move' })).not.toBeInTheDocument()   // theirs to move
  expect(ravi).toHaveAttribute('draggable', 'false')

  fireEvent.click(within(ganga).getByRole('button', { name: 'Assign' }))
  expect(within(screen.getByRole('dialog', { name: 'Assign Ganga buyer' })).getByText('Pass box for a, open')).toBeInTheDocument()
})

describe('the overview and filters on top of the board', () => {
  it('counts each agent’s and each area’s buyers per stage and how many wait on us, waiting first', () => {
    const agents = overviewOf(LEADS, 'agent', NOW)
    expect(agents.map((r) => [r.name, r.waiting, r.stages.new, r.stages.contacted, r.stages.site_visit]))
      .toEqual([['Not given yet', 1, 1, 0, 0], ['House Deal', 1, 0, 1, 1], ['Royal Estate', 0, 0, 1, 0]])
    const areas = overviewOf(LEADS, 'area', NOW)
    expect(areas.map((r) => [r.name, r.total, r.waiting])).toEqual([['Wagholi', 2, 2], ['Hinjewadi', 1, 0], ['Area not known', 1, 0]])
    expect(areasOf(LEADS).map((a) => `${a.name} ${a.count}`)).toEqual(['Wagholi 2', 'Hinjewadi 1', 'Area not known 1'])
  })

  it('waiting on us means not reached yet or the buyer wrote last, on an open lead only', () => {
    expect(LEADS.filter(waitingOnUs).map((l) => l.id)).toEqual(['a', 'd'])
    expect(waitingOnUs(lead({ stage: 'won', contact: { state: 'waiting_you', at: null, by: 'them', channel: null } }))).toBe(false)
  })

  it('filters by agent, area, waiting and a search that ignores case', () => {
    expect(filterLeads(LEADS, { ...NO_FILTER, who: 'AG2', area: 'wagholi' }).map((l) => l.id)).toEqual(['d'])
    expect(filterLeads(LEADS, { ...NO_FILTER, waiting: true }).map((l) => l.id)).toEqual(['a', 'd'])
    expect(filterLeads(LEADS, { ...NO_FILTER, q: 'ganga PAV' }).map((l) => l.id)).toEqual(['a'])
    expect(filterLeads(LEADS, { ...NO_FILTER, area: 'none' }).map((l) => l.id)).toEqual(['c'])
  })

  it('a tap on an agent in the overview narrows the board to their buyers, and Clear brings everyone back', async () => {
    render(<PipelineBoard now={NOW} />)
    const overview = await screen.findByRole('region', { name: 'Overview' })
    fireEvent.click(within(overview).getByRole('button', { name: 'House Deal' }))
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label')).sort()).toEqual(['Asha', 'Ravi Patil'])
    expect(within(screen.getByRole('listitem', { name: 'Contacted' })).getByText('1')).toBeInTheDocument()
    expect(screen.getByTestId('filter-line')).toHaveTextContent('Showing 2 of 4 buyers')
    expect((screen.getByLabelText('Agent') as HTMLSelectElement).value).toBe('AG2')
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.getAllByRole('article')).toHaveLength(4)
  })

  it('a tap on a waiting number shows only the buyers waiting on us there', async () => {
    render(<PipelineBoard now={NOW} />)
    const overview = await screen.findByRole('region', { name: 'Overview' })
    fireEvent.click(within(overview).getByRole('button', { name: 'Area' }))
    fireEvent.click(within(overview).getByRole('button', { name: 'Wagholi, waiting on us: 2' }))
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label')).sort()).toEqual(['Asha', 'Ganga buyer'])
    expect(screen.getByRole('button', { name: 'Waiting on us 2' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('filters from the agent and area lists and the search box', async () => {
    render(<PipelineBoard now={NOW} />)
    await screen.findByRole('region', { name: 'Overview' })
    const agent = screen.getByLabelText('Agent')
    expect(within(agent).getAllByRole('option').map((o) => o.textContent)).toEqual(['Everyone (4)', 'Not given yet (1)', 'House Deal (2)', 'Royal Estate (1)'])
    fireEvent.change(agent, { target: { value: 'unassigned' } })
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label'))).toEqual(['Ganga buyer'])
    fireEvent.change(agent, { target: { value: 'all' } })
    fireEvent.change(screen.getByLabelText('Area'), { target: { value: 'hinjewadi' } })
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label'))).toEqual(['Ravi Patil'])
    fireEvent.change(screen.getByLabelText('Area'), { target: { value: 'all' } })
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'sunita' } })
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label'))).toEqual(['Sunita K'])
  })
})

it('an agent sees only their own buyers, with no filter and no Assign', async () => {
  desk = false
  render(<PipelineBoard now={NOW} />)
  await screen.findByRole('article', { name: 'Ganga buyer' })
  expect(calls.listLeads).toHaveBeenCalledWith(undefined, { passed: false })
  expect(screen.queryByRole('region', { name: 'Overview' })).not.toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Filters' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Assign' })).not.toBeInTheDocument()
})
