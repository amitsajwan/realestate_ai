/**
 * A new launch with a page on its own domain (docs/plan/launch-pages.md).
 *
 * RERA bars advertising a project, or collecting interest in it, before MahaRERA has registered it, agents included. So a
 * launch page is served only once the project is in the register we read: until `projectSlug` names it and `hosts` names
 * its domains, there is nothing at any address. No figure is typed here; the page takes them from the registration.
 */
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
  /** local preview only: draw the page without a registration, marked unpublished; never on the production server,
   *  whatever its settings say, since the page takes enquiries */
  preview: boolean
}

// publishing: name the registered project's slug here, and add these domains to deploy/gcp/Caddyfile
const UK2_PROJECT = ''
const UK2_HOSTS = 'godrejuk2.in,godrejuk2kharadi.in'

export const listOfHosts = (value: string | undefined): string[] =>
  (value || '').split(',').map((h) => h.trim().toLowerCase()).filter(Boolean)

export function godrejUk2(env: Record<string, string | undefined> = process.env): Launch {
  return {
    path: '/launch/godrej-upper-kharadi',
    name: 'Godrej Upper Kharadi',
    // Godrej Properties' announcement of 2 June 2025, as Business Standard reported it
    land: 'In June 2025 Godrej Properties announced two land purchases here: about 14 acres in Kharadi-Wagholi (2 June) and about 16 acres in Upper Kharadi (17 June). Neither announcement names a project.',
    landSources: [
      { name: 'Business Standard, 2 June 2025', url: 'https://www.business-standard.com/amp/markets/capital-market-news/godrej-properties-acquires-land-in-pune-for-premium-housing-project-125060200105_1.html' },
      { name: 'Business Standard, 17 June 2025', url: 'https://www.business-standard.com/markets/capital-market-news/godrej-properties-acquires-land-parcel-125061700202_1.html' },
    ],
    info: { path: '/godrej-upper-kharadi', title: 'Godrej Upper Kharadi: what is known so far', place: 'upper-kharadi', checked: '2026-12-28' },
    builder: 'godrej-properties',
    builderName: 'Godrej',
    areaKey: 'upper_kharadi',
    near: ['upper_kharadi', 'kharadi', 'wagholi', 'mundhwa', 'keshav_nagar', 'manjari'],
    projectSlug: env.LAUNCH_UK2_PROJECT || UK2_PROJECT,
    hosts: listOfHosts(env.LAUNCH_UK2_HOSTS || UK2_HOSTS),
    // House Deal's number as the Avasetu team checked it on MahaRERA's register, 2026-11-27
    agent: { slug: 'house-deal', name: 'House Deal', reraNo: 'A031262502865' },
    preview: env.LAUNCH_UK2_PREVIEW === '1' && env.NODE_ENV !== 'production',
  }
}

/** True once the page may be served to the public: a registered project and a domain to serve it on. */
export const isLive = (l: Launch): boolean => !!l.projectSlug && l.hosts.length > 0

/** The launch served on a request's Host header, or null for Avasetu's own addresses (and for a launch not live yet). */
export function launchForHost(host: string | null | undefined, launches: Launch[] = [godrejUk2()]): Launch | null {
  const name = (host || '').toLowerCase().replace(/:\d+$/, '').replace(/\.$/, '')
  return launches.find((l) => isLive(l) && l.hosts.some((h) => name === h || name === 'www.' + h)) ?? null
}

/** Pages of the main site a launch domain still shows as they are: the legal ones its form and footer link to. */
export const LAUNCH_KEPT_PATHS = new Set(['/privacy', '/terms', '/data-deletion', '/robots.txt'])
