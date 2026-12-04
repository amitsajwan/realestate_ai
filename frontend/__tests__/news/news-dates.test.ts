import { isoUtc, newsDates } from '@/lib/news/seo'

describe('news dates in the markup', () => {
  test('a UTC time without a zone gets Z (and milliseconds, not microseconds); a zoned time or a day stays as it is', () => {
    expect(isoUtc('2026-11-28T15:53:14.609000')).toBe('2026-11-28T15:53:14.609Z')
    expect(isoUtc('2026-11-28T15:53:14')).toBe('2026-11-28T15:53:14Z')
    expect(isoUtc('2026-11-28T15:53:14+05:30')).toBe('2026-11-28T15:53:14+05:30')
    expect(isoUtc('2026-11-28T15:53:14.609Z')).toBe('2026-11-28T15:53:14.609Z')
    expect(isoUtc('2026-11-28')).toBe('2026-11-28')
    expect(isoUtc(null)).toBeUndefined()
  })

  test('modified is never before published: the source report\'s older day does not count as a change', () => {
    expect(newsDates({ published_at: '2026-11-28T15:53:14.609000', as_of: '2026-11-23T17:03:44' }))
      .toEqual({ published: '2026-11-28T15:53:14.609Z', modified: '2026-11-28T15:53:14.609Z' })
    expect(newsDates({ published_at: '2026-11-20T10:00:00', as_of: '2026-11-28T09:00:00' }))
      .toEqual({ published: '2026-11-20T10:00:00Z', modified: '2026-11-28T09:00:00Z' })
  })
})
