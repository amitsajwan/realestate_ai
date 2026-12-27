import { render, screen } from '@testing-library/react'
import React from 'react'
import { bookedFact, CardFacts, PriceBlock, sizeTags } from '@/components/site/cardParts'
import FinderCard from '@/components/site/finder/FinderCard'
import { RailCard } from '@/components/site/ListCard'
import type { FacetRow } from '@/lib/site/facets'
import type { FinderItem } from '@/lib/site/finder'

// Every project card is made of the same parts (owner's card redesign, 2026-12-16), with the site's one wording for a date's
// status and for homes booked, so a hub card, a finder card and a Top-list card cannot say the same fact two ways.

test('homes booked is the share with homes open, else why there is no share', () => {
  expect(bookedFact({ units_total: null, units_booked: null })).toEqual({ value: '—', note: "Builder hasn't filed it", pct: null })
  expect(bookedFact({ units_total: 120, units_booked: null })).toEqual({ value: '—', note: '120 homes; bookings not reported', pct: null })
  expect(bookedFact({ units_total: 2792, units_booked: 489 })).toEqual({ value: '18%', note: '2,303 of 2,792 open', pct: 18 })
  expect(bookedFact({ units_total: 137, units_booked: 0, stage: 'new-launch' })).toEqual({ value: '—', note: '137 homes · booking just opened', pct: null })
})

test('size tags keep each size once at its lowest price, smallest first, whatever the label', () => {
  expect(sizeTags([{ bhk: '3 BHK', price: 2e7 }, { bhk: 2, price: 9e6 }, { bhk: '3', price: 1.8e7 }, { bhk: 'Shop', price: 5e6 }, { bhk: 4, price: null }]))
    .toEqual([{ bhk: 2, price: 9e6 }, { bhk: 3, price: 1.8e7 }])
})

test('a price says all in or + taxes only when the source says which', () => {
  const { rerender } = render(<PriceBlock from={13_700_000} allIn />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹1.37 Crall in')
  rerender(<PriceBlock from={13_700_000} allIn={false} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹1.37 Cr+ taxes')
  rerender(<PriceBlock from={13_700_000} allIn={null} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent(/^From₹1.37 Cr$/)
  rerender(<PriceBlock from={null} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('Price on request')
})

test('a passed date says so, and no date says no date filed', () => {
  const { rerender } = render(<CardFacts possession="Mar 2024" date={{ now: '2024-03-31', monthsLater: 0 }} booked={{}} />)
  expect(screen.getByTestId('date-status')).toHaveTextContent('Was due Mar 2024')
  rerender(<CardFacts possession={null} date={{ now: null }} booked={{}} />)
  expect(screen.getByTestId('card-facts-grid')).toHaveTextContent('No date filed yet')
})

const item = (x: Partial<FinderItem> = {}): FinderItem => ({
  id: 'p', href: '/pune/upper-kharadi/godrej-ivara', name: 'Godrej Ivara', builder: 'Godrej Properties', area: 'Upper Kharadi', type: 'apartment',
  homes: [{ bhk: 3, price: 18_000_000, allIn: true }, { bhk: 2, price: 12_000_000, allIn: true }], possession: '2032-12-31', monthsLater: 0,
  booked: 50, total: 280, video: false, image: null, map: null, rank: 0, listedBy: null, ...x,
})

test('a finder card is the shared card: picture, price, sizes, the two facts, and Compare above the card-wide link', () => {
  const { container } = render(<FinderCard item={item({ image: '/uploads/x.webp' })} q={{}} basePath="/projects" />)
  expect(container.querySelector('img')).toHaveAttribute('src', '/uploads/x.webp')
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹1.2 Crall in')
  expect(screen.getByTestId('card-sizes')).toHaveTextContent('2 BHK ₹1.2 Cr3 BHK ₹1.8 Cr')
  expect(container).toHaveTextContent('Godrej · Upper Kharadi')
  expect(container).toHaveTextContent('Dec 2032')
  expect(container).toHaveTextContent('18%')
  expect(container).toHaveTextContent('Most homes still open')
  expect(screen.getByRole('link', { name: 'Godrej Ivara' })).toHaveAttribute('href', '/pune/upper-kharadi/godrej-ivara')
  expect(screen.getByRole('link', { name: '+ Compare' }).className).toContain('z-10')
})

test("a finder card names the home that fits the buyer's ask instead of the starting price", () => {
  render(<FinderCard item={item({ image: '/uploads/x.webp' })} q={{ bhk: '3' }} basePath="/projects" />)
  expect(screen.getByTestId('fit')).toHaveTextContent('3 BHK · ₹1.8 Cr')
  expect(screen.queryByTestId('card-price')).toBeNull()
})

test('a finder card with no picture is short: price, possession and whether it moved, booked, Compare (owner 2026-12-27)', () => {
  const { container, rerender } = render(<FinderCard item={item({ listedBy: 'House Deal' })} q={{}} basePath="/projects" />)
  expect(container.querySelector('img')).toBeNull()
  expect(container).not.toHaveTextContent('Photos coming soon')
  expect(screen.getByTestId('card-price')).toHaveTextContent('From ₹1.2 Crall in')
  expect(container).toHaveTextContent('Possession Dec 2032 · Date not moved')
  expect(container).toHaveTextContent('18% booked, 230 of 280 open')
  expect(container).toHaveTextContent('Listed by House Deal')
  expect(screen.getByRole('link', { name: 'Godrej Ivara' })).toHaveAttribute('href', '/pune/upper-kharadi/godrej-ivara')
  expect(screen.getByRole('link', { name: '+ Compare' }).className).toContain('z-10')
  // asked for a size, it says that home and its own price, not the starting one
  rerender(<FinderCard item={item()} q={{ bhk: '3' }} basePath="/projects" />)
  expect(screen.getByTestId('fit')).toHaveTextContent('3 BHK')
  expect(screen.getByTestId('card-price')).toHaveTextContent(/^₹1.8 Cr$/)
})

const row = (x: Partial<FacetRow> = {}): FacetRow => ({
  rank: 1, slug: 'gera-avive', name: 'Gera Avive', legal_name: 'GERA AVIVE', regno: 'PR1261012500289', promoter: 'GERA DEVELOPMENTS PRIVATE LIMITED',
  builder_slug: null, registered_on: '2025-01-10', completion_now: '2031-01-31', completion_at_registration: '2031-01-31', units_total: 973,
  units_booked: 219, reason: '', source: 'MahaRERA', price_from: 13_700_000, price_all_in: true, sizes: [{ bhk: 3, from_inr: 13_700_000 }, { bhk: 4, from_inr: 30_200_000 }],
  ...x,
} as FacetRow)

test('a Top-list card has the same body: price with what it holds, sizes, possession status, booked, MahaRERA', () => {
  const { container } = render(<RailCard r={row()} rank={1} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('From₹1.37 Crall in')
  expect(screen.getByTestId('card-sizes')).toHaveTextContent('3 BHK ₹1.37 Cr4 BHK ₹3.02 Cr')
  expect(screen.getByTestId('date-status')).toHaveTextContent('Date not moved by builder')
  expect(container).toHaveTextContent('754 of 973 open')
  expect(container).toHaveTextContent('MahaRERA PR1261012500289')
  expect(screen.getByRole('link', { name: 'View project' })).toHaveAttribute('href', expect.stringContaining('gera-avive'))
})

test('a Top-list card with no price asks for it instead of a View button', () => {
  render(<RailCard r={row({ price_from: null, sizes: [], price: null })} />)
  expect(screen.getByTestId('card-price')).toHaveTextContent('Price on request')
  expect(screen.queryByRole('link', { name: 'View project' })).toBeNull()
  expect(screen.getByRole('button', { name: /Ask the price/ })).toBeInTheDocument()
})
