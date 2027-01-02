/** Leads as one screen (24 Dec 2026): going through leads and back, the filters kept, moving a lead, and the admin's columns. */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { ColumnsScreen, columnsProblem } from '@/components/app/leads/ColumnsScreen'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import { ownerOnlyPath } from '@/lib/app/owner'
import { DEFAULT_COLUMNS } from '@/lib/app/pipeline'
import type { AppApi } from '@/lib/app/types'
import { nav, windowOf } from '@/test-utils/nav'

let fx: AppApi
const updateLead = jest.fn()
const saveColumns = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: () => fx.listListings(), listLeads: () => fx.listLeads(), getPipeline: () => fx.getPipeline(), getLead: (id: string) => fx.getLead(id),
    getColumns: () => fx.getColumns(),
    saveColumns: (c: Parameters<AppApi['saveColumns']>[0]) => { saveColumns(c); return fx.saveColumns(c) },
    updateLead: (...a: unknown[]) => { updateLead(...a); return (fx.updateLead as (...x: unknown[]) => unknown)(...a) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
// the lead itself has tests of its own (lead-page, lead-detail); here only what is around it matters
jest.mock('@/components/app/LeadDetailView', () => ({
  LeadDetailView: ({ id, top, onNext }: { id: string; top: React.ReactNode; onNext?: () => void }) => (
    <div>{top}<h1>Lead {id}</h1>{onNext && <button onClick={onNext}>Save and next lead</button>}</div>
  ),
}))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

let narrow = () => undefined as void
beforeEach(() => {
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  updateLead.mockClear()
  saveColumns.mockClear()
  sessionStorage.clear()
  localStorage.clear()
  nav.reset('/studio/leads')
  narrow = windowOf(1440)
})
afterEach(() => narrow())

const rows = () => screen.getAllByRole('row').slice(1).map((r) => r.getAttribute('aria-label'))
const open = async (at = '/studio/leads') => {
  nav.reset(at)
  const view = render(<LeadsWorkspace />)
  await screen.findByRole('group', { name: 'Filters' })
  return view
}
const panel = () => within(screen.getByRole('region', { name: 'Open lead' }))
const tapRow = (name: string) => nav.follow(screen.getByRole('link', { name }))

describe('going through leads', () => {
  it('→ and ← follow the order on the screen, ✕ returns to it, and the search is still there', async () => {
    await open()
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'a' } })
    const order = rows()
    expect(order.length).toBeGreaterThan(1)
    tapRow(order[0]!)
    expect(panel().getByText(`1 of ${order.length}`, { exact: false })).toBeInTheDocument()
    expect(panel().queryByRole('link', { name: 'Previous lead' })).toBeNull()
    nav.follow(panel().getByRole('link', { name: 'Next lead' }))
    expect(panel().getByText(`2 of ${order.length}`, { exact: false })).toBeInTheDocument()
    expect(screen.getByRole('row', { name: order[1]! }).className).toContain('bg-[#e7ebf2]')   // the one open is marked in the list
    nav.follow(panel().getByRole('link', { name: 'Previous lead' }))
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(nav.at).toBe('/studio/leads')
    expect(screen.queryByRole('region', { name: 'Open lead' })).toBeNull()
    expect(screen.getByLabelText('Search')).toHaveValue('a')
    expect(rows()).toEqual(order)
  })

  it('from the Pipeline it goes down the open columns, and ✕ returns to the Pipeline', async () => {
    await open('/studio/pipeline')
    const cards = screen.getAllByRole('article').map((a) => a.getAttribute('aria-label')!)
    tapRow(cards[0])
    expect(panel().getByText(`1 of ${cards.length}`, { exact: false })).toBeInTheDocument()
    fireEvent.click(panel().getByRole('button', { name: 'Save and next lead' }))
    expect(panel().getByText(`2 of ${cards.length}`, { exact: false })).toBeInTheDocument()
    expect(panel().getByRole('link', { name: 'Close' })).toHaveAttribute('href', '/studio/pipeline')
  })

  it('✕ goes back to the Inbox for a lead opened from there', async () => {
    await open('/studio/leads/c1?view=chat&back=inbox')
    expect(panel().getByRole('link', { name: 'Close' })).toHaveAttribute('href', '/studio/inbox')
  })
})

describe('filters', () => {
  it('are the same on Pipeline and List, and after leaving Leads and coming back', async () => {
    const view = await open()
    fireEvent.change(screen.getByLabelText('Search'), { target: { value: 'sneha' } })
    fireEvent.change(screen.getByLabelText('Sort'), { target: { value: 'hottest' } })
    nav.follow(screen.getByRole('link', { name: 'Pipeline' }))
    expect(screen.getAllByRole('article').map((a) => a.getAttribute('aria-label'))).toEqual(['Sneha Kulkarni'])
    view.unmount()
    await open()
    expect(rows()).toEqual(['Sneha Kulkarni'])
    expect(screen.getByLabelText('Sort')).toHaveValue('hottest')
  })

  it('saved with a name become a tab with its count, and the tab can be removed', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: 'More filters' }))
    fireEvent.click(within(screen.getByRole('dialog', { name: 'More filters' })).getByRole('button', { name: 'Hot' }))
    fireEvent.click(screen.getByRole('button', { name: /^Show \d+ leads?$/ }))
    const hot = rows().length
    fireEvent.click(screen.getByRole('button', { name: '+ Save this filter' }))
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'My hot ones' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(screen.getByRole('button', { name: `My hot ones ${hot}` })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(screen.getByRole('button', { name: /^All open/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Clear' }))
    expect(rows().length).toBeGreaterThan(hot)
    fireEvent.click(screen.getByRole('button', { name: /^My hot ones/ }))
    expect(rows()).toHaveLength(hot)
    fireEvent.click(screen.getByRole('button', { name: 'Remove this tab' }))
    expect(screen.queryByRole('button', { name: /^My hot ones/ })).toBeNull()
  })

  it('a heading of the List sorts by it, and a second tap turns it round', async () => {
    await open()
    fireEvent.click(screen.getByRole('button', { name: /^Buyer/ }))
    const byName = rows()
    expect(byName).toEqual([...byName].sort((a, b) => a!.localeCompare(b!)))
    fireEvent.click(screen.getByRole('button', { name: /^Buyer/ }))
    expect(rows()).toEqual([...byName].reverse())
  })
})

describe('after a site visit', () => {
  async function visited() {
    await fx.updateLead('c4', { visit_at: new Date(Date.now() - 3 * 3_600_000).toISOString() })
    await fx.updateLead('c4', { reminder_at: '' } as never).catch(() => undefined)
    await open()
    const row = within(screen.getByRole('row', { name: 'Priya Nair' }))
    fireEvent.click(row.getByRole('button', { name: 'Log visit Priya Nair' }))
    return within(screen.getByRole('dialog', { name: 'How was the visit?' }))
  }

  it('saves what happened in one tap, with what stops them when picked first, then asks when next', async () => {
    const sheet = await visited()
    fireEvent.click(sheet.getByRole('button', { name: 'Price' }))
    fireEvent.click(sheet.getByRole('button', { name: 'Liked it' }))
    await waitFor(() => expect(updateLead).toHaveBeenLastCalledWith('c4', { visit: { result: 'liked', stopping: 'price' } }))
    expect(await screen.findByRole('dialog', { name: 'When next?' })).toBeInTheDocument()
  })

  it('"Booked" saves the visit and goes straight to the sale', async () => {
    const sheet = await visited()
    fireEvent.click(sheet.getByRole('button', { name: 'Booked' }))
    await waitFor(() => expect(updateLead).toHaveBeenLastCalledWith('c4', { visit: { result: 'liked' } }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'How was the visit?' })).toBeNull())
    expect(screen.getByRole('dialog').textContent).toMatch(/deal|price|sold|closed/i)
  })
})

describe('the columns of the Pipeline', () => {
  it('the admin renames and adds one, and it is saved in order with the closed ones last', async () => {
    nav.reset('/studio/pipeline/columns')
    render(<ColumnsScreen />)
    fireEvent.change(await screen.findByRole('textbox', { name: 'Name of Contacted' }), { target: { value: 'Spoke to' } })
    const active = within(screen.getByRole('region', { name: 'Active' }))
    fireEvent.click(active.getByRole('button', { name: '+ Add column' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Give every column a name.')
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
    fireEvent.change(screen.getByRole('textbox', { name: 'Name of the new column' }), { target: { value: 'Trying to reach' } })
    fireEvent.click(active.getByRole('button', { name: 'Move Trying to reach up' }))
    fireEvent.click(screen.getByRole('button', { name: 'Hide Negotiating' }))
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(nav.at).toBe('/studio/pipeline'))
    expect((await fx.getColumns()).map((c) => [c.name, c.stage, c.hidden])).toEqual([
      ['New', 'new', false], ['Spoke to', 'contacted', false], ['Site visit', 'site_visit', false], ['Trying to reach', 'contacted', false], ['Negotiating', 'negotiating', true],
      ['Won', 'won', false], ['Lost', 'lost', false], ['Not interested', 'not_interested', false]])
  })

  it('every state keeps a column, and no two have the same name', () => {
    expect(columnsProblem(DEFAULT_COLUMNS)).toBeNull()
    expect(columnsProblem(DEFAULT_COLUMNS.filter((c) => c.stage !== 'lost'))).toMatch(/counts as Lost/)
    expect(columnsProblem([...DEFAULT_COLUMNS, { name: ' new ', stage: 'new' }])).toMatch(/same name/)
  })

  it('is the admin’s screen only; the Pipeline is everyone’s', () => {
    expect(ownerOnlyPath('/studio/pipeline/columns')).toBe(true)
    expect(ownerOnlyPath('/studio/pipeline')).toBe(false)
  })
})
