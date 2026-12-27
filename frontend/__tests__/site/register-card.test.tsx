import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterCard, { builderShort } from '@/components/site/RegisterCard'
import type { RegisterListItem } from '@/lib/site/register'

// The project card of the owner's card redesign (2026-12-16): a picture first, one price line, possession, homes booked and the
// MahaRERA number in the same place on every card, and a missing fact said as a fact.
const card = (x: Partial<RegisterListItem> = {}): RegisterListItem & { path?: string } => ({
  slug: 'gera-avive', path: '/pune/upper-kharadi/gera-avive', regno: 'PR1261012500289', name: 'GERA AVIVE', marketed_name: 'Gera Avive', area: 'upper_kharadi', place: 'upper_kharadi',
  place_name: 'Upper Kharadi', completion_now: '2031-01-31', possession_to: '2031-10-31', registrations: 2, units_total: 973, units_booked: 219,
  promoter: 'GERA REAL ESTATE PRIVATE LIMITED', listed_or_updated: null, indexable: true, months_later: 0, checked: 4, checks_total: 4,
  homes: [{ bhk: '3 BHK', from_inr: 13_700_000, all_in: true }, { bhk: '3.5 BHK', from_inr: 22_600_000 }, { bhk: '4 BHK', from_inr: 30_200_000 }],
  photo: '/uploads/projects/gera-avive.jpg', ...x,
})
const WA = 'https://wa.me/919999999999'

test('a card leads with the photo and says the lowest price, each size, possession, booked and the MahaRERA number', () => {
  const { container } = render(<RegisterCard r={card()} wa={WA} />)
  expect(container.querySelector('img')).toHaveAttribute('src', '/uploads/projects/gera-avive.jpg')
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹1.37 Crall in')
  expect(screen.getAllByRole('listitem').map((x) => x.textContent)).toEqual(['3 BHK ₹1.37 Cr', '3.5 BHK ₹2.26 Cr', '4 BHK ₹3.02 Cr'])
  expect(container).toHaveTextContent('Jan 2031 to Oct 2031')
  expect(container).toHaveTextContent('Date not moved by builder')   // the site's one date status (lib/site/dateStatus)
  expect(container).toHaveTextContent('23%')
  expect(container).toHaveTextContent('754 of 973 open')
  expect(container).toHaveTextContent('MahaRERA PR1261012500289 and 1 more')
  expect(container).toHaveTextContent('Gera · Upper Kharadi')
  expect(container).toHaveTextContent('Most homes still open')   // 23% booked
})

test('the whole card opens the project, and one quiet WhatsApp button asks about it', () => {
  render(<RegisterCard r={card()} wa={WA} />)
  expect(screen.getByRole('link', { name: 'Gera Avive' })).toHaveAttribute('href', '/pune/upper-kharadi/gera-avive')
  const ask = screen.getByRole('link', { name: 'Ask about Gera Avive on WhatsApp' })
  expect(ask.getAttribute('href')).toMatch(/^https:\/\/wa\.me\/919999999999\?text=/)
  render(<RegisterCard r={card({ slug: 'x' })} wa={null} />)
  expect(screen.getAllByRole('link', { name: /on WhatsApp/ })).toHaveLength(1)   // no number, no button
})

test('a project with no photo gets a short card with the same facts, not a picture box (owner 2026-12-27)', () => {
  const { container } = render(<RegisterCard r={card({ photo: null })} wa={null} />)
  expect(container.querySelector('img')).toBeNull()
  expect(container).not.toHaveTextContent('Photos coming soon')
  expect(screen.getByTestId('register-card')).toHaveAttribute('data-short', 'true')
  expect(screen.getByTestId('card-price')).toHaveTextContent('From ₹1.37 Crall in')
  expect(container).toHaveTextContent('Date not moved by builder')
  expect(container).toHaveTextContent('23% booked, 754 of 973 open')
  expect(container).toHaveTextContent('MahaRERA PR1261012500289 and 1 more')
})

test('missing facts are said as facts', () => {
  const { container } = render(<RegisterCard r={card({ homes: [], price_from: null, units_total: null, units_booked: null, months_later: null })} wa={null} />)
  expect(container).toHaveTextContent('Price on request')
  expect(container).toHaveTextContent("Builder hasn't filed it")
  expect(container).not.toHaveTextContent(/moved/i)   // the date history not read: nothing said
})

test('a price says what it holds only when the size says so', () => {
  const { container } = render(<RegisterCard r={card({ homes: [{ bhk: '2 BHK', from_inr: 9_000_000 }] })} wa={null} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹90 L')
  expect(container).not.toHaveTextContent('all in')
})

test('most homes still open is said under 30% booked; a moved date is said as the site says it', () => {
  const { container } = render(<RegisterCard r={card({ units_booked: 400 })} wa={null} />)
  expect(container).not.toHaveTextContent('Most homes still open')   // 41% booked
  expect(within(render(<RegisterCard r={card({ units_booked: 100 })} wa={null} />).container).getByText('Most homes still open')).toBeInTheDocument()
  const moved = render(<RegisterCard r={card({ slug: 'm', months_later: 14 })} wa={null} />).container
  expect(within(moved).getByTestId('date-status')).toHaveTextContent('Moved 14 months later')
})

test("a builder is named short, and a registration of several companies as the first one's and partners", () => {
  expect(builderShort('GERA DEVELOPMENTS PRIVATE LIMITED')).toBe('Gera')
  expect(builderShort('Gera Developments Private Limited, Happy Face Investments Private Limited and Gera Developers LLP')).toBe('Gera and partners')
  expect(builderShort('Godrej Properties Limited')).toBe('Godrej')
  expect(builderShort('Asoj Realty')).toBe('Asoj')
  expect(builderShort(null)).toBeNull()
})
