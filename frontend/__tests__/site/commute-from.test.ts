// The drive times are measured from the place's centre: every Kharadi page said they were from its own pin (2026-12-22)
import { commuteFrom } from '@/lib/site/researchPages'
import type { CommuteBlock } from '@/lib/site/research'

const b = (x: Partial<CommuteBlock>) => ({ rows: [], ...x }) as unknown as CommuteBlock

test('the table says where it was measured from', () => {
  expect(commuteFrom(b({ measured_from: 'place', from: 'the Kharadi centre' }), 'Kharadi')).toBe('from the Kharadi centre')
  expect(commuteFrom(b({}), 'Kharadi')).toBe('from the Kharadi centre')
  expect(commuteFrom(b({ measured_from: 'pin' }), 'Kharadi')).toBe("from the project's pin")
})
