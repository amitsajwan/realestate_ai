"""What our page words mean, defined once (docs/plan/page-facts.md, "Definitions").

Why: the same word meant different things on different pages. "New launch" was 183 days on a place page's stage groups and 365
on its New launches list; "moved its date" was counted among every project on the place page and among projects still before
their filed date on the compare page; a price was "all inclusive" in a table and "taxes usually extra" two sections below it
(2026-12-12 review of Wagholi). Each page counted again from the raw records with its own constants and its own wording.

Every module that says one of these words to a buyer reads its threshold here, and the site reads the same values from
shared/site/definitions.ts. tests/test_definitions.py fails when the two differ. A page that needs a stricter threshold for a
different story (a reel about big delays) gets its own name here, so two numbers never pass for one.
"""

# --- dates -----------------------------------------------------------------------------------------------------------------

LAUNCH_DAYS = 365          # "new launch": registered with MahaRERA in the last year, on lists, cards and stage groups alike
SOON_DAYS = 365            # "possession soon": the filed completion date falls within this from today
OLD_AFTER_DAYS = 365       # "finished more than a year ago": the filed completion date passed longer ago than this
READY_DAYS = 3 * 365       # "ready to move" lists: the filed completion date passed within this (and homes are still open)
MOVED_MIN_MONTHS = 3       # "moved its date": the filed completion date is this many months or more later than at registration,
                           # net of MahaRERA's 2026 blanket extension; smaller shifts are paperwork
BIG_MOVE_MONTHS = 6        # a reel's "big delay": a different, stricter story, never said as "moved its date"
MIN_TO_SAY_MOVED = 5       # projects with both dates a place needs before its pages say how many moved theirs

# --- homes -----------------------------------------------------------------------------------------------------------------

OPEN_MIN = 10              # homes not booked a project needs to be on a "you can still buy" list; fewer is sold out or nearly

# --- prices ----------------------------------------------------------------------------------------------------------------

PRICE_FRESH_DAYS = 45      # a published price older than this is not shown
# Every published price is all inclusive (areastats.prices.public adds GST, stamp duty and registration once to a price quoted
# before taxes, 2026-12-11). The one sentence that says so, wherever a page talks about what a price holds.
PRICE_BASIS_NOTE = ("Prices are all inclusive: GST, stamp duty and registration are added where a site quotes a price before "
                    "taxes. Parking and club house charges are extra: ask the builder for the full cost sheet.")

# --- comparing projects ("How it compares", areastats.stars) --------------------------------------------------------------

COMPARE_MIN = 8            # other projects in the area with a figure before a project is set beside them: with 5 the middle swung
                           # with one project (Upper Kharadi has few); fewer gives the figure alone, never 0 stars
PACE_MIN_MONTHS = 6        # selling pace counts a project at least this old: a launch's first weeks would read as a race
COMPARE_MIN_HOMES = 20     # homes (the whole project's) before its share booked and selling pace are set beside other projects: with
                           # 3 homes one sale read as 33% booked and "faster than 170 of 201 Kothrud projects" (Alapshree, 2026-12-19),
                           # so a smaller project says its count alone and is left out of the others' comparisons too

# --- MahaRERA records shown --------------------------------------------------------------------------------------------------

COMPLAINTS_SHOWN = True    # show MahaRERA's public complaint counts; names and complaint text are never read or shown
