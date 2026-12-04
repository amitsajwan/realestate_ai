import { ownFirst } from '@/lib/news/data'
import { newsDates } from '@/lib/news/seo'

test('/news puts stories from our own records and the roundup before retold reports, keeping each order', () => {
  const items = [
    { id: 'a', kind: 'story', story_kind: 'report' },
    { id: 'b', kind: 'story', story_kind: 'data' },
    { id: 'c', kind: 'digest' },
    { id: 'd', kind: 'story', story_kind: 'analysis' },
    { id: 'e', kind: 'story', story_kind: 'data' },
  ] as any[]
  const { ours, reports } = ownFirst(items)
  expect(ours.map((i) => i.id)).toEqual(['b', 'c', 'e'])
  expect(reports.map((i) => i.id)).toEqual(['a', 'd'])
})

test('a correction moves dateModified; without one it is the published time', () => {
  const base = { published_at: '2026-12-01T12:06:17Z', as_of: '2026-11-30' } as any
  expect(newsDates(base).modified).toBe(newsDates(base).published)
  const fixed = newsDates({ ...base, corrections: [{ date: '2026-12-03', text: 'The date is 30 October 2028.' }] })
  expect(Date.parse(fixed.modified!)).toBeGreaterThan(Date.parse(fixed.published!))
})
