// "from" is the lowest price of any home size the page publishes (owner 2026-12-22): The Strand's title and hero said "from
// ₹3.75 Cr", the agent's duplexes, over 3 BHK homes at ₹1.9 Cr on the same page.
import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { registerProjectJsonLd, searchTitle, TITLE_HOLD_UNTIL } from '@/lib/site/projectSeo'
import { registerAnswer } from '@/lib/site/projectFacts'
import { pagePrice, projectFaq, pricesBesideOffer } from '@/lib/site/register'
import type { Offer, RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const row = (bhk: string, from_inr: number, all_in = true) => ({ bhk, from_inr, to_inr: null, official: false, all_in, sources: [{ site: 'x', url: null }] })
const STRAND = {
  slug: 'the-strand-kharadi', name: 'The Strand', regno: 'P52100050923', promoter: 'X', pincode: '411014',
  area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, completion_now: '2029-06-30', completion_at_registration: '2029-06-30',
  units_total: 160, units_booked: 40, details_read_at: '2026-12-01', maharera_url: null, paragraph: '', indexable: true, same_area: [],
  source: 'MahaRERA public records', prices: { read_at: '2026-11-30', rows: [row('3 BHK', 19000000), row('4 BHK', 21900000)] },
} as unknown as RegisterProject
const DUPLEXES: Offer = { price_inr: 37500000, all_in: true, homes: [
  { bhk: 4.5, label: '4.5 BHK', carpet_sqft: 2456, price_inr: 37500000 }, { bhk: 4.5, label: '4.5 BHK', carpet_sqft: 2909, price_inr: 44100000 }] }

test('the lowest price of any size leads, over every size', () => {
  expect(pagePrice(STRAND, DUPLEXES)).toMatchObject({ from: '₹1.9 Cr', bhks: '3, 4 & 4.5 BHK', asked: true })
  expect(searchTitle(STRAND, pagePrice(STRAND, DUPLEXES), TITLE_HOLD_UNTIL + 1)).toContain('from ₹1.9 Cr')
})

test('the agent keeps the price when nothing is lower once taxes are in', () => {
  const dear = { prices: { read_at: null, rows: [row('4 BHK', 41000000)] } } as unknown as RegisterProject
  expect(pagePrice(dear, DUPLEXES)?.from).toBe('₹3.75 Cr')
  // ₹3.6 Cr before taxes costs more than ₹3.75 Cr with them
  expect(pagePrice({ prices: { read_at: null, rows: [row('4 BHK', 36000000, false)] } } as unknown as RegisterProject, DUPLEXES)?.from).toBe('₹3.75 Cr')
  expect(pagePrice(STRAND, null)).toBeNull()
})

test('the page says the lower price as published and the agent price as the agent\'s', () => {
  const price = pagePrice(STRAND, DUPLEXES)
  expect(registerAnswer(STRAND, price)).toContain('from ₹1.9 Cr, checked on 30 Nov 2026')
  expect(registerAnswer(STRAND, price)).not.toContain('agent')
  const a = projectFaq(STRAND, [], 'from ₹3.75 Cr', pricesBesideOffer(STRAND.prices, DUPLEXES))[0].a
  expect(a).toMatch(/3 BHK: ₹1.9 Cr/)
  expect(a).toMatch(/A local agent quotes from ₹3.75 Cr for the homes they sell there/)
  const ld = registerProjectJsonLd({ p: STRAND, siteUrl: 'https://avasetu.in', offer: DUPLEXES })[0] as { offers: { price: number }[] }
  expect(ld.offers.map((o) => o.price)).toEqual([37500000, 44100000, 19000000, 21900000])
})

const draw = (extra: object = {}) => render(<RegisterProjectPage p={{ ...STRAND, ...extra } as RegisterProject} siteUrl="https://avasetu.in"
  facts={{ offer: DUPLEXES } as never} />)

test('the hero says it too, and the agent price stays against its own size', () => {
  draw()
  expect(screen.getByTestId('chip-price')).toHaveTextContent('from ₹1.9 Cr')
  expect(screen.queryByTestId('hero-sizes')).toBeNull()   // the sheet's 2,456 sq ft is not what ₹1.9 Cr buys
  expect(within(screen.getByTestId('prices-section')).getAllByText(/3\.75 Cr/).length).toBeGreaterThan(0)
})

test('complaints carry their own registration and date', () => {
  draw({ complaints: { scope: 'registration', regno: 'P52100079217', registered_on: '2025-02-01', count: 7, decided: 0, heard: 6, other: 1, read_on: '2026-12-16', booked: 10 } })
  const line = screen.queryByTestId('complaints')
  if (!line) return expect(jest.requireActual('@shared/site/definitions').COMPLAINTS_SHOWN).toBe(false)
  expect(line).toHaveTextContent('since 1 Feb 2025')
  expect(line).toHaveTextContent('For registration P52100079217.')
  expect(line).not.toHaveTextContent('P52100050923')
})

test('a filed zero is said as what the sheet shows, with no figure worked out from it', () => {
  draw({ maharera_land: { scope: 'registration', regno: 'P52100050923', registrations: 1, with_sheet: 1, land_sqm: 6500, land_acres: 1.61, layout_sqm: null,
    open_space_sqm: null, open_space_filed_zero: true, open_space_pct: null, open_space_per_home_sqm: null, open_space_per_home_sqft: null,
    homes: 106, homes_per_acre: 66, built_up_sqm: null, built_over_land: null, authority: null, towers: 2, floors_max: 10, read_on: '2026-12-19', maharera_url: null, area: null } })
  expect(screen.getByTestId('land-open-space')).toHaveTextContent('The filed sheet shows 0')
  expect(document.body.textContent).not.toMatch(/\b0 m²/)
})

test('the location comes before the site from above (owner 2026-12-22)', () => {
  const dir = '/uploads/from_above/p52100050923'
  const pin = { lat: 18.55, lon: 73.93 }
  const frame = (year: number) => ({ year, day: `${year}-02-27`, src: `${dir}/${year}.webp`, width: 600, height: 600 })
  draw({ map: pin, map_from: 'google', from_above: { pin, story: 'The ground around the pin.', where: 'The ring.', credit: 'Copernicus',
    frames: [frame(2021), frame(2022), frame(2023)], video: null, updated: '2026-11-20', registered: '2022-08-10',
    seasons: [{ label: 'Jan-Mar 2021', day: '2021-01-01', line: 'Open ground.' }] } })
  const above = document.querySelector('#from-above, [data-testid^="from-above"]')
  expect(above).not.toBeNull()
  expect(document.getElementById('project-location')!.compareDocumentPosition(above!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})
