import { fromLocalInput, nextFollowUp, quickTimes, shortWhen, toLocalInput, whenText } from '@/lib/app/followUp'
import { distanceText, shareText, sizesText } from '@/lib/app/nearby'
import { outcomePatchError, reasonsFor } from '@/lib/app/outcomes'
import { setLang, t } from '@shared/strings'

const at = (h: number, m = 0) => new Date(2026, 11, 22, h, m)   // a Tuesday, on this machine's clock

it('Today 6 pm is offered only while it is still ahead', () => {
  expect(quickTimes(at(15)).map((q) => q.label)).toEqual(['Today 6 pm', 'Tomorrow 10 am', 'In 3 days', 'Next week'])
  expect(quickTimes(at(15))[0].iso).toBe(at(18).toISOString())
  expect(quickTimes(at(18)).map((q) => q.key)).toEqual(['tomorrow', 'days3', 'week'])
  expect(quickTimes(at(15))[1].iso).toBe(new Date(2026, 11, 23, 10).toISOString())
  expect(quickTimes(at(15))[3].iso).toBe(new Date(2026, 11, 29, 10).toISOString())
})

it('a date and time picked on the phone is that moment on the phone’s clock', () => {
  expect(fromLocalInput('2026-12-24T17:30', at(15)).iso).toBe(new Date(2026, 11, 24, 17, 30).toISOString())
  expect(fromLocalInput(toLocalInput(at(16)), at(15)).iso).toBe(at(16).toISOString())
  expect(fromLocalInput('2026-12-22T14:00', at(15)).error).toMatch(/passed/)
  expect(fromLocalInput('', at(15)).error).toMatch(/Pick a date/)
})

it('says a time in words', () => {
  expect(whenText(at(18).toISOString(), at(15))).toBe('today, 6:00 pm')
  expect(whenText(new Date(2026, 11, 23, 10).toISOString(), at(15))).toBe('tomorrow, 10:00 am')
  expect(whenText(new Date(2026, 11, 24, 17, 30).toISOString(), at(15))).toBe('Thu 24 Dec, 5:30 pm')
  expect(shortWhen(new Date(2026, 11, 24, 17, 30).toISOString(), false, at(15))).toBe('24 Dec 5:30 pm')
  expect(shortWhen(new Date(2026, 11, 20, 9).toISOString(), true, at(15))).toBe('20 Dec')
})

it('the next follow-up is the reminder while it is ahead, else the lead’s date; a closed lead has none', () => {
  const due = { due_at: at(12).toISOString(), overdue: true }
  const reminder_at = at(18).toISOString()
  expect(nextFollowUp({ stage: 'contacted', follow_up: due, reminder_at }, at(15))).toEqual({ iso: reminder_at, overdue: false, alert: true })
  expect(nextFollowUp({ stage: 'contacted', follow_up: due, reminder_at: at(12).toISOString() }, at(15))).toEqual({ iso: due.due_at, overdue: true, alert: false })
  expect(nextFollowUp({ stage: 'contacted' }, at(15))).toBeNull()   // a server from before teams sends none of it
  expect(nextFollowUp({ stage: 'lost', follow_up: due, reminder_at }, at(15))).toBeNull()
})

it('a distance, the sizes and the words sent to a buyer', () => {
  expect([0.04, 0.42, 0.97, 1.13, 5, null].map(distanceText)).toEqual(['100 m', '400 m', '1 km', '1.1 km', '5 km', ''])
  expect([sizesText('2, 3 BHK'), sizesText(['2', '3']), sizesText(null)]).toEqual(['2, 3 BHK', '2, 3 BHK', ''])
  expect(shareText({ name: 'VTP Kharadi', area: 'Kharadi', url: 'https://avasetu.in/x' })).toBe('VTP Kharadi\nhttps://avasetu.in/x')
})

it('not interested is a state, not a reason for Lost; each has its own reasons, and the old reason still reads in every language', () => {
  const keys = (s: 'lost' | 'not_interested') => reasonsFor(s).map((r) => r.key)
  expect(keys('lost')).not.toContain('not_interested')
  expect(keys('lost')).toContain('price')
  expect(keys('not_interested')).toEqual(expect.arrayContaining(['not_responding', 'bought_elsewhere', 'wrong_number']))
  expect(outcomePatchError({ stage: 'not_interested', outcome: { lost_reason: 'wrong_number' } })).toBeNull()
  expect(outcomePatchError({ stage: 'lost', outcome: { lost_reason: 'wrong_number' } })).toMatch(/reason/)
  expect(outcomePatchError({ stage: 'not_interested', outcome: { deal_price_inr: 1 } })).toMatch(/Only a won lead/)
  setLang('hi')
  expect(t('reasonNotInterested')).not.toBe('Not interested')
  setLang('mr')
  expect(t('reasonNotInterested')).not.toBe('Not interested')
  setLang('en')
})
