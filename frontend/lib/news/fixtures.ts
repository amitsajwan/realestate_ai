import type { NewsItem } from './data'
import { TEAM } from '@/lib/brand'

/** Sample news for local review and tests (SITE_USE_FIXTURES=1). Written for design review, not live news. */
const DISCLAIMER = 'Approvals and project status change, so check the sources before you decide. This is general information, not investment or legal advice.'
const GOOGLE = (id: string) => `https://news.google.com/rss/articles/CBMi${id}Pq3Jf0lX8vN2mWk9TgYh7QdLr5sUe1aOcZbV4xEiMuHnR6yKtDjSwB?oc=5`
const media = (id: string) => `https://media.example.com/uploads/news/${id}-fb.jpg`
const wide = (id: string) => `https://media.example.com/uploads/news/${id}-web.jpg`
const K = { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }
const W = { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }
const UK = { key: 'upper_kharadi', slug: 'upper-kharadi', name: 'Upper Kharadi' }

const base = {
  kind: 'story' as const, permalinks: [], items: [], tip: '', article: [], disclaimer: DISCLAIMER, our_view: '', buyer_line: null,
  body: [] as string[], background: '', sources: [] as NewsItem['sources'],
  image_wide_url: null as string | null,   // most samples are older stories: only the square card, as on the live site today
}
// the fixed lines the backend chooses for these pillars (backend/app/modules/newsroom/policy.py BUYER_LINES)
const LINE = {
  transport: 'Worth checking: how far your shortlisted project is from this road or line.',
  maharera: "Worth checking: before a visit, open the project's MahaRERA page and match the possession date.",
  loan: 'Worth checking: ask your bank how this applies to your loan before you decide.',
  locality: 'Worth checking on a weekday visit: traffic and water at the times you would use them.',
  rules: 'Worth checking: ask your lawyer how this applies to your purchase before you decide.',
}

export const FIXTURE_NEWS: NewsItem[] = [
  {
    ...base, id: 'pune-ring-road-10502-crore-approved-a1b2c3', headline: 'Pune Ring Road: ₹10,502 crore approved for the 32 km eastern stretch',
    summary: 'The eastern stretch of the Pune Ring Road is 32 km long. ₹10,502 crore has been approved for this stretch.',
    pillar: 'infrastructure', pillar_label: 'Infrastructure', areas: [K, W], source_name: 'Times of India', source_url: GOOGLE('a1b2c3d4e5'),
    as_of: '2026-09-29T06:30:00+00:00', image_url: media('a1b2c3d4e5'), image_wide_url: wide('a1b2c3d4e5'), published_at: '2026-09-29T09:00:00+00:00',
    our_view: 'It may matter to people who commute between east Pune and the highways, but approval is not the same as work on the ground.',
    what_to_check: 'Read the official notice for the latest status before you decide.', buyer_line: LINE.transport,
    permalinks: [{ channel: 'facebook', url: 'https://www.facebook.com/PunePropertyHub/posts/1' }],
  },
  {
    ...base, id: 'pmc-starts-land-acquisition-for-kharadi-roads-27-b2c3d4', headline: 'PMC starts land acquisition for Kharadi roads, ₹27.14 crore deposited',
    summary: 'PMC has deposited ₹27.14 crore to acquire land for road widening in Kharadi. Land acquisition for the Kharadi roads has started.',
    pillar: 'infrastructure', pillar_label: 'Infrastructure', areas: [K], source_name: 'Hindustan Times',
    source_url: 'https://www.hindustantimes.com/cities/pune-news/kharadi-roads-land-acquisition-101.html',
    as_of: '2026-09-28T06:30:00+00:00', image_url: media('b2c3d4e5f6'), published_at: '2026-09-28T10:00:00+00:00',
    what_to_check: 'Ask the PMC ward office which roads and plots are covered before you rely on the widening.', buyer_line: LINE.transport,
  },
  {
    ...base, id: 'metro-corridor-2b-ramwadi-to-wagholi-approved-c3d4e5', headline: 'Metro corridor 2B Ramwadi to Wagholi approved, not running yet',
    summary: 'Metro corridor 2B from Ramwadi to Wagholi has been approved. The line is not running yet and no opening date is given.',
    pillar: 'infrastructure', pillar_label: 'Infrastructure', areas: [W, K], source_name: 'The Indian Express', source_url: GOOGLE('c3d4e5f6a7'),
    as_of: '2026-09-27T06:30:00+00:00', image_url: media('c3d4e5f6a7'), published_at: '2026-09-27T10:00:00+00:00',
    what_to_check: 'Check the official metro notice for the construction status before you plan around the line.', buyer_line: LINE.transport,
  },
  {
    ...base, id: 'three-new-projects-registered-with-maharera-in-kharadi-d4e5f6', headline: 'Three new projects registered with MahaRERA in Kharadi this week',
    summary: 'Three new residential projects were registered with MahaRERA in Kharadi this week. Each listing carries its own registration number.',
    pillar: 'new_supply', pillar_label: 'New supply', areas: [K], source_name: 'MahaRERA', source_url: 'https://maharera.maharashtra.gov.in/',
    as_of: '2026-09-26T06:30:00+00:00', image_url: media('d4e5f6a7b8'), published_at: '2026-09-26T10:00:00+00:00',
    what_to_check: 'Look up the registration number on the MahaRERA website before you pay any token amount.', buyer_line: LINE.maharera,
  },
  {
    ...base, id: 'rbi-keeps-the-repo-rate-at-5-5-e5f6a7', headline: 'RBI keeps the repo rate at 5.5 percent, home-loan rates stay put',
    summary: 'The RBI kept the repo rate unchanged at 5.5 percent. Banks linked to the repo rate are not expected to change home-loan rates today.',
    pillar: 'rules_money', pillar_label: 'Rules and money', areas: [K, W], source_name: 'ET Realty', source_url: GOOGLE('e5f6a7b8c9'),
    as_of: '2026-09-25T06:30:00+00:00', image_url: null, published_at: '2026-09-25T10:00:00+00:00',
    what_to_check: 'Ask your bank which rate your loan is linked to and when it resets.', buyer_line: LINE.loan,
  },
  {
    ...base, id: 'new-traffic-signals-planned-at-three-kharadi-it-f6a7b8', headline: 'New traffic signals planned at three Kharadi IT park junctions',
    summary: 'PMC plans new traffic signals at three junctions near the Kharadi IT park. Work is expected to be tendered first.',
    pillar: 'locality_life', pillar_label: 'Locality life', areas: [K], source_name: 'Punekar News', source_url: 'https://www.punekarnews.in/kharadi-signals',
    as_of: '2026-09-24T06:30:00+00:00', image_url: media('f6a7b8c9d0'), published_at: '2026-09-24T10:00:00+00:00',
    what_to_check: 'Check the tender notice for the junctions and the timeline.', buyer_line: LINE.locality,
  },
  {
    // a researched article: written from two publishers' reports, with every source listed
    ...base, id: 'pune-buyers-still-owed-rs-106-72-crore-under-maharera-a9b8c7',
    headline: 'Pune buyers still owed Rs 106.72 crore under MahaRERA orders',
    summary: 'Homebuyers in Pune district are owed Rs 106.72 crore in refunds and compensation that MahaRERA ordered, but developers have not paid.',
    body: [
      'According to Punekar News, the dues are spread across 176 recovery cases at the district collectorate.',
      "When a developer ignores an order, the collector can attach and auction the developer's property to recover the money.",
      'Hindustan Times reported that 41 of the cases involve projects in Haveli taluka.',
    ],
    pillar: 'rules_money', pillar_label: 'Rules and money', areas: [], source_name: 'Punekar News',
    source_url: 'https://www.punekarnews.in/pune-homebuyers-await-refunds',
    sources: [
      { name: 'Punekar News', url: 'https://www.punekarnews.in/pune-homebuyers-await-refunds', is_redirect: false },
      { name: 'Hindustan Times', url: 'https://www.hindustantimes.com/cities/pune-news/maharera-recovery-cases', is_redirect: false },
      { name: 'The Times of India', url: null, is_redirect: false },
    ],
    as_of: '2026-09-30T09:00:00+00:00', image_url: null, published_at: '2026-09-30T10:00:00+00:00',
    our_view: 'A MahaRERA order in your favour may still take a long time to turn into money. Buyers in a delayed project could weigh that before choosing refund or possession.',
    what_to_check: "Ask the developer for the project's MahaRERA complaint history. Look up the project's registration status on the MahaRERA website.",
    buyer_line: LINE.rules,
  },
  {
    ...base, id: 'digest-2026-w40', kind: 'digest', headline: 'Kharadi and Wagholi this week',
    summary: 'Kharadi and Wagholi this week', pillar: 'digest', pillar_label: 'This week', areas: [K, W, UK], source_name: TEAM, source_url: null,
    as_of: '2026-09-27T12:30:00+00:00', image_url: media('digest-2026-w40'), published_at: '2026-09-27T13:00:00+00:00',
    items: [
      { id: 'pune-ring-road-10502-crore-approved-a1b2c3', headline: 'Pune Ring Road: ₹10,502 crore approved for the 32 km eastern stretch', source_name: 'Times of India', line: '', linked: true },
      { id: 'metro-corridor-2b-ramwadi-to-wagholi-approved-c3d4e5', headline: 'Metro corridor 2B Ramwadi to Wagholi approved, not running yet', source_name: 'The Indian Express', line: '', linked: true },
      { id: 'three-new-projects-registered-with-maharera-in-kharadi-d4e5f6', headline: 'Three new projects registered with MahaRERA in Kharadi this week', source_name: 'MahaRERA', line: '', linked: true },
    ],
    tip: 'Ask for the project\'s MahaRERA registration number and look it up on the MahaRERA website before you pay any token amount.',
    what_to_check: '',
  },
  {
    // a data story (2026-11-28): our own count from the MahaRERA register, based on no outlet
    ...base, id: 'homes-booked-in-wagholi-this-quarter-1a2b3c', story_kind: 'data',
    headline: 'Wagholi: 64 homes booked across 3 projects in the latest quarter',
    summary: 'Builders of 3 Wagholi projects still selling told MahaRERA of 64 more homes booked in their latest quarterly filings.',
    pillar: 'new_supply', pillar_label: 'Our data', areas: [W], source_name: '', source_url: null,
    as_of: '2026-11-27T06:30:00+00:00', image_url: null, published_at: '2026-11-27T08:00:00+00:00',
    what_to_check: "Open the project's MahaRERA page and match the booked count with what the sales office tells you.",
    table: {
      caption: 'Homes booked in the latest quarterly filing, Wagholi',
      columns: ['Project', 'Homes', 'Booked before', 'Booked now'],
      rows: [['Sample Heights', '320', '180', '204'], ['Sample Greens', '212', '150', '171'], ['Sample Park', '96', '60', '79']],
    },
    records: [
      { name: 'MahaRERA project register', url: 'https://maharera.maharashtra.gov.in/' },
      { name: 'Quarterly progress filings, read 27 Nov 2026', url: null },
    ],
  },
  {
    // an analysis (2026-11-28): an outlet's report plus our own check of what is near it, with one correction
    ...base, id: 'hcmtr-survey-restarts-near-kharadi-4d5e6f', story_kind: 'analysis',
    headline: 'HCMTR survey restarts near Kharadi; 2 projects within 2 km of the line',
    summary: 'The survey for the HCMTR elevated road has restarted near Kharadi, the report says. We checked which registered projects are near its line.',
    pillar: 'infrastructure', pillar_label: 'Infrastructure', areas: [K], source_name: 'Punekar News', source_url: 'https://www.punekarnews.in/hcmtr-survey-restarts',
    as_of: '2026-11-26T06:30:00+00:00', image_url: null, published_at: '2026-11-26T09:00:00+00:00',
    what_to_check: 'Ask PMC for the road line map before you rely on the road.', buyer_line: LINE.transport,
    our_check: {
      projects: [
        { name: 'Sample Towers', slug: 'sample-towers', path: '/pune/viman-nagar/sample-towers', distance_km: 0.8, homes: 412, possession: 'Dec 2028' },
        { name: 'Sample Residency', slug: null, path: null, distance_km: 1.6, homes: 180, possession: 'Jun 2027' },
      ],
      drive_time: 'Kharadi bypass to the planned Viman Nagar ramp: 12 minutes at 9 am on a weekday (Google Maps).',
      maharera: 'Both projects are registered with MahaRERA and neither filed a later possession date this year.',
      lines: [],
    },
    records: [{ name: 'MahaRERA project register', url: 'https://maharera.maharashtra.gov.in/' }],
    corrections: [{ date: '2026-11-27', text: 'An earlier version said 3 projects; one is 2.3 km away, outside the 2 km we count.' }],
  },
]

/** The corrections log as GET /public/news/corrections returns it (SITE_USE_FIXTURES=1). */
export const FIXTURE_CORRECTIONS = [
  { id: 'hcmtr-survey-restarts-near-kharadi-4d5e6f', slug: 'hcmtr-survey-restarts-near-kharadi-4d5e6f',
    headline: 'HCMTR survey restarts near Kharadi; 2 projects within 2 km of the line', date: '2026-11-27',
    text: 'An earlier version said 3 projects; one is 2.3 km away, outside the 2 km we count.' },
]
