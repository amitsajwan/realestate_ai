// The page said 214 homes per acre in "In short" (a point written when the land was 0.99 acres) and 216 in "Check before you book"
// (worked out from today's 0.98), 2026-12-27: the caution alone says it when the page shows one.
import { pointsOf } from '@/lib/site/register'
import type { RegisterProject } from '@/lib/site/register'

const POINT = { label: '214 homes per acre', text: 'The project packs about 214 homes per acre on its 0.99-acre site.', facts: ['homes_per_acre'] }
const OTHER = { label: 'Date kept', text: 'The builder has not moved the date.', facts: ['date'] }
const p = (cautions: unknown[]) => ({ points: [POINT, OTHER], maharera_land: null, cautions } as unknown as RegisterProject)

test('a stored homes-per-acre point is left out when the density caution says today\'s figure', () => {
  expect(pointsOf(p([{ key: 'dense', text: 'About 216 homes per acre.', source: 'web' }])).map((x) => x.label)).toEqual(['Date kept'])
})

test('without that caution the point stays', () => {
  expect(pointsOf(p([])).map((x) => x.label)).toEqual(['214 homes per acre', 'Date kept'])
})
