// One price string for every place a project page says its price: the title, the description (and so the shared link), the
// hero, and the structured data. Titles rounded ("₹1.25 Cr" read "₹1.3 Cr", higher than the page), 2026-12-17 page review.
import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { registerProjectJsonLd, searchDescription, searchTitle, TITLE_HOLD_UNTIL } from '@/lib/site/projectSeo'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const AFTER = TITLE_HOLD_UNTIL + 1
const P = (inr: number) => ({
  slug: 'park-titan-hinjawadi', name: 'Park Titan', regno: 'P52100012345', promoter: 'X', pincode: '411057',
  area: { key: 'hinjawadi', slug: 'hinjawadi', name: 'Hinjawadi' }, completion_now: '2029-06-30', completion_at_registration: '2029-06-30',
  units_total: 400, units_booked: 100, details_read_at: '2026-12-01', listed_or_updated: '2026-11-28', maharera_url: null,
  paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: inr, to_inr: null, official: true, sources: [] }] },
}) as unknown as RegisterProject

test.each([[12_500_000, '₹1.25 Cr'], [21_700_000, '₹2.17 Cr'], [7_310_000, '₹73.1 L']])('%i is %s everywhere', (inr, text) => {
  const p = P(inr)
  expect(searchTitle(p, undefined, AFTER)).toContain(`from ${text}`)
  expect(searchDescription(p, undefined, AFTER)).toContain(`from ${text}`)
  const ld = JSON.stringify(registerProjectJsonLd({ p, siteUrl: 'https://avasetu.in' }))
  expect(ld).toContain(text)
  render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} />)
  expect(screen.getByTestId('chip-price')).toHaveTextContent(`from ${text}`)
})
