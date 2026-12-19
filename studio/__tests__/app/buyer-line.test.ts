import { clockTime } from '@/lib/app/format'
import { buyerLine, contactLine } from '@/lib/app/leads'
import type { BuyerSeen } from '@/lib/app/types'

// 19 Dec 2026, 11:56 AM in India: when the owner saw "In touch on WhatsApp · last word from you 1h ago" for a message sent at 10:02 AM
const NOW = new Date('2026-12-19T06:26:00Z')

describe('clock times are India times', () => {
  it('says the time today, yesterday, this week and earlier', () => {
    expect(clockTime('2026-12-19T04:32:43.897000', NOW)).toBe('10:02 AM')          // naive server time is UTC
    expect(clockTime('2026-12-18T14:12:03Z', NOW)).toBe('7:42 PM yesterday')
    expect(clockTime('2026-12-18T19:00:00Z', NOW)).toBe('12:30 AM')                // after midnight in India is today
    expect(clockTime('2026-12-15T10:00:00Z', NOW)).toBe('Tue 3:30 PM')
    expect(clockTime('2026-12-01T10:00:00Z', NOW)).toBe('1 Dec, 3:30 PM')
    expect(clockTime('nonsense', NOW)).toBe('')
  })
})

describe('the contact line', () => {
  it('gives the exact time of our last word and says the move is the buyer\'s', () => {
    const line = contactLine({ state: 'in_touch', at: '2026-12-19T04:32:43.897000', by: 'you', channel: 'whatsapp' }, NOW)
    expect(line?.text).toBe('In touch on WhatsApp · last word from you 10:02 AM · their move')
    expect(line?.text).not.toContain('1h ago')
  })

  it('says the move is ours when their message waits', () => {
    expect(contactLine({ state: 'waiting_you', at: '2026-12-19T05:50:00Z', by: 'them', channel: 'whatsapp' }, NOW)?.text)
      .toBe('They wrote on WhatsApp 11:20 AM · your move')
  })
})

describe('the buyer line', () => {
  const seen = (b: Partial<BuyerSeen>): BuyerSeen => ({ wrote_at: null, wrote_on: null, viewed_at: null, page: null, active_now: false, ...b })

  it('marks a buyer on the site now', () => {
    expect(buyerLine(seen({ viewed_at: '2026-12-19T06:25:00Z', page: 'Alapshree Kothrud', active_now: true }), NOW))
      .toEqual({ text: 'Active now · on Alapshree Kothrud', live: true })
  })

  it('names their latest page with its time, and on the lead page their last message too', () => {
    const b = seen({ wrote_at: '2026-12-18T13:58:24', wrote_on: 'whatsapp', viewed_at: '2026-12-18T14:12:03', page: 'Elitas Kothrud' })
    expect(buyerLine(b, NOW)).toEqual({ text: 'Buyer last active 7:42 PM yesterday · on Elitas Kothrud', live: false })
    expect(buyerLine(b, NOW, true)?.text).toBe('Buyer last active 7:42 PM yesterday · on Elitas Kothrud · wrote on WhatsApp 7:28 PM yesterday')
  })

  it('leads with their message when that came last', () => {
    const b = seen({ wrote_at: '2026-12-19T05:00:00Z', wrote_on: 'whatsapp', viewed_at: '2026-12-18T14:12:03', page: 'Elitas Kothrud' })
    expect(buyerLine(b, NOW)?.text).toBe('Buyer last active 10:30 AM · wrote on WhatsApp')
    expect(buyerLine(b, NOW, true)?.text).toBe('Buyer last active 10:30 AM · wrote on WhatsApp · visited the site 7:42 PM yesterday')
  })

  it('says nothing when we never saw them', () => {
    expect(buyerLine(null, NOW)).toBeNull()
    expect(buyerLine(seen({}), NOW)).toBeNull()
  })
})
