/**
 * A new launch with a page on its own domain (docs/plan/launch-pages.md).
 *
 * RERA bars advertising a project, or collecting interest in it, before MahaRERA has registered it, agents included. So a
 * launch page is served only once the project is in the register we read: until `projectSlug` names it, its domains show
 * the information page, which takes no enquiry, and the launch page is nowhere. The launch page takes its figures
 * from the registration; the ones typed here (`brief`) are sellers' and are
 * not shown to the public until the builder confirms them.
 */
import type { EsriShot } from './esriPast'

export interface LaunchHome {
  label: string
  /** carpet area as the site states it */
  sqft: number | null
  from_inr: number | null
  /** whether the price holds the taxes; null when nobody says */
  all_in: boolean | null
}

/** What other sellers' sites say of a launch before there is a registration to read. The information
 *  page leaves it out (owner, 2026-12-30: "lets not sell it yet"); the launch page draws it for the public only once `confirmed` names
 *  who at the builder confirmed it and when. */
export interface LaunchBrief {
  confirmed: string | null
  facts: [string, string][]
  homes: LaunchHome[]
  features: { name: string; text: string }[]
  sources: { name: string; url: string; read: string }[]
  /** where the sources differ */
  note: string
}

/** The place on the ground a launch is sold from. */
export interface LaunchSite {
  lat: number
  lon: number
  plusCode: string
  /** the place's own link on Google Maps */
  mapsUrl: string
  /** what stands around it, measured from our checked pins */
  near: string
  /** Esri's dated pictures of it, oldest first (as lib/site/esriPast) */
  shots: EsriShot[]
}

export interface Launch {
  /** the page's own route; a launch domain's `/` is rewritten to it */
  path: string
  /** the name buyers use before the registration gives one */
  name: string
  /** what the developer has announced about land here, in our words; '' when there is nothing to say. It must not tie a
   *  parcel to this project unless the announcement or the registration does */
  land: string
  /** where `land` comes from */
  landSources: { name: string; url: string }[]
  /** the plain information page shown before MahaRERA registers it: its address on the main site, the research place its
   *  schools and drive times are of, and the day the register was last searched for it */
  info: { path: string; title: string; place: string; checked: string }
  /** the builder's page slug on the site, and its name as buyers say it: its other projects are listed */
  builder: string
  builderName: string
  /** the area whose projects count as nearby, and the places to list the builder's projects from, nearest first */
  areaKey: string
  near: string[]
  /** our register slug of the registered project; '' until MahaRERA lists it */
  projectSlug: string
  /** the domains it is served on, the first one canonical; also add them to deploy/gcp/Caddyfile */
  hosts: string[]
  /** the registered agent who markets it and takes its enquiries, with the number MahaRERA gave them */
  agent: { slug: string; name: string; reraNo: string }
  brief: LaunchBrief
  site: LaunchSite
  /** local preview only: draw the page without a registration, marked unpublished; never on the production server,
   *  whatever its settings say, since the page takes enquiries */
  preview: boolean
}

// publishing: name the registered project's slug here, and add these domains to deploy/gcp/Caddyfile
const UK2_PROJECT = ''
// the first is the one address search engines are given (canonical); the others show the same page and point to it
const UK2_HOSTS = 'godrejuk2kharadi.in,godrejuk2.in'

export const listOfHosts = (value: string | undefined): string[] =>
  (value || '').split(',').map((h) => h.trim().toLowerCase()).filter(Boolean)

export function godrejUk2(env: Record<string, string | undefined> = process.env): Launch {
  return {
    path: '/launch/godrej-upper-kharadi',
    name: 'Godrej UK2',
    // Godrej Properties' announcement of 2 June 2025, as Business Standard reported it
    land: 'In June 2025 Godrej Properties announced two land purchases here: about 14 acres in Kharadi-Wagholi (2 June) and about 16 acres in Upper Kharadi (17 June). Neither announcement names a project.',
    landSources: [
      { name: 'Business Standard, 2 June 2025', url: 'https://www.business-standard.com/amp/markets/capital-market-news/godrej-properties-acquires-land-in-pune-for-premium-housing-project-125060200105_1.html' },
      { name: 'Business Standard, 17 June 2025', url: 'https://www.business-standard.com/markets/capital-market-news/godrej-properties-acquires-land-parcel-125061700202_1.html' },
    ],
    info: { path: '/godrej-upper-kharadi', title: 'Godrej UK2, Upper Kharadi: what is known so far', place: 'upper-kharadi', checked: '2026-12-28' },
    builder: 'godrej-properties',
    builderName: 'Godrej',
    areaKey: 'upper_kharadi',
    near: ['upper_kharadi', 'kharadi', 'wagholi', 'mundhwa', 'keshav_nagar', 'manjari'],
    projectSlug: env.LAUNCH_UK2_PROJECT || UK2_PROJECT,
    hosts: listOfHosts(env.LAUNCH_UK2_HOSTS || UK2_HOSTS),
    // House Deal's number as the Avasetu team checked it on MahaRERA's register, 2026-11-27
    agent: { slug: 'house-deal', name: 'House Deal', reraNo: 'A031262502865' },
    // read off sellers' sites, which disagree on the land (14 and 16 acres) and by a few sq ft on the sizes; none shows a registration
    brief: {
      confirmed: null,
      facts: [['Land', '14 to 16 acres'], ['Towers', '12'], ['Homes', '3 and 4.5 BHK'], ['Carpet area', '1,159 to 1,768 sq ft']],
      homes: [
        { label: '3 BHK', sqft: 1163, from_inr: 23500000, all_in: null },
        { label: '3 BHK', sqft: 1190, from_inr: 24000000, all_in: null },
        { label: '4.5 BHK', sqft: 1768, from_inr: 35000000, all_in: null },
      ],
      features: [
        { name: 'A 1-acre forest', text: 'Set aside inside the project.' },
        { name: '5 acres of open space', text: 'Greens and outdoor amenities between the towers.' },
        { name: 'Infinity pool', text: 'Placed to look over the forest.' },
        { name: 'A high street', text: 'An L-shaped row of shops at the project.' },
      ],
      sources: [
        { name: 'godrejshomes.net (an agent)', url: 'https://www.godrejshomes.net/CBD-UK2/', read: '2026-12-30' },
        { name: 'HomeBazaar', url: 'https://www.homebazaar.com/godrej-uk2-kharadi-8875', read: '2026-12-30' },
      ],
      note: 'Prices are godrejshomes.net\'s. HomeBazaar says ₹2.40 Cr to ₹3.55 Cr.',
    },
    // "Godrej UK2 Kharadi - The Experience Center" on Google Maps (owner's link, 2026-12-30); lat and lon are its plus code's, good
    // to 3 m. The pictures are those Lodha Camelot's record lists, 110 m away.
    site: {
      lat: 18.562738, lon: 73.963484, plusCode: 'HX77+39X, Wagholi, Pune',
      mapsUrl: 'https://maps.app.goo.gl/85xvEAKkjME2rbxo7',
      near: 'The experience centre is about 110 m from Lodha Camelot and 1.4 km from Godrej Ivara, which is a different project.',
      shots: [
        { release: 39767, captured: '2022-11-12', source: 'Maxar', res: 0.31 },
        { release: 27982, captured: '2024-01-11', source: 'Maxar', res: 0.31 },
        { release: 64001, captured: '2025-02-02', source: 'Vantor', res: 0.31 },
        { release: 12718, captured: '2026-04-04', source: 'Vantor', res: 0.34 },
      ],
    },
    preview: env.LAUNCH_UK2_PREVIEW === '1' && env.NODE_ENV !== 'production',
  }
}

/** True once the page may be served to the public: a registered project and a domain to serve it on. */
export const isLive = (l: Launch): boolean => !!l.projectSlug && l.hosts.length > 0

/** The launch whose own domain a request's Host header names, or null for Avasetu's own addresses. */
export function launchForHost(host: string | null | undefined, launches: Launch[] = [godrejUk2()]): Launch | null {
  const name = (host || '').toLowerCase().replace(/:\d+$/, '').replace(/\.$/, '')
  return launches.find((l) => l.hosts.some((h) => name === h || name === 'www.' + h)) ?? null
}

/** Pages of the main site a launch domain still shows as they are: the legal ones its form and footer link to. */
export const LAUNCH_KEPT_PATHS = new Set(['/privacy', '/terms', '/data-deletion', '/robots.txt'])

/** The place without its sales office: LaunchSite is a client component, so whatever it is handed is in the page's source. */
export const areaOnly = (site: LaunchSite): LaunchSite => ({ ...site, plusCode: '', mapsUrl: '', near: '' })

/** What the page may show of the brief: all of it in a preview, and to the public only what the builder has confirmed. */
export const briefFor = (l: Launch, registered: boolean): LaunchBrief | null => (!registered || l.brief.confirmed ? l.brief : null)
