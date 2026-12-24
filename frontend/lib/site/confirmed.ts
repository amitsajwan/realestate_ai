import type { ProjectProfile } from './profile'
import type { RegisterProject } from './register'

/** What a page may state of facts read outside MahaRERA, in one place for the page, its title and its lists. */

type Size = NonNullable<RegisterProject['home_sizes']>[number]

/** A size the page may state: from the builder's site or two sites that agree (rule 9), and with its kind of area, since carpet
 *  and saleable differ by 30-40% and a bare number misleads by that much. One site's size, or one whose kind no site states, stays
 *  on the record only (outside review of Godrej Ivara, 2026-11-20: "875 to 1,250 sq ft, area kind not stated (not yet confirmed)"
 *  under a price sheet giving 890 to 1,234). The backend (pages.view) sends only these from then on. */
export const confirmedSize = (x: Size) => !x.one_site && !!x.kind && !/not stated/i.test(x.kind)

/** A highlight the page may state: from the builder's own site, or two sites that say it (rule 9 of docs/plan/seo-system.md). One
 *  property site's word stays on the record but not on the page: "(not yet confirmed)" beside an amenity read as an unfinished page
 *  and undercut the facts around it (outside review of Godrej Ivara, 2026-11-20). The backend (profile.public) sends only these
 *  from then on; this keeps a page cached before that honest too. */
export const confirmedHighlight = (h: ProjectProfile['highlights'][number]) => h.official || h.sources.length >= 2
