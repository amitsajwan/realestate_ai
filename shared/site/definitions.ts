/** What our page words mean, defined once (docs/plan/page-facts.md, "Definitions"). The backend's copy is
 *  backend/app/core/definitions.py; backend/tests/test_definitions.py fails when a value here differs from it. Change both
 *  together, in the same commit. Plain values only: the test reads this file with a pattern, not with a TypeScript parser. */

// --- dates
/** "new launch": registered with MahaRERA in the last year, on lists, cards and stage groups alike */
export const LAUNCH_DAYS = 365
/** "possession soon": the filed completion date falls within this from today */
export const SOON_DAYS = 365
/** "finished more than a year ago": the filed completion date passed longer ago than this */
export const OLD_AFTER_DAYS = 365
/** "ready to move" lists: the filed completion date passed within this (and homes are still open) */
export const READY_DAYS = 1095
/** "moved its date": filed completion 3 months or more later than at registration, net of MahaRERA's 2026 blanket extension */
export const MOVED_MIN_MONTHS = 3
/** a reel's "big delay": a different, stricter story, never said as "moved its date" */
export const BIG_MOVE_MONTHS = 6
/** projects with both dates a place needs before its pages say how many moved theirs */
export const MIN_TO_SAY_MOVED = 5

// --- homes
/** homes not booked a project needs to be on a "you can still buy" list */
export const OPEN_MIN = 10

// --- prices
/** a published price older than this is not shown */
export const PRICE_FRESH_DAYS = 45
/** Every published price is all inclusive: the one sentence that says what a price holds, wherever a page talks about it. */
export const PRICE_BASIS_NOTE = 'Prices are all inclusive: GST, stamp duty and registration are added where a site quotes a price before taxes. Parking and club house charges are extra: ask the builder for the full cost sheet.'

// --- comparing projects ("How it compares")
/** other projects in the area with a figure before a project is set beside them; fewer gives the figure alone, never 0 stars */
export const COMPARE_MIN = 8
/** selling pace counts a project at least this many months old */
export const PACE_MIN_MONTHS = 6
/** homes (the whole project's) before its share booked and selling pace are set beside other projects; fewer says the count alone */
export const COMPARE_MIN_HOMES = 20

// --- MahaRERA records shown
/** show MahaRERA's public complaint counts; names and complaint text are never read or shown */
export const COMPLAINTS_SHOWN = true
