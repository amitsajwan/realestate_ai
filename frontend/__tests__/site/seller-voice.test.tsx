import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { backing, priceHelp, sizeHelp } from '@/lib/site/sellerHelp'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

// one floor plan, so the page's asks may name the price sheet (lib/site/strings projectAsks)
const PLANS = { read_at: null, highlights: [], photos: [], plans: [{ url: '/uploads/plan.webp', alt: '2 BHK floor plan', photo_kind: 'floor_plan', source: 'manual' }] }
const P = {
  profile: PLANS,
  slug: 'rose-court-wagholi', name: 'Rose Court', regno: 'P52100011111', promoter: 'B', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2029-03-31', completion_at_registration: '2029-03-31',
  units_total: 100, units_booked: 10, details_read_at: '2026-10-03', listed_or_updated: '2026-01-02', completion_passed: false,
  maharera_url: null, paragraph: 'Rose Court is a project in Wagholi.', indexable: true, finished: false, source: 'MahaRERA', same_area: [],
  home_sizes: [{ bhk: '2 BHK', low: 800, high: 800, kind: 'carpet', one_site: false }],
  prices: { read_at: '2026-10-20', rows: [{ bhk: '2 BHK', from_inr: 6900000, to_inr: null, sources: [{ site: '99acres' }, { site: 'Housing' }] }] },
} as unknown as RegisterProject

const page = (p: RegisterProject = P, facts: unknown = null) =>
  render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={facts as never} />)

describe('what a project page may promise', () => {
  it('backs every open page anywhere in Pune, an agent\'s sheet as a sheet, and a closed page outranks everything', () => {
    expect(backing({ closed: false, offer: false })).toBe('covered')
    expect(backing({ closed: false, offer: true })).toBe('sheet')
    expect(backing({ closed: true, offer: true })).toBe('closed')
  })

  it("names the team on Avasetu's pages and the agent on theirs", () => {
    expect(priceHelp('covered', 'Avasetu')).toBeNull()   // the form under the prices asks the same (owner 2026-12-27)
    expect(priceHelp('sheet', 'House Deal')?.body).toContain('House Deal confirms')
  })

  it('offers no confirmed size or price sheet on a closed page', () => {
    expect(priceHelp('closed', 'Avasetu')).toBeNull()
    expect(sizeHelp('closed', 'Avasetu')).toBeNull()
  })
})

describe('a project page in the seller voice', () => {
  it('never sends the buyer to the builder or names a portal in the price and size blocks', () => {
    page()
    const section = screen.getByTestId('prices-section')
    const sizes = screen.getByTestId('home-sizes')
    for (const block of [section, sizes]) {
      expect(block.textContent).not.toMatch(/confirm .*with the builder|as the sites|99acres|Housing/i)
    }
    expect(within(section).getByTestId('price-checked')).toHaveTextContent('Last checked 20 Oct 2026')
  })

  it('asks once under the prices, in the form, and links the size note to it', () => {
    page()
    expect(screen.queryByTestId('price-help')).toBeNull()
    const block = screen.getByTestId('prefer-a-call')
    expect(block).toHaveTextContent('Get the price sheet or book a visit')
    expect(within(block).queryByRole('button', { name: /call me back/i })).toBeNull()
    expect(within(screen.getByTestId('sizes-note')).getByRole('link')).toHaveAttribute('href', '#enquire')
  })

  it('keeps every source in the page, under Sources', () => {
    page()
    const box = screen.getByTestId('checks')
    expect(box).toHaveTextContent("The builder's site, or two property sites that agree (20 Oct 2026)")
    const sizes = within(box).getByText('Home sizes').closest('li')!
    expect(sizes).toHaveTextContent("The builder's site, or two property sites that agree")
    expect(box).not.toHaveTextContent('not yet confirmed')
  })

  // reversed 2026-11-20 (owner, after an outside review): one site's size was shown marked "(not yet confirmed)"; rule 9 says a page
  // states only the builder's word or two sites', so it stays on the record and off the page
  it('leaves out a size only one site gives', () => {
    const { container } = page({ ...P, home_sizes: [{ bhk: '2 BHK', low: 800, high: 800, kind: 'carpet', one_site: true }] })
    expect(screen.queryByTestId('home-sizes')).toBeNull()
    expect(container).not.toHaveTextContent('not yet confirmed')
  })

  it('promises nothing on a finished project', () => {
    page({ ...P, finished: true, completion_passed: true } as RegisterProject)
    expect(screen.queryByTestId('price-help')).toBeNull()
    expect(within(screen.getByTestId('sizes-note')).queryByRole('link')).toBeNull()
  })

  it('offers the price sheet form anywhere in Pune, not only East Pune', () => {
    for (const area of [{ key: 'baner', slug: 'baner', name: 'Baner' }, null]) {
      const { unmount } = page({ ...P, area } as RegisterProject)
      expect(screen.getByTestId('prefer-a-call')).toHaveTextContent('Get the price sheet or book a visit')
      expect(document.body).not.toHaveTextContent(/outside our main|finds out what it can/i)
      unmount()
    }
  })
})
