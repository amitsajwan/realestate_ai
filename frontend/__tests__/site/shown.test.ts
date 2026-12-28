import { HOT_STRIP_SHOWN } from '@/lib/site/shown'

// owner 2026-12-11: the "Hot in <place>" strip is off until it is redesigned
test('the hot strip is switched off', () => {
  expect(HOT_STRIP_SHOWN).toBe(false)
})
