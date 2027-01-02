/** Act now as each person's list of what they owe (docs/plan/studio-crm.md step 5): what buyers wait for, late follow-ups, who owes what. */
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { owedCount, type DeskQueue, type DeskRow } from '@/lib/app/leadDesk'

const mockQueue = jest.fn()
const mockDone = jest.fn()
jest.mock('@/lib/app/leadDesk', () => ({
  ...jest.requireActual('@/lib/app/leadDesk'),
  deskApi: {
    queue: () => mockQueue(),
    overview: async () => null,
    done: (...a: unknown[]) => mockDone(...a),
    setAvailable: async (v: boolean) => ({ available: v }),
  },
}))
jest.mock('@/lib/app/inbox', () => ({ ...jest.requireActual('@/lib/app/inbox'), inboxApi: { agents: async () => [] } }))

// eslint-disable-next-line import/first
import { ActNow } from '@/components/app/ActNow'

function row(over: Partial<DeskRow> = {}): DeskRow {
  return {
    lead_id: 'P1', name: 'Breeza Buyer', phone: '+918459149041', project: 'Breeza', area: 'Mundhwa', wants: null, budget: null, bhk: 2,
    source: 'ChatGPT', signals: [], heat: 'cold', kind: null, started_at: null, minutes_left: null, overdue: false, next_step: null,
    claimed_at: null, claimed_by: null, backlog: false, holder: null, holder_id: 'AG', follow_up_due_at: null,
    whatsapp_url: 'https://wa.me/918459149041?text=Hi', tel: 'tel:+918459149041', has_project: true, steps: [], why: '', said: null,
    project_url: null, ...over,
  }
}
const waitingRow = row({ request: { kind: 'floor_plans', label: 'Floor plans', what: 'Floor plans · Breeza', at: '2026-12-12T05:30:00Z',
  action: 'Send', broken: false, waited: '3 d 0 h', late: true } })
const queue = (over: Partial<DeskQueue> = {}): DeskQueue => ({
  items: [], waiting: [waitingRow], follow_ups: [row({ lead_id: 'F1', name: 'Old Follow', follow_up_due_at: '2026-11-15T05:30:00Z', late: true })],
  available: true, owner: false, mode: 'on', in_hours: true, ...over,
})

beforeEach(() => {
  mockQueue.mockReset()
  mockDone.mockReset()
})

describe('Act now: what buyers wait for and late follow-ups', () => {
  it('counts every first call, wait and follow-up, and an older backend without waiting', () => {
    expect(owedCount(queue({ items: [row()] }))).toBe(3)
    expect(owedCount({ items: [], follow_ups: [] })).toBe(0)
    expect(owedCount(null)).toBe(0)
  })

  it('shows what the buyer waits for and how long, and marks a late follow-up', async () => {
    mockQueue.mockResolvedValue(queue())
    render(<ActNow />)
    const waiting = within(await screen.findByRole('region', { name: 'Waiting on us' }))
    expect(waiting.getByTestId('act-request').textContent).toBe('Waiting for: Floor plans · Breeza · 3 d 0 h')
    const follow = within(screen.getByRole('region', { name: 'Follow-ups' }))
    expect(follow.getByRole('heading').textContent).toBe('Follow-ups due (1, 1 late)')
    expect(follow.getByTestId('act-late').textContent).toMatch(/^Follow-up was due 15 Nov/)
    expect(screen.queryByRole('region', { name: 'Who owes what' })).toBeNull()
  })

  it('puts buyers who wrote on top, with their words, and counts them', async () => {
    const wrote = row({ lead_id: 'W1', name: 'New Message', high_value: true,
      wrote: { at: '2026-12-15T05:30:00Z', channel: 'whatsapp', text: 'Any 3 BHK left?', waited: '20 min', late: false } })
    expect(owedCount(queue({ wrote: [wrote] }))).toBe(3)
    mockQueue.mockResolvedValue(queue({ wrote: [wrote] }))
    render(<ActNow />)
    const region = within(await screen.findByRole('region', { name: 'Buyer wrote' }))
    expect(region.getByTestId('act-wrote').textContent).toBe('“Any 3 BHK left?” · 20 min ago')
    expect(region.getByText('High value')).toBeTruthy()
    fireEvent.click(region.getByRole('button', { name: 'Mark done' }))
    expect(region.getByRole('form', { name: 'Their message: what did you do?' })).toBeTruthy()
  })

  it('Mark done asks what was done before anything is saved', async () => {
    mockQueue.mockResolvedValue(queue())
    mockDone.mockResolvedValue({ ok: true })
    render(<ActNow />)
    const waiting = within(await screen.findByRole('region', { name: 'Waiting on us' }))
    fireEvent.click(waiting.getByRole('button', { name: 'Mark done' }))
    const form = within(waiting.getByRole('form', { name: 'Floor plans: what did you do?' }))
    expect(form.getByRole('button', { name: 'Mark done' })).toHaveProperty('disabled', true)
    fireEvent.change(form.getByLabelText('Note'), { target: { value: 'Sent the plans on WhatsApp' } })
    mockQueue.mockResolvedValue(queue({ waiting: [] }))
    fireEvent.click(form.getByRole('button', { name: 'Mark done' }))
    await waitFor(() => expect(mockDone).toHaveBeenCalledWith('P1', 'Sent the plans on WhatsApp'))
    expect(await screen.findByText('Marked done. It is on the lead as a note.')).toBeTruthy()
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Waiting on us' })).toBeNull())
  })

  it('the owner sees who owes what, late only', async () => {
    mockQueue.mockResolvedValue(queue({ owner: true, owes: [
      { agent_id: 'AG', name: 'House Deal', first_calls: 2, waiting: 5, follow_ups: 1, total: 8 },
      { agent_id: 'OWNER', name: 'You', first_calls: 0, waiting: 1, follow_ups: 0, total: 1 },
    ] }))
    render(<ActNow />)
    const table = within(await screen.findByRole('region', { name: 'Who owes what' }))
    expect(table.getAllByRole('row').slice(1).map((r) => r.textContent)).toEqual(['House Deal251', 'You010'])
  })

  it('says so when nobody is late', async () => {
    mockQueue.mockResolvedValue(queue({ owner: true, owes: [] }))
    render(<ActNow />)
    expect(within(await screen.findByRole('region', { name: 'Who owes what' })).getByText('Nobody is late on anything.')).toBeTruthy()
  })
})

describe('the owed list and "is this finished?"', () => {
  const ask = (kind: string, label: string, id: string, noted?: { at: string; text: string }) =>
    row({ lead_id: id, request: { ...waitingRow.request!, kind, label, noted } })

  it('splits what buyers wait for into things to send and calls to make, with counts', async () => {
    mockQueue.mockResolvedValue(queue({ waiting: [ask('floor_plans', 'Floor plans', 'A'), ask('callback', 'Call back', 'B'), ask('visit', 'Site visit', 'C')] }))
    render(<ActNow />)
    const waiting = within(await screen.findByRole('region', { name: 'Waiting on us' }))
    expect(waiting.getByTestId('owed-count').textContent).toBe('1 to send · 1 to call · 1 other')
    expect(waiting.getAllByRole('heading', { level: 3 }).map((h) => h.textContent)).toEqual(['Plans and prices to send (1)', 'Calls to make (1)', 'Also waiting (1)'])
  })

  it('asks whether a noted request is finished, and marks it done only on yes', async () => {
    window.localStorage.clear()
    mockQueue.mockResolvedValue(queue({ waiting: [ask('floor_plans', 'Floor plans', 'A', { at: '2026-12-13T05:30:00Z', text: 'Sent from my phone' }),
      ask('callback', 'Call back', 'B', { at: '2026-12-13T05:30:00Z', text: 'Rang, no answer' })] }))
    mockDone.mockResolvedValue({ ok: true })
    render(<ActNow />)
    const [first, second] = await screen.findAllByTestId('finished-ask')
    expect(first.textContent).toContain('Note since they asked: “Sent from my phone”')
    fireEvent.click(within(second).getByRole('button', { name: 'Not yet' }))
    expect(screen.getAllByTestId('finished-ask')).toHaveLength(1)
    expect(mockDone).not.toHaveBeenCalled()
    fireEvent.click(within(first).getByRole('button', { name: "Yes, it's finished" }))
    await waitFor(() => expect(mockDone).toHaveBeenCalledWith('A', 'Confirmed finished'))
  })
})
