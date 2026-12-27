import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import { cardValue, columnsOf, DEFAULT_COLUMNS, onBoard, pipelineTotals, totalLine } from '@/lib/app/pipeline'
import type { AppApi, Lead } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

let fx: AppApi
const updateLead = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: () => fx.listListings(),
    listLeads: () => fx.listLeads(),
    getPipeline: () => fx.getPipeline(),
    getColumns: () => fx.getColumns(),
    updateLead: (...a: unknown[]) => { updateLead(...a); return (fx.updateLead as (...x: unknown[]) => unknown)(...a) },
    setListingStatus: (...a: unknown[]) => (fx.setListingStatus as (...x: unknown[]) => unknown)(...a),
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

const NOW = new Date('2026-12-15T12:00:00Z')
const days = (n: number) => new Date(NOW.getTime() - n * 86_400_000).toISOString()
const lead = (over: Partial<Lead>): Lead => ({
  id: 'x', name: 'A', phone: '+919800000000', stage: 'new', score: 10, temperature: 'cold', created_at: days(1), last_activity_at: days(1), ...over,
})
const outcome = (o: Partial<NonNullable<Lead['outcome']>>) => ({ result: 'won' as const, deal_price_inr: null, listing_id: null, lost_reason: null, closed_at: days(1), ...o })

beforeEach(() => {
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  updateLead.mockClear()
  sessionStorage.clear()
  nav.reset('/studio/pipeline')
})

describe('pipeline rules', () => {
  it('keeps open leads, and won or lost only from the last 30 days', () => {
    expect(onBoard(lead({ stage: 'contacted', last_activity_at: days(200) }), NOW)).toBe(true)
    expect(onBoard(lead({ stage: 'won', outcome: outcome({ closed_at: days(10) }) }), NOW)).toBe(true)
    expect(onBoard(lead({ stage: 'lost', outcome: outcome({ result: 'lost', closed_at: days(40) }) }), NOW)).toBe(false)
  })

  it('puts each lead in its column, in the order the screen sorted them', () => {
    const cols = columnsOf([lead({ id: 'a', last_activity_at: days(3) }), lead({ id: 'b', last_activity_at: days(1) }), lead({ id: 'c', stage: 'negotiating' })], DEFAULT_COLUMNS, NOW)
    expect(cols.new.map((l) => l.id)).toEqual(['a', 'b'])
    expect(cols.negotiating.map((l) => l.id)).toEqual(['c'])
    expect(cols.won).toEqual([])
  })

  it('a card is worth its deal price once won and its typed value before; nothing is guessed', () => {
    expect(cardValue(lead({ stage: 'won', deal_value_inr: 1, outcome: outcome({ deal_price_inr: 8_200_000 }) }))).toBe(8_200_000)
    expect(cardValue(lead({ stage: 'negotiating', deal_value_inr: 9_000_000 }))).toBe(9_000_000)
    expect(cardValue(lead({ stage: 'negotiating' }))).toBeNull()
    expect(cardValue(lead({ stage: 'lost', deal_value_inr: 9_000_000 }))).toBeNull()
  })

  it('says how much of a column has a value', () => {
    expect(totalLine({ stage: 'negotiating', count: 4, value_inr: 16_500_000, valued: 2 })).toBe('₹1.65 Cr · 2 of 4 with a value')
    expect(totalLine({ stage: 'negotiating', count: 2, value_inr: 16_500_000, valued: 2 })).toBe('₹1.65 Cr')
    expect(totalLine({ stage: 'new', count: 3, value_inr: 0, valued: 0 })).toBe('No values yet')
    expect(totalLine({ stage: 'lost', count: 3, value_inr: 0, valued: 0 })).toBe('')
  })

  it('counts like the server', () => {
    const t = pipelineTotals([
      lead({ stage: 'negotiating', deal_value_inr: 9_000_000 }), lead({ stage: 'negotiating' }),
      lead({ stage: 'lost', outcome: outcome({ result: 'lost', lost_reason: 'price' }) }),
      lead({ stage: 'lost', outcome: outcome({ result: 'lost', lost_reason: 'price', closed_at: days(60) }) }),
    ], NOW)
    expect(t.stages.find((r) => r.stage === 'negotiating')).toEqual({ stage: 'negotiating', count: 2, value_inr: 9_000_000, valued: 1 })
    expect(t.open).toEqual({ count: 2, value_inr: 9_000_000, valued: 1 })
    expect(t.stages.find((r) => r.stage === 'lost')!.count).toBe(1)
    expect(t.top_lost_reason).toBe('price')
  })
})

const column = async (name: string) => within(await screen.findByRole('listitem', { name }))

describe('Pipeline board', () => {
  it('folds the closed columns to a strip with their count; a tap opens one', async () => {
    await fx.updateLead('c3', { stage: 'not_interested', outcome: { lost_reason: 'wrong_number' } })
    render(<LeadsWorkspace />)
    const strip = await column('Not interested')
    expect(strip.queryByRole('article')).toBeNull()
    fireEvent.click(strip.getByRole('button', { name: 'Open Not interested, 1' }))
    expect((await column('Not interested')).getByRole('article', { name: 'Imran Shaikh' })).toHaveTextContent('wrong number')
    expect((await column('Lost')).getByRole('button', { name: 'Open Lost, 0' })).toBeTruthy()   // counted apart
  })

  it('shows the columns the admin set; a move to a second one of a stage says which, and between two of a stage asks nothing', async () => {
    const [a, b, ...rest] = await fx.getColumns()
    await fx.saveColumns([a, b, { name: 'Trying to reach', stage: 'contacted', hidden: false }, ...rest])
    const extra = (await fx.getColumns())[2].id
    render(<LeadsWorkspace />)
    const card = within((await column('Contacted')).getByRole('article', { name: 'Sneha Kulkarni' }))
    fireEvent.click(card.getByRole('button', { name: 'More for Sneha Kulkarni' }))
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Sneha Kulkarni' })).getByRole('button', { name: 'Trying to reach' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c2', { column: extra }))
    expect(await (await column('Trying to reach')).findByRole('article', { name: 'Sneha Kulkarni' })).toBeTruthy()
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('shows every stage with its count and each buyer once', async () => {
    render(<LeadsWorkspace />)
    const names = (await screen.findAllByRole('listitem')).map((c) => c.getAttribute('aria-label'))
    expect(names).toEqual(['New', 'Contacted', 'Site visit', 'Negotiating', 'Won', 'Lost', 'Not interested'])
    expect((await column('Contacted')).getByRole('link', { name: 'Sneha Kulkarni' })).toBeTruthy()
    expect((await column('Site visit')).getByRole('link', { name: 'Priya Nair' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Pipeline' }).getAttribute('aria-current')).toBe('page')
    expect(screen.getByTestId('pipeline-summary').textContent).toMatch(/open buyers/)
  })

  it('moving to Negotiating asks why and the expected value, then saves both', async () => {
    render(<LeadsWorkspace />)
    const card = within((await column('Site visit')).getByRole('article', { name: 'Priya Nair' }))
    fireEvent.click(card.getByRole('button', { name: 'More for Priya Nair' }))
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Priya Nair' })).getByRole('button', { name: 'Negotiating' }))
    const sheet = within(await screen.findByRole('dialog', { name: 'Move Priya Nair to Negotiating' }))
    expect(sheet.getByRole('button', { name: 'Save' })).toHaveProperty('disabled', true)
    fireEvent.change(sheet.getByLabelText('Expected deal value (optional)'), { target: { value: '92 lakh' } })
    fireEvent.change(sheet.getByLabelText('Note'), { target: { value: 'Visit done, wants 2% off' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c4', { stage: 'negotiating', note: 'Visit done, wants 2% off', deal_value_inr: 9_200_000 }))
    expect(await (await column('Negotiating')).findByRole('article', { name: 'Priya Nair' })).toBeTruthy()
    // no lead is left without a next step: the move asks for one, and it can be passed over
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'When next?' })).getByRole('button', { name: /Keep it as it is|Not now/ }))
    expect(screen.queryByRole('dialog')).toBeNull()
    const neg = await column('Negotiating')
    expect(neg.getByTestId('card-value')).toHaveTextContent('₹92 L')
    expect(neg.getAllByText('₹92 L')).toHaveLength(2)   // the card, and the column's total
  })

  it('dropping a card on Lost opens the lost reasons and nothing changes before one is picked', async () => {
    render(<LeadsWorkspace />)
    const card = (await column('Contacted')).getByRole('article', { name: 'Sneha Kulkarni' })
    const data = { store: '' as string, setData(_: string, v: string) { this.store = v }, getData() { return this.store } }
    fireEvent.dragStart(card, { dataTransfer: data })
    fireEvent.dragOver(await screen.findByRole('listitem', { name: 'Lost' }), { dataTransfer: data })
    fireEvent.drop(screen.getByRole('listitem', { name: 'Lost' }), { dataTransfer: data })
    expect(await screen.findByRole('dialog', { name: 'Why was it lost?' })).toBeTruthy()
    expect(updateLead).not.toHaveBeenCalled()
  })

  it('each column says what its state means, and every card in it says the state', async () => {
    render(<LeadsWorkspace />)
    const fresh = await column('New')
    expect(fresh.getByTestId('column-meaning')).toHaveTextContent('nobody has called or written yet')
    expect((await column('Contacted')).getByTestId('column-meaning')).toHaveTextContent('one of us called or wrote')
    for (const card of fresh.getAllByRole('article')) expect(within(card).getByTestId('lead-state')).toHaveTextContent('New')
  })

  it('a value can be typed on a card and taken off again', async () => {
    render(<LeadsWorkspace />)
    const card = within((await column('Contacted')).getByRole('article', { name: 'Sneha Kulkarni' }))
    fireEvent.click(card.getByRole('button', { name: 'More for Sneha Kulkarni' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Add the expected deal value' }))
    let sheet = within(await screen.findByRole('dialog', { name: 'Expected deal value' }))
    fireEvent.change(sheet.getByLabelText(/^Value/), { target: { value: 'lots' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Save value' }))
    expect(sheet.getAllByText('Write it like 92 lakh or 1.1 cr.').length).toBeGreaterThan(0)
    expect(updateLead).not.toHaveBeenCalled()
    fireEvent.change(sheet.getByLabelText(/^Value/), { target: { value: '1.5 cr' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Save value' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c2', { deal_value_inr: 15_000_000 }))
    expect(await (await column('Contacted')).findByTestId('card-value')).toHaveTextContent('₹1.5 Cr')
    fireEvent.click(screen.getByRole('button', { name: 'More for Sneha Kulkarni' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Expected deal: ₹1.5 Cr. Change it' }))
    sheet = within(await screen.findByRole('dialog', { name: 'Expected deal value' }))
    fireEvent.click(sheet.getByRole('button', { name: 'Take the value off' }))
    await waitFor(() => expect(updateLead).toHaveBeenLastCalledWith('c2', { deal_value_inr: 0 }))
  })
})
