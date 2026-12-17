// A project page draws whatever part of its record is missing (Nivaan Grandeur Phase II answered "Internal Server Error" twice on
// 17 Dec 2026, with a sparse record): an all-in price with no size, no homes count, an offer with no agent, no pictures.
import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const SPARSE = {
  slug: 'nivaan-grandeur-phase-ii-wagholi', name: 'NIVAAN GRANDEUR PHASE-II', regno: 'P52100099999', promoter: null, pincode: null,
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: null, completion_at_registration: null,
  units_total: null, units_booked: null, details_read_at: null, status_read_at: null, listed_or_updated: null, completion_passed: null,
  maharera_url: null, paragraph: '', indexable: false, finished: false, source: 'MahaRERA public records', same_area: [], towers: [],
  prices: { read_at: null, rows: [{ bhk: 'All homes', from_inr: 6_500_000, to_inr: null, official: false, sqft: null, all_in: true,
    sources: [{ site: 'housing.com', url: null }] }] },
  profile: { read_at: null, highlights: [], plans: [], photos: [] },
} as unknown as RegisterProject

const OFFERS = [
  { price_inr: 6_900_000, all_in: true, agent: null, photos: [{ url: '/uploads/a.webp' }], homes: [{ bhk: 2, label: '2 BHK' }] },
  { price_inr: null, all_in: true, agent: { slug: 'house-deal', name: '', listing_id: '' }, photos: null, homes: null },
  {},
]

describe('a project page with missing data', () => {
  it('draws a page, not an error, for a sparse record with no offer', () => {
    render(<RegisterProjectPage p={SPARSE} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getAllByText(/NIVAAN|Nivaan/).length).toBeGreaterThan(0)
  })

  it.each(OFFERS.map((o, i) => [i, o]))('draws a page for offer shape %i', (_i, offer) => {
    render(<RegisterProjectPage p={SPARSE} siteUrl="https://avasetu.in" facts={{ offer } as never} />)
    expect(screen.getByTestId('regno')).toBeInTheDocument()
  })

  it('draws a page for an agent copy with no photos', () => {
    render(<RegisterProjectPage p={SPARSE} siteUrl="https://avasetu.in" facts={{ offer: OFFERS[0] } as never}
      seller={{ slug: 'agent-one', name: 'Agent One', home: '/agents/agent-one', listingId: 'l1' }} />)
    expect(screen.getByTestId('regno')).toBeInTheDocument()
  })
})
