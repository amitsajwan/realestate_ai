// Step 2 of the phone project page (docs/plan/phone-project-page.md): the MahaRERA record, the comparison and what is around the
// project are folds with a one-line summary, and every fact is still in the server-rendered HTML, which is all Google and the AI
// readers see (they run no script). The page is rendered to a string, as the server does, and read back as a document.
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import AroundProject from '@/components/site/research/AroundProject'
import { compareSummary, recordSummary } from '@/lib/site/foldSummaries'
import type { CompareStar, CompareStars, MahaReraLand, RegisterProject } from '@/lib/site/register'
import type { ProjectResearch } from '@/lib/site/research'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const REGNO = 'PR1260002502426'
const LAND: MahaReraLand = {
  scope: 'project', regno: REGNO, registrations: 1, with_sheet: 1, land_sqm: 52104.74, land_acres: 12.88, layout_sqm: 53171,
  open_space_sqm: 5322.46, open_space_pct: 10.2, open_space_per_home_sqm: 1.9, open_space_per_home_sqft: 21, homes: 2792,
  homes_per_acre: 217, built_up_sqm: 322509.97, built_over_land: 6.19, authority: 'Pune Metropolitan Region Development Authority',
  towers: 11, floors_max: 38, read_on: '2026-12-10', maharera_url: null, area: null,
}
const row = (o: Partial<CompareStar> & Pick<CompareStar, 'key' | 'label'>): CompareStar => ({
  stars: 3, value: 1, value_text: '1', rule: 'open_space_per_home', better: 'higher', peers: 22, better_than: 10, same_as: 0,
  area_median_text: null, reason: null, ...o,
})
const STARS: CompareStars = {
  place: 'Upper Kharadi', field: 'pune_place', area_key: 'upper_kharadi', scope: 'project', regno: REGNO, min_peers: 8, read_on: '2026-12-15',
  rows: [row({ key: 'selling_pace', label: 'Selling pace', value: 0.24, value_text: '24% a year', rule: 'booked_share_per_year',
    area_median_text: "The area's middle is 26%" })],
}
const P = {
  slug: 'godrej-ivara-upper-kharadi', name: 'GODREJ IVARA', marketed_name: 'Godrej Ivara', regno: REGNO, promoter: 'GODREJ PROPERTIES LIMITED',
  pincode: '412207', area: { key: 'upper_kharadi', slug: 'upper-kharadi', name: 'Upper Kharadi' }, pune_place: { key: 'upper_kharadi', name: 'Upper Kharadi' },
  completion_now: '2032-08-16', completion_at_registration: '2032-08-16', units_total: 2792, units_booked: 489, details_read_at: '2026-12-15',
  details: { towers: 11, max_floors: 38, units_total: 2792, units_residential: 2792, units_other: 0, registered_on: '2024-02-21' },
  listed_or_updated: '2026-12-01', maharera_url: null, paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  maharera_land: LAND, compare_stars: STARS,
  cautions: [{ key: 'dense', text: 'Dense: ask how many homes share each lift.', source: 'rera' }],
} as unknown as RegisterProject

const RESEARCH: ProjectResearch = {
  slug: 'x', place: 'upper-kharadi', pinned: true, changes: [], blocks: {
    being_built: { sources: [], updated: '2026-12-01', within_km: 2, projects: 34, homes: 9000, due_from: 2027, due_to: 2031, biggest: [] },
    schools: { sources: [], updated: '2026-12-01', page_ready: true, total_within_km: { km: 3, count: 8, by_board: { CBSE: 5, State: 3 } },
      schools: [{ name: 'Podar International', board: 'CBSE', km: 1.2 }, { name: 'City School', board: 'State', km: 2 }] },
  },
}

const docOf = (html: string) => new DOMParser().parseFromString(html, 'text/html')
const serverPage = () => docOf(renderToStaticMarkup(
  <RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} around={{ project: RESEARCH, pages: { schools: false, commute: false, rent: false } }} />))

describe('folds on the project page', () => {
  it('puts the MahaRERA record in one closed <details> with its facts inside and a summary above them', () => {
    const doc = serverPage()
    const record = doc.querySelector('[data-testid="record"]')!
    expect(record.tagName).toBe('DETAILS')
    expect(record.hasAttribute('open')).toBe(false)
    expect(record.querySelector('summary h2')?.textContent).toBe('MahaRERA record')
    expect(record.querySelector('summary [data-testid="fold-summary"]')?.textContent).toBe('Completion date not moved by the builder. 1 registration, first filed 21 Feb 2024')
    // what Google must still read: the possession text and the land figures, inside the fold
    const body = record.textContent ?? ''
    expect(body).toContain('Completion date filed with MahaRERA')
    expect(body).toContain('52,104.74 m² (12.88 acres)')
    expect(body).toContain('Homes booked')
    expect(record.querySelector('[data-testid="land-open-space"]')).not.toBeNull()
  })

  it('folds the comparison on its own with the measure and the area middle in the summary', () => {
    const doc = serverPage()
    const fold = doc.querySelector('[data-testid="compare-stars"]')!
    expect(fold.tagName).toBe('DETAILS')
    expect(fold.querySelector('[data-testid="fold-summary"]')?.textContent).toBe("Selling pace 24% a year; The area's middle is 26%")
    expect(fold.querySelectorAll('[data-testid="compare-row"]')).toHaveLength(1)
    expect(fold.nextElementSibling).toBe(doc.querySelector('[data-testid="record"]'))
  })

  it('never folds "Check before you book"', () => {
    const doc = serverPage()
    const cautions = doc.querySelector('[data-testid="cautions"]')!
    expect(cautions.textContent).toContain('Dense: ask how many homes share each lift.')
    expect(cautions.closest('details')).toBeNull()
  })

  it('folds being built and schools, each with its count above and its list inside', () => {
    const doc = serverPage()
    const built = doc.querySelector('[data-testid="research-being-built"]')!.closest('details')!
    expect(built.querySelector('summary [data-testid="fold-summary"]')?.textContent).toBe('34 projects being built within 2 km')
    expect(built.textContent).toContain('34 projects with 9,000 homes being built within 2 km')
    const schools = doc.querySelector('[data-testid="research-schools"]')!.closest('details')!
    expect(schools.querySelector('summary [data-testid="fold-summary"]')?.textContent).toBe('5 CBSE schools within 3 km')
    expect(schools.textContent).toContain('Podar International')
    expect(schools.hasAttribute('open')).toBe(false)
    // the fold carries the heading: the block does not say it twice
    expect(schools.querySelectorAll('h3')).toHaveLength(1)
  })

  it('keeps the air fold\'s month in its title, which the block\'s own heading used to say', () => {
    const air = { sources: [], updated: '2026-12-01', station: 'Hadapsar', km: 3, month: '2026-11', pm25: { mean: 18, days: 25, standard_24h: 60 } }
    const doc = docOf(renderToStaticMarkup(<AroundProject research={{ ...RESEARCH, blocks: { air } }} name="X" placeName="Kharadi" />))
    expect(doc.querySelector('details summary h3')?.textContent).toBe('Air in November 2026')
    expect(doc.querySelector('[data-testid="fold-summary"]')?.textContent).toBe('PM2.5 18 µg/m³ at Hadapsar')
    expect(doc.querySelector('details')?.textContent).toContain('18 µg/m³')
  })

  it('leaves out a fold for a measure the project has none of', () => {
    const html = renderToStaticMarkup(<AroundProject research={{ ...RESEARCH, blocks: { schools: RESEARCH.blocks.schools } }} name="X" placeName="Kharadi" />)
    const doc = docOf(html)
    expect(doc.querySelectorAll('details')).toHaveLength(1)
    expect(doc.querySelector('[data-testid="research-being-built"]')).toBeNull()
  })

  it('says the registrations of a whole project and a moved date in the record summary', () => {
    const whole = { ...P, project: { registrations: 4, regnos: ['a', 'b', 'c', 'd'], units_total: 1, units_counted: 4, units_booked: 1, booked_of: 1,
      booked_counted: 4, completion_first: '2030-01-01', completion_last: '2032-08-16', completion_passed: false }, towers: [
      { regno: 'a', name: 'A', completion_now: null, completion_at_registration: null, units_total: null, units_booked: null, registered_on: '2023-11-03', maharera_url: null }] } as unknown as RegisterProject
    expect(recordSummary(whole)).toBe("Main registration's completion date not moved by the builder. 4 registrations, first filed 3 Nov 2023")
    expect(recordSummary({ ...P, completion_now: '2033-02-16' } as RegisterProject)).toBe('Completion date moved later. 1 registration, first filed 21 Feb 2024')
  })

  it('says the comparison as an answer: faster, slower or as fast as the middle project, from the row\'s own words', () => {
    const pace = (mine: number, middle: number) => compareSummary({ ...STARS, place: 'Chakan', rows: [row({ key: 'selling_pace', label: 'Selling pace',
      rule: 'booked_share_per_year', value_text: `${mine}% of its homes booked a year (80 of 212 so far)`, area_median_text: `The middle Chakan project: ${middle}% a year` })] })
    expect(pace(12, 12)).toBe('Selling as fast as the middle Chakan project: 12% of homes booked a year')
    expect(pace(24, 12)).toBe('Selling faster than the middle Chakan project: 24% of homes booked a year, against 12%')
    expect(pace(5, 12)).toBe('Selling slower than the middle Chakan project: 5% of homes booked a year, against 12%')
  })

  it('gives every fold a bar that names what opens, and "Hide" for when it is open', () => {
    const doc = serverPage()
    const bar = (id: string) => doc.querySelector(`[data-testid="${id}"] > summary [data-testid="fold-bar"]`)?.textContent
    expect(bar('record')).toBe('See the full record ⌄Hide ⌃')
    expect(bar('compare-stars')).toContain('See the comparison')
    for (const x of doc.querySelectorAll('[data-testid="fold-summary"]')) expect(x.closest('summary')!.querySelector('[data-testid="fold-bar"]')).not.toBeNull()
  })

  it('puts "Check before you book" right under "In short", before the prices and the record', () => {
    const doc = serverPage()
    const after = (a: string, b: string) => !!(doc.querySelector(a)!.compareDocumentPosition(doc.querySelector(b)!) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(after('[data-testid="project-points"]', '[data-testid="cautions"]')).toBe(true)
    expect(after('[data-testid="cautions"]', '[data-testid="prefer-a-call"]')).toBe(true)
    expect(after('[data-testid="cautions"]', '#project-record')).toBe(true)
  })

  it('writes no summary for a comparison with no figure', () => {
    expect(compareSummary({ ...STARS, rows: [row({ key: 'room', label: 'Room', value_text: null })] })).toBeNull()
  })
})
