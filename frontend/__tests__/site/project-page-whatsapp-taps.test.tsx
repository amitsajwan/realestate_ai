import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import StickyJoinBar from '@/components/marketing/StickyJoinBar'
import type { RegisterProject } from '@/lib/site/register'

// Every WhatsApp button on a project page reports its tap with the project (backend tracking/taps.py joins that tap to the
// WhatsApp lead it starts; a button that reports nothing leaves the lead with no visit behind it). 18 Dec 2026: the bottom bar on
// a nearly sold-out page, an agent's copy of a page, the old catalog page and the similar-options ask opened WhatsApp silently.
const track = jest.fn()
jest.mock('@/lib/site/tracking', () => ({ ...jest.requireActual('@/lib/site/tracking'), trackEvent: (...a: unknown[]) => track(...a) }))
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const WA = 'https://wa.me/919834256406'
const P: RegisterProject = {
  slug: 'vj-indilife-wakad', name: 'VJ IndiLife', regno: 'P52100012345', promoter: 'VJ Group', pincode: '411057',
  area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, completion_now: '2027-06-30', completion_at_registration: '2027-06-30',
  units_total: 475, units_booked: 470, details_read_at: '2026-12-01', listed_or_updated: '2026-11-28', maharera_url: null,
  paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 8_000_000, to_inr: null, official: true, sources: [] }] },
} as unknown as RegisterProject
const ALT = { booked_pct: 99, area: 'Wakad', cards: [
  { name: 'Open One', slug: 'open-one', path: '/pune/wakad/open-one', bhk: '2 BHK', price_from: 8_500_000, price_all_in: false, completion_now: '2027-12-31', booked_pct: 20, near: false, area: 'Wakad' },
] }
const WHATSAPP_TAPS = ['whatsapp_click', 'whatsapp_price_sheet']

function tapEveryWhatsAppLink() {
  const links = screen.getAllByRole('link', { hidden: true }).filter((a) => (a.getAttribute('href') ?? '').startsWith('https://wa.me/'))
  expect(links.length).toBeGreaterThan(0)
  for (const a of links) {
    track.mockClear()
    fireEvent.click(a)
    expect(track).toHaveBeenCalledTimes(1)
    const [type, , project] = track.mock.calls[0]
    expect(WHATSAPP_TAPS).toContain(type)
    expect(project).toBe('vj-indilife-wakad')
  }
}

beforeEach(() => track.mockClear())

describe('every WhatsApp button on a project page reports its tap with the project', () => {
  it('on a nearly sold-out page (the similar-options ask and the bottom bar)', () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    tapEveryWhatsAppLink()
  })

  it('on a page with homes to sell', () => {
    render(<RegisterProjectPage p={{ ...P, units_booked: 45, alternatives: null }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    tapEveryWhatsAppLink()
  })

  it("on an agent's copy of a page", () => {
    render(<RegisterProjectPage p={{ ...P, units_booked: 45, alternatives: null }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA}
      seller={{ slug: 'agent-one', name: 'Agent One', home: '/agents/agent-one', listingId: 'l1' }} />)
    tapEveryWhatsAppLink()
  })
})

describe('the bottom bar', () => {
  it('reports a WhatsApp tap in its plain modes when it stands on a project', () => {
    render(<StickyJoinBar watchId="h" formId="f" label="Ask" whatsappUrl={WA} whatsappLabel="WhatsApp" agentSlug="avasetu" projectId="vj-indilife-wakad" />)
    fireEvent.click(screen.getByText('WhatsApp', { exact: false }))
    expect(track).toHaveBeenCalledWith('whatsapp_click', 'avasetu', 'vj-indilife-wakad')
  })

  it('reports nothing on a page with no project (the agents page)', () => {
    render(<StickyJoinBar watchId="h" formId="f" label="Join" whatsappUrl={WA} whatsappLabel="WhatsApp" />)
    fireEvent.click(screen.getByText('WhatsApp', { exact: false }))
    expect(track).not.toHaveBeenCalled()
  })
})
