import React from 'react'
import { render, screen } from '@testing-library/react'
import PriceIdea, { bandText, positionText } from '@/components/site/PriceIdea'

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

// owner 2026-12-11: PRK Miracle's ₹32 L 2 BHK under Moshi's "about ₹40 - 65 L" read as a wrong price; it was a small flat
describe('where a price sits in its area, and why', () => {
  const base = { bhk: '2 BHK', from_inr: 3_200_000, side: 'below' as const, lower: 0, higher: 150, of: 168,
    sqft: 535, usual_sqft: 680, per_sqft: 5_981, usual_per_sqft: 6_100 }

  it('says a small flat at the usual rate is cheaper for its size, not its rate', () => {
    expect(positionText({ ...base, why: ['smaller'] }, 'Moshi')).toEqual([
      'The 2 BHK at ₹32 L starts below 150 of the 168 projects in Moshi priced for a 2 BHK.',
      "It is a smaller flat: 535 sq ft carpet, where Moshi's usual 2 BHK is about 680 sq ft.",
      "Per sq ft of carpet it asks ₹5,981/sq ft, near Moshi's usual ₹6,100/sq ft: the lower price is the smaller flat, not a cheaper rate.",
    ])
  })

  it('gives both reasons when the flat is smaller and its rate lower', () => {
    const t = positionText({ ...base, usual_per_sqft: 7_500, why: ['smaller', 'lower_rate'] }, 'Moshi')
    expect(t[2]).toBe('It also asks less per sq ft of carpet: ₹5,981/sq ft, against about ₹7,500/sq ft usual in Moshi.')
  })

  it('never invents a reason: with size and rate near the usual it says to ask what the price leaves out', () => {
    const t = positionText({ ...base, sqft: 670, per_sqft: 6_000, why: [] }, 'Moshi')
    expect(t[1]).toMatch(/neither explains it: ask the builder what the price leaves out/)
  })

  it('shows the comparison under the bands, which say a quarter of projects start below them', () => {
    render(<PriceIdea shown="PRK Miracle" idea={{ place: 'Moshi', read_at: null, rows: [], area: [{ bhk: '2 BHK', low: 4_000_000, high: 6_500_000, projects: 168 }],
      position: [{ ...base, why: ['smaller'] }] }} />)
    expect(screen.getByText('Where most new homes in Moshi start, all inclusive')).toBeInTheDocument()
    expect(screen.getByTestId('usual-bands')).toHaveTextContent('A quarter of the projects start below each band')
    expect(screen.getByTestId('price-position-row')).toHaveTextContent('starts below 150 of the 168 projects in Moshi')
  })
})
