import { booked, bookedPct } from '@/lib/site/booked'

it('says 100% only when every home is booked', () => {
  expect(bookedPct(545, 546)).toBe(99)   // Pristine Allure, Kharadi, 2026-12-27
  expect(bookedPct(546, 546)).toBe(100)
  expect(bookedPct(80, 212)).toBe(38)
  expect(booked({ units_total: 546, units_booked: 545 })!.short).toBe('1 of 546 open · 99% booked')
})
