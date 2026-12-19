/** How "How it compares" on a project page is worked out, in the words the About page says it once (/about#how-we-compare); each
 *  project page carries one line and a link here, not its own copy (2026-12-16). Mirrors backend areastats/stars.py. */
import { COMPARE_MIN, COMPARE_MIN_HOMES, PACE_MIN_MONTHS } from '@shared/site/definitions'

export const COMPARE_PATH = '/about#how-we-compare'

export const COMPARE_HOW = 'Each row puts a project beside the other projects in its place on MahaRERA, on one measure. We sort them and '
  + 'split them into five equal groups: the top fifth gets five stars, the bottom fifth one. Projects tied on a figure share the '
  + `better place. The same rule for every project, including the ones we sell. With fewer than ${COMPARE_MIN} projects to compare we `
  + 'show the figure and no stars. No stars are given for a project as a whole, and none for price, build quality, legal title or water: we have '
  + 'no record we can check for those. These are comparisons of MahaRERA figures, not reviews.'

/** The five measures, each in one sentence: what is compared and which way is ahead. */
export const COMPARE_MEASURES: { name: string; how: string }[] = [
  { name: 'Open space a home', how: "The recreational open space on the project's MahaRERA land sheet, divided by its homes. More is ahead." },
  { name: 'Room', how: 'Homes an acre of land, from the same sheet. Fewer is ahead.' },
  { name: 'Date kept', how: "How many months the builder moved the completion date filed at registration, net of MahaRERA's August 2026 "
    + 'order for most projects. Fewer is ahead. Projects registered under a year ago are not compared.' },
  { name: 'Selling pace', how: "The share of homes booked a year since registration, from the builder's own quarterly counts; a project "
    + `registered under ${PACE_MIN_MONTHS} months counts as ${PACE_MIN_MONTHS} months old. Faster is ahead. A project of fewer than `
    + `${COMPARE_MIN_HOMES} homes shows its count and is not compared: one sale would move its share too far.` },
  { name: "Builder's record", how: "The share of the builder's Pune projects with both dates that kept their completion date, beside the "
    + 'other builders with projects in the same place. More is ahead.' },
]
