import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

// project-page-leads (2026-12-05): a nearly sold-out page leads with similar projects, and a phone's first screen holds the
// name, the key facts and the WhatsApp button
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
  { name: 'Open Two', slug: 'open-two', path: '/pune/wakad/open-two', bhk: '2, 3 BHK', price_from: 7_500_000, price_all_in: false, completion_now: '2028-03-31', booked_pct: 45, near: false, area: 'Wakad' },
  { name: 'Next Door', slug: 'next-door', path: '/pune/punawale/next-door', bhk: '2 BHK', price_from: null, price_all_in: null, completion_now: null, booked_pct: null, near: true, area: 'Punawale' },
] }

const text = (href: string | null) => decodeURIComponent((href ?? '').split('text=')[1] ?? '')

describe('a nearly sold-out project page', () => {
  it('shows three similar projects under the hero and one WhatsApp ask for more, marked alt', () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const block = screen.getByTestId('similar-options')
    expect(within(block).getByRole('heading')).toHaveTextContent('99% booked. 3 similar projects in and near Wakad still have homes')
    const cards = within(block).getAllByTestId('similar-card')
    expect(cards).toHaveLength(3)
    expect(cards[0]).toHaveAttribute('href', '/pune/wakad/open-one')
    expect(cards[0]).toHaveTextContent('2 BHK · from ₹85 L · possession Dec 2027')
    expect(cards[0]).toHaveTextContent('20% booked')
    const ask = within(block).getByTestId('similar-whatsapp')
    expect(ask).toHaveTextContent('Send me similar options in Wakad')
    expect(text(ask.getAttribute('href'))).toBe('Hi, VJ IndiLife is almost sold out. Please send similar options in Wakad (page vj-indilife-wakad, alt)')
    // the block sits right under the hero
    expect(document.getElementById('project-hero')!.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("puts the similar-homes ask beside the project's own ask in the bottom bar (contact redesign, 2026-12-18)", () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const sticky = screen.getByTestId('sticky-similar')
    expect(sticky).toHaveTextContent('Similar homes')
    expect(text(sticky.getAttribute('href'))).toMatch(/\(page vj-indilife-wakad, alt\)$/)
  })

  it('keeps only the ask when no similar project was found', () => {
    render(<RegisterProjectPage p={{ ...P, alternatives: { ...ALT, cards: [] } }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.getByTestId('similar-options')).toHaveTextContent('99% booked. Ask us for similar projects in Wakad')
    expect(screen.queryByTestId('similar-card')).toBeNull()
    expect(screen.getByTestId('similar-whatsapp')).toBeInTheDocument()
  })

  it('puts the similar projects above the prices only when every home is booked (owner 2026-12-27)', () => {
    const above = (p: RegisterProject) => {
      const { container, unmount } = render(<RegisterProjectPage p={{ ...p, alternatives: ALT }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
      expect(screen.getAllByTestId('similar-options')).toHaveLength(1)
      const first = !!(screen.getByTestId('similar-options').compareDocumentPosition(container.querySelector('#project-prices')!) & Node.DOCUMENT_POSITION_FOLLOWING)
      expect(screen.getByTestId('hero-whatsapp')).toBeInTheDocument()   // its own ask stays
      unmount()
      return first
    }
    expect(above(P)).toBe(false)
    expect(above({ ...P, sold_out: true })).toBe(true)
  })

  it('shows no block on a page with homes to sell', () => {
    render(<RegisterProjectPage p={{ ...P, units_booked: 45, alternatives: null }} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.queryByTestId('similar-options')).toBeNull()
    expect(text(screen.getByTestId('sticky-whatsapp-price-sheet').getAttribute('href'))).not.toContain('alt)')
  })
})

describe("a phone's first screen", () => {
  it('orders the name, key facts and registration first, with the asks in the phone bar', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveClass('order-1')
    const facts = screen.getByTestId('hero-key-facts')
    expect(facts).toHaveTextContent('2 BHK · from ₹80 L · possession Jun 2027')
    expect(facts).toHaveClass('order-2')
    expect(facts).not.toHaveClass('md:hidden')   // the desktop hero says it too (no gap under the name)
    // the asks are back in the first screen after the facts (contact redesign, 2026-12-18), and in the phone bar
    expect(screen.getByTestId('hero-whatsapp').parentElement).toHaveClass('order-3')
    expect(screen.getByTestId('sticky-whatsapp-price-sheet')).toBeInTheDocument()
    expect(screen.getByTestId('regno').parentElement).toHaveClass('order-4')
    expect(facts.parentElement).toHaveClass('flex', 'flex-col', 'md:block')
  })

  it('puts the hot banner under the hero when the page is given it', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} afterHero={<aside data-testid="hot-strip" />} />)
    const strip = screen.getByTestId('hot-strip')
    expect(document.getElementById('project-hero')!.compareDocumentPosition(strip) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})

import { projectFaq } from '@/lib/site/register'
import { searchDescription, searchTitle, templateTitle, TITLE_HOLD_UNTIL } from '@/lib/site/projectSeo'

// the description promises floor plans only where the page shows one (owner-floor-plans.test.tsx has the pages without)
const WITH_PLAN = { photos: [], highlights: [], read_at: null, plans: [{ url: '/uploads/plan.webp', alt: '2 BHK floor plan', width: 1, height: 1, site: null, page_url: null }] }

const AFTER = TITLE_HOLD_UNTIL + 1
const NIRVANA = { ...P, slug: 'nirvana-lifecity-lohegaon', name: 'Nirvana Lifecity', area: { key: 'lohegaon', slug: 'lohegaon', name: 'Lohegaon' },
  completion_now: '2026-03-31', completion_at_registration: '2025-06-30', completion_passed: true, units_total: 120, units_booked: 60, prices: null,
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/1' } as unknown as RegisterProject

describe('a project whose possession date has passed', () => {
  it('says a status with its source, never the past date as if it were to come', () => {
    render(<RegisterProjectPage p={NIRVANA} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    const chip = screen.getByTestId('chip-possession')
    expect(chip).toHaveTextContent('Was due Mar 2026')
    expect(chip).toHaveTextContent('Check status · MahaRERA, checked 1 Dec 2026')
    expect(screen.getByTestId('hero-key-facts')).toHaveTextContent('possession was due Mar 2026')
  })

  it('answers "is it delayed?" from the record, with the dates and the link', () => {
    const q = projectFaq(NIRVANA).find((f) => f.q === 'Is Nirvana Lifecity delayed?')!
    expect(q.a).toContain('31 Mar 2026 as the completion date, and that date has passed; at registration it was 30 Jun 2025')
    expect(q.a).toContain('checked 1 Dec 2026 (https://maharerait.maharashtra.gov.in/public/project/view/1)')
  })

  it('leaves a future date as it is', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(screen.getByTestId('chip-possession')).toHaveTextContent('Jun 2027')
    expect(projectFaq(P).some((f) => /delayed/.test(f.q))).toBe(false)
  })

  it('says the date status in the cards\' words, and never calls MahaRERA\'s extension a move', () => {
    const details = { towers: null, max_floors: null, units_total: null, units_residential: null, units_other: null, booked_pct: null,
      registered_on: '2024-01-10', completion_moved_months: null }
    const { unmount } = render(<RegisterProjectPage p={{ ...P, completion_now: '2027-12-31', completion_at_registration: '2027-06-30', details }}
      siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(within(screen.getByTestId('chip-possession')).getByTestId('date-status')).toHaveTextContent('Moved from Jun 2027')
    unmount()
    render(<RegisterProjectPage p={{ ...P, completion_now: '2027-10-31', completion_at_registration: '2027-06-30', extension_only: true, details }}
      siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
    expect(within(screen.getByTestId('chip-possession')).getByText('Builder has not moved it (MahaRERA added 4 months)')).toBeInTheDocument()
  })
})

describe('search titles from the templates', () => {
  it('writes the five reference pages within 60 characters, the area once', () => {
    const maitri = { ...P, name: 'Maitri Meadows Lohgaon', area: { key: 'lohegaon', slug: 'lohegaon', name: 'Lohegaon' }, units_booked: 0, units_total: 69,
      prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 4_307_000, to_inr: null, official: true, sources: [] }] } } as unknown as RegisterProject
    const velmore = { ...P, name: 'Dream Velmore Balewadi', area: { key: 'baner', slug: 'baner', name: 'Baner' }, units_booked: 45, units_total: 327,
      prices: { read_at: '2026-12-01', rows: [{ bhk: '3 BHK', from_inr: 21_700_000, to_inr: null, official: true, sources: [] }] } } as unknown as RegisterProject
    const sanctuary = { ...P, name: 'Goyal My Home Sanctuary Mamurdi', area: { key: 'ravet', slug: 'ravet', name: 'Ravet' }, units_booked: 350, units_total: 1191,
      prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 6_700_000, to_inr: null, official: true, sources: [] }] } } as unknown as RegisterProject
    const titles = {
      vj: templateTitle({ ...P, name: 'VJ IndiLife Wakad' } as RegisterProject),
      nirvana: templateTitle(NIRVANA), maitri: templateTitle(maitri), velmore: templateTitle(velmore), sanctuary: templateTitle(sanctuary),
    }
    expect(titles.vj).toBe('VJ IndiLife, Wakad: availability, price & similar projects')
    expect(titles.nirvana).toBe('Nirvana Lifecity, Lohegaon: possession status, due Mar 2026')
    expect(titles.maitri).toBe('Maitri Meadows, Lohegaon: 2 BHK from ₹43.07 L · Price list')
    expect(titles.velmore).toBe('Dream Velmore Balewadi, Baner: 3 BHK from ₹2.17 Cr')
    expect(titles.sanctuary).toMatch(/^Goyal My Home Sanctuary Mamurdi, Ravet: 2 BHK from ₹67 L/)
    for (const t of Object.values(titles)) expect(t.length).toBeLessThanOrEqual(60)
    expect(templateTitle({ ...NIRVANA, completion_passed: false, completion_now: '2028-01-31' } as RegisterProject))
      .toBe('Nirvana Lifecity, Lohegaon: 120 homes, ready Jan 2028')
  })

  it('waits for the title hold to end', () => {
    expect(searchTitle(NIRVANA, undefined, TITLE_HOLD_UNTIL - 1)).not.toContain('possession status')
    expect(searchTitle(NIRVANA, undefined, AFTER)).toBe('Nirvana Lifecity, Lohegaon: possession status, due Mar 2026')
    const d = searchDescription({ ...P, profile: WITH_PLAN, completion_now: '2027-06-30', units_booked: 10 } as RegisterProject, undefined, AFTER)
    // the pincode is searched ("<project> pin code"): said before the MahaRERA number, "checked by" giving way to it
    expect(d).toBe('2 BHK in Wakad, Pune from ₹80 L. Possession Jun 2027. Pincode 411057. MahaRERA P52100012345. Get the price sheet and floor plans on WhatsApp.')
    expect(d.length).toBeLessThanOrEqual(155)
  })

  it('leaves the pincode out when there is none, and keeps "checked by"', () => {
    const d = searchDescription({ ...P, profile: WITH_PLAN, pincode: null, completion_now: '2027-06-30', units_booked: 10 } as unknown as RegisterProject, undefined, AFTER)
    expect(d).toBe('2 BHK in Wakad, Pune from ₹80 L. Possession Jun 2027. MahaRERA P52100012345, checked by Avasetu. Get the price sheet and floor plans on WhatsApp.')
  })
})
