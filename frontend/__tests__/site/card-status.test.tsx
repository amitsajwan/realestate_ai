import React from 'react'
import { render, screen } from '@testing-library/react'
import { dateStatus } from '@/lib/site/dateStatus'
import { booked } from '@/lib/site/booked'
import { rankFacts } from '@/lib/site/facets'
import { RailCard, RankedCard } from '@/components/site/ListCard'
import type { FacetRow } from '@/lib/site/facets'

const TODAY = new Date('2026-12-11T00:00:00Z')

describe('the one date status a card says', () => {
  it('says a builder move with the date it moved from', () => {
    expect(dateStatus({ now: '2029-06-30', first: '2028-12-31', registeredOn: '2024-01-10' }, TODAY))
      .toEqual({ state: 'moved', label: 'Moved from Dec 2028', note: 'by the builder' })
  })

  it("calls MahaRERA's 2026 extension what it is, never a move", () => {
    const s = dateStatus({ now: '2031-04-30', first: '2030-12-31', registeredOn: '2026-04-01' }, TODAY)
    expect(s).toEqual({ state: 'unchanged', label: 'Date not moved by builder', note: "MahaRERA's 2026 order added 4 months" })
  })

  it('says a kept date with no note, and a few days in the same month are no change', () => {
    expect(dateStatus({ now: '2032-12-31', first: '2032-12-31', registeredOn: '2024-03-01' }, TODAY))
      .toEqual({ state: 'unchanged', label: 'Date not moved by builder', note: null })
    expect(dateStatus({ now: '2030-12-31', first: '2030-12-15', registeredOn: '2025-01-01' }, TODAY)?.note).toBeNull()
  })

  it('says a passed date before anything else, by the latest part of a several-registration project', () => {
    expect(dateStatus({ now: '2026-03-31', first: '2025-06-30', registeredOn: '2022-01-01' }, TODAY)?.label).toBe('Was due Mar 2026')
    expect(dateStatus({ now: '2026-03-31', latest: '2028-06-30' }, TODAY)).toBeNull()
  })

  it('says nothing beyond the date when the date at registration is unknown', () => {
    expect(dateStatus({ now: '2030-12-31', first: null, registeredOn: '2025-01-01' }, TODAY)).toBeNull()
    expect(dateStatus({ now: null }, TODAY)).toEqual({ state: 'no_date', label: 'No date filed yet', note: null })
  })

  it('takes a months-later count already worked out (the finder)', () => {
    expect(dateStatus({ now: '2030-12-31', monthsLater: 0 }, TODAY)?.label).toBe('Date not moved by builder')
    expect(dateStatus({ now: '2030-12-31', monthsLater: 6 }, TODAY)?.label).toBe('Moved 6 months later')
  })
})

describe('the one bookings line', () => {
  it('leads with the homes open, then booked of all', () => {
    expect(booked({ units_total: 520, units_booked: 94, units_open: 426 }))
      .toEqual({ pct: 18, text: '426 homes open · 94 of 520 booked (18%)', short: '426 of 520 open · 18% booked' })
  })

  it('says booking just opened for a launch with nothing booked, and only the homes when bookings are unknown', () => {
    expect(booked({ units_total: 137, units_booked: 0, stage: 'new-launch' })?.text).toBe('137 homes · booking just opened')
    expect(booked({ units_total: 137, units_booked: null })?.text).toBe('137 homes')
    expect(booked({ units_total: null, units_booked: 4 })).toBeNull()
  })
})

describe('why a Top list card is where it is', () => {
  const reason = '38 homes booked in the last 90 days; 426 of 520 homes still open; completion date not moved by the builder; the builder kept the date on 9 of 11 Pune projects'

  it('says the measure on its own and drops what the pill and the bookings line already say', () => {
    expect(rankFacts(reason, true)).toEqual({ measure: '38 homes booked in the last 90 days', rest: 'The builder kept the date on 9 of 11 Pune projects.' })
  })

  it('keeps the date note when no pill shows it', () => {
    expect(rankFacts(reason, false).rest).toBe('Completion date not moved by the builder; the builder kept the date on 9 of 11 Pune projects.')
  })
})

const row = (x: Partial<FacetRow> = {}): FacetRow => ({
  rank: 1, slug: 'skyline-p1', name: 'Skyline', legal_name: 'SKYLINE', regno: 'P521', promoter: 'Builder One LLP', builder_slug: null,
  registered_on: '2024-03-01', completion_now: '2029-06-30', completion_at_registration: '2028-12-31', units_total: 360,
  units_booked: 220, units_open: 140, reason: '31 homes booked in the last 90 days; 140 of 360 homes still open; completion date moved 6 months later',
  source: 'MahaRERA', ...x,
})

describe('the cards say one status and one bookings line', () => {
  it('the ranked card: the move once, the measure, the bookings', () => {
    render(<ul><RankedCard r={row()} /></ul>)
    expect(screen.getByTestId('date-status')).toHaveTextContent('Moved from Dec 2028')
    expect(screen.queryByText(/completion date moved/i)).toBeNull()
    expect(screen.getByTestId('card-measure')).toHaveTextContent('Why #1: 31 homes booked in the last 90 days')
    expect(screen.getByTestId('booked-line')).toHaveTextContent('140 homes open · 220 of 360 booked (61%)')
  })

  it('the rail card: the same status and bookings even with a price', () => {
    render(<RailCard r={row({ price_from: 9_200_000 })} />)
    expect(screen.getByTestId('date-status')).toHaveTextContent('Moved from Dec 2028')
    expect(screen.getByTestId('card-facts-grid')).toHaveTextContent('61%140 of 360 open')   // the shared card's booked fact (cardParts)
  })

  it('a several-registration card shows no one-part pill', () => {
    render(<RailCard r={row({ completion_at_registration: null, registrations: 3, possession_to: '2031-12-31' })} />)
    expect(screen.queryByTestId('date-status')).toBeNull()
  })
})
