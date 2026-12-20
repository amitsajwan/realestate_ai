// "How it compares" and MahaRERA's land sheet on a project page (docs/plan/maharera-sheets.md, 2026-12-16). The stars are a
// picture of a sentence: the text carries the meaning, the page never calls them a rating, and no rating markup goes to Google.
import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { registerProjectJsonLd } from '@/lib/site/projectSeo'
import { complaintsOf, landPoint, pointsOf, projectFaq, roadsOf, roadsText, starSentence } from '@/lib/site/register'
import type { CompareStar, CompareStars, MahaReraLand, RegisterProject } from '@/lib/site/register'
import { COMPARE_HOW } from '@/lib/site/compareRules'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const REGNO = 'PR1260002502426'
// Godrej Ivara's land sheet as the backend sends it (one registration)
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
  rows: [
    row({ key: 'open_space', label: 'Open space a home', stars: 2, value: 1.9, value_text: '1.9 m² (21 sq ft)', better_than: 6, area_median_text: 'The middle Upper Kharadi project: 2.4 m² a home.' }),
    row({ key: 'room', label: 'Room', stars: null, value: 217, value_text: '217 homes an acre', rule: 'homes_per_acre', better: 'lower', peers: 5, better_than: 2, reason: 'few_projects' }),
    row({ key: 'date_kept', label: 'Date kept', stars: 5, value: 0, value_text: 'Not moved', rule: 'months_moved', better: 'lower', better_than: 0, same_as: 9 }),
    row({ key: 'selling_pace', label: 'Selling pace', stars: 3, value: 0.04, value_text: '4% of homes a year', rule: 'booked_share_per_year', better_than: 11 }),
    row({ key: 'builder_record', label: "Builder's record", stars: null, value: null, value_text: null, rule: 'builder_kept_share', reason: 'no_figure' }),
  ],
}

const P: RegisterProject = {
  slug: 'godrej-ivara-upper-kharadi', name: 'GODREJ IVARA', marketed_name: 'Godrej Ivara', regno: REGNO, promoter: 'GODREJ PROPERTIES LIMITED',
  pincode: '412207', area: { key: 'upper_kharadi', slug: 'upper-kharadi', name: 'Upper Kharadi' }, pune_place: { key: 'upper_kharadi', name: 'Upper Kharadi' },
  completion_now: '2032-12-16', completion_at_registration: '2032-08-16', units_total: 2792, units_booked: 489, details_read_at: '2026-12-15',
  listed_or_updated: '2026-12-01', maharera_url: null, paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  area_compare: { place: 'Upper Kharadi', booked: { pct: 18, area_pct: 30, projects: 20 }, moved: null },
  points: [{ label: 'Bookings', text: '489 of 2,792 homes are booked.' }, { label: 'Density', text: 'About 217 homes per acre.', facts: ['homes_per_acre'] }],
  maharera_land: LAND, compare_stars: STARS,
  roads: { scope: 'project', regno: REGNO, read_on: '2026-12-10', rows: [{ side: 'West', width_m: 6 }, { side: 'East', width_m: 15 }] },
  complaints: { scope: 'project', count: 3, decided: 1, heard: 2, other: 0, read_on: '2026-12-15', booked: 489 },
} as RegisterProject

const page = (p: Partial<RegisterProject> = {}) => render(<RegisterProjectPage p={{ ...P, ...p } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)

describe('How it compares', () => {
  it('leads the MahaRERA record in place of the area comparison, and the nav links to it', () => {
    const { container } = page()
    const block = screen.getByTestId('compare-stars')
    expect(within(block).getByRole('heading', { level: 2 })).toHaveTextContent('How it compares with other Upper Kharadi projects')
    expect(screen.queryByTestId('area-compare')).toBeNull()
    const record = screen.getByTestId('record')
    // a fold of its own, right before the record's (step 2 of the phone page): its one-line summary shows while it is closed
    expect(block.nextElementSibling).toBe(record)
    expect(block.tagName).toBe('DETAILS')
    expect(within(block).getByTestId('fold-summary')).toHaveTextContent(/\S/)
    // the section bar is five items at most (step 3): the comparison is reached from the "In short" box and sits right before the record
    expect(container.querySelector('nav[aria-label="Project sections"] a[href="#project-record"]')).not.toBeNull()
    expect(within(block).getByRole('link', { name: 'How we compare' }).getAttribute('href')).toBe('/about#how-we-compare')
    expect(block).toHaveTextContent('Compared on 15 Dec 2026 among Upper Kharadi projects in our MahaRERA register.')
  })

  it('says each position in words beside a hidden meter, and leaves out a row with no figure', () => {
    page()
    const rows = screen.getAllByTestId('compare-row')
    expect(rows.map((r) => r.getAttribute('data-key'))).toEqual(['open_space', 'room', 'date_kept', 'selling_pace'])
    expect(rows[0]).toHaveTextContent('More than 6 of 22 other Upper Kharadi projects with a MahaRERA land sheet.')
    expect(rows[0].querySelector('svg')?.getAttribute('aria-hidden')).toBe('true')
    expect(rows[0].querySelector('svg')?.getAttribute('data-filled')).toBe('2')
    expect(rows[2]).toHaveTextContent("The builder has not moved it since registration (MahaRERA's extension for all projects is not counted), like 9 of 22 other Upper Kharadi projects being built.")
    expect(rows[3]).toHaveTextContent('Faster than 11 of 22 other Upper Kharadi projects.')
  })

  it('shows the figure and no stars with too few projects to compare, never zero stars', () => {
    page()
    const room = screen.getAllByTestId('compare-row')[1]
    expect(room).toHaveTextContent('217 homes an acre')
    expect(room).toHaveTextContent('Not enough projects to compare yet')
    expect(room.querySelector('svg')).toBeNull()
    expect(room).not.toHaveTextContent(/of 5 other/)
  })

  it('is hidden with no row that has stars, and the area comparison shows as before', () => {
    page({ compare_stars: { ...STARS, rows: STARS.rows.map((r) => ({ ...r, stars: null, reason: 'few_projects' as const })) } })
    expect(screen.queryByTestId('compare-stars')).toBeNull()
    expect(screen.getByTestId('area-compare')).toBeInTheDocument()
    expect(document.querySelector('a[href="#how-it-compares"]')).toBeNull()
  })

  it('never says rating, score, out of 5 or a judgement, nor uses the star character', () => {
    const { container } = page()
    const html = container.innerHTML
    expect(html).not.toMatch(/\brat(ing|ed)\b|\bscore\b|\bout of 5\b|\/5\b|★|risky|\bbad\b|good deal/i)
  })

  it('sends no rating or review markup, only the filed land figures', () => {
    const ld = JSON.stringify(registerProjectJsonLd({ p: P, siteUrl: 'https://avasetu.in', faq: projectFaq(P) }))
    expect(ld).not.toMatch(/AggregateRating|Review|Rating|ratingValue|starRating/)
    expect(ld).toContain('{"@type":"PropertyValue","name":"Land area (MahaRERA)","value":52104.74,"unitCode":"MTK"}')
    expect(ld).toContain('"name":"Homes an acre","value":217,"unitText":"homes per acre"')
    expect(ld).toContain('"name":"Planning authority","value":"Pune Metropolitan Region Development Authority"')
  })

  it('words the lowest place and ties plainly', () => {
    const r = row({ key: 'selling_pace', label: 'Selling pace', better_than: 0, same_as: 0 })
    expect(starSentence(r, 'Wagholi')).toBe('Slower than the 22 other Wagholi projects.')
    expect(starSentence({ ...r, same_as: 3 }, 'Wagholi')).toBe('The same as 3 of 22 other Wagholi projects.')
    expect(starSentence({ ...r, key: 'builder_record', better_than: 4, same_as: 2 }, 'Wagholi')).toBe('More than 4 of 22 builders with projects in Wagholi, and the same as 2.')
  })

  it('the About page says the one rule, without calling it a rating or a score', () => {
    expect(COMPARE_HOW).toContain('Projects tied on a figure share the better place')
    expect(COMPARE_HOW).not.toMatch(/\brating\b|\bscore\b/i)
  })
})

describe('Land and open space', () => {
  it('sits inside the record, which now follows the cautions (they are never folded), with MahaRERA figures', () => {
    page({ cautions: [{ key: 'dense', text: 'Dense.', source: 'rera' }] })
    const land = screen.getByTestId('land-open-space')
    expect(screen.getByTestId('cautions').compareDocumentPosition(land) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByTestId('cautions').closest('details')).toBeNull()
    expect(land).toHaveTextContent('52,104.74 m² (12.88 acres)')
    expect(land).toHaveTextContent('Part of an approved layout of 53,171 m².')
    expect(land).toHaveTextContent('10.2% of the land; 1.9 m² (21 sq ft) a home.')
    expect(land).toHaveTextContent('2,792 homes on 12.88 acres.')
    expect(land).toHaveTextContent('6.19 times the land.')
    expect(land).toHaveTextContent('PMRDA')
    expect(screen.queryByTestId('land-scope')).toBeNull()   // one registration: no scope line
  })

  it('names its registration when only one of the project\'s registrations has a sheet', () => {
    page({ maharera_land: { ...LAND, scope: 'registration', registrations: 3, with_sheet: 1 } })
    expect(screen.getByTestId('land-scope')).toHaveTextContent(`For registration ${REGNO}, one of the project's 3.`)
  })

  it('gives the land point for Ivara in place of the model\'s density point', () => {
    expect(landPoint(P)?.text).toBe('1.9 m² (21 sq ft) of recreational open space a home and 217 homes an acre, 2,792 homes on 12.88 acres.')
    expect(pointsOf(P).map((x) => x.label)).toEqual(['18% of homes booked', 'Land, as filed on MahaRERA'])
    page()
    const points = screen.getByTestId('project-points')
    expect(points).toHaveTextContent('Land, as filed on MahaRERA: 1.9 m² (21 sq ft)')
    expect(within(points).getByRole('link', { name: 'How it compares' }).getAttribute('href')).toBe('#how-it-compares')
  })

  it('asks the open space question only with open space filed', () => {
    const q = (p: RegisterProject) => projectFaq(p).find((f) => /open space/.test(f.q))
    expect(q(P)?.a).toBe("Godrej Ivara's layout has 5,322.46 m² (57,290 sq ft) of recreational open space, as filed with MahaRERA for "
      + `${REGNO}: 10.2% of 12.88 acres of land, or 1.9 m² (21 sq ft) a home for its 2,792 homes. Read by Avasetu from MahaRERA on 10 Dec 2026.`)
    expect(q({ ...P, maharera_land: { ...LAND, open_space_sqm: null } } as RegisterProject)).toBeUndefined()
    expect(q({ ...P, maharera_land: null } as RegisterProject)).toBeUndefined()
  })
})

describe('roads and complaints', () => {
  it('lists the roads at the plot widest first', () => {
    expect(roadsText(roadsOf(P)!)).toBe('15 m road on the east, 6 m road on the west')
    page()
    expect(screen.getByTestId('plot-roads')).toHaveTextContent('Roads at the plot15 m road on the east, 6 m road on the west')
    expect(screen.getByTestId('plot-roads')).not.toHaveTextContent(/approach/i)
  })

  it('shows complaint counts without case details', () => {
    expect(complaintsOf(P)).toEqual(P.complaints)
    page()
    expect(screen.getByTestId('complaints')).toHaveTextContent('3')
    expect(screen.getByTestId('complaints')).not.toHaveTextContent('CC1')
  })

  it('does not treat combined mixed-use bookings as home bookings in the FAQ', () => {
    const mixed = { ...P, units_total: 403, units_booked: null, homes: true, mixed_use: true,
      mixed_unit_bookings: { scope: 'registration' as const, units_total: 607, units_counted: 1, units_booked: 209,
        booked_of: 607, booked_counted: 1, registrations: 1, read_on: '2026-12-17' },
      details: { towers: 1, max_floors: 20, units_total: 607, units_residential: 403, units_other: 204,
        booked_pct: 34, registered_on: '2024-01-01', completion_moved_months: 0 } }
    const booked = projectFaq(mixed).find((x) => /booked/.test(x.q))
    expect(booked?.a).toContain('209 of 607 combined units booked')
    expect(booked?.a).toContain('home-only bookings are not separated')
    expect(booked?.a).not.toContain('209 of 403 homes')
  })
})
