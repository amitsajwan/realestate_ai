// A place's "good and what to check" and a neighbour's price gap, written only from counts the page shows (lib/site/placeFacts,
// lib/site/register)
import { PRICE_BASIS_NOTE } from '@shared/site/definitions'
import { placeAnswer, placeFaq, placeGoodToKnow } from '@/lib/site/placeFacts'
import { lowestPriceInr, priceGap } from '@/lib/site/register'
import type { RegisterListItem, RegisterPlace } from '@/lib/site/register'

const NOW = '2026-11-18'
const PLACE = { key: 'wagholi', slug: 'wagholi', name: 'Wagholi', projects: 94, indexable: 90, zone: 'East Pune' } as unknown as RegisterPlace

const row = (i: number, x: Partial<RegisterListItem> = {}): RegisterListItem => ({
  slug: `p${i}`, regno: `P${i}`, name: `Project ${i}`, area: 'wagholi', completion_now: '2029-06-30', listed_or_updated: null,
  indexable: true, units_total: 100, units_booked: 60, months_later: 0, stage: 'mid', ...x,
})

describe('a place: the good and what to check', () => {
  it('says builders mostly keep their dates when few moved them, and that buyers are booking', () => {
    const rows = [row(1, { months_later: 4 }), ...[2, 3, 4, 5, 6, 7, 8].map((i) => row(i))]
    const { good, check } = placeGoodToKnow(PLACE, rows, [], NOW, null)
    expect(good).toContain('Builders here mostly keep their dates: 1 of 8 projects still before their filed date have moved their possession date by 3 months or more.')
    expect(good).toContain('Buyers are booking here: 60% of the homes in projects being built are already booked.')
    expect(check).toEqual([])
  })

  it('puts moved dates under what to check, with the usual move, net of MahaRERA\'s order', () => {
    const rows = [row(1, { months_later: 12 }), row(2, { months_later: 24 }), row(3, { months_later: 36 }), row(4), row(5), row(6, { months_later: 2 })]
    const { check } = placeGoodToKnow(PLACE, rows, [], NOW, null)
    expect(check[0]).toBe("3 of 6 projects still before their filed date have moved their possession date by 3 months or more, usually by 24 months "
      + "(not counting MahaRERA's 2026 extension for all projects). See the date history on a project's page before you book.")
  })

  it('counts moved dates among projects still before their filed date, as the compare page does', () => {
    // a project past its date is late either way; the place page counted it and said 38 of 138 where compare said 25 of 99
    const rows = [row(1, { months_later: 12 }), row(2), row(3), row(4), row(5), row(8), row(9),
      row(6, { months_later: 40, stage: 'passed', completion_now: '2025-06-30' }), row(7, { months_later: 30, stage: 'passed', completion_now: '2024-12-31' })]
    const { good } = placeGoodToKnow(PLACE, rows, [], NOW, null)
    expect(good[0]).toBe('Builders here mostly keep their dates: 1 of 7 projects still before their filed date have moved their possession date by 3 months or more.')
  })

  it('says nothing about dates with fewer than 5 projects to count', () => {
    const rows = [row(1, { months_later: 30 }), row(2), row(3)]
    const { good, check } = placeGoodToKnow(PLACE, rows, [], NOW, null)
    expect([...good, ...check].join(' ')).not.toMatch(/possession date by/)
    expect(placeFaq(PLACE, rows, [], NOW, null).map((f) => f.q)).not.toContain('Do builders in Wagholi keep their possession dates?')
  })

  it('names possession within a year, projects past their date with the OC, and open homes when few are booked', () => {
    const rows = [row(1, { completion_now: '2027-03-31', units_booked: 10 }), row(2, { stage: 'passed', completion_now: '2025-12-31', units_booked: 10 })]
    const { good, check } = placeGoodToKnow(PLACE, rows, [], NOW, null)
    expect(good).toContain('1 project has possession filed within the next 12 months.')
    expect(good).toContain('Room to choose: 180 of 200 homes in projects being built are still open.')
    expect(check).toContain('1 project is past the completion date filed with MahaRERA: ask for the occupancy certificate (OC) before you pay.')
  })

  it('answers whether builders keep their dates in the FAQ', () => {
    const rows = [row(1, { months_later: 10 }), ...[2, 3, 4, 5].map((i) => row(i))]
    const faq = placeFaq(PLACE, rows, [], NOW, null).find((f) => f.q === 'Do builders in Wagholi keep their possession dates?')
    expect(faq?.a).toContain('1 of the 5 projects in Wagholi still before their filed completion date whose dates we have read have moved their MahaRERA possession date by 3 months or more, usually by 10 months')
  })
})

describe('a place says what each of its counts counts', () => {
  it('sets projects being built beside MahaRERA registrations, never projects out of registrations', () => {
    // "138 ... out of 345 projects MahaRERA has listed there" while the lists held 281 (2026-12-12)
    const faq = placeFaq(PLACE, [row(1), row(2)], [row(3)], NOW, null).find((f) => f.q === 'How many new projects are there in Wagholi, Pune?')
    expect(faq?.a).toContain('3 projects registered with MahaRERA are being built or recently finished in Wagholi')
    expect(faq?.a).toContain('MahaRERA holds 94 registrations there in all, finished ones included; a project filed in several phases or towers is one page here.')
    expect(faq?.a).not.toMatch(/out of 94/)
  })
})

describe('a place names its earliest possession among dates still ahead', () => {
  // the Wagholi page called Mainland Valencia (filed for Dec 2018) its "earliest filed completion date" (2026-12-12)
  const rows = [row(1, { name: 'Late One', completion_now: '2018-12-31', stage: 'passed' }),
    row(2, { name: 'Next One', completion_now: '2027-03-31' }), row(3, { name: 'Later One', completion_now: '2029-06-30' })]

  it('says the next filed date in the answer, not a date that has passed', () => {
    const a = placeAnswer(PLACE, rows, [], NOW, null)
    expect(a).toContain('The next filed completion date is Next One (Mar 2027).')
    expect(a).not.toContain('Late One')
  })

  it('answers the earliest possession question with dates still ahead only', () => {
    const faq = placeFaq(PLACE, rows, [], NOW, null).find((f) => f.q === 'Which projects in Wagholi have the earliest possession?')
    expect(faq?.a).toContain('among dates still ahead: Next One (Mar 2027), Later One (Jun 2029)')
    expect(faq?.a).not.toContain('Late One')
  })
})

describe('a place says what its prices hold the way its price table does', () => {
  // the Wagholi page's table said "all inclusive" while its checks and FAQ said the taxes were "usually extra" (2026-12-12)
  const prices = { place: 'wagholi', as_of: NOW, usual: [], sizes: [{ bhk: 2, projects: 3, low: 2340000, high: 9000000,
    cheapest: { name: 'Ravinanda Towers', slug: 'ravinanda-towers-wagholi' }, path: '/pune/wagholi/2-bhk', key: 'wagholi|all|bhk=2' }] } as never
  const rows = [row(1), row(2)]

  it('says all inclusive in what to check, with parking extra', () => {
    const { check } = placeGoodToKnow(PLACE, rows, [], NOW, prices)
    const line = check.find((x) => x.startsWith('Starting prices'))
    expect(line).toContain('all inclusive of GST, stamp duty and registration')
    expect(check.join(' ')).not.toMatch(/usually (leave out|extra)/)
  })

  it('answers the price question with the one price note', () => {
    const faq = placeFaq(PLACE, rows, [], NOW, prices).find((f) => f.q === 'What is the price of a 2 BHK flat in Wagholi?')
    expect(faq?.a).toContain(PRICE_BASIS_NOTE)
    expect(faq?.a).not.toMatch(/usually extra/)
  })
})

describe('a neighbour\'s price against this project\'s', () => {
  it('says lower or higher in round lakhs, and about the same within 5%', () => {
    expect(priceGap(12000000, 9800000, 'Godrej Ivara')).toBe('Starts ₹22 L lower than Godrej Ivara')
    expect(priceGap(12000000, 15000000, 'Godrej Ivara')).toBe('Starts ₹30 L higher than Godrej Ivara')
    expect(priceGap(12000000, 12400000, 'Godrej Ivara')).toBe('About the same starting price as Godrej Ivara')
    expect(priceGap(null, 9800000, 'Godrej Ivara')).toBeNull()
    expect(priceGap(12000000, null, 'Godrej Ivara')).toBeNull()
  })

  it('works from the agent\'s offer when there is one, else the lowest published size price', () => {
    const prices = { read_at: null, rows: [{ bhk: '3 BHK', from_inr: 16000000, to_inr: null, official: true, sources: [] },
      { bhk: '2 BHK', from_inr: 12000000, to_inr: null, official: true, sources: [] }] }
    expect(lowestPriceInr({ prices } as never)).toBe(12000000)
    expect(lowestPriceInr({ prices } as never, { inr: 11500000 })).toBe(11500000)
    expect(lowestPriceInr({ prices: null } as never)).toBeNull()
  })
})
