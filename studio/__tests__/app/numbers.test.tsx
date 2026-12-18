import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { logLine, NumbersToApprove, requestLine } from '@/components/app/NumberPanels'
import { managesLeads, roleCan, ROLE_CAN } from '@/lib/app/team'
import type { NumberState } from '@/lib/app/inbox'

const waiting = jest.fn()
const decide = jest.fn()
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { numbersWaiting: () => waiting(), decideNumber: (...a: unknown[]) => decide(...a) },
}))

const state = (request: NumberState['request']): NumberState => ({ hidden: true, hidden_from: 'a1', buyer_asked: null, request })
const req = (status: 'waiting' | 'declined' | 'hidden' | 'approved', decided_note: string | null = null) => ({
  status, why: 'asked' as const, why_text: '', note: null, asked_at: null, asked_by: 'a1', decided_at: null, decided_by: null, decided_note })

describe('who may do what, by permission and not by role name', () => {
  it('admin and presales see and approve numbers; sales and agents work leads in Studio without them', () => {
    expect(['admin', 'presales', 'sales', 'agent'].map((r) => roleCan(r as never, 'see_numbers'))).toEqual([true, true, false, false])
    expect(['admin', 'presales', 'sales', 'agent'].map((r) => roleCan(r as never, 'approve_numbers'))).toEqual([true, true, false, false])
    expect(['admin', 'presales', 'sales', 'agent'].map((r) => roleCan(r as never, 'whatsapp_templates'))).toEqual([true, true, true, true])
    expect(roleCan(null, 'whatsapp_reply')).toBe(false)
  })

  it('every role answers every permission, and managing leads is the assign permission', () => {
    const keys = Object.keys(ROLE_CAN.admin).sort()
    Object.values(ROLE_CAN).forEach((row) => expect(Object.keys(row).sort()).toEqual(keys))
    expect(managesLeads('presales')).toBe(roleCan('presales', 'assign_leads'))
  })
})

describe('the lines about a hidden number', () => {
  it('tell the person who asked where their request stands', () => {
    expect(requestLine(state(null))).toBeNull()
    expect(requestLine(state(req('waiting')))).toBe('You asked for the number. The team will decide soon.')
    expect(requestLine(state(req('declined', 'after the visit is booked')))).toBe('The team kept the number hidden for now: after the visit is booked You can ask again.')
    expect(requestLine(state(req('hidden')))).toBe('The team hid the number again.')
  })

  it('the record names who did what for whom', () => {
    const at = new Date().toISOString()
    const names = { p1: 'Priya Shah', a1: 'Rahul Patil' }
    expect(logLine({ what: 'approved', who: 'p1', for: 'a1', why: 'asked', note: null, where: null, at }, names)).toMatch(/^Priya Shah showed it to Rahul Patil, /)
    expect(logLine({ what: 'shown', who: 'a1', for: null, why: null, note: null, where: 'lead_page', at }, names)).toMatch(/^Rahul Patil opened the lead with the number, /)
    expect(logLine({ what: 'asked', who: 'a1', for: 'a1', why: 'asked', note: 'visit Sunday', where: null, at }, names)).toMatch(/^Rahul Patil asked for it \(“visit Sunday”\), /)
  })
})

describe('numbers waiting on Act now', () => {
  beforeEach(() => { waiting.mockReset(); decide.mockReset() })

  it('shows nothing when nothing waits', async () => {
    waiting.mockResolvedValue([])
    const { container } = render(<NumbersToApprove />)
    await waitFor(() => expect(waiting).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it('lists who asked and why, and showing it takes the row off', async () => {
    waiting.mockResolvedValue([{ lead_id: 'L1', name: 'Namrata', for: 'a1', for_name: 'Rahul Patil', why: 'buyer_visit',
      why_text: 'The buyer asked for a site visit', note: null, asked_at: null, asked_by: null, asked_by_name: null, buyer_asked: 'buyer_visit', stage: 'new' }])
    decide.mockResolvedValue({ lead_id: 'L1', for: 'a1', status: 'approved' })
    render(<NumbersToApprove />)
    const row = await screen.findByTestId('number-row')
    expect(row).toHaveTextContent('With Rahul Patil. The buyer asked for a site visit.')
    fireEvent.click(within(row).getByRole('button', { name: 'Show it to Rahul' }))
    await waitFor(() => expect(decide).toHaveBeenCalledWith('L1', 'approve', ''))
    expect(await screen.findByRole('status')).toHaveTextContent('Rahul Patil can now see the number.')
    expect(screen.queryByTestId('number-row')).toBeNull()
  })
})
