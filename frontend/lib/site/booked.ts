/**
 * The one way a card says how a project sells (audit 2026-12-11, P0): homes still open first, then booked of all and the share.
 * The counts are the whole project's when the card stands for several registrations (backend pages.card_counts, CLAUDE.md
 * rule 11). A missing count is left out, never guessed; a launch with nothing booked yet says booking just opened, since
 * "0 of 137 booked" reads as nobody wanting it.
 */
export interface BookedInput {
  units_total?: number | null
  units_booked?: number | null
  units_open?: number | null
  stage?: string | null
}

export interface Booked {
  /** 0 to 100, for the bar; null when there is no bar to draw */
  pct: number | null
  /** "426 homes open · 94 of 520 booked (18%)" */
  text: string
  /** "426 of 520 open · 18% booked", for a narrow card */
  short: string
}

const n = (x: number) => x.toLocaleString('en-IN')

/** The share booked as a whole number, 100 only when every home is: 545 of 546 rounds to 100, and Pristine Allure's card said
 *  "100% booked" beside "1 of 546 open" (2026-12-27). */
export const bookedPct = (booked: number, of: number): number =>
  booked >= of ? 100 : Math.min(99, Math.round((100 * booked) / of))

export function booked(r: BookedInput): Booked | null {
  const total = r.units_total
  if (!total) return null
  if (r.units_booked == null) return { pct: null, text: `${n(total)} homes`, short: `${n(total)} homes` }
  if (r.stage === 'new-launch' && r.units_booked === 0) {
    const text = `${n(total)} homes · booking just opened`
    return { pct: null, text, short: text }
  }
  const pct = bookedPct(r.units_booked, total)
  const open = r.units_open ?? Math.max(0, total - r.units_booked)
  return {
    pct,
    text: `${n(open)} homes open · ${n(r.units_booked)} of ${n(total)} booked (${pct}%)`,
    short: `${n(open)} of ${n(total)} open · ${pct}% booked`,
  }
}
