import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { DashboardScreen } from '@/components/app/dashboard/DashboardScreen'
import { ALL_OPEN, filterLeads } from '@/lib/app/leadsView'
import { aboutOf, DEFAULT_COLUMNS, setupOf, overviewOf, pipelineTotals, waitingOnUs, wantsLine, workersOf, zonesOf } from '@/lib/app/pipeline'
import type { Lead } from '@/lib/app/types'
import { nav, windowOf } from '@/test-utils/nav'

const NOW = new Date('2026-12-15T12:00:00Z')
const days = (n: number) => new Date(NOW.getTime() - n * 86_400_000).toISOString()
const lead = (over: Partial<Lead>): Lead => ({
  id: 'x', name: 'A', phone: '+919800000000', stage: 'new', score: 10, temperature: 'warm', created_at: days(2), last_activity_at: days(1), ...over,
})

const LEADS: Lead[] = [
  lead({ id: 'a', name: 'Ganga buyer', project: { name: 'Ganga Pavitra', url: 'https://avasetu.in/p/ganga', area: 'Wagholi' }, area: 'Wagholi',
    requirement_line: '2 BHK · 60L-70L · Wagholi', place: { key: 'wagholi', name: 'Wagholi', zone: 'East Pune' }, source: 'whatsapp', contact: { state: 'not_contacted', at: null, by: null, channel: null } }),
  lead({ id: 'b', name: 'Ravi Patil', message: 'Website chat: Need a 3 BHK near Hinjewadi phase 1 for my parents, ready to move', area: 'Hinjewadi', place: { key: 'hinjawadi', name: 'Hinjawadi', zone: 'West Pune' },
    stage: 'site_visit', holder: { id: 'AG2', name: 'House Deal' } }),
  lead({ id: 'c', name: 'Sunita K', channel: 'studio', stage: 'contacted', holder: { id: 'AG3', name: 'Royal Estate' } }),
  lead({ id: 'd', name: 'Asha', stage: 'contacted', area: 'Wagholi', place: { key: 'wagholi', name: 'Wagholi', zone: 'East Pune' }, holder: { id: 'AG2', name: 'House Deal' },
    contact: { state: 'waiting_you', at: null, by: 'them', channel: 'whatsapp' } }),
]

let desk = true
const calls = { listLeads: jest.fn(), getPipeline: jest.fn(), updateLead: jest.fn(), takeOver: jest.fn() }
jest.mock('@/components/app/agents/useIsOwner', () => ({ useManagesLeads: () => desk, useChair: () => null }))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
jest.mock('@/components/app/PassBox', () => ({
  PassBox: ({ leadId, startOpen, from }: { leadId: string; startOpen?: boolean; from?: string }) => <p>Pass box for {leadId}{from ? ` from ${from}` : ''}{startOpen ? ', open' : ''}</p>,
}))
// Coverage as the admin set it up: Wagholi and Kesnand make the "Wagholi belt" area of East Pune
const COVERAGE = {
  zones: [{ id: 'east-pune', name: 'East Pune', areas: [{ id: 'wagholi-belt', name: 'Wagholi belt' }] }, { id: 'west-pune', name: 'West Pune', areas: [] }],
  places: [{ key: 'wagholi', name: 'Wagholi', zone_id: 'east-pune', area_id: 'wagholi-belt' }, { key: 'kesnand', name: 'Kesnand', zone_id: 'east-pune', area_id: 'wagholi-belt' },
    { key: 'hinjawadi', name: 'Hinjawadi', zone_id: 'west-pune', area_id: null }],
}
jest.mock('@/lib/app/leadDesk', () => ({ deskApi: { takeOver: async (id: string) => calls.takeOver(id) } }))
jest.mock('@/lib/app/desk', () => ({ deskApi: { coverage: async () => COVERAGE } }))
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: async () => [],
    updateLead: async (...a: unknown[]) => calls.updateLead(...a) ?? {},
    listLeads: async (...a: unknown[]) => { calls.listLeads(...a); return LEADS },
    getColumns: async () => DEFAULT_COLUMNS,
    getReach: async () => ({ days: 30, came_in: 0, steps: [], sources: [], visits: { project: [], source: [], agent: [] } }),
    getPipeline: async (...a: unknown[]) => { calls.getPipeline(...a); return pipelineTotals(LEADS, new Date('2026-12-15T12:00:00Z')) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))

let narrow = () => undefined as void
afterEach(() => narrow())
beforeEach(() => {
  desk = true
  calls.listLeads.mockClear()
  calls.getPipeline.mockClear()
  calls.updateLead.mockReset()
  calls.takeOver.mockReset()
  sessionStorage.clear()
  nav.reset('/studio/pipeline')
  narrow = windowOf(1440)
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
    expect(wantsLine(LEADS[0])).toBe('Wagholi · 2 BHK · 60L-70L')
    expect(wantsLine(lead({ requirement_line: '3 BHK · 1Cr-1.2Cr' }))).toBe('3 BHK · 1Cr-1.2Cr')
    // what the line above says is not said again; part of a word is not the word
    expect(wantsLine(lead({ area: 'Hinjewadi', requirement_line: '1 BHK · Under50L · Hinjewadi' }), '1 BHK in Hinjewadi')).toBe('Under50L')
    expect(wantsLine(lead({ area: 'Baner', requirement_line: '2 BHK · Baner' }), 'Banerji Park')).toBe('Baner · 2 BHK')
  })

  it('filters by who holds the buyer and counts each person', () => {
    expect(filterLeads(LEADS, { ...ALL_OPEN, who: ['unassigned'] }, {}, NOW).map((l) => l.id)).toEqual(['a'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, who: ['AG2'] }, {}, NOW).map((l) => l.id)).toEqual(['b', 'd'])
    expect(workersOf(LEADS)).toEqual([{ id: 'AG2', name: 'House Deal', count: 2 }, { id: 'AG3', name: 'Royal Estate', count: 1 }])
  })
})

it('shows the desk every buyer with what they asked, their area and who has them, and assigns one nobody has', async () => {
  render(<LeadsWorkspace now={NOW} />)
  const ganga = await screen.findByRole('article', { name: 'Ganga buyer' })
  expect(calls.listLeads).toHaveBeenCalledWith(undefined, { passed: true })
  expect(calls.getPipeline).toHaveBeenCalledWith({ passed: true })
  expect(within(ganga).getByTestId('card-about')).toHaveTextContent('Ganga Pavitra')
  expect(within(ganga).getByTestId('lead-wants')).toHaveTextContent('Wagholi · 2 BHK · 60L-70L')
  expect(within(ganga).getByTestId('row-facts')).toHaveTextContent('Not assigned · 2d ago')

  const ravi = screen.getByRole('article', { name: 'Ravi Patil' })
  expect(within(ravi).getByTestId('row-facts')).toHaveTextContent('House Deal')
  expect(within(ravi).queryByRole('link', { name: /^(Call|WhatsApp|Message)/ })).not.toBeInTheDocument()   // theirs to work

  fireEvent.click(within(ganga).getByRole('button', { name: 'Assign Ganga buyer' }))
  expect(within(screen.getByRole('dialog', { name: 'Assign Ganga buyer' })).getByText('Pass box for a, open')).toBeInTheDocument()
})

// owner, 22 Dec 2026: "How new lead status can change": 66 buyers in New were with agents, and their cards had no button at all
describe('a buyer an agent has', () => {
  const more = async () => {
    render(<LeadsWorkspace now={NOW} />)
    fireEvent.click(within(await screen.findByRole('article', { name: 'Ravi Patil' })).getByRole('button', { name: 'More for Ravi Patil' }))
    return within(screen.getByRole('dialog', { name: 'Ravi Patil' }))
  }

  it('can be moved by the desk, with a note', async () => {
    const sheet = await more()
    expect(sheet.getByText('House Deal')).toBeInTheDocument()
    fireEvent.click(sheet.getByRole('button', { name: 'Negotiating' }))
    const note = within(screen.getByRole('dialog', { name: 'Move Ravi Patil to Negotiating' }))
    fireEvent.change(note.getByLabelText('Note'), { target: { value: 'Agent said they want 2% off' } })
    fireEvent.click(note.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(calls.updateLead).toHaveBeenCalledWith('b', { stage: 'negotiating', note: 'Agent said they want 2% off' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    expect(calls.listLeads).toHaveBeenCalledTimes(2)
  })

  it('moves to another agent without coming back first', async () => {
    fireEvent.click((await more()).getByRole('button', { name: 'Move to another agent' }))
    expect(within(screen.getByRole('dialog', { name: 'Move Ravi Patil to another agent' })).getByText('Pass box for b from House Deal, open')).toBeInTheDocument()
    expect(calls.takeOver).not.toHaveBeenCalled()
  })

  it('comes back only after a second tap', async () => {
    fireEvent.click((await more()).getByRole('button', { name: 'Take back from House Deal' }))
    expect(calls.takeOver).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Take Ravi Patil back from House Deal?' })).getByRole('button', { name: 'Take back' }))
    await waitFor(() => expect(calls.takeOver).toHaveBeenCalledWith('b'))
  })

  it('stays with them, and says why, when the server refuses', async () => {
    calls.takeOver.mockImplementation(() => { throw new Error('Only a lead you passed can come back to you') })
    fireEvent.click((await more()).getByRole('button', { name: 'Take back from House Deal' }))
    fireEvent.click(screen.getByRole('button', { name: 'Take back' }))
    expect(await screen.findByText('Only a lead you passed can come back to you')).toBeInTheDocument()
  })
})

describe('the table on the Dashboard and the filters on Leads', () => {
  it('groups by agent or by zone, each row summing the rows under it, waiting first', () => {
    const agents = overviewOf(LEADS, 'agent', NOW)
    expect([agents.total, agents.waiting]).toEqual([4, 2])
    expect(agents.children.map((r) => [r.name, r.waiting, r.stages.new, r.stages.contacted, r.stages.site_visit]))
      .toEqual([['Not given yet', 1, 1, 0, 0], ['House Deal', 1, 0, 1, 1], ['Royal Estate', 0, 0, 1, 0]])
    const zones = overviewOf(LEADS, 'area', NOW).children
    expect(zones.map((r) => [r.name, r.total, r.waiting])).toEqual([['East Pune', 2, 2], ['West Pune', 1, 0], ['Area not known', 1, 0]])
    expect(zones[0].children[0].children.map((r) => [r.name, r.who, r.areas]))
      .toEqual([['Not given yet', ['unassigned'], ['wagholi']], ['House Deal', ['AG2'], ['wagholi']]])
    expect(zonesOf(LEADS).map((z) => `${z.zone}: ${z.areas.map((a) => `${a.name} ${a.count}`).join()}`))
      .toEqual(['East Pune: Wagholi 2', 'West Pune: Hinjawadi 1', 'Area not known: Area not known 1'])
  })

  it('groups by the zones and areas set up in Coverage, a place no area holds standing as its own area', () => {
    const setup = setupOf(COVERAGE as never)
    expect(setup.wagholi).toEqual({ area: 'a:wagholi-belt', name: 'Wagholi belt', zone: 'East Pune' })
    expect(setup.hinjawadi).toEqual({ area: 'hinjawadi', name: 'Hinjawadi', zone: 'West Pune' })
    expect(zonesOf(LEADS, setup)[0]).toEqual({ zone: 'East Pune', count: 2, areas: [{ key: 'a:wagholi-belt', name: 'Wagholi belt', count: 2 }] })
    expect(filterLeads(LEADS, { ...ALL_OPEN, area: ['a:wagholi-belt'] }, setup, NOW).map((l) => l.id)).toEqual(['a', 'd'])
  })

  it('waiting on us means not reached yet or the buyer wrote last, on an open lead only', () => {
    expect(LEADS.filter(waitingOnUs).map((l) => l.id)).toEqual(['a', 'd'])
    expect(waitingOnUs(lead({ stage: 'won', contact: { state: 'waiting_you', at: null, by: 'them', channel: null } }))).toBe(false)
  })

  it('filters by several agents and areas, waiting and a search that ignores case', () => {
    expect(filterLeads(LEADS, { ...ALL_OPEN, who: ['AG2'], area: ['wagholi'] }, {}, NOW).map((l) => l.id)).toEqual(['d'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, area: ['wagholi', 'hinjawadi'] }, {}, NOW).map((l) => l.id)).toEqual(['a', 'b', 'd'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, who: ['AG2', 'AG3'] }, {}, NOW).map((l) => l.id)).toEqual(['b', 'c', 'd'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, need: 'waiting' }, {}, NOW).map((l) => l.id)).toEqual(['a', 'd'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, q: 'ganga PAV' }, {}, NOW).map((l) => l.id)).toEqual(['a'])
    expect(filterLeads(LEADS, { ...ALL_OPEN, area: ['none'] }, {}, NOW).map((l) => l.id)).toEqual(['c'])
  })

  const names = () => screen.getAllByRole('article').map((a) => a.getAttribute('aria-label')).sort()

  const table = async () => {
    nav.reset('/studio/dashboard')
    const view = render(<DashboardScreen now={NOW} />)
    return { ...view, table: within(await screen.findByRole('region', { name: 'Overall tracking' })) }
  }
  /** Tap it on the Dashboard, and look at what Leads shows. */
  const openLeads = async (name: string, on: Awaited<ReturnType<typeof table>>) => {
    const link = on.table.getByRole('link', { name })
    on.unmount()
    nav.follow(link)
    render(<LeadsWorkspace now={NOW} />)
    await screen.findByRole('group', { name: 'Filters' })
  }

  it('the board has no table of its own: it starts with the cards', async () => {
    render(<LeadsWorkspace now={NOW} />)
    await screen.findByRole('article', { name: 'Ganga buyer' })
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('a tap on an agent opens Leads on their buyers, Clear brings everyone back, and ← goes to the Dashboard', async () => {
    await openLeads('House Deal', await table())
    expect(names()).toEqual(['Asha', 'Ravi Patil'])
    expect(within(screen.getByRole('listitem', { name: 'Contacted' })).getByText('1')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Agent', expanded: false })).toHaveTextContent('House Deal')
    expect(screen.getByRole('link', { name: '← Dashboard' })).toHaveAttribute('href', '/studio/dashboard')
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(screen.getAllByRole('article')).toHaveLength(4)
  })

  it('opens a zone into its areas, and a tap on a waiting number shows only the buyers waiting on us there', async () => {
    const d = await table()
    fireEvent.click(d.table.getByRole('button', { name: 'By area' }))
    expect(d.table.queryByRole('link', { name: 'Wagholi belt' })).not.toBeInTheDocument()   // closed from the start
    fireEvent.click(d.table.getByRole('button', { name: 'Open East Pune' }))
    expect(d.table.getByRole('link', { name: 'Wagholi belt' })).toBeInTheDocument()   // the areas set up in Coverage
    fireEvent.click(d.table.getByRole('button', { name: 'Open all' }))
    expect(d.table.getAllByRole('link', { name: 'House Deal' }).length).toBeGreaterThan(0)
    await openLeads('Wagholi belt, waiting on us: 2', d)
    expect(names()).toEqual(['Asha', 'Ganga buyer'])
    expect(screen.getByRole('button', { name: 'Waiting on us 2' })).toHaveAttribute('aria-pressed', 'true')
  })

  it('every number on the Dashboard is the number of leads it opens', async () => {
    const d = await table()
    fireEvent.click(d.table.getByRole('button', { name: 'Open all' }))
    const cells = d.table.getAllByRole('link').filter((a) => /: \d+$/.test(a.getAttribute('aria-label') ?? ''))
    const cards = within(screen.getByRole('group', { name: 'Now' })).getAllByRole('link')
    const asked = [...cells.map((a) => [a.getAttribute('href')!, Number(a.textContent)] as const), ...cards.map((a) => [a.getAttribute('href')!, Number(/^\d+/.exec(a.textContent!)![0])] as const)]
    expect(cells.length).toBeGreaterThan(10)
    d.unmount()
    for (const [href, n] of asked) {
      nav.reset(href.replace('/pipeline?', '/leads?'))
      const { unmount } = render(<LeadsWorkspace now={NOW} />)
      await screen.findByRole('group', { name: 'Filters' })
      expect([href, screen.queryAllByRole('row').slice(1).length]).toEqual([href, n])
      unmount()
    }
  })

  it('picks several areas, a whole zone at once, and searches', async () => {
    render(<LeadsWorkspace now={NOW} />)
    await screen.findByRole('article', { name: 'Ganga buyer' })
    fireEvent.click(screen.getByRole('button', { name: 'Area', expanded: false }))
    const choices = screen.getByRole('group', { name: 'Area choices' })
    fireEvent.click(within(choices).getByRole('checkbox', { name: /^East Pune/ }))
    expect(names()).toEqual(['Asha', 'Ganga buyer'])
    expect(within(choices).queryByRole('checkbox', { name: /^Hinjawadi/ })).not.toBeInTheDocument()   // inside West Pune, closed
    fireEvent.click(within(choices).getByRole('button', { name: 'Open West Pune' }))
    fireEvent.click(within(choices).getByRole('checkbox', { name: /^Hinjawadi/ }))
    expect(names()).toEqual(['Asha', 'Ganga buyer', 'Ravi Patil'])
    fireEvent.click(within(choices).getByRole('checkbox', { name: 'All areas' }))
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'sunita' } })
    expect(names()).toEqual(['Sunita K'])
  })
})

it('an agent sees only their own buyers, with no Agent filter and no Assign', async () => {
  desk = false
  render(<LeadsWorkspace now={NOW} />)
  await screen.findByRole('article', { name: 'Ganga buyer' })
  expect(calls.listLeads).toHaveBeenCalledWith(undefined, { passed: false })
  expect(screen.queryByRole('region', { name: 'Overall tracking' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Agent' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Assign/ })).not.toBeInTheDocument()
})
