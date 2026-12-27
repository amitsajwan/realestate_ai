import { render, screen, within } from '@testing-library/react'
import React from 'react'
import PriceBox from '@/components/site/PriceBox'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { allInCost, insideAllIn, isCommercial } from '@/lib/site/allin'
import { formatPrice } from '@/lib/site/format'
import { emiFor, ownCashAllIn } from '@/lib/site/upfront'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div /> }))

const amounts = (price: number, stage: 'building' | 'completion_passed', sqft?: number | null) =>
  Object.fromEntries(allInCost(price, stage, sqft).lines.map((l) => [l.key, l.amount]))

describe('the all-in cost of a price (lib/site/allin.ts)', () => {
  it('adds 5% GST, 7% stamp duty and registration capped at ₹30,000 to a home being built', () => {
    const c = allInCost(9_600_000, 'building', 750)
    expect(amounts(9_600_000, 'building', 750)).toEqual({ price: 9_600_000, gst: 480_000, stamp: 672_000, registration: 30_000 })
    expect(c.total).toBe(10_782_000)
    expect(c.gstLeftOut).toBe(false)
  })

  it('charges registration at 1% when that is under ₹30,000', () => {
    expect(amounts(2_500_000, 'building', null).registration).toBe(25_000)
  })

  it('gives the 1% affordable rate only when both the price and the size are within the limits', () => {
    expect(amounts(4_000_000, 'building', 650).gst).toBe(40_000)
    expect(amounts(4_500_000, 'building', 968).gst).toBe(45_000)        // both limits are inclusive
    expect(amounts(4_500_001, 'building', 650).gst).toBe(225_000)       // a rupee over ₹45 L
    expect(amounts(4_000_000, 'building', 969).gst).toBe(200_000)       // over 90 sq m
    expect(allInCost(4_000_000, 'building', 650).total).toBe(4_350_000)
  })

  it('does not assume the affordable rate when the size is not known, and says when it would apply', () => {
    const gst = allInCost(4_000_000, 'building', null).lines.find((l) => l.key === 'gst')!
    expect(gst.amount).toBe(200_000)
    expect(gst.note).toMatch(/1% instead if the carpet area is 90 sq m/)
    expect(allInCost(9_600_000, 'building', null).lines.find((l) => l.key === 'gst')!.note).not.toMatch(/1%/)
  })

  it('leaves GST out once the completion date has passed, because the occupancy certificate decides it', () => {
    const c = allInCost(9_600_000, 'completion_passed', 750)
    expect(c.lines.find((l) => l.key === 'gst')).toMatchObject({ amount: null, note: expect.stringMatching(/occupancy certificate/) })
    expect(c.total).toBe(9_600_000 + 672_000 + 30_000)
    expect(c.gstLeftOut).toBe(true)
  })
})

const ROW = { official: false, sources: [{ site: 'a.example', url: null }, { site: 'b.example', url: null }] }

describe('prices on a project page fold out their all-in cost', () => {
  it('shows each home size with the taxes added and the builder charges left to the cost sheet', () => {
    render(<PriceBox stage="building" prices={{ read_at: '2026-10-20', rows: [
      { ...ROW, bhk: '2 BHK', from_inr: 9_600_000, to_inr: null, sqft: 750 },
      { ...ROW, bhk: '1 BHK', from_inr: 4_000_000, to_inr: null, sqft: 650 },
    ] }} />)
    const [two, one] = screen.getAllByTestId('all-in')
    expect(two).toHaveTextContent('All-in cost of the 2 BHK at ₹96 L: about ₹1.08 Cr')
    expect(within(two).getByText('GST (5%)')).toBeInTheDocument()
    expect(within(two).getByTestId('all-in-total')).toHaveTextContent('₹1.08 Cr')
    // the builder's charges are said once under the list, not in every row's fold-out
    expect(two).not.toHaveTextContent(/Not included/)
    expect(screen.getAllByText(/Not included: parking, club house, maintenance deposit/)).toHaveLength(1)
    expect(within(two).queryByText(/6% if a woman buys/)).toBeNull()
    expect(one).toHaveTextContent('All-in cost of the 1 BHK at ₹40 L: about ₹43.5 L')
    expect(within(one).getByText('GST (1%)')).toBeInTheDocument()
  })

  it('says "+ GST if any" and asks about GST when the completion date has passed', () => {
    render(<PriceBox stage="completion_passed" prices={{ read_at: null, rows: [{ ...ROW, bhk: '3 BHK', from_inr: 9_600_000, to_inr: null }] }} />)
    const box = screen.getByTestId('all-in')
    expect(box).toHaveTextContent('about ₹1.03 Cr + GST if any')
    expect(within(box).getByText('Ask')).toBeInTheDocument()
  })

  it("says a site's all-inclusive price is all inclusive and shows what it holds instead of adding the taxes (2026-11-30)", () => {
    render(<PriceBox stage="building" prices={{ read_at: '2026-11-30', rows: [{ ...ROW, bhk: '2 BHK', from_inr: 8_405_000, to_inr: 8_878_000, sqft: 827, all_in: true }] }} />)
    expect(screen.getByTestId('price-all-in')).toHaveTextContent('All inclusive (GST, stamp duty, registration)')
    expect(screen.queryByTestId('all-in')).toBeNull()
    expect(screen.getByTestId('all-in-included')).toHaveTextContent('The 2 BHK at ₹84.05 L is all inclusive')
    expect(screen.getByTestId('all-in-total')).toHaveTextContent('₹84.05 L')
  })

  it('says what the site quoted before taxes beside the all-in price the backend worked out, and the kind of area (2026-12-11)', () => {
    render(<PriceBox stage="building" prices={{ read_at: '2026-12-11', rows: [{ ...ROW, bhk: '2 BHK', from_inr: 10_782_000, to_inr: null, sqft: 750,
      all_in: true, quoted_inr: 9_600_000, quoted_to_inr: null, area_kind: 'carpet area' }] }} />)
    expect(screen.getByTestId('price-all-in')).toBeInTheDocument()
    expect(screen.getByTestId('price-quoted')).toHaveTextContent('Quoted ₹96 L before taxes')
    expect(screen.getByTestId('price-row')).toHaveTextContent('750 sq ft carpetFrom ₹1.08 Cr')
    // the taxes are worked back out of the price, so the agreement value is the site's figure again
    expect(screen.getByTestId('all-in-included')).toHaveTextContent('₹96 L')
  })

  it('gives a plot no breakdown', () => {
    render(<PriceBox stage="building" prices={{ read_at: null, rows: [{ ...ROW, bhk: 'Plot', from_inr: 2_000_000, to_inr: null }] }} />)
    expect(screen.queryByTestId('all-in')).toBeNull()
  })
})

const P: RegisterProject = {
  slug: 'kesnand-greens-wagholi', name: 'Kesnand Greens', regno: 'P52100099999', promoter: 'B', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2029-10-30', completion_at_registration: '2029-10-30',
  units_total: 100, units_booked: 10, details_read_at: '2026-10-03', listed_or_updated: '2026-09-28',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/99999', paragraph: 'Kesnand Greens is a project in Wagholi.', indexable: true, same_area: [],
  source: 'MahaRERA public records',
  prices: { read_at: '2026-10-20', rows: [{ ...ROW, bhk: '2 BHK', from_inr: 9_600_000, to_inr: null, sqft: 750 }] },
}

describe('the register project page', () => {
  it('adds GST while the filed completion date is ahead', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('prices')).getByText('GST (5%)')).toBeInTheDocument()
  })

  it('asks about GST once the completion date has passed, or before it is read', () => {
    const { unmount } = render(<RegisterProjectPage p={{ ...P, completion_passed: true }} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('prices')).getByTestId('all-in')).toHaveTextContent('+ GST if any')
    unmount()
    render(<RegisterProjectPage p={{ ...P, completion_now: null }} siteUrl="https://avasetu.in" facts={null} />)
    expect(within(screen.getByTestId('prices')).getByTestId('all-in')).toHaveTextContent('+ GST if any')
  })

  it("works out the agent's offer too, on the first home of its price sheet, but never a plot's or a rent", () => {
    const sheet = { offer: { property_type: 'apartment', price_inr: 4_000_000, source: "the agent's listing",
      homes: [{ bhk: 1, label: '1 BHK', carpet_sqft: 650, price_inr: 4_000_000 }, { bhk: 2, label: '2 BHK', carpet_sqft: 900, price_inr: 6_000_000 }] } } as never
    const { unmount } = render(<RegisterProjectPage p={{ ...P, prices: null }} siteUrl="https://avasetu.in" facts={sheet} />)
    expect(within(screen.getByTestId('offer')).getByTestId('all-in')).toHaveTextContent('All-in cost of the 1 BHK at ₹40 L: about ₹43.5 L')
    unmount()
    // a headline price that is none of the sheet's homes: no home is named and no size is assumed, so no 1% rate
    const odd = { offer: { property_type: 'apartment', price_inr: 4_000_000,
      homes: [{ bhk: 2, label: '2 BHK', carpet_sqft: 650, price_inr: 6_000_000 }, { bhk: 3, label: '3 BHK', carpet_sqft: 900, price_inr: 8_000_000 }] } } as never
    const r0 = render(<RegisterProjectPage p={{ ...P, prices: null }} siteUrl="https://avasetu.in" facts={odd} />)
    const box = within(screen.getByTestId('offer')).getByTestId('all-in')
    expect(box).toHaveTextContent('All-in cost of this home at ₹40 L')
    expect(within(box).getByText('GST (5%)')).toBeInTheDocument()
    expect(screen.getByTestId('own-cash')).not.toHaveTextContent('for the 2 BHK')
    r0.unmount()
    const plot = { offer: { property_type: 'plot', price_inr: 3_230_000, plot_sqft: 1000 } } as never
    const r1 = render(<RegisterProjectPage p={{ ...P, prices: null }} siteUrl="https://avasetu.in" facts={plot} />)
    expect(within(screen.getByTestId('offer')).queryByTestId('all-in')).toBeNull()
    r1.unmount()
    const rent = { offer: { transaction: 'rent', property_type: 'apartment', price_inr: 30_000 } } as never
    render(<RegisterProjectPage p={{ ...P, prices: null }} siteUrl="https://avasetu.in" facts={rent} />)
    expect(within(screen.getByTestId('offer')).queryByTestId('all-in')).toBeNull()
  })
})

it('a shop or office pays neither home rate: its GST is asked of the builder and stays out of the total', () => {
  const c = allInCost(5_500_000, 'building', 445, true)
  expect(c.lines.find((l) => l.key === 'gst')?.amount).toBeNull()
  expect(c.gstLeftOut).toBe(true)
  expect(c.total).toBe(5_500_000 + 385_000 + 30_000)
  expect(isCommercial('office')).toBe(true)
  expect(isCommercial('apartment')).toBe(false)
})

describe("an agent's all-inclusive price (House Deal, 2026-11-30: their prices already hold GST, stamp duty and registration)", () => {
  it('takes the taxes out of the price instead of adding them on top, and the parts add back up to it', () => {
    const c = insideAllIn(8_400_000, 'building', 827)!
    const parts = Object.fromEntries(c.lines.map((l) => [l.key, l.amount]))
    expect(parts).toEqual({ price: 7_473_214, gst: 373_661, stamp: 523_125, registration: 30_000 })
    expect(c.total).toBe(8_400_000)
    expect(Math.abs(c.lines.reduce((t, l) => t + (l.amount ?? 0), 0) - 8_400_000)).toBeLessThanOrEqual(2)
  })

  it('undoes allInCost exactly, at the 1% affordable rate, the 5% rate and an uncapped registration', () => {
    for (const [price, sqft] of [[4_000_000, 650], [9_600_000, 750], [2_500_000, 500], [4_500_000, 1200]] as const) {
      const quoted = allInCost(price, 'building', sqft).total
      expect(Math.abs(insideAllIn(quoted, 'building', sqft)!.lines[0].amount! - price)).toBeLessThanOrEqual(1)
    }
  })

  it('gives no split when the GST cannot be known: past the completion date, or a shop', () => {
    expect(insideAllIn(8_400_000, 'completion_passed', 827)).toBeNull()
    expect(insideAllIn(8_400_000, 'building', 827, true)).toBeNull()
  })

  it('says the offer is all inclusive and works the own cash and the EMI on the agreement value inside it', () => {
    const sheet = { offer: { property_type: 'apartment', price_inr: 8_400_000, all_in: true, source: "the agent's listing",
      agent: { slug: 'house-deal', name: 'House Deal', listing_id: 'L1' },
      homes: [{ bhk: 2, label: '2 BHK', carpet_sqft: 827, price_inr: 8_400_000 }, { bhk: 3, label: '3 BHK', carpet_sqft: 1028, price_inr: 10_200_000 }] },
      numbers: { emi: { emi: 72_900, loan: 6_720_000, rate: 8.5, years: 20 } } } as never
    render(<RegisterProjectPage p={{ ...P, prices: null }} siteUrl="https://avasetu.in" facts={sheet} />)
    const box = within(screen.getByTestId('offer'))
    expect(box.queryByTestId('all-in')).toBeNull()                       // nothing added on top
    expect(box.getByTestId('offer-all-in')).toHaveTextContent('These prices are all inclusive: GST, stamp duty and registration are in them, as House Deal quotes.')
    expect(box.getByTestId('all-in-included')).toHaveTextContent('The 2 BHK at ₹84 L is all inclusive: what the price holds')
    expect(box.getByTestId('all-in-total')).toHaveTextContent('₹84 L')
    // each home's card says its price is all in, under the price
    expect(box.getAllByText('all in')).toHaveLength(2)
    expect(box.getByTestId('own-cash')).toHaveTextContent(formatPrice(ownCashAllIn(8_400_000, 7_473_214)))
    expect(box.getByTestId('emi')).toHaveTextContent(`about ${formatPrice(emiFor(7_473_214)!.emi)} a month`)
    expect(box.getByTestId('emi')).toHaveTextContent('80% of the agreement value')
  })
})

it("a page whose lowest published price is all inclusive works its EMI on the agreement value and says all in (Address One, 2026-11-30)", () => {
  const prices = { read_at: '2026-11-30', rows: [{ ...ROW, bhk: '3 BHK', from_inr: 19_900_000, to_inr: null, sqft: 1101, all_in: true }] }
  render(<RegisterProjectPage p={{ ...P, prices }} siteUrl="https://avasetu.in" facts={null} />)
  const base = insideAllIn(19_900_000, 'building', 1101)!.lines[0].amount!
  expect(screen.getByTestId('published-emi')).toHaveTextContent(`about ${formatPrice(emiFor(base)!.emi)} a month`)
  expect(screen.getByTestId('published-emi')).toHaveTextContent('the agreement value inside ₹1.99 Cr')
  expect(screen.getByTestId('chip-price')).toHaveTextContent('Price, all in')
})

it("the hero's EMI on an all-inclusive price uses the home's size, so it says what the price section says (Ritzz City, 2026-12-01)", () => {
  const prices = { read_at: '2026-12-01', rows: [{ ...ROW, bhk: '1 BHK', from_inr: 3_982_500, to_inr: 4_696_500, sqft: 445, all_in: true }] }
  render(<RegisterProjectPage p={{ ...P, prices }} siteUrl="https://avasetu.in" facts={null} />)
  const emi = formatPrice(emiFor(insideAllIn(3_982_500, 'building', 445)!.lines[0].amount!)!.emi)
  expect(screen.getByTestId('hero-emi')).toHaveTextContent(`EMI about ${emi} a month`)
  expect(screen.getByTestId('published-emi')).toHaveTextContent(`about ${emi} a month`)
})
