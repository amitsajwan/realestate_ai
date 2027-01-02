import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'
import { trackEvent } from '@/lib/site/tracking'

// The project page's contact area (owner approved the design brief, 2026-12-18): the buyer can ask about this project from the
// first screen, Call shows once a number is set, the bottom bar's every button reports its tap, and the form sits after the prices.
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" data-testid="form" /> }))
jest.mock('@/lib/site/tracking', () => ({ ...jest.requireActual('@/lib/site/tracking'), trackEvent: jest.fn() }))

const WA = 'https://wa.me/919834256406'
// one floor plan, so the page's asks may name plans (lib/site/strings projectAsks; without one they ask for prices)
const PLAN = { url: '/uploads/plan.webp', alt: '2 BHK floor plan', photo_kind: 'floor_plan', plan_type: 'unit', unit_type: '2 BHK', bhk: 2, source: 'manual' }
const PLANS = { read_at: null, highlights: [], photos: [], plans: [PLAN] }

const P: RegisterProject = {
  profile: PLANS,
  slug: 'vj-indilife-wakad', name: 'VJ IndiLife', regno: 'P52100012345', promoter: 'VJ Group', pincode: '411057',
  area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, completion_now: '2027-06-30', completion_at_registration: '2027-06-30',
  units_total: 475, units_booked: 200, details_read_at: '2026-12-01', listed_or_updated: '2026-11-28', maharera_url: null,
  paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 8_000_000, to_inr: null, official: true, sources: [] }] },
} as unknown as RegisterProject
const ALT = { booked_pct: 99, area: 'Wakad', cards: [
  { name: 'Open One', slug: 'open-one', path: '/pune/wakad/open-one', bhk: '2 BHK', price_from: 8_500_000, price_all_in: false, completion_now: '2027-12-31', booked_pct: 20, near: false, area: 'Wakad' },
] }
const text = (href: string | null) => decodeURIComponent((href ?? '').split('text=')[1] ?? '')
const NUMBER = 'NEXT_PUBLIC_PROJECT_CALL_NUMBER'

afterEach(() => { delete process.env[NUMBER]; (trackEvent as jest.Mock).mockClear() })

describe("the project page's first screen", () => {
  it('opens with the price sheet on WhatsApp and a site visit, each reporting its tap with the project', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const hero = document.getElementById('project-hero')!
    const wa = within(hero).getByTestId('hero-whatsapp')
    expect(text(wa.getAttribute('href'))).toContain('please send the price sheet and floor plans for VJ IndiLife')
    expect(wa).toHaveTextContent('Price sheet on WhatsApp')
    fireEvent.click(wa)
    expect(trackEvent).toHaveBeenLastCalledWith('whatsapp_price_sheet', 'avasetu', 'vj-indilife-wakad')
    const visit = within(hero).getByTestId('hero-visit')
    expect(visit).toHaveAttribute('href', '#visit')
    fireEvent.click(visit)
    expect(trackEvent).toHaveBeenLastCalledWith('site_visit', 'avasetu', 'vj-indilife-wakad')
  })

  it('shows no Call button until a number is set, and a tel link that reports call_click once one is', () => {
    const { unmount } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.queryByTestId('hero-call')).toBeNull()
    expect(screen.queryByTestId('sticky-call')).toBeNull()
    unmount()
    process.env[NUMBER] = '98765 43210'
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const call = screen.getByTestId('hero-call')
    expect(call).toHaveAttribute('href', 'tel:+919876543210')
    fireEvent.click(call)
    expect(trackEvent).toHaveBeenLastCalledWith('call_click', 'avasetu', 'vj-indilife-wakad')
    expect(screen.getByTestId('sticky-call')).toHaveAttribute('href', 'tel:+919876543210')
  })
})

describe('Call as a call back (owner 2026-12-18: "its call back")', () => {
  it('offers Call me back at the top and Call back in the phone bar, each reporting a call_click with the project', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const hero = document.getElementById('project-hero')!
    const top = within(hero).getByTestId('callback-open')
    expect(top).toHaveTextContent('Call me back')
    // it sits between WhatsApp and Visit
    expect(within(hero).getByTestId('hero-whatsapp').compareDocumentPosition(top) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(top.compareDocumentPosition(within(hero).getByTestId('hero-visit')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    fireEvent.click(top)
    expect(trackEvent).toHaveBeenLastCalledWith('call_click', 'avasetu', 'vj-indilife-wakad')
    expect(within(hero).getByTestId('callback-form')).toBeInTheDocument()

    const bar = screen.getByTestId('sticky-join')
    const back = within(bar).getByTestId('sticky-callback')
    expect(back).toHaveTextContent('Call back')
    expect(within(bar).queryByTestId('sticky-callback-panel')).toBeNull()
    fireEvent.click(back)
    expect(trackEvent).toHaveBeenLastCalledWith('call_click', 'avasetu', 'vj-indilife-wakad')
    // the panel opens straight on the number, with the consent box the buyer ticks themselves
    const panel = within(bar).getByTestId('sticky-callback-panel')
    expect(within(panel).getByLabelText('Your mobile number')).toBeInTheDocument()
    expect(within(panel).getByRole('checkbox')).not.toBeChecked()
  })

  it('keeps Call back on a nearly sold-out page, between the project ask and similar homes', () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const bar = screen.getByTestId('sticky-join')
    const ids = Array.from(bar.querySelectorAll('[data-testid^="sticky-"]')).map((e) => e.getAttribute('data-testid'))
    expect(ids).toEqual(['sticky-whatsapp-price-sheet', 'sticky-callback', 'sticky-similar'])
  })

  it('gives way to a real Call button once a number is set', () => {
    process.env[NUMBER] = '98765 43210'
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.queryByTestId('sticky-callback')).toBeNull()
    expect(within(document.getElementById('project-hero')!).queryByTestId('callback-open')).toBeNull()
  })
})

describe("the phone's bottom bar", () => {
  it('holds WhatsApp, Call and Visit once a number is set', () => {
    process.env[NUMBER] = '98765 43210'
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const bar = screen.getByTestId('sticky-join')
    expect(within(bar).getAllByRole('link', { hidden: true }).map((a) => a.textContent)).toEqual(['Price sheet on WhatsApp', 'Call', 'Visit'])
    fireEvent.click(within(bar).getByTestId('sticky-call'))
    expect(trackEvent).toHaveBeenLastCalledWith('call_click', 'avasetu', 'vj-indilife-wakad')
  })

  it('on a nearly sold-out page asks about this project first, with similar homes beside it', () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const bar = screen.getByTestId('sticky-join')
    const own = within(bar).getByTestId('sticky-whatsapp-price-sheet')
    expect(own).toHaveTextContent('Ask about this project')
    expect(text(own.getAttribute('href'))).not.toContain('alt)')
    const similar = within(bar).getByTestId('sticky-similar')
    expect(similar).toHaveTextContent('Similar homes')
    expect(text(similar.getAttribute('href'))).toMatch(/alt\)$/)
    fireEvent.click(similar)
    expect(trackEvent).toHaveBeenLastCalledWith('whatsapp_click', 'avasetu', 'vj-indilife-wakad')
    // the hero asks about this project too, and the desktop card's price-sheet button asks for this project's sheet
    expect(text(screen.getByTestId('hero-whatsapp').getAttribute('href'))).not.toContain('alt)')
    expect(text(within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Price sheet + plans on WhatsApp' })
      .getAttribute('href'))).not.toContain('alt)')
  })
})

describe('the enquiry form', () => {
  it('sits right after the prices, before the photos', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const form = screen.getByTestId('form')
    const prices = document.getElementById('project-prices')!
    const photos = document.getElementById('project-photos')!
    expect(prices.compareDocumentPosition(form) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(form.compareDocumentPosition(photos) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
