/** Buying a home in Pune from abroad (app/nri; owner 2027-01-02: his partner wants more NRI leads, and asked how we earn their
 *  trust and what we do for them from start to finish).
 *
 *  The page says only what is true today. It offers no video visit, renting or home management, because nobody has agreed to do
 *  them, and it names what Avasetu does not do. A rule of law here carries its source below; when a rule changes, change the
 *  words and RULES_READ together. */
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
    q: 'How does an NRI pay for a home in India?',
    a: 'Through a bank: money sent to India, or from an NRE, NRO or FCNR(B) account. The Reserve Bank says not to pay in foreign currency notes or travellers\' cheques.',
  },
  {
    q: 'Can an NRI get a home loan in India?',
    a: 'Banks in India are allowed to lend rupees to NRIs and OCI cardholders for a home. Each bank sets its own terms, so ask before you book.',
  },
  {
    q: 'Do I have to be in India to buy?',
    a: 'Not for every step. Someone you trust can sign and register for you under a power of attorney. Have a property lawyer draw it up, because a paper signed abroad needs further steps before it can be used in India.',
  },
  {
    q: 'Is tax deducted when buying from a builder?',
    a: 'When the price or the stamp duty value is ₹50 lakh or more, the buyer deducts 1% as tax (TDS) from the payments to the builder and deposits it with the government. Ask a tax adviser how it applies to you.',
  },
]
