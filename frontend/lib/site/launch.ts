/**
 * The plain information page about a coming launch that MahaRERA has not registered yet (docs/plan/launch-pages.md).
 *
 * RERA bars advertising a project, or collecting interest in it, before MahaRERA has registered it, agents included. So
 * what is here is only what the developer announced, and the page asks for nothing: no form, chat, call button or price.
 */
export interface Launch {
  /** what the developer has announced about land here, in our words. It must not tie a parcel to this project unless the
   *  announcement or the registration does */
  land: string
  /** where `land` comes from */
  landSources: { name: string; url: string }[]
  /** the page's address on the main site, its title, the research place its schools and drive times are of, and the day the
   *  register was last searched for the project */
  info: { path: string; title: string; place: string; checked: string }
  /** the builder's page slug on the site, and its name as buyers say it: its registered projects are listed */
  builder: string
  builderName: string
  /** the places to list the builder's projects from, nearest first */
  near: string[]
}

export function godrejUk2(): Launch {
  return {
    land: 'In June 2025 Godrej Properties announced two land purchases here: about 14 acres in Kharadi-Wagholi (2 June) and about 16 acres in Upper Kharadi (17 June). Neither announcement names a project.',
    landSources: [
      { name: 'Business Standard, 2 June 2025', url: 'https://www.business-standard.com/amp/markets/capital-market-news/godrej-properties-acquires-land-in-pune-for-premium-housing-project-125060200105_1.html' },
      { name: 'Business Standard, 17 June 2025', url: 'https://www.business-standard.com/markets/capital-market-news/godrej-properties-acquires-land-parcel-125061700202_1.html' },
    ],
    info: { path: '/godrej-upper-kharadi', title: 'Godrej Upper Kharadi: what is known so far', place: 'upper-kharadi', checked: '2026-12-28' },
    builder: 'godrej-properties',
    builderName: 'Godrej',
    near: ['upper_kharadi', 'kharadi', 'wagholi', 'mundhwa', 'keshav_nagar', 'manjari'],
  }
}
