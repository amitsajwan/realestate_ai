import React from 'react'
import { render, screen } from '@testing-library/react'
import PriceIdea, { bandText } from '@/components/site/PriceIdea'

describe('bandText', () => {
  it('says a band once with its unit, as a rough guide', () => {
    expect(bandText({ low: 22_000_000, high: 26_000_000 })).toBe('about ₹2.2 – 2.6 Cr')
    expect(bandText({ low: 7_000_000, high: 8_000_000 })).toBe('about ₹70 – 80 L')
  })
  it('keeps both units when the band crosses a crore', () => {
    expect(bandText({ low: 9_000_000, high: 11_000_000 })).toBe('about ₹90 L – ₹1.1 Cr')
  })
})

describe('PriceIdea', () => {
  const idea = { place: 'Pashan', read_at: '2026-11-20', rows: [{ bhk: '4 BHK', low: 72_500_000, high: 82_500_000 }], area: [] }
  it('says a guide pricing only the bigger homes is for the larger homes', () => {
    render(<PriceIdea idea={{ ...idea, larger_only: true }} shown="Vraja Vilas Tower" />)
    expect(screen.getByText(/Rough price guide for Vraja Vilas Tower: the larger homes/)).toBeTruthy()
    expect(screen.getByText(/Smaller homes here have no price we could check yet/)).toBeTruthy()
  })
  it('says nothing of other sizes otherwise', () => {
    render(<PriceIdea idea={idea} shown="Vraja Vilas Tower" />)
    expect(screen.queryByText(/the larger homes/)).toBeNull()
    expect(screen.queryByText(/Smaller homes/)).toBeNull()
  })
})
