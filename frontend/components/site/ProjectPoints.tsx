import { longDay, pointsOf } from '@/lib/site/register'
import type { BookedDated, RegisterProject } from '@/lib/site/register'

const numbers = (s: string): string[] => s.match(/\d[\d,.]*/g)?.map((x) => x.replace(/[,.]+$/, '').replace(/,/g, '')) ?? []

/** True when a point's sentence already says every number its label does ("0 of 523 homes booked: None of the 523 units have been
 *  booked"): the label then only repeats it, a pattern that read as machine-written (2026-11-20), so the sentence stands alone. A
 *  label with no number, or one whose number the sentence leaves out, still leads. */
export function labelRepeats(label: string, text: string): boolean {
  const own = numbers(label)
  if (!own.length) return false
  const said = new Set(numbers(text))
  if (/\b(none|no)\b/i.test(text)) said.add('0')   // "None of the 523" says the label's 0
  return own.every((x) => said.has(x))
}

/** The dated line under the heading: the day we read MahaRERA, and how old the homes-booked count is, since it is the builder's
 *  quarterly filing (owner 2026-12-11: "As of 11 Dec 2026, from MahaRERA" sat over a count unchanged since 16 Nov). */
export function pointsAsOf(read: string | null | undefined, booked?: BookedDated | null): string {
  const first = read ? `Read on MahaRERA on ${longDay(read)}, with the sources below.` : 'From MahaRERA and the sources below.'
  if (!booked) return first
  // a reader took "55% booked" as today's figure (owner 2026-12-11): builders file the count once a quarter, so say how old it is
  // and that bookings since the last filing are missing from it
  const since = booked.changed ? `it last changed on ${longDay(booked.on)}` : `it has not changed since ${longDay(booked.on)}`
  return `${first} Homes booked is the builder's own count, filed with MahaRERA once a quarter: ${since}, so homes booked after `
    + 'their last filing are not in it yet.'
}

/** The most points the opening block shows (spec Part 3, 2026-12-18): two blocks of up to six points ("Avasetu's read" over "What
 *  stands out") pushed the prices below the photos and videos, so one block keeps three, the land sheet's point among them when
 *  there is one. */
export const POINTS_SHOWN = 3

/** The points the opening block keeps: the first ones, with the land sheet's point in place of the last when it would fall off. */
export function shownPoints<T extends { land?: boolean }>(all: T[]): T[] {
  if (all.length <= POINTS_SHOWN) return all
  const land = all.find((x) => x.land)
  const rest = all.filter((x) => x !== land)
  return land ? [...rest.slice(0, POINTS_SHOWN - 1), land] : rest.slice(0, POINTS_SHOWN)
}

/** The one opening block: Avasetu's read as its lead line, then at most three points picked from the stored fact sheet, under one
 *  dated line. Both kinds of project page open with it. `booked`: the whole project's booked-count date (homesOf(p).dated, rule 11).
 *  `compareLink`: the page shows "How it compares", so the land sheet's point ends with a link to it. */
export default function ProjectPoints({ p, updated, booked, compareLink = false }: { p: Pick<RegisterProject, 'points' | 'regno' | 'details_read_at' | 'read' | 'maharera_land'> & Partial<RegisterProject>; updated?: string | null; booked?: BookedDated | null; compareLink?: boolean }) {
  // the model's points, and the land sheet's in place of any of theirs on land or open space (lib/site/register pointsOf)
  const points = shownPoints(pointsOf(p))
  if (!points.length) return null
  return (
    <section className="max-w-4xl rounded-2xl bg-[#0f2340] px-4 py-4 text-white sm:px-5" aria-labelledby="points-title" data-testid="project-points">
      {/* the navy "In short" box of the phone page (step 3): at most three points, a sentence each with its number; the dated
          line under it says how old the figures are */}
      <h2 id="points-title" className="text-lg font-semibold text-amber-300">In short</h2>
      {p.read?.text && (
        <p className="mt-2 text-base leading-relaxed text-white" data-testid="avasetu-read">
          <strong className="font-semibold">Avasetu&apos;s read</strong>
          <span className="text-sm font-normal text-slate-300"> (from MahaRERA data{p.read.on ? `, ${longDay(p.read.on)}` : ''})</span>: {p.read.text}
        </p>
      )}
      <ul className="mt-2 list-disc space-y-1.5 pl-5 marker:text-amber-300">
        {points.map((x) => (
          <li key={x.label} className="text-[15px] leading-relaxed text-white">
            {labelRepeats(x.label, x.text) ? x.text : <><strong className="font-semibold">{x.label}:</strong> {x.text}</>}
            {compareLink && x.land && <> <a href="#how-it-compares" className="font-semibold text-amber-300 underline underline-offset-2">How it compares</a></>}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs text-slate-300" data-testid="points-asof">
        {pointsAsOf(p.details_read_at, booked)}
      </p>
      {updated && <p className="mt-1 text-xs text-slate-300" data-testid="updated">Updated {longDay(updated)}</p>}
    </section>
  )
}

type Size = NonNullable<RegisterProject['home_sizes']>[number]

/** A size the page may state: from the builder's site or two sites that agree (rule 9), and with its kind of area, since carpet
 *  and saleable differ by 30-40% and a bare number misleads by that much. One site's size, or one whose kind no site states, stays
 *  on the record only (outside review of Godrej Ivara, 2026-11-20: "875 to 1,250 sq ft, area kind not stated (not yet confirmed)"
 *  under a price sheet giving 890 to 1,234). The backend (pages.view) sends only these from then on. */
export const confirmedSize = (x: Size) => !x.one_site && !!x.kind && !/not stated/i.test(x.kind)

/** Each kind of home's size as the builder's site or two sites state it, always with its kind of area. `help` is who confirms a
 *  size (lib/site/sellerHelp). */
export function HomeSizes({ sizes: all, help }: { sizes?: RegisterProject['home_sizes']; name: string; help?: string | null }) {
  const sizes = (all ?? []).filter(confirmedSize)
  if (!sizes.length) return null
  return (
    <section aria-labelledby="sizes-title" data-testid="home-sizes">
      <h2 id="sizes-title" className="text-xl font-bold">Flat sizes</h2>
      <ul className="mt-3 list-none space-y-1 p-0">
        {sizes.map((x) => (
          <li key={x.bhk} className="text-slate-800">
            <strong className="font-semibold">{x.bhk}:</strong> {x.low === x.high ? `${x.low.toLocaleString('en-IN')} sq ft` : `${x.low.toLocaleString('en-IN')} to ${x.high.toLocaleString('en-IN')} sq ft`}, {x.kind}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-sm text-slate-600" data-testid="sizes-note">
        Your agreement for sale states the final carpet area.
        {help && <> <a href="#enquire" className="font-semibold text-[#0f2340] underline underline-offset-2">{help}</a></>}
      </p>
    </section>
  )
}
