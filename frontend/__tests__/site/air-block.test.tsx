import { render, screen } from '@testing-library/react'
import React from 'react'
import LivingHere from '@/components/site/research/LivingHere'
import { AirNearby } from '@/components/site/research/ResearchBlocks'

const AIR = { station: 'Mhada Colony, Pune - IITM', provider: 'CPCB', km: 3.3, month: '2026-11', url: 'https://explore.openaq.org/locations/11609',
  pm25: { mean: 84, days: 30, standard_24h: 60 }, pm10: { mean: 193, days: 30, standard_24h: 100 },
  sources: [{ name: 'CPCB, MPCB and IITM monitoring stations, via OpenAQ', url: 'https://explore.openaq.org', read_on: '2026-12-04' }], updated: '2026-12-04' }

test('the air block says the figure, the station, the distance and the standard, and no word of ours about it', () => {
  render(<AirNearby b={AIR as any} />)
  const text = screen.getByTestId('research-air').textContent ?? ''
  expect(text).toContain('Air in November 2026')
  expect(text).toContain('84 µg/m³')
  expect(text).toContain("India's 24-hour standard: 60 µg/m³")
  expect(text).toMatch(/3\.3 km/)
  expect(text).not.toMatch(/clean|polluted|good|bad|unhealthy/i)
})

test('no station near, no air block', () => {
  const { container } = render(<AirNearby b={undefined} />)
  expect(container.textContent).toBe('')
})

test('an area page names its month of air in "Living in"', () => {
  render(<LivingHere research={{ place: 'kharadi', blocks: { air: AIR as any }, changes: [], pages: { schools: false, commute: false, rent: false } } as any} placeName="Kharadi" />)
  expect(screen.getByTestId('living-air').textContent).toContain('averaged 84 µg/m³ at the Mhada Colony, Pune - IITM station')
})
