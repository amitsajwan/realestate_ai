// A price row names the size its lowest price is for, never "from <size>", which read as the smallest home and sat beside a size
// table that started lower (2026-12-17: "2 BHK from 789 sq ft" beside homes from 726 sq ft).
import { render, screen } from '@testing-library/react'
import React from 'react'
import PriceBox from '@/components/site/PriceBox'

const PRICES = { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 7_310_000, to_inr: null, official: false, sqft: 789,
  per_sqft: 9265, area_kind: 'carpet area', all_in: false, sources: [{ site: 'housing.com', url: null }] }] }

test("a price row says the lowest price's own size, not a smallest home", () => {
  render(<PriceBox prices={PRICES} stage="building" />)
  const row = screen.getByTestId('price-row')
  expect(row).toHaveTextContent('789 sq ft carpet')
  expect(screen.getByTestId('prices')).toHaveTextContent('Each size is the home the lowest price is for.')
  expect(row).not.toHaveTextContent('from 789')
})

// One small table and one fold (owner 2026-12-27): a card a size, each with its own notes, was two screens on a phone.
test('the prices are one table, and what they hold is in a closed fold that is still in the page', () => {
  render(<PriceBox prices={PRICES} stage="building"><p>EMI example</p></PriceBox>)
  expect(screen.getAllByRole('columnheader').map((x) => x.textContent)).toEqual(['Home', 'Size', 'Price'])
  const notes = screen.getByTestId('price-notes')
  expect(notes.tagName).toBe('DETAILS')
  expect(notes).not.toHaveAttribute('open')
  expect(notes).toHaveTextContent('What the price includes and leaves out')
  expect(notes).toHaveTextContent('All-in cost of the 2 BHK at ₹73.1 L')
  expect(notes).toHaveTextContent('EMI example')
})
