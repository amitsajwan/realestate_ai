/** Buying a home in Pune from abroad (app/nri; owner 2027-01-02: his partner wants more NRI leads, and asked how we earn their
 *  trust and what we do for them from start to finish).
 *
 *  The page says only what is true today. It offers no video visit, renting or home management, because nobody has agreed to do
 *  them, and it names what Avasetu does not do. A rule of law here carries its source below; when a rule changes, change the
 *  words and RULES_READ together. */
import type { FacetRow } from './facets'
import { STAMP_DUTY_PATH } from './stampDuty'

export const NRI_PATH = '/nri'
export { STAMP_DUTY_PATH }

/** The day the rules below were last read at their sources. */
export const RULES_READ = '2027-01-02'

export const NRI_SOURCES: { label: string; href: string }[] = [
  { label: 'Reserve Bank of India: questions on property bought by NRIs and OCIs (updated 6 April 2023)', href: 'https://www.rbi.org.in/scripts/FAQView.aspx?Id=117' },
  { label: 'Reserve Bank of India: borrowing and lending rules, home loans to NRIs and OCIs (2018)', href: 'https://rbidocs.rbi.org.in/rdocs/notification/PDFs/BORO17122018141D6FF9D78A4F3BBB96BC74A6C11945.PDF' },
]

/** What an enquiry from this page says it is about, so the team knows the buyer lives abroad even on an Indian number. */
export const NRI_TOPIC = 'buying a home from outside India'
export const NRI_WHATSAPP_MESSAGE = 'Hi, I live outside India and want to buy a home in Pune.'

export const NRI_FAQ: { q: string; a: string }[] = [
  {
    q: 'Can an NRI or OCI cardholder buy a flat in Pune?',
    a: 'Yes. The Reserve Bank of India lets NRIs and OCI cardholders buy homes and commercial property in India. Agricultural land, farmhouses and plantation property are the exceptions.',
  },
  {
    q: 'Can an NRI get a home loan in India?',
    a: 'Banks in India are allowed to lend rupees to NRIs and OCI cardholders for a home. Each bank sets its own terms, so ask before you book.',
  },
  {
    q: 'Do I have to be in India to buy?',
    a: 'Not for every step. Someone you trust can sign and register for you under a power of attorney. Have a property lawyer draw it up, because a paper signed abroad needs further steps before it can be used in India.',
  },
]

/** The launches the page shows: one from each area's own new-launch list (registered with MahaRERA in the last 12 months,
 *  newest first), preferring the newest with a published price, since many are registered before any price is out; areas with
 *  the newer registration come first. Nothing is ranked as a better buy: we promise no returns. */
export function pickLaunches(lists: (FacetRow[] | null | undefined)[], max = 8): FacetRow[] {
  const seen = new Set<string>()
  const picked: FacetRow[] = []
  for (const rows of lists) {
    const open = (rows ?? []).filter((r) => !seen.has(r.slug) && r.stage !== 'ready')
    const row = open.find((r) => !!r.price || !!r.sizes?.length) ?? open[0]
    if (row) {
      seen.add(row.slug)
      picked.push(row)
    }
  }
  return picked.sort((a, b) => (b.registered_on ?? '').localeCompare(a.registered_on ?? '')).slice(0, max)
}
