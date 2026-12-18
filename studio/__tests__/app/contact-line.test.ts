import { contactLine, needsYou } from '@/lib/app/leads'
import type { ContactStatus } from '@/lib/app/types'

const NOW = new Date('2026-12-18T11:45:00Z')

// 18 Dec 2026: a lead whose only WhatsApp failed with 131026 read "You messaged on WhatsApp 29m ago" and "Contacted"
describe('a WhatsApp message that never reached the buyer', () => {
  const lost: ContactStatus = { state: 'not_delivered', at: '2026-12-18T11:15:56', by: 'bot', channel: 'whatsapp', error: '131026 Message undeliverable: Message Undeliverable.' }

  it('says WhatsApp did not reach them and to call, in red', () => {
    const line = contactLine(lost, NOW)
    expect(line?.tone).toBe('bad')
    expect(line?.text).toContain('WhatsApp did not reach them')
    expect(line?.text).toContain('(131026 Message undeliverable)')
    expect(line?.text).toContain('call instead')
    expect(line?.text).not.toContain('messaged')
  })

  it('puts the lead among the ones that need you', () => {
    expect(needsYou(lost)).toBe(true)
    expect(needsYou({ state: 'no_reply', at: lost.at, by: 'bot', channel: 'whatsapp' })).toBe(false)
    expect(needsYou(null)).toBe(false)
  })
})
