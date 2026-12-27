import { render, screen } from '@testing-library/react'
import React from 'react'
import { LeadCard } from '@/components/app/LeadCard'
import { buyerText, cardText } from '@/lib/app/format'
import { shortBuyer, shortContact } from '@/lib/app/leads'
import { byUrgency, cardActions, leadHref, nextStep } from '@/lib/app/leadCard'
import type { Lead } from '@/lib/app/types'

const NOW = new Date(2026, 11, 22, 12, 0)
const ago = (h: number) => new Date(NOW.getTime() - h * 3_600_000).toISOString()
const lead = (over: Partial<Lead>): Lead => ({
  id: 'x', name: 'Asha', phone: '+919800000000', stage: 'contacted', score: 10, temperature: 'warm', created_at: ago(48), last_activity_at: ago(20), ...over,
})
const wrote = { state: 'waiting_you' as const, at: ago(1), by: 'them' as const, channel: 'whatsapp' }
const fresh = { state: 'not_contacted' as const, at: ago(1), by: null, channel: null }
const quiet = { state: 'no_reply' as const, at: ago(5), by: 'you' as const, channel: 'whatsapp' }
const late = { due_at: ago(20), overdue: true }
const labels = (l: Lead, o = {}) => cardActions(l, { now: NOW, ...o }).actions.map((a) => a.label)

it('says the one thing that matters now, and the other fact under it', () => {
  expect(nextStep(lead({ contact: wrote, follow_up: late }), NOW)).toMatchObject({ kind: 'wrote', also: expect.stringMatching(/^Overdue: yesterday/), alsoLate: true })
  expect(nextStep(lead({ contact: quiet, follow_up: late }), NOW)).toMatchObject({ kind: 'overdue', tone: 'bad', also: expect.stringMatching(/no reply/) })
  expect(nextStep(lead({ contact: quiet, follow_up: { due_at: ago(-3), overdue: false } }), NOW)!.kind).toBe('today')
  expect(nextStep(lead({ contact: quiet, follow_up: { due_at: ago(-50), overdue: false } }), NOW)!.kind).toBe('waiting')
  expect(nextStep(lead({ stage: 'won', contact: wrote, follow_up: late }), NOW)).toBeNull()
  expect(nextStep(lead({}), NOW)).toBeNull()
})

it('a visit that is over asks how it went, once, and price talk or two weeks answer it', () => {
  const visited = { stage: 'site_visit' as const, visit_at: ago(5), contact: quiet }
  expect(nextStep(lead(visited), NOW)!.kind).toBe('visited')
  expect(labels(lead(visited))[0]).toBe('Log visit')
  expect(nextStep(lead({ ...visited, visit: { result: 'liked', stopping: null, at: ago(1) } as Lead['visit'] }), NOW)!.kind).toBe('waiting')
  expect(nextStep(lead({ ...visited, stage: 'negotiating' }), NOW)!.kind).toBe('waiting')
  expect(nextStep(lead({ ...visited, visit_at: ago(24 * 15) }), NOW)!.kind).toBe('waiting')
  expect(nextStep(lead({ ...visited, visit_at: ago(-2) }), NOW)).toMatchObject({ kind: 'today', text: expect.stringMatching(/^Visit today/) })
})

it('a lead with nothing planned and nothing happening for three days says so, and offers the next step', () => {
  const forgotten = lead({ last_activity_at: ago(24 * 4) })
  expect(nextStep(forgotten, NOW)).toMatchObject({ kind: 'idle', text: 'No next step, quiet 4 days' })
  expect(labels(forgotten)[0]).toBe('Next step')
  expect(nextStep(lead({ last_activity_at: ago(24 * 4), follow_up: { due_at: ago(-50), overdue: false } }), NOW)!.kind).toBe('later')
})

it('puts the most useful button first', () => {
  expect(labels(lead({ contact: wrote }))).toEqual(['Reply', 'Call'])
  expect(labels(lead({ contact: fresh }))).toEqual(['Call', 'WhatsApp'])
  expect(cardActions(lead({ contact: quiet }), { now: NOW }).filled).toBe(false)   // their move: nothing is pressed for
  // a hidden number: write from Studio, or ask for it; never Call
  expect(labels(lead({ phone: '', phone_locked: true, can_whatsapp: true, contact: fresh }))).toEqual(['Message', 'Ask number'])
  expect(labels(lead({ phone: '', phone_locked: true }))).toEqual(['Ask number'])
  expect(labels(lead({ stage: 'lost' }))).toEqual([])
})

it('Assign comes first unless the buyer is waiting, and the desk calls a new buyer before giving them out', () => {
  const o = { canAssign: true }
  expect(labels(lead({ contact: fresh }), o)).toEqual(['Assign', 'Call', 'WhatsApp'])
  expect(labels(lead({ contact: fresh }), { ...o, desk: true })).toEqual(['Call', 'Assign', 'WhatsApp'])
  expect(labels(lead({ contact: wrote }), o)).toEqual(['Reply', 'Assign', 'Call'])
})

it('orders a column by who waits longest, then late and today’s follow-ups, then the latest activity', () => {
  const all = [lead({ id: 'old', last_activity_at: ago(40) }), lead({ id: 'recent', last_activity_at: ago(2) }), lead({ id: 'today', follow_up: { due_at: ago(-3), overdue: false } }),
    lead({ id: 'late', follow_up: late }), lead({ id: 'wrote', contact: wrote }), lead({ id: 'waitsLonger', contact: { ...wrote, at: ago(9) } })]
  expect(all.sort(byUrgency(NOW)).map((l) => l.id)).toEqual(['waitsLonger', 'wrote', 'late', 'today', 'recent', 'old'])
})

it('shows a waiting buyer’s words over our note, and the note otherwise', () => {
  const both = { message: 'Is parking included?', last_note: { text: 'Wants a high floor', ts: ago(30) } }
  const { rerender } = render(<LeadCard now={NOW} lead={lead({ ...both, contact: wrote })} />)
  expect(screen.getByTestId('buyer-words')).toHaveTextContent('Is parking included?')
  expect(screen.queryByTestId('last-note')).toBeNull()
  expect(screen.getByRole('link', { name: 'Reply Asha' })).toHaveAttribute('href', leadHref('x', 'reply'))
  rerender(<LeadCard now={NOW} lead={lead({ ...both, contact: quiet })} />)
  expect(screen.getByTestId('last-note')).toHaveTextContent('Note: Wants a high floor')
  expect(screen.getByRole('link', { name: 'Asha' })).toHaveAttribute('href', '/studio/leads/x')
  expect(screen.getByRole('link', { name: 'Call Asha' })).toHaveAttribute('href', 'tel:+919800000000')
})

it('names the agent and their sales person, and a hidden number gives nothing away', () => {
  const { container } = render(<LeadCard desk now={NOW} lead={lead({ phone: '', phone_locked: true, holder: { id: 'A', name: 'House Deal' }, assigned: { id: 'S', name: 'Rahul', at: ago(3) } })} />)
  expect(screen.getByTestId('row-facts')).toHaveTextContent('House Deal · Rahul')
  expect(screen.queryByRole('group')).toBeNull()   // theirs to work: tap to see it
  expect(container.innerHTML).not.toMatch(/tel:|wa\.me/)
})

// 22 Dec 2026, the first real cards: "last word from the bot …", "wrote on Wh…" and half of our own ready-made message
it('says it in words that fit a card', () => {
  const at = '2026-12-02T10:52:00Z'
  expect(shortContact({ state: 'in_touch', at, by: 'bot', channel: 'whatsapp' }, NOW)).toBe('Bot wrote 2 Dec, 4:22 PM')
  expect(shortContact({ state: 'in_touch', at, by: 'you', channel: 'call' }, NOW)).toBe('Spoke 2 Dec, 4:22 PM')
  expect(shortContact({ state: 'not_delivered', at, by: 'bot', channel: 'whatsapp', error: '131026 Message undeliverable' }, NOW)).toBe('WhatsApp did not reach them')
  expect(shortBuyer({ wrote_at: at, wrote_on: 'whatsapp', viewed_at: null, page: null, active_now: false }, NOW)!.text).toBe('Buyer wrote 2 Dec, 4:22 PM')
})

it('says what our own button asked for in a few words, and keeps anything the buyer typed', () => {
  const ours = "WhatsApp: Hi, please send today's price sheet and floor plans for VJ IndiLife Kharadi (page vilas-javdekar-indilife-kharadi)"
  expect(cardText(ours)).toEqual({ text: 'Asked for the price sheet and floor plans', note: true })
  expect(cardText(`${ours} Is a 2 BHK left?`).text).toMatch(/Is a 2 BHK left\?$/)
  expect(cardText('Is parking included?')).toEqual({ text: 'Is parking included?', note: false })
  expect(buyerText(ours).text).toBe("Hi, please send today's price sheet and floor plans for VJ IndiLife Kharadi")
  expect(buyerText('see the brochure (page 3)').text).toBe('see the brochure (page 3)')
})

// 27 Dec 2026: 34 of 38 New leads had only automatic messages, and 26 of the 38 cards said "We wrote" in quiet blue or green
describe('a buyer only the bot has answered', () => {
  const at = '2026-12-02T10:52:00Z'
  const bot = { state: 'in_touch' as const, at, by: 'bot' as const, channel: 'whatsapp', person: false }

  it('says nobody has called, and calling is the thing to do', () => {
    expect(shortContact(bot, NOW)).toBe('Bot replied 2 Dec, 4:22 PM · nobody has called')
    expect(shortContact({ ...bot, state: 'no_reply' }, NOW)).toBe('Automatic message 2 Dec, 4:22 PM · nobody has called')
    expect(nextStep(lead({ stage: 'new', contact: bot }), NOW)).toMatchObject({ kind: 'new', tone: 'bad' })
    expect(cardActions(lead({ stage: 'new', contact: bot }), { now: NOW })).toMatchObject({ filled: true, actions: [{ do: 'call' }, { do: 'whatsapp' }] })
  })

  it('says the last word was the bot’s once a person has spoken to them', () => {
    expect(shortContact({ ...bot, person: true }, NOW)).toBe('Bot wrote 2 Dec, 4:22 PM')
    // somebody spoke to them after the bot did, and said so in a note
    expect(shortContact({ ...bot, person: true, noted_at: at }, NOW)).toBe('Contacted 2 Dec, 4:22 PM · see the note')
    expect(shortContact({ ...bot, state: 'waiting_you', by: 'them', person: true, noted_at: at }, NOW)).toContain('They wrote')
  })

  it('every open card says its state in words', () => {
    const { rerender } = render(<LeadCard now={NOW} lead={lead({ stage: 'new', contact: bot })} />)
    expect(screen.getByTestId('lead-state')).toHaveTextContent('New')
    expect(screen.getByTestId('lead-state')).toHaveAttribute('title', 'nobody has called or written yet')
    rerender(<LeadCard now={NOW} lead={lead({ contact: { ...bot, state: 'no_answer', by: 'you', channel: 'call', person: true } })} />)
    expect(screen.getByTestId('lead-state')).toHaveTextContent('Contacted')
    expect(screen.getByTestId('lead-step')).toHaveTextContent('Called 2 Dec, 4:22 PM · no answer')
  })
})
