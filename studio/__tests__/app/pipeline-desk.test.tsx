import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { PipelineBoard } from '@/components/app/PipelineBoard'
import { aboutOf, byHolder, holdersOf, pipelineTotals, wantsLine } from '@/lib/app/pipeline'
import type { Lead } from '@/lib/app/types'

const NOW = new Date('2026-12-15T12:00:00Z')
const days = (n: number) => new Date(NOW.getTime() - n * 86_400_000).toISOString()
const lead = (over: Partial<Lead>): Lead => ({
  id: 'x', name: 'A', phone: '+919800000000', stage: 'new', score: 10, temperature: 'warm', created_at: days(2), last_activity_at: days(1), ...over,
})

const LEADS: Lead[] = [
  lead({ id: 'a', name: 'Ganga buyer', project: { name: 'Ganga Pavitra', url: 'https://avasetu.in/p/ganga', area: 'Wagholi' }, area: 'Wagholi',
    requirement_line: '2 BHK · 60L-70L · Wagholi', source: 'whatsapp' }),
  lead({ id: 'b', name: 'Ravi Patil', message: 'Website chat: Need a 3 BHK near Hinjewadi phase 1 for my parents, ready to move', area: 'Hinjewadi',
    stage: 'site_visit', holder: { id: 'AG2', name: 'House Deal' } }),
  lead({ id: 'c', name: 'Sunita K', channel: 'studio', stage: 'contacted', holder: { id: 'AG3', name: 'Royal Estate' } }),
  lead({ id: 'd', name: 'Asha', stage: 'contacted', holder: { id: 'AG2', name: 'House Deal' } }),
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

it('filters the board to one person’s buyers or to those not given yet', async () => {
  render(<PipelineBoard now={NOW} />)
  const filter = await screen.findByRole('group', { name: 'Who has them' })
  expect(within(filter).getAllByRole('button').map((b) => b.textContent)).toEqual(['Everyone 4', 'Not given yet 1', 'House Deal 2', 'Royal Estate 1'])
  fireEvent.click(within(filter).getByRole('button', { name: 'House Deal 2' }))
  expect(screen.queryByRole('article', { name: 'Ganga buyer' })).not.toBeInTheDocument()
  expect(screen.getByRole('article', { name: 'Asha' })).toBeInTheDocument()
  expect(within(screen.getByRole('listitem', { name: 'Contacted' })).getByText('1')).toBeInTheDocument()
  fireEvent.click(within(filter).getByRole('button', { name: 'Not given yet 1' }))
  expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label'))).toEqual(['Ganga buyer'])
})

it('an agent sees only their own buyers, with no filter and no Assign', async () => {
  desk = false
  render(<PipelineBoard now={NOW} />)
  await screen.findByRole('article', { name: 'Ganga buyer' })
  expect(calls.listLeads).toHaveBeenCalledWith(undefined, { passed: false })
  expect(screen.queryByRole('group', { name: 'Who has them' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Assign' })).not.toBeInTheDocument()
})
