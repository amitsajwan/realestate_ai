// Two contradictions an outside review found on the Upper Kharadi lists (2026-12-11):
// - a Top list card said "completion date not moved by the builder" and, two lines below, "moved from Dec 2030": the 4 months
//   were MahaRERA's 2026 extension, which the sentence nets out and the card did not;
// - Majestique Towers East's line read "possession Dec 2022 · 0/616 booked" while its later phases run to Apr 2029.
import { dateMove } from '@/lib/site/facets'
import { projectSummary } from '@/lib/site/register'

describe('the date line under a list card', () => {
  it('says MahaRERA moved it when the 2026 extension is the whole change', () => {
    const m = dateMove({ completion_now: '2031-04-30', completion_at_registration: '2030-12-31', registered_on: '2026-04-01' })
    expect(m).toEqual({ text: "Dec 2030 at registration; MahaRERA's 2026 extension, not moved by the builder", moved: false })
  })

  it('says moved from when the builder moved it beyond the extension', () => {
    expect(dateMove({ completion_now: '2029-10-31', completion_at_registration: '2029-01-31', registered_on: '2024-12-01' }))
      .toEqual({ text: 'moved from Jan 2029', moved: true })
  })

  it('says moved from for a project registered after the extension', () => {
    expect(dateMove({ completion_now: '2031-04-30', completion_at_registration: '2030-12-31', registered_on: '2026-09-01' }))
      .toEqual({ text: 'moved from Dec 2030', moved: true })
  })

  it('says nothing when the month is the same or a date is missing', () => {
    expect(dateMove({ completion_now: '2030-12-31', completion_at_registration: '2030-12-15', registered_on: '2025-01-01' })).toBeNull()
    expect(dateMove({ completion_now: '2030-12-31', completion_at_registration: null, registered_on: '2025-01-01' })).toBeNull()
  })

  it('never calls a date brought earlier a move', () => {
    expect(dateMove({ completion_now: '2029-06-30', completion_at_registration: '2029-12-31', registered_on: '2025-01-01' }))
      .toEqual({ text: 'Dec 2029 at registration', moved: false })
  })
})

describe('the summary line under a project link', () => {
  it('says the whole span of a project in several registrations', () => {
    expect(projectSummary({ completion_now: '2022-12-31', possession_to: '2029-04-30', units_total: 616, units_booked: 40 }))
      .toBe('possession Dec 2022 to Apr 2029 · 40/616 booked')
  })

  it('says no bookings reported for a count of 0', () => {
    expect(projectSummary({ completion_now: '2029-04-30', units_total: 616, units_booked: 0 })).toBe('possession Apr 2029 · 616 homes, no bookings reported')
  })

  it('keeps the counts as they were otherwise', () => {
    expect(projectSummary({ promoter: 'GERA DEVELOPMENTS PVT LTD', completion_now: '2031-01-31', units_total: 973, units_booked: 219 }))
      .toMatch(/possession Jan 2031 · 219\/973 booked$/)
    expect(projectSummary({ completion_now: '2031-01-31', units_total: 973, units_booked: null })).toBe('possession Jan 2031 · 973 homes')
  })
})
