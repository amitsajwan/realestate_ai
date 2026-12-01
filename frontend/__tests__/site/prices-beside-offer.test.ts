// The asked prices shown beside an agent's sheet: only the home sizes the agent does not sell (The Strand, 2026-12-01)
import { pricesBesideOffer } from '@/lib/site/register'
import type { Offer, ProjectPrices } from '@/lib/site/register'

const row = (bhk: string, from_inr: number) => ({ bhk, from_inr, to_inr: null, official: false, all_in: true, sources: [{ site: 'housiey.com', url: null }] })
const PRICES: ProjectPrices = {
  read_at: '2026-11-30',
  rows: [row('3 BHK', 19000000), row('4 BHK', 21900000), row('4.5 BHK', 37500000)],
}
const DUPLEXES: Offer = {
  price_inr: 37500000, all_in: true,
  homes: [{ bhk: 4.5, label: '4.5 BHK', carpet_sqft: 2456, price_inr: 37500000 }, { bhk: 4.5, label: '4.5 BHK', carpet_sqft: 2909, price_inr: 44100000 }],
}

describe('prices beside the agent sheet', () => {
  it('keeps the sizes the agent does not sell', () => {
    expect(pricesBesideOffer(PRICES, DUPLEXES)?.rows.map((r) => r.bhk)).toEqual(['3 BHK', '4 BHK'])
  })

  it('reads a one-home offer by its BHK', () => {
    expect(pricesBesideOffer(PRICES, { price_inr: 19000000, bhk: 3 })?.rows.map((r) => r.bhk)).toEqual(['4 BHK', '4.5 BHK'])
  })

  it('says nothing when the agent sells every size, or for an "All homes" price', () => {
    const all: Offer = { price_inr: 1, homes: [3, 4, 4.5].map((bhk) => ({ bhk, label: `${bhk} BHK`, price_inr: 1 })) }
    expect(pricesBesideOffer(PRICES, all)).toBeNull()
    expect(pricesBesideOffer({ read_at: null, rows: [row('All homes', 19000000)] }, DUPLEXES)).toBeNull()
    expect(pricesBesideOffer(null, DUPLEXES)).toBeNull()
  })
})
