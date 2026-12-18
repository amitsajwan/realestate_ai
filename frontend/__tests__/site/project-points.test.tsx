import { render, screen } from '@testing-library/react'
import ProjectPoints, { HomeSizes, shownPoints } from '@/components/site/ProjectPoints'

describe('the points and the sizes', () => {
  it('opens with a dated line and each point', () => {
    render(<ProjectPoints p={{ regno: 'P1', details_read_at: '2026-11-03', points: [{ label: '99% of 832 homes booked', text: 'Almost all are sold.' }] }} />)
    expect(screen.getByRole('heading', { name: 'What stands out' })).toBeTruthy()
    expect(screen.getByTestId('points-asof')).toHaveTextContent('Read on MahaRERA on 3 Nov 2026, with the sources below.')
    expect(screen.getByText('99% of 832 homes booked:')).toBeTruthy()
  })

  // owner 2026-12-11: "As of 11 Dec 2026, from MahaRERA" sat over a booked count unchanged since 16 Nov
  it('says how old the builder\'s booked count is, not only when we read MahaRERA', () => {
    render(<ProjectPoints p={{ regno: 'P1', details_read_at: '2026-12-11', points: [{ label: '0 of 108 homes booked', text: 'None are booked.' }] }}
      booked={{ on: '2026-11-16', changed: false }} />)
    expect(screen.getByTestId('points-asof')).toHaveTextContent(
      "Read on MahaRERA on 11 Dec 2026, with the sources below. Homes booked is the builder's own count, filed with MahaRERA once a "
      + "quarter: it has not changed since 16 Nov 2026, so homes booked after their last filing are not in it yet.")
    expect(screen.getByTestId('points-asof')).not.toHaveTextContent('As of')
  })

  it('says when a count that moved last changed, and that it still lags the bookings since', () => {
    render(<ProjectPoints p={{ regno: 'P1', details_read_at: '2026-12-11', points: [{ label: '55% booked', text: 'x' }] }}
      booked={{ on: '2026-10-21', changed: true }} />)
    expect(screen.getByTestId('points-asof')).toHaveTextContent('it last changed on 21 Oct 2026, so homes booked after their last filing are not in it yet.')
  })

  it('shows nothing without points', () => {
    const { container } = render(<ProjectPoints p={{ regno: 'P1', details_read_at: null, points: [] }} />)
    expect(container.firstChild).toBeNull()
  })

  // a size whose kind no site states is left out (2026-11-20): carpet and saleable differ by 30-40%
  it('says the kind of area with every size, and leaves out a size whose kind is not stated', () => {
    render(<HomeSizes name="Rose Court" sizes={[{ bhk: '2 BHK', low: 725, high: 780, kind: 'carpet area' }, { bhk: '3 BHK', low: 1050, high: 1050, kind: 'area kind not stated' }]} />)
    expect(screen.getByText(/725 to 780 sq ft, carpet area/)).toBeTruthy()
    expect(screen.queryByText(/1,050 sq ft/)).toBeNull()
  })
})

describe("Avasetu's read", () => {
  it('says it comes from MahaRERA data and when', () => {
    render(<ProjectPoints p={{ regno: 'P1', details_read_at: null, read: { text: 'Half the homes are gone.', on: '2026-11-03' }, points: [{ label: 'One', text: 'Two.' }] }} />)
    expect(screen.getByTestId('avasetu-read').textContent).toContain('from MahaRERA data, 3 Nov 2026')
    expect(screen.getByTestId('avasetu-read')).toHaveTextContent(/Half the homes are gone\.$/)
  })

  // spec Part 3 (2026-12-18): one block, the read leading it, under the one heading, instead of a box over a second list
  it('leads the one points block, under its heading', () => {
    render(<ProjectPoints p={{ regno: 'P1', details_read_at: null, read: { text: 'Half the homes are gone.', on: '2026-11-03' }, points: [{ label: 'One', text: 'Two.' }] }} />)
    const heading = screen.getByRole('heading', { name: 'What stands out' })
    expect(heading.compareDocumentPosition(screen.getByTestId('avasetu-read')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getAllByRole('heading')).toHaveLength(1)
  })
})

describe('at most three points', () => {
  const pt = (label: string, land = false) => ({ label, text: label + '.', ...(land ? { land: true } : {}) })
  it('keeps the first three', () => {
    expect(shownPoints([pt('a'), pt('b'), pt('c'), pt('d')]).map((x) => x.label)).toEqual(['a', 'b', 'c'])
  })
  it("keeps the land sheet's point, last, when it would fall off", () => {
    expect(shownPoints([pt('a'), pt('b'), pt('c'), pt('d'), pt('land', true)]).map((x) => x.label)).toEqual(['a', 'b', 'land'])
  })
  it('leaves three or fewer as they are', () => {
    expect(shownPoints([pt('a'), pt('land', true)]).map((x) => x.label)).toEqual(['a', 'land'])
  })
})
