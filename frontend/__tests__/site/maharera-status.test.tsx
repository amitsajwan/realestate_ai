import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const P: RegisterProject = {
  slug: 'kosmic-kourtyard-wagholi', name: 'Kosmic Kourtyard', regno: 'P52100055341', promoter: 'B', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2029-04-30', completion_at_registration: '2028-12-31',
  units_total: 261, units_booked: 106, details_read_at: '2026-11-27', status_read_at: '2026-12-01', listed_or_updated: '2026-11-13', completion_passed: false,
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/43848', paragraph: 'A project in Wagholi.',
  indexable: true, finished: false, source: 'MahaRERA public records', same_area: [],
}

describe('a project MahaRERA has flagged (deregistered or in abeyance)', () => {
  it('leads with the warning and takes no enquiry', () => {
    render(<RegisterProjectPage p={{ ...P, maharera_status: 'deregistered' }} siteUrl="https://avasetu.in" facts={null} />)
    const alert = screen.getByTestId('maharera-status')
    expect(alert).toHaveTextContent('MahaRERA has deregistered this project')
    expect(alert).toHaveTextContent('1 Dec 2026')
    expect(screen.getByTestId('status-rera')).toHaveAttribute('href', P.maharera_url!)
    expect(screen.queryByTestId('enquiry-form')).not.toBeInTheDocument()
  })

  it('also removes enquiry actions from an agent page for a flagged registration', () => {
    render(<RegisterProjectPage p={{ ...P, maharera_status: 'deregistered' }} siteUrl="https://avasetu.in" facts={null}
      seller={{ slug: 'agent-one', name: 'Agent One', home: '/agents/agent-one', listingId: 'listing-1' }} />)
    expect(screen.getByTestId('maharera-status')).toBeInTheDocument()
    expect(screen.queryByTestId('enquiry-form')).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /whatsapp/i })).not.toBeInTheDocument()
  })

  it('says "in abeyance" when that is the status', () => {
    render(<RegisterProjectPage p={{ ...P, maharera_status: 'abeyance' }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('maharera-status')).toHaveTextContent('abeyance')
  })

  it('warns when MahaRERA lists the registration as lapsed', () => {
    render(<RegisterProjectPage p={{ ...P, maharera_status: 'lapsed' }} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('maharera-status')).toHaveTextContent('lists this registration as lapsed')
    expect(screen.queryByTestId('enquiry-form')).not.toBeInTheDocument()
  })

  it('shows no warning and keeps the form for an Active project', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.queryByTestId('maharera-status')).not.toBeInTheDocument()
    expect(screen.getByTestId('enquiry-form')).toBeInTheDocument()
  })

  it('never calls a flagged registration "registered" and offers no price or size help, while its prices stay as the record', () => {
    const priced = { ...P, prices: { rows: [{ bhk: '2 BHK', from_inr: 7310000, to_inr: null, official: false, sqft: 789, all_in: false, sources: [{ site: 'housing.com', url: null }] }], read_at: '2026-12-01' } } as unknown as RegisterProject
    for (const status of ['abeyance', 'deregistered', 'lapsed'] as const) {
      const { unmount } = render(<RegisterProjectPage p={{ ...priced, maharera_status: status }} siteUrl="https://avasetu.in" facts={null} />)
      expect(document.body).not.toHaveTextContent('MahaRERA registered')
      expect(screen.getByTestId('regno')).toHaveTextContent(`MahaRERA: ${status === 'abeyance' ? 'in abeyance' : status}`)
      expect(screen.queryByTestId('ask-offer')).not.toBeInTheDocument()
      expect(screen.queryByTestId('price-help')).not.toBeInTheDocument()
      unmount()
    }
  })

  it('keeps the green badge and the enquiry form on an Active project', () => {
    const priced = { ...P, prices: { rows: [{ bhk: '2 BHK', from_inr: 7310000, to_inr: null, official: false, sqft: 789, all_in: false, sources: [{ site: 'housing.com', url: null }] }], read_at: '2026-12-01' } } as unknown as RegisterProject
    render(<RegisterProjectPage p={priced} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('regno')).toHaveTextContent('MahaRERA registered')
    expect(screen.getByTestId('prefer-a-call')).toBeInTheDocument()
  })
})
