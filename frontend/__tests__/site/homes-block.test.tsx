// The Homes block (owner 2026-12-25, "you decide"): the agent's price sheet as a card a home type, each with its floor plan, one
// ask a card, plans and prices open in the HTML; a home type with no plan has no empty picture and asks for the plan.
import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { homeTypes, oddRates } from '@/lib/site/homeCards'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const P = {
  slug: 'springshire-wagholi', name: 'SPRINGSHIRE', marketed_name: 'Kolte Patil Springshire', regno: 'P52100076743', promoter: 'Kolte Patil', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2028-07-31', completion_at_registration: '2028-03-31',
  units_total: 632, units_booked: 445, details_read_at: '2026-12-18', listed_or_updated: '2026-12-18',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/46974', indexable: true, source: 'MahaRERA public records', same_area: [],
} as unknown as RegisterProject
const HOMES = [{ bhk: 2, label: '2 BHK', carpet_sqft: 827, price_inr: 8_400_000 }, { bhk: 2, label: '2 BHK', carpet_sqft: 870, price_inr: 8_878_000 },
  { bhk: 3, label: '3 BHK', carpet_sqft: 1028, price_inr: 10_200_000 }]
const FACTS = { offer: { property_type: 'apartment', price_inr: 8_400_000, all_in: true, source: 'House Deal', read_at: '2026-12-11', homes: HOMES } } as never
const plan = (alt: string, extra: Record<string, unknown> = {}) => ({ url: `/uploads/${alt.replace(/\W+/g, '-')}.webp`, small_url: null, alt, width: 1600, height: 1200,
  site: 'koltepatil.com', page_url: null, source: 'manual', photo_kind: 'floor_plan', credit: 'Kolte Patil', ...extra })
const photo = (i: number) => ({ url: `/uploads/p${i}.webp`, small_url: null, alt: `photo ${i}`, width: 1600, height: 1000, site: null, page_url: null, source: 'builder' })
const profile = (plans: unknown[], photos = [photo(1), photo(2), photo(3)]) => ({ read_at: null, highlights: [], photos, plans })
const WA = 'https://wa.me/919800000000'
const page = (plans: unknown[], extra: Partial<RegisterProject> = {}) =>
  render(<RegisterProjectPage p={{ ...P, profile: profile(plans), ...extra } as never} siteUrl="https://avasetu.in" facts={FACTS} whatsappUrl={WA} />)
const text = (href: string | null) => decodeURIComponent((href ?? '').split('text=')[1] ?? '')

test('each home type is one card holding its own floor plan, with every size and price in the HTML', () => {
  const { container } = page([plan('2 BHK floor plan', { bhk: 2, size_sqft: 827 }), plan('2 BHK large floor plan', { bhk: 2, size_sqft: 870 }), plan('3 BHK floor plan', { bhk: 3 })])
  const cards = within(screen.getByTestId('home-cards')).getAllByTestId('home-card')
  expect(cards.map((c) => within(c).getByRole('heading').textContent)).toEqual(['2 BHK', '3 BHK'])
  expect(within(cards[0]).getByTestId('home-plan').querySelector('img')).toHaveAttribute('alt', 'Kolte Patil Springshire 2 BHK floor plan')
  expect(cards[0]).toHaveTextContent('827 sq ft carpet')
  expect(cards[0]).toHaveTextContent('870 sq ft carpet')
  expect(cards[0]).toHaveTextContent('₹88.78 L')
  // with every unit plan on a card there is no separate Floor plans section, and FAQ keeps its place in the bar
  expect(container.querySelector('#project-floor-plans')).toBeNull()
  const labels = within(screen.getByRole('navigation', { name: 'Project sections' })).getAllByRole('link').map((a) => a.textContent)
  expect(labels).not.toContain('Floor plans')
  expect(labels[0]).toBe('Homes')
})

test('a size button shows the plan that draws that size', () => {
  page([plan('2 BHK floor plan', { bhk: 2, size_sqft: 827 }), plan('2 BHK large floor plan', { bhk: 2, size_sqft: 868 })])
  const card = within(screen.getByTestId('home-cards')).getAllByTestId('home-card')[0]
  const img = () => within(card).getByTestId('home-plan').querySelector('img')!.getAttribute('src')
  expect(img()).toBe('/uploads/2-BHK-floor-plan.webp')
  fireEvent.click(within(card).getByRole('button', { name: /870 sq ft carpet/ }))
  expect(img()).toBe('/uploads/2-BHK-large-floor-plan.webp')
})

test('a home type with no plan has no empty picture, and its one ask is for the plan and the price', () => {
  page([plan('2 BHK floor plan', { bhk: 2 })])
  const [two, three] = within(screen.getByTestId('home-cards')).getAllByTestId('home-card')
  expect(within(three).queryByTestId('home-plan')).toBeNull()
  expect(three.querySelector('img')).toBeNull()
  const ask = within(three).getByTestId('home-ask')
  expect(ask).toHaveTextContent('Get the 3 BHK plan and price')
  expect(text(ask.getAttribute('href'))).toContain('the floor plan and today\'s price for the 3 BHK, 1,028 sq ft carpet at Kolte Patil Springshire')
  expect(text(ask.getAttribute('href'))).toContain('(page springshire-wagholi)')
  const askTwo = within(two).getByTestId('home-ask')
  expect(askTwo).toHaveTextContent("Get today's 2 BHK price")
  expect(text(askTwo.getAttribute('href'))).toContain("today's price and cost sheet for the 2 BHK, 827 sq ft carpet")
})

test('a page with no plans at all still shows every home, with no plan pictures and no Floor plans section', () => {
  const { container } = page([])
  const cards = within(screen.getByTestId('home-cards')).getAllByTestId('home-card')
  expect(cards).toHaveLength(2)
  expect(screen.queryAllByTestId('home-plan')).toHaveLength(0)
  expect(within(cards[0]).getByTestId('home-ask')).toHaveTextContent('Get the 2 BHK plan and price')
  expect(within(cards[1]).getByTestId('home-ask')).toHaveTextContent('Get the 3 BHK plan and price')
  expect(container.querySelector('#project-floor-plans')).toBeNull()
})

test('the sizes are said once: the hero keeps the range, the Homes block drops the range line and the offer banner', () => {
  page([])
  expect(screen.getByTestId('hero-sizes')).toHaveTextContent('827 to 1,028 sq ft carpet')
  expect(screen.getByTestId('offer')).not.toHaveTextContent('827 to 1,028 sq ft carpet')
  expect(screen.queryByTestId('price-help')).toBeNull()
  // the loan and own-cash lines fold away under the cards
  expect(screen.getByTestId('offer-money')).toContainElement(screen.getByTestId('own-cash'))
})

test('the master plan sits in Pictures, and a plan no card shows stays in Floor plans', () => {
  const { container } = page([plan('2 BHK floor plan', { bhk: 2 }), plan('Typical floor plan', { plan_type: 'typical_floor' }),
    plan('Master plan', { photo_kind: 'master_plan' })])
  expect(within(screen.getByTestId('photos')).getByTestId('site-plans')).toHaveTextContent('Master plan')
  const rest = container.querySelector('#project-floor-plans')!
  expect(rest).toHaveTextContent('Typical floor plan')
  expect(rest).not.toHaveTextContent('Master plan')
  expect(within(screen.getByRole('navigation', { name: 'Project sections' })).getByRole('link', { name: 'Floor plans' })).toBeInTheDocument()
})

test("an agent's copy of the page asks through the enquiry form, with the home filled in", () => {
  render(<RegisterProjectPage p={{ ...P, profile: profile([]) } as never} siteUrl="https://avasetu.in" facts={FACTS}
    seller={{ slug: 'house-deal', name: 'House Deal', listingId: 'L1', home: '/agent/house-deal', photos: [] } as never} />)
  const ask = within(screen.getByTestId('home-cards')).getAllByTestId('home-ask')[1]
  expect(ask).toHaveAttribute('href', '#enquire')
  expect(ask).toHaveAttribute('data-enquiry-note', 'Please send the floor plan and price for the 3 BHK, 1,028 sq ft.')
})

test('the chips show one home type at a time, and All brings every card back', () => {
  page([])
  const block = screen.getByTestId('home-cards')
  fireEvent.click(within(within(block).getByTestId('home-chips')).getByRole('button', { name: '3 BHK' }))
  expect(within(block).getAllByTestId('home-card')).toHaveLength(1)
  fireEvent.click(within(within(block).getByTestId('home-chips')).getByRole('button', { name: 'All' }))
  expect(within(block).getAllByTestId('home-card')).toHaveLength(2)
})

test('plans are matched by printed size within 3%, else one to a size in order, and never moved to another home type', () => {
  const a = plan('2 BHK A', { bhk: 2, size_sqft: 870 }), b = plan('2 BHK B', { bhk: 2, size_sqft: 828 }), c = plan('4 BHK', { bhk: 4 })
  const { types, rest, site } = homeTypes(HOMES, [a, b, c, plan('Site plan', { photo_kind: 'site_plan' })] as never)
  expect(types[0].homes.map((h) => h.plan?.alt)).toEqual(['2 BHK B', '2 BHK A'])
  expect(types[1].homes[0].plan).toBeNull()
  expect(rest.map((x) => x.alt)).toEqual(['4 BHK'])
  expect(site.map((x) => x.alt)).toEqual(['Site plan'])
  expect(oddRates([{ bhk: 2, label: '2 BHK', carpet_sqft: 800, price_inr: 8e6 }, { bhk: 3, label: '3 BHK', carpet_sqft: 1000, price_inr: 1e7 },
    { bhk: 4, label: '4 BHK', carpet_sqft: 1000, price_inr: 2e7 }])).toEqual([false, false, true])
})
