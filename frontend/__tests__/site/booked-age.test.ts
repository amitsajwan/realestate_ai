// A booked count is the builder's own, filed with MahaRERA each quarter: the page dates it by when it was last new in our reads,
// not by the day we read MahaRERA (owner 2026-12-11: "maharera records are mostly month old")
import { bookedAge, homesOf, projectFaq } from '@/lib/site/register'
import type { RegisterProject } from '@/lib/site/register'

const P = {
  slug: 'pavilion-2-kharadi', name: 'PAVILION 2', regno: 'P52100003546', units_total: 173, units_booked: 28, details_read_at: '2026-12-11',
  completion_now: '2028-07-31', booked_dated: { on: '2026-11-03', changed: true },
} as unknown as RegisterProject

describe('the age of a booked count', () => {
  it('says when the count last changed, not when we read it', () => {
    expect(homesOf(P).dated).toEqual({ on: '2026-11-03', changed: true })
    expect(bookedAge(homesOf(P).dated)).toBe('The builder\'s own count, filed with MahaRERA each quarter; it last changed on 3 Nov 2026.')
    expect(bookedAge(homesOf(P).dated, true)).toBe('builder\'s count, changed 3 Nov 2026')
  })

  it('says a count that never moved is unchanged since our first read', () => {
    expect(bookedAge({ on: '2026-10-04', changed: false })).toContain('unchanged since we first read it on 4 Oct 2026')
  })

  it('goes into the FAQ answer beside the read date', () => {
    const a = projectFaq(P).find((f) => f.q.includes('booked'))?.a ?? ''
    expect(a).toContain('28 of 173')
    expect(a).toContain('it last changed on 3 Nov 2026')
  })

  it('says nothing without a reading', () => {
    expect(bookedAge(null)).toBeNull()
  })
})
