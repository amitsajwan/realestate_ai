/** Act now, the in-app sounds and the Inbox's Expired tab (spec of 6 Dec 2026: a person answers every lead within 15 minutes). */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { pickSound, quietHours, soundFor, titleWith } from '@/lib/app/alertSound'
import { isExpired } from '@/lib/app/inbox'
import { leftText, leftTone, type DeskRow } from '@/lib/app/leadDesk'

const mockQueue = jest.fn()
const mockClaim = jest.fn()
const mockOutcome = jest.fn()
const mockOverview = jest.fn()
const mockMaterials = jest.fn()
const mockSend = jest.fn()
jest.mock('@/lib/app/leadDesk', () => ({
  ...jest.requireActual('@/lib/app/leadDesk'),
  deskApi: {
    queue: () => mockQueue(),
    overview: () => mockOverview(),
    claim: (id: string) => mockClaim(id),
    materials: (id: string) => mockMaterials(id),
    sendMaterials: (id: string, files: string[]) => mockSend(id, files),
    outcome: (...a: unknown[]) => mockOutcome(...a),
    setAvailable: async (v: boolean) => ({ available: v }),
  },
}))
jest.mock('@/lib/app/inbox', () => ({ ...jest.requireActual('@/lib/app/inbox'), inboxApi: { agents: async () => [] } }))

// eslint-disable-next-line import/first
import { ActNow } from '@/components/app/ActNow'

const NOON_IST = new Date('2026-12-06T06:30:00Z')

function row(over: Partial<DeskRow> = {}): DeskRow {
  return {
    lead_id: 'L1', name: 'Ganga Buyer', phone: '+918459149041', project: 'Ganga Pavitra', area: 'Wagholi', wants: 'A call back',
    budget: 'Rs 60 L to Rs 80 L', bhk: 2, source: 'ChatGPT', signals: ['Replied to us on WhatsApp (8 messages)'], heat: 'hot',
    kind: 'lead', started_at: null, minutes_left: 3, overdue: false, next_step: null, claimed_at: null, claimed_by: null, backlog: false,
    holder: null, holder_id: 'AG', follow_up_due_at: null, whatsapp_url: 'https://wa.me/918459149041?text=Hi', tel: 'tel:+918459149041',
    has_project: true, steps: [], why: 'Enquired from Google search, 6 Dec, 11:00 am; nobody has called yet', said: 'Over budget',
    project_url: 'https://avasetu.in/pune/wagholi/ganga-pavitra-wagholi', ...over,
  }
}

describe('the rules', () => {
  it('sounds by kind: escalations are the loudest and cannot be muted; nothing in quiet hours', () => {
    expect(soundFor('hot_lead')).toBe('hot')
    expect(soundFor('whatsapp_reply')).toBe('reply')
    expect(soundFor('lead_overdue')).toBe('escalation')
    expect(soundFor('seo_week')).toBeNull()
    expect(pickSound(['whatsapp_reply', 'hot_lead'], [], NOON_IST)).toBe('hot')
    expect(pickSound(['hot_lead', 'lead_remind'], ['hot'], NOON_IST)).toBe('escalation')
    expect(pickSound(['hot_lead'], ['hot'], NOON_IST)).toBeNull()
    expect(quietHours(new Date('2026-12-06T16:00:00Z'))).toBe(true)    // 9:30 pm IST
    expect(pickSound(['lead_overdue'], [], new Date('2026-12-06T16:00:00Z'))).toBeNull()
  })

  it('the tab title carries the unread count', () => {
    expect(titleWith(3, 'Studio')).toBe('(3) Studio')
    expect(titleWith(0, '(3) Studio')).toBe('Studio')
  })

  it('the countdown turns red under 5 minutes and says overdue past the limit', () => {
    expect(leftText(12)).toBe('12 min left')
    expect(leftText(-32)).toBe('Overdue 32 min')
    expect(leftText(65)).toBe('1 h 5 min left')
    // past a day it counts days, with hours only under 3 days (owner review, 18 Dec 2026: "Overdue 163 h 15 min")
    expect(leftText(-(43 * 60 + 10))).toBe('Overdue 1 day 19 h')
    expect(leftText(-(163 * 60 + 15))).toBe('Overdue 6 days')
    expect(leftText(-(48 * 60))).toBe('Overdue 2 days')
    expect([leftTone(3), leftTone(10), leftTone(40), leftTone(-1)]).toEqual(['red', 'amber', 'grey', 'red'])
  })

  it('a "Needs you" over a week old with no reply is expired', () => {
    const now = Date.parse('2026-12-06T06:00:00Z')
    expect(isExpired({ needs_you: true, last_at: '2026-11-05T06:00:00Z' }, now)).toBe(true)
    expect(isExpired({ needs_you: true, last_at: '2026-12-04T06:00:00Z' }, now)).toBe(false)
    expect(isExpired({ needs_you: false, last_at: '2026-11-05T06:00:00Z' }, now)).toBe(false)
  })
})

describe('Act now', () => {
  beforeEach(() => {
    mockQueue.mockReset()
    mockClaim.mockReset().mockResolvedValue({ ok: true })
    mockOutcome.mockReset().mockResolvedValue({ ok: true, next: '6 Dec, 1:00 pm', cold: false })
    mockOverview.mockReset().mockResolvedValue({ strip: null, overdue: [], overdue_count: 0, untouched: 0, by_heat: {}, agents: [], days: 7, mode: 'on' })
  })

  it('shows the countdown and the one-tap buttons, and Claim claims', async () => {
    mockQueue.mockResolvedValue({ items: [row()], follow_ups: [], available: true, owner: false, mode: 'on', in_hours: true })
    render(<ActNow />)
    expect(await screen.findByTestId('countdown')).toHaveTextContent('3 min left')
    expect(screen.getByRole('link', { name: /Call/ })).toHaveAttribute('href', 'tel:+918459149041')
    expect(screen.getByRole('link', { name: 'Message' })).toHaveAttribute('href', '/studio/leads/L1?do=reply')
    expect(document.querySelector('a[href*="wa.me"]')).toBeNull()
    expect(screen.getByRole('button', { name: 'Send price sheet' })).toBeInTheDocument()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Claim' })) })
    expect(mockClaim).toHaveBeenCalledWith('L1')
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Claimed'))
  })

  it('says why the lead waits and what they wrote, and opens the lead and the project page', async () => {
    mockQueue.mockResolvedValue({ items: [row()], follow_ups: [], available: true, owner: true, mode: 'on', in_hours: true })
    render(<ActNow />)
    expect(await screen.findByTestId('act-why')).toHaveTextContent('Enquired from Google search, 6 Dec, 11:00 am; nobody has called yet')
    expect(screen.getByTestId('act-said')).toHaveTextContent('They wrote: “Over budget”')
    expect(screen.getByRole('link', { name: /Open lead/ })).toHaveAttribute('href', '/studio/leads/L1')
    expect(screen.getByRole('link', { name: 'Ganga Buyer · Ganga Pavitra' })).toHaveAttribute('href', '/studio/leads/L1')
    expect(screen.getByRole('link', { name: /Project page/ })).toHaveAttribute('href', 'https://avasetu.in/pune/wagholi/ganga-pavitra-wagholi')
  })

  it('a card without the buyers words or a project page leaves those lines out', async () => {
    mockQueue.mockResolvedValue({ items: [row({ said: null, project_url: null })], follow_ups: [], available: true, owner: true, mode: 'on', in_hours: true })
    render(<ActNow />)
    await screen.findByTestId('act-card')
    expect(screen.queryByTestId('act-said')).toBeNull()
    expect(screen.queryByRole('link', { name: /Project page/ })).toBeNull()
  })

  it('Send price sheet shows the files first: open, tick, check, and only then send (owner, 30 Dec 2026)', async () => {
    mockQueue.mockResolvedValue({ items: [row()], follow_ups: [], available: true, owner: false, mode: 'on', in_hours: true })
    mockMaterials.mockResolvedValue({ project: 'Ganga Pavitra', can_send: true, why_not: null, files: [
      { kind: 'floor_plan', label: '2 BHK floor plan', url: 'https://avasetu.in/uploads/plan.jpg', caption: 'Ganga Pavitra: 2 BHK floor plan', sent_before: false },
      { kind: 'brochure', label: 'Brochure', url: 'https://avasetu.in/uploads/b.pdf', caption: 'Ganga Pavitra brochure', sent_before: true }] })
    mockSend.mockResolvedValue({ ok: true, sent: 1, failed: 0 })
    render(<ActNow />)
    fireEvent.click(await screen.findByRole('button', { name: 'Send price sheet' }))
    const sheet = within(await screen.findByRole('dialog', { name: /Brochure and floor plans for Ganga/ }))
    expect(await sheet.findByRole('link', { name: 'Open Brochure' })).toHaveAttribute('href', 'https://avasetu.in/uploads/b.pdf')
    expect(sheet.getByText('(sent before)')).toBeInTheDocument()
    expect(sheet.getByRole('button', { name: 'Tick what to send' })).toBeDisabled()
    fireEvent.click(sheet.getByRole('checkbox', { name: /2 BHK floor plan/ }))
    fireEvent.click(sheet.getByRole('button', { name: 'Check 1 before sending' }))
    expect(sheet.getByRole('region', { name: 'What will go' })).toHaveTextContent('Ganga Pavitra: 2 BHK floor plan')
    expect(mockSend).not.toHaveBeenCalled()
    await act(async () => { fireEvent.click(sheet.getByRole('button', { name: 'Send this to Ganga' })) })
    expect(mockSend).toHaveBeenCalledWith('L1', ['https://avasetu.in/uploads/plan.jpg'])
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('1 file sent to Ganga'))
  })

  it('the files can be looked at when WhatsApp cannot take them, with why, and nothing can be ticked', async () => {
    mockQueue.mockResolvedValue({ items: [row()], follow_ups: [], available: true, owner: false, mode: 'on', in_hours: true })
    mockMaterials.mockResolvedValue({ project: 'Ganga Pavitra', can_send: false, why_not: 'They have not written in 24 hours.', files: [
      { kind: 'brochure', label: 'Brochure', url: 'https://avasetu.in/uploads/b.pdf', caption: 'Ganga Pavitra brochure', sent_before: false }] })
    render(<ActNow />)
    fireEvent.click(await screen.findByRole('button', { name: 'Send price sheet' }))
    const sheet = within(await screen.findByRole('dialog', { name: /Brochure and floor plans for Ganga/ }))
    expect(await sheet.findByRole('note')).toHaveTextContent('They have not written in 24 hours.')
    expect(sheet.getByRole('link', { name: 'Open Brochure' })).toBeInTheDocument()
    expect(sheet.getByRole('checkbox', { name: /Brochure/ })).toBeDisabled()
    expect(sheet.queryByRole('button', { name: /before sending|Tick what to send/ })).toBeNull()
  })

  it('asks how the call went and saves a one-tap answer', async () => {
    mockQueue.mockResolvedValue({ items: [row()], follow_ups: [], available: true, owner: false, mode: 'on', in_hours: true })
    render(<ActNow />)
    await screen.findByTestId('act-card')
    fireEvent.click(screen.getByRole('button', { name: /Log a call, pass/ }))
    fireEvent.click(screen.getByRole('button', { name: 'How did the call go?' }))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'No answer' })) })
    expect(mockOutcome).toHaveBeenCalledWith('L1', 'no_answer', '', undefined)
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Next: 6 Dec, 1:00 pm'))
  })

  it('the owner sees the red overdue strip; shadow mode says nobody is alerted yet', async () => {
    mockQueue.mockResolvedValue({ items: [row({ overdue: true, minutes_left: -32 })], follow_ups: [], available: true, owner: true, mode: 'shadow', in_hours: true })
    mockOverview.mockResolvedValue({ strip: '1 lead overdue: 1 hot (32 min)', overdue: [], overdue_count: 1, untouched: 1, by_heat: {}, agents: [], days: 7, mode: 'shadow' })
    render(<ActNow />)
    expect(await screen.findByTestId('overdue-strip')).toHaveTextContent('1 lead overdue: 1 hot (32 min)')
    expect(screen.getByTestId('countdown')).toHaveTextContent('Overdue 32 min')
    expect(screen.getAllByText(/shadow mode/).length).toBeGreaterThan(0)
  })

  it('the owner ticks overdue leads to move only after Move several, not on every card', async () => {
    mockQueue.mockResolvedValue({ items: [row({ overdue: true, minutes_left: -40 }), row({ lead_id: 'L2', overdue: true, minutes_left: -90 })],
      follow_ups: [], available: true, owner: true, mode: 'on', in_hours: true })
    render(<ActNow />)
    await screen.findAllByTestId('act-card')
    expect(screen.queryByRole('checkbox', { name: 'Move this one' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Move several (2 overdue)' }))
    expect(screen.getAllByRole('checkbox', { name: 'Move this one' })).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: 'Done moving' }))
    expect(screen.queryByRole('checkbox', { name: 'Move this one' })).toBeNull()
  })

  it('a lead passed to the agent shows no number, Call or WhatsApp: they message from the lead until the team shows it', async () => {
    mockQueue.mockResolvedValue({ items: [row({ phone: null, tel: null, whatsapp_url: null, phone_locked: true })], follow_ups: [],
      available: true, owner: false, mode: 'on', in_hours: true })
    render(<ActNow />)
    expect(await screen.findByRole('button', { name: 'Claim' })).toBeInTheDocument()
    expect(screen.getByTestId('act-number-hidden')).toHaveTextContent('ask the team for the number')
    expect(screen.queryByRole('link', { name: /Call/ })).toBeNull()
    expect(screen.queryByRole('link', { name: 'WhatsApp' })).toBeNull()
  })
})
