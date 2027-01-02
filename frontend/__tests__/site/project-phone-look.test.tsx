// Step 3 of docs/plan/phone-project-page.md: the hero's price box, record table and size line, the section bar, the price rows, the photo row.
import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const P = {
  slug: 'pristine-o2-world-upper-kharadi', name: 'Pristine O2 World', regno: 'P52100054937', promoter: 'Logipark Warehousing', pincode: '411014',
  area: { key: 'upper-kharadi', slug: 'upper-kharadi', name: 'Upper Kharadi' }, completion_now: '2029-04-30', completion_at_registration: '2029-04-30',
  units_total: 2072, units_booked: 1136, details_read_at: '2026-12-11', listed_or_updated: '2026-12-11',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/54937', indexable: true, source: 'MahaRERA public records',
  area_rate: { place: 'Upper Kharadi', per_sqft: 13866, projects: 17 }, same_area: [],
} as unknown as RegisterProject
const OFFER = { property_type: 'apartment', price_inr: 11_300_000, all_in: true, source: 'House Deal', read_at: '2026-12-11',
  homes: [{ bhk: 2, label: '2 BHK', carpet_sqft: 811, price_inr: 11_300_000 }, { bhk: 3, label: '3 BHK', carpet_sqft: 1103, price_inr: 16_400_000 },
    { bhk: 4, label: '4 BHK', carpet_sqft: 1688, price_inr: 24_900_000 }] }
const SHEET = { offer: OFFER } as never
const pic = (i: number) => ({ url: `/uploads/p${i}.webp`, small_url: `/uploads/p${i}-small.webp`, alt: `photo ${i}`, width: 1600, height: 1000, source: 'builder' })

test('the hero has a price box and a record table: price, rate against the area, possession and homes booked', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  expect(screen.queryByTestId('chip-bhk')).toBeNull()
  expect(screen.getByTestId('chip-price')).toHaveTextContent('from ₹1.13 Cr')
  expect(screen.getByTestId('chip-possession')).toBeInTheDocument()
  expect(screen.getByTestId('chip-booked')).toHaveTextContent('1,136 of 2,072')
  // ₹1.13 Cr over 811 sq ft; the area's middle rate beside it
  expect(screen.getByTestId('chip-sqft')).toHaveTextContent('₹13,933')
  expect(screen.getByTestId('chip-sqft')).toHaveTextContent('Upper Kharadi: ₹13,866')
})

test('the price box says which home the price is for, off the same line as the price, and whose it is', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  const box = screen.getByTestId('price-box')
  expect(within(box).getByTestId('hero-price-home')).toHaveTextContent('2 BHK · 811 sq ft carpet')
  expect(within(box).getByTestId('hero-price-by')).toBeInTheDocument()
  const record = screen.getByTestId('record-box')
  expect(within(record).getByTestId('chip-possession')).toBeInTheDocument()
  expect(within(record).getByTestId('chip-booked')).toBeInTheDocument()
})

test('the WhatsApp button comes before the price box in the page, so a desktop screen has it high up', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} whatsappUrl="https://wa.me/910000000000" />)
  const button = screen.getByTestId('hero-whatsapp')
  expect(button.compareDocumentPosition(screen.getByTestId('hero-facts')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

test('a published saleable size is called saleable and never set against the area rate, which is on carpet', () => {
  const row = { bhk: '2 BHK', from_inr: 9_000_000, to_inr: null, official: true, all_in: true, sqft: 900, area_kind: 'saleable area', sources: [] }
  render(<RegisterProjectPage p={{ ...P, prices: { read_at: '2026-12-11', rows: [row] } } as never} siteUrl="https://avasetu.in" facts={null} />)
  expect(screen.getByTestId('hero-price-home')).toHaveTextContent('2 BHK · 900 sq ft saleable')
  expect(screen.getByTestId('chip-sqft')).toHaveTextContent('₹10,000 per sq ft · on saleable area')
  expect(screen.getByTestId('chip-sqft')).not.toHaveTextContent('13,866')
})

test('the sizes and carpet range are one line under the name', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  expect(screen.getByTestId('hero-sizes')).toHaveTextContent('2, 3 & 4 BHK · 811 to 1,688 sq ft carpet')
})

test('the section bar is five items at most, in the page order, and names only sections the page has', () => {
  const { container } = render(<RegisterProjectPage p={{ ...P, profile: { read_at: null, highlights: [], plans: [], photos: [pic(1), pic(2)] } } as never} siteUrl="https://avasetu.in" facts={SHEET} />)
  const labels = within(screen.getByRole('navigation', { name: 'Project sections' })).getAllByRole('link').map((a) => a.textContent)
  expect(labels.length).toBeLessThanOrEqual(5)
  expect(labels.slice(0, 4)).toEqual(['Homes', 'Photos', 'Location', 'MahaRERA'])
  const order = ['project-prices', 'project-photos', 'project-location', 'project-record']
  const els = order.map((id) => container.querySelector('#' + id)!)
  els.forEach((e, i) => { if (i) expect(els[i - 1].compareDocumentPosition(e) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy() })
})

test('a page with no photos has no Photos item', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  const labels = within(screen.getByRole('navigation', { name: 'Project sections' })).getAllByRole('link').map((a) => a.textContent)
  expect(labels).not.toContain('Photos')
})

test('each home type is one card, swiped on a phone and two a row from sm up, with each price once in the HTML', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  const block = screen.getByTestId('home-cards')
  const cards = within(block).getAllByTestId('home-card')
  expect(cards).toHaveLength(3)
  expect(cards[0].closest('ul')).toHaveClass('snap-x', 'snap-mandatory', 'overflow-x-auto', 'sm:grid-cols-2')
  expect(cards[0]).toHaveTextContent('2 BHK')
  expect(cards[0]).toHaveTextContent('811 sq ft carpet')
  expect(cards[0]).toHaveTextContent('₹13,933 a sq ft')
  // one ask a card, in place of "Request cost breakup" on every row
  expect(within(cards[0]).getAllByTestId('home-ask')).toHaveLength(1)
  expect(within(block).queryByRole('link', { name: /cost breakup/i })).toBeNull()
  expect(block.textContent!.match(/₹1\.13 Cr/g)).toHaveLength(1)
})

test('the photo preview is one swipe row on a phone with every photo a real image, and four across on a desktop', () => {
  const photos = [1, 2, 3, 4, 5, 6].map(pic)
  const { container } = render(<RegisterProjectPage p={{ ...P, profile: { read_at: null, highlights: [], plans: [], photos } } as never} siteUrl="https://avasetu.in" facts={SHEET} />)
  const grid = within(container.querySelector('#project-photos')!).getByTestId('photo-grid')
  expect(grid).toHaveClass('snap-x', 'snap-mandatory', 'overflow-x-auto', 'sm:grid-cols-4')
  expect(grid.querySelectorAll('img').length).toBeGreaterThanOrEqual(3)
  expect(container.querySelector('#project-photos')!.querySelectorAll('img').length).toBeGreaterThanOrEqual(5)
})

// ---- the owner's review of the live pages after the first push (2026-12-20) ----

const WHOLE = { registrations: 4, regnos: ['A', 'B', 'C', 'D'], units_total: 2072, units_counted: 4, units_booked: 1136, booked_of: 2072, booked_counted: 4,
  booked_dated: { on: '2026-12-11', changed: true }, completion_first: '2029-04-30', completion_last: '2031-04-30', completion_passed: false }

test('"In short" says the whole project\'s booked count the tile says, not a stored part\'s', () => {
  const p = { ...P, project: WHOLE, units_total: 778, units_booked: 548,
    points: [{ label: 'Bookings', text: 'MahaRERA shows 548 of 778 homes booked', facts: ['booked'] },
      { label: 'Possession', text: 'The builder has not moved the date since 2024.', facts: ['filed'] }] } as unknown as RegisterProject
  render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={SHEET} />)
  const box = screen.getByTestId('project-points')
  expect(box).toHaveTextContent('1,136 of 2,072 homes booked')
  expect(box).not.toHaveTextContent('548 of 778')
  expect(screen.getByTestId('chip-booked')).toHaveTextContent('1,136 of 2,072')
})

test('a size priced far above the others per sq ft carries a note to confirm it, and the price stays', () => {
  const homes = [{ bhk: 2, label: '2 BHK', carpet_sqft: 811, price_inr: 11_300_000 }, { bhk: 3, label: '3 BHK', carpet_sqft: 1103, price_inr: 16_400_000 },
    { bhk: 3.5, label: '3.5 BHK', carpet_sqft: 1300, price_inr: 28_000_000 }, { bhk: 4, label: '4 BHK', carpet_sqft: 1688, price_inr: 24_900_000 }]
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={{ offer: { ...OFFER, homes } } as never} />)
  const rows = within(screen.getByTestId('home-cards')).getAllByTestId('home-size')
  expect(rows[2]).toHaveTextContent('₹2.8 Cr')
  expect(within(rows[2]).getByTestId('price-odd')).toBeInTheDocument()
  expect(screen.getAllByTestId('price-odd')).toHaveLength(1)
})

test('the hero photo asks for the full copy from a desktop and the small one only on a phone', () => {
  const { container } = render(<RegisterProjectPage p={{ ...P, profile: { read_at: null, highlights: [], plans: [], photos: [pic(1)] } } as never} siteUrl="https://avasetu.in" facts={SHEET} />)
  const img = container.querySelector('[data-testid="hero-photo"] img')!
  expect(img.getAttribute('srcset')).toBe('/uploads/p1-small.webp 640w, /uploads/p1.webp 1600w')
  expect(img.getAttribute('sizes')).toBe('(max-width: 639px) 210px, 1600px')
})

test('the price and possession line is on every screen size', () => {
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={SHEET} />)
  const line = screen.getByTestId('hero-key-facts')
  expect(line).toHaveTextContent(/from ₹1\.13 Cr/)
  expect(line).not.toHaveClass('md:hidden')
})

test('the sample videos and the project video are one swipe row on a phone, with their text in the page', () => {
  const offer = { ...OFFER, videos: [{ url: 'https://agent.example/tour.mp4', label: 'Sample 2 BHK' }],
    main_video: { url: '/uploads/v.mp4', poster: '/uploads/v.jpg', uploaded_at: '2026-12-01', seconds: 24, headline: 'Pristine O2 World tour' } }
  render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={{ offer } as never} />)
  const row = screen.getByTestId('video-row')
  expect(row).toHaveClass('snap-x', 'overflow-x-auto')
  expect(within(row).getByTestId('videos')).toBeInTheDocument()
  expect(within(row).getByTestId('project-video')).toBeInTheDocument()
  expect(row.querySelectorAll('video')).toHaveLength(2)
})
