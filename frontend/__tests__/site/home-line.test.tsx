import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { homeLine, sizeText, typesIn } from '@/lib/site/homeLine'
import { searchDescription, templateTitle, TITLE_HOLD_UNTIL } from '@/lib/site/projectSeo'
import type { RegisterProject } from '@/lib/site/register'

// VJ Indilife, Wakad, as production held it on 2026-12-24: every home a studio, no price of its own, 470 of 475 booked. Its title
// promised a price and its price section led with Wakad's 2 BHK prices (3 clicks from 1,958 views).
const said = (text: string, official = true, sites = 1) => ({ topic: 'homes', text, official, sources: Array.from({ length: sites }, (_, i) => ({ site: `s${i}.in`, url: null })) })
const VJ = {
  slug: 'vj-indilife-wakad', path: '/pune/wakad/vj-indilife-wakad', name: 'VJ IndiLife Wakad', search_name: 'Vj Indilife', regno: 'P52100047721', promoter: 'VJ',
  area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, pincode: '411057', completion_now: '2027-06-30', completion_at_registration: '2027-06-30',
  completion_passed: false, units_total: 475, units_booked: 470, checked_at: '2026-12-20', source: 'MahaRERA', home_sizes: [], prices: null,
  profile: { read_at: '2026-12-20', highlights: [said('Studio apartments ranging from 232 to 485 square feet')], photos: [], plans: [] },
  same_area: [], builder: null, price_idea: { place: 'Wakad', rows: [], area: [{ bhk: '2 BHK', low: 8_500_000, high: 12_000_000, projects: 12 }] },
} as unknown as RegisterProject
const without = (p: RegisterProject, more: Record<string, unknown>) => ({ ...p, ...more }) as unknown as RegisterProject

it('reads the home types and sizes from a confirmed fact only', () => {
  // the source does not say the 232 to 485 sq ft is carpet area: the kind of home is said, the size is not
  expect(homeLine(VJ)).toMatchObject({ types: 'Studio', low: null, high: null })
  expect(homeLine(without(VJ, { profile: { highlights: [said('Studio apartments of 232 to 485 sq ft carpet area')], photos: [], plans: [] } })))
    .toMatchObject({ types: 'Studio', low: 232, high: 485, carpet: true })
  expect(homeLine(without(VJ, { home_sizes: [{ bhk: '2 BHK', low: 900, high: 990, kind: 'saleable area' }] }))).toMatchObject({ types: '2 BHK', low: null })
  // one property site's word is not confirmed: nothing is said
  expect(homeLine(without(VJ, { profile: { highlights: [said('2 BHK flats of 700 sq ft', false, 1)], photos: [], plans: [] } }))).toBeNull()
  const sized = without(VJ, { home_sizes: [{ bhk: '2 BHK', low: 650, high: 720, kind: 'carpet area' }, { bhk: '3 BHK', low: 900, high: 1100, kind: 'carpet area' }] })
  expect(homeLine(sized)).toMatchObject({ types: '2 & 3 BHK', low: 650, high: 1100, carpet: true })
  // carpet and saleable areas are never made one range
  expect(homeLine(without(VJ, { home_sizes: [{ bhk: '2 BHK', low: 650, high: 720, kind: 'carpet area' }, { bhk: '3 BHK', low: 1400, high: 1500, kind: 'saleable area' }] })))
    .toMatchObject({ types: '2 & 3 BHK', low: null })
  expect(typesIn(['1 RK, 1, 2 and 2.5 BHK homes'])).toBe('1 RK, 1, 2 & 2.5 BHK')
  expect(sizeText({ types: '', low: 232, high: 485, carpet: true }, true)).toBe('232-485 sq ft carpet')
})

it('titles a project with no price by its homes and date, and never says "price"', () => {
  const t = templateTitle(VJ)
  expect(t).toBe('VJ IndiLife, Wakad: studios, ready Jun 2027')
  expect(t.length).toBeLessThanOrEqual(60)
  for (const p of [VJ, without(VJ, { profile: null }), without(VJ, { profile: null, units_total: null, units_booked: null, completion_now: null }),
    without(VJ, { completion_now: '2026-03-31', completion_passed: true })]) {
    expect(templateTitle(p)).not.toMatch(/price/i)
    expect(templateTitle(p).length).toBeLessThanOrEqual(60)
  }
})

it('describes it by its homes too', () => {
  expect(searchDescription(VJ, undefined, TITLE_HOLD_UNTIL + 1)).toMatch(/^Studios in Wakad, Pune\./)
})

it('opens on its own homes, with the area\'s prices last and named as the area\'s', () => {
  render(<RegisterProjectPage p={VJ} siteUrl="https://avasetu.in" facts={null} whatsappUrl={null} />)
  expect(screen.getByTestId('chip-types')).toHaveTextContent('Studio')
  const own = screen.getByTestId('own-homes'), area = screen.getByTestId('area-prices')
  expect(own).toHaveTextContent('Studio')
  expect(own).not.toHaveTextContent('MahaRERA')   // it publishes no home sizes
  expect(area).toHaveTextContent('What other projects in Wakad ask')
  expect(own.compareDocumentPosition(area) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  // no other project's price before the project's own homes
  const text = document.body.textContent ?? ''
  expect(text.slice(0, text.indexOf('The homes in '))).not.toContain('₹')
})

it('leaves out a size the source does not call carpet area, everywhere on the page', () => {
  // Pavilion 2, Kharadi: "206-288 sq ft" led its title, first tile and price section (owner 2026-12-27)
  const pavilion = without(VJ, { profile: { highlights: [said('Homes of 206 to 288 sq ft')], photos: [], plans: [] } })
  render(<RegisterProjectPage p={pavilion} siteUrl="https://avasetu.in" facts={null} whatsappUrl={null} />)
  expect(document.body.textContent).not.toMatch(/206|carpet area: ask|from the builder's site/)
  expect(templateTitle(pavilion)).toBe('VJ IndiLife, Wakad: 475 homes, ready Jun 2027')
})

it('gives a phone the small copy of the hero picture', () => {
  const photo = { url: '/uploads/a.webp', small_url: '/uploads/a-small.webp', alt: 'VJ', width: 1350, height: 700, site: 'vj.in' }
  render(<RegisterProjectPage p={without(VJ, { profile: { read_at: null, highlights: [], plans: [], photos: [photo] } })} siteUrl="https://avasetu.in" facts={null} whatsappUrl={null} />)
  const sizes = screen.getByTestId('hero-photo').querySelector('img')!.getAttribute('sizes')!
  expect(Number(/max-width: 639px\) (\d+)px/.exec(sizes)![1]) * 3).toBeLessThanOrEqual(640)   // a 3x screen still fits the 640px copy
})
