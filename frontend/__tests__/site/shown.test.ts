import { COMING_SOON_DOCK_SHOWN, HOT_STRIP_SHOWN } from '@/lib/site/shown'

// owner 2026-12-11: the "Hot in <place>" strip and the coming-soon corner card are off until they are redesigned
test('the hot strip and the coming-soon corner card are switched off', () => {
  expect(HOT_STRIP_SHOWN).toBe(false)
  expect(COMING_SOON_DOCK_SHOWN).toBe(false)
})
