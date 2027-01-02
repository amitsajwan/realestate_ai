/**
 * Our own page for every MahaRERA project (docs/plan/project-pages.md): GET /api/v1/public/register/projects/{slug} and the list.
 * The facts are Avasetu's (the register); an agent's listing in the project lives on the agent's page and uses them.
 */
import { bookedPct } from './booked'
import { PAGE_DATA_MS, getCatalog, getCatalogProject, serverApiBase, KEEP_S } from './api'
import type { CatalogProject } from './types'
import { badStatus, failed, withRetry, type Got } from './retry'
import type { WebFacts } from './webfacts'
import type { ProjectProfile } from './profile'
import { onAllIn } from './allin'
import { formatPrice, readableName } from './format'
import { placePath as punePlacePath, projectPath, siteAddress } from './paths'
import { COMPLAINTS_SHOWN } from '@shared/site/definitions'

/** A nearly sold-out project's block of similar projects nearby with homes left: its own area first, then the places next to it
 *  (`near`). `booked_pct` is the whole project's share booked. */
export interface AlternativeCard {
  name: string; slug: string; path: string; bhk: string | null; price_from: number | null; price_all_in: boolean | null
  completion_now: string | null; booked_pct: number | null; near: boolean; area: string | null
}
export interface Alternatives { booked_pct: number; area: string | null; cards: AlternativeCard[] }

export interface RegisterProject {
  slug: string
  /** MahaRERA's legal name ("Geras World of Joy M") */
  name: string
  /** the name buyers search for ("Gera World of Joy"); absent until the backend sends it */
  marketed_name?: string | null
  /** other names the project is known by */
  aliases?: string[]
  /** newest date this page's facts changed (our crawler or MahaRERA); null when unknown */
  page_updated?: string | null
  /** the promoter's other projects in our register */
  same_promoter?: { name: string; marketed_name?: string | null; search_name?: string | null; market_name?: string | null; slug: string; path?: string | null; completion_now: string | null
    /** its lowest published size price and the sizes priced (backend pages.project_page), like same_area */
    price_from?: number | null; bhk?: string | null; price_all_in?: boolean | null; price_cmp?: number | null }[]
  regno: string
  promoter: string | null
  pincode: string | null
  area: { key: string; slug: string; name: string } | null
  completion_now: string | null
  completion_at_registration: string | null
  units_total: number | null
  units_booked: number | null
  mixed_use?: boolean | null
  /** what the whole project sells (backend areastats.pages.use): "commercial" is shops and offices only, "mixed" both, "unknown"
   *  when MahaRERA's filing does not say */
  use?: 'homes' | 'commercial' | 'mixed' | 'unknown' | 'plots' | null
  mixed_unit_bookings?: MixedUnitBookings | null
  completion_passed?: boolean
  /** MahaRERA's status when it is a warning: deregistered, abeyance or lapsed. Null when Active or no status has been read. */
  maharera_status?: 'deregistered' | 'abeyance' | 'lapsed' | null
  /** The date that status was read from MahaRERA; separate from the details read date. */
  status_read_at?: string | null
  details_read_at: string | null
  listed_or_updated: string | null
  maharera_url: string | null
  paragraph: string
  indexable: boolean
  /** finished (backend pages.is_old: the filed completion date passed over a year ago): no enquiry form, out of search, and
   *  same_area holds the projects still being built nearby, soonest possession first */
  finished?: boolean
  /** other projects in the area; price_from (rupees) and bhk ("2, 3 BHK") from their published prices, when there are any */
  /** similar projects that still sell, when this one is 90% or more booked or sold out (backend areastats.alternatives) */
  alternatives?: Alternatives | null
  /** the projects near it by straight line, the first few (backend areastats/around.py for_page); null with none, or without a checked position */
  nearby?: NearbyList | null
  same_area: { name: string; slug: string; path?: string | null; completion_now: string | null; price_from?: number | null; bhk?: string | null
    /** whether price_from includes the taxes, and the lowest price on the all-inclusive footing (backend pagefacts.card_price) */
    price_all_in?: boolean | null; price_cmp?: number | null }[]
  source: string
  details?: ProjectDetailsGrid
  buildings?: RegisterBuilding[]
  map?: { lat: number; lon: number } | null
  /** a street map drawn around the checked pin, for the hero when there is no picture (backend areastats/locmap.py) */
  location_picture?: { url: string; width: number; height: number } | null
  /** the site from above, stored by the daily pass (backend areastats/fromabove.py); checked by lib/site/fromAbove fromRecord */
  from_above?: unknown
  esri_past?: unknown   // Esri's sharp past pictures at the pin (lib/site/esriPast.ts)
  /** what a person saw at the site, dated and signed, never model-written (backend areastats/sitevisits.py) */
  site_visit?: { visited_on: string; by: string; text: string } | null
  builder?: BuilderRecord | null
  place?: string | null
  taluka?: string | null
  /** the Pune place the register groups it under (app/core/pune_places.py): every Pune district project has one */
  pune_place?: { key: string; name: string | null } | null
  map_from?: string | null
  checks?: EnrichCheck[]
  text_checked?: boolean
  enriched_at?: string | null
  /** the marketed project this registration is one tower of, when that project is live on our pages (agentprojects.groups) */
  group?: { name: string; tower: string; towers: number; path: string } | null
  /** what the builder's site and the sites ranking for the project say, checked (backend areastats/webfacts.py) */
  web_facts?: WebFacts | null
  /** highlights, the builder's pictures and floor plans while the project is being built (backend areastats/profile.py) */
  profile?: ProjectProfile | null
  /** asked prices per home size, from the builder's site or two sites that agree (backend areastats/prices.py) */
  prices?: ProjectPrices | null
  /** the rounded price idea under the exact prices (backend areastats/priceidea.py) */
  price_idea?: PriceIdea | null
  plans_3d?: Plans3D | null
  /** 'Check before you book': weak points worked out by code from MahaRERA and checked web facts (backend areastats/cautions.py) */
  cautions?: { key: string; text: string; source: 'rera' | 'web' }[]
  stage?: Stage | null
  sold_out?: boolean
  /** how people search for the project (backend seo/targets.py, docs/plan/rank-loop.md R1): leads the title and H1 */
  search_name?: string | null
  /** the name the sites printing its MahaRERA number sell it under ("VTP Altamira"; backend seo/marketname.py): after search_name */
  market_name?: string | null
  /** the place those sites put it in when it is not ours ("Kharadi" for a Wagholi pincode): the title names both, the page which is which */
  market_place?: string | null
  /** how many of those sites name that place */
  market_sites?: number | null
  /** the name with the builder's brand in front when MahaRERA's lacks it ("Kolte Patil Life Republic"; backend pages.branded_name) */
  branded_name?: string | null
  /** Google's "People also ask" questions about it, answered from our facts (backend seo/questions.py, R4) */
  faq?: { q: string; a: string; source: string; topic?: string }[]
  /** a search description from the facts: the page doctor's (R3) when it wrote one, else the page writer's one-line summary */
  search_description?: string | null
  /** the page writer's sections under the paragraph (backend areastats/enrich.py SECTIONS), checked with it */
  sections?: { heading: string; text: string }[]
  /** what stands out, the model's points from the stored fact sheet (backend areastats/enrich.py write_points) */
  points?: { label: string; text: string; facts?: string[] }[]
  /** the facts taken together, from MahaRERA's data (backend areastats/enrich.py buyer_read) */
  read?: { text: string; on?: string | null } | null
  /** each kind of home's size, as sites state it, with its kind of area (backend areastats/enrich.py home_sizes) */
  home_sizes?: { bhk: string; low: number; high: number; kind: string; official?: boolean; one_site?: boolean; sites?: string[] }[]
  /** every MahaRERA registration of the project (towers, phases) when this page stands for several (R0) */
  towers?: RegisterTower[]
  /** the whole project when the page stands for several registrations (backend pages.project_scope); null for one */
  project?: ProjectScope | null
  /** the nearest neighbourhood guide (R5) */
  near_guide?: { name: string; path: string; km: number } | null
  /** the builder's page: /builders/<slug> (R6) */
  builder_slug?: string | null
  /** the area's median ₹ per sq ft from at least 3 other projects' published prices with a size (backend pages.project_page) */
  area_rate?: { place: string; per_sqft: number; projects: number } | null
  /** this project beside the other projects still being built in its area (backend pages.area_compare): each part null with
   *  fewer than 8 to compare with. No rate comparison: sites mix carpet and super built-up areas */
  area_compare?: AreaCompare | null
  /** false for offices or shops only (backend pages.homes): the page says units, not homes, and shows no flat prices */
  homes?: boolean | null
  /** MahaRERA's project type or land sheet identifies a plotted layout. */
  plotted?: boolean
  /** homes booked between two MahaRERA reads 30-90 days apart; null without two reads or when none were booked */
  sales?: { booked: number; days: number; since: string } | null
  /** straight-line km from the checked map position to the work hubs people commute to, nearest first */
  commute?: { name: string; km: number }[]
  /** the only change to the filed completion date is MahaRERA's 2026 blanket extension: the builder moved nothing */
  extension_only?: boolean | null
  /** homes booked as we read them from MahaRERA over time, oldest first, one per day (backend pagefacts.booked_readings);
   *  empty with fewer than two days. MahaRERA itself shows only today's count. */
  booked_readings?: { on: string; booked: number }[] | null
  /** the day the booked count was last new in our reads (backend pagefacts.booked_dated): the builder files it each quarter */
  booked_dated?: BookedDated | null
  /** every change of the filed completion date we saw, oldest first; `blanket`: MahaRERA's 2026 extension, not the builder
   *  (backend pages.completion_moves) */
  completion_moves?: { seen_on: string | null; from: string; to: string; blanket: boolean
    /** 'maharera': an extension MahaRERA itself lists for the project (its extensions record, dated `on`); 'read': a change we saw */
    source?: 'read' | 'maharera'; on?: string | null }[] | null
  /** the land, open space and built-up area the builder filed on MahaRERA's land sheet (backend areastats/landview.py); read
   *  through landOf. Its `scope` says whether the figures are the whole project's or one registration's. */
  maharera_land?: MahaReraLand | null
  /** the roads on the plot's boundaries, from the same sheets; read through roadsOf */
  roads?: PlotRoads | null
  /** the project beside the other projects in its place on five MahaRERA measures (backend areastats/stars.py); read through
   *  compareStarsOf. Null for offices, finished projects and pages with no area. */
  compare_stars?: CompareStars | null
  /** facts read off the MahaRERA sheets, each with its own words (backend areastats/sheetfacts) */
  sheet_facts?: SheetFact[] | null
  /** buyers' complaints on MahaRERA, counts only and never names; the key is absent while COMPLAINTS_SHOWN is off */
  complaints?: ProjectComplaints | null
}

/** The land sheet's figures as a page states them (docs/plan/maharera-sheets.md). `scope` 'project': every registration of the
 *  project has a sheet and these are the whole project's; 'registration': only `regno`'s, one of `registrations`. */
export interface MahaReraLand {
  scope: 'project' | 'registration'; regno: string | null; registrations: number; with_sheet: number
  /** land_sqm and land_acres are null when the filed land cannot be true (`land_held`): landOf then says there is no block */
  land_sqm: number; land_acres: number; layout_sqm: number | null
  land_held?: boolean
  open_space_sqm: number | null; open_space_pct: number | null
  /** the filed sheet has 0 in its open-space field: said as that, never as a figure (backend landview) */
  open_space_filed_zero?: boolean
  open_space_per_home_sqm: number | null; open_space_per_home_sqft: number | null
  homes: number | null; homes_per_acre: number | null; plotted?: boolean
  built_up_sqm: number | null; built_over_land: number | null
  authority: string | null; towers: number | null; floors_max: number | null
  read_on: string
  maharera_url: string | null
  /** the middle of the place's projects with a land sheet, once there are COMPARE_MIN of them */
  area: { place: string; projects: number; with_open_space?: number; open_space_per_home_sqm: number | null; homes_per_acre: number | null } | null
}

/** One fact from the backend's list (areastats/sheetfacts.FACTS): its words already say which registrations they are about, so
 *  a new fact needs nothing here. */
export interface SheetFact {
  key: string; title: string; text: string
  read_on: string | null
  /** the MahaRERA page it was read from */
  url: string | null
}

/** The roads at the plot's boundaries as filed with MahaRERA, widest first. */
export interface PlotRoads {
  scope: 'project' | 'registration'; regno: string | null; read_on: string
  rows: { side: 'East' | 'West' | 'South' | 'North'; width_m: number }[]
}

export type StarKey = 'open_space' | 'room' | 'date_kept' | 'selling_pace' | 'builder_record'

/** One measure of "How it compares": the project's place among the other projects in its place (`peers`, itself left out) by a
 *  fixed rule. `stars` is null with a `reason` when there is too little to compare, never 0. */
export interface CompareStar {
  key: StarKey; label: string
  stars: 1 | 2 | 3 | 4 | 5 | null
  value: number | null; value_text: string | null
  rule: 'open_space_per_home' | 'homes_per_acre' | 'months_moved' | 'booked_share_per_year' | 'builder_kept_share'
  better: 'higher' | 'lower'
  peers: number
  /** peers strictly worse on the measure, and peers tied with it */
  better_than: number
  same_as: number
  area_median_text: string | null
  reason: null | 'few_projects' | 'no_figure' | 'too_new' | 'not_every_registration_read' | 'builder_few_projects' | 'few_homes'
}

export interface CompareStars {
  place: string; field: 'pune_place' | 'locality'; area_key: string
  scope: 'project' | 'registration'; regno: string | null; min_peers: number; read_on: string
  /** always five rows, in StarKey order */
  rows: CompareStar[]
}

export interface ProjectComplaints {
  scope: 'project' | 'registration'
  /** the registration these are for, and its own registration date (the first one's for the whole project); null `regno` = whole project */
  regno?: string | null; registered_on?: string | null
  count: number; decided: number; heard: number; other: number; read_on: string
  booked: number | null
}

/** One registration of a project that MahaRERA holds tower by tower or phase by phase. */
export interface RegisterTower {
  regno: string
  name: string
  completion_now: string | null
  completion_at_registration: string | null
  units_total: number | null
  units_booked: number | null
  registered_on: string | null
  maharera_url: string | null
}

/** One enrichment check behind the page (areastats.enrich): passed or not, when, and what was compared. */
export interface EnrichCheck {
  key: 'maharera_general' | 'buildings' | 'places' | 'text'
  label: string
  ok: boolean
  at: string | null
  note: string
}

export interface ProjectDetailsGrid {
  towers: number | null
  max_floors: number | null
  units_total: number | null
  units_residential: number | null
  units_other: number | null
  units_booked?: number | null
  units_booked_dated?: BookedDated | null
  booked_pct: number | null
  registered_on: string | null
  completion_moved_months: number | null
  extension_months?: number
}

export interface RegisterBuilding {
  name: string | null
  wing: string | null
  floors: number | null
  units_residential: number | null
  units_other: number | null
  units_total: number | null
}

export interface BuilderLogo { url: string; width: number | null; height: number | null; tone: 'light' | 'dark'; site: string | null }

export interface AreaCompare {
  place: string
  /** share of homes booked against the middle of the area's projects registered within a year of this one */
  booked: { pct: number; area_pct: number; projects: number } | null
  /** months the builder moved the filed date (net of MahaRERA's 2026 order) against how many of the area's projects moved theirs */
  moved: { months: number; area_moved: number; area_with_dates: number } | null
}

export interface BuilderRecord {
  /** the brand's name (backend areastats/brands.py), else the MahaRERA promoter's */
  name: string
  slug?: string
  count: number
  /** enough projects with both dates (5+) to state the record */
  record_ok?: boolean
  with_dates: number
  moved_later: number
  avg_months_later: number | null
  projects: { name: string; regno: string; slug: string | null; path?: string | null; completion_now: string | null; months_later: number | null; this: boolean }[]
  /** the builder's logo from its own home page (backend areastats/logos.py); tone 'light' is drawn for a dark background */
  logo?: BuilderLogo | null
}

export interface Faq { q: string; a: string }

/** The whole project a page stands for when MahaRERA holds it as several registrations (towers, phases): worked out once, by the
 *  backend (areastats/pages.project_scope), and sent as `project`. The page's own record is one of the registrations, so its
 *  `units_total`, `units_booked`, `completion_now` and the rest are one part's (2026-11-12: 85 of 88 such pages said one wing's
 *  homes as the project's; Venkatesh Vanaya 168 of 745).
 *
 *  THE RULE: a project page never reads those record fields directly. It asks `homesOf`, `possessionOf`, `completionPassedOf`
 *  and `areaCompareOf` for what the page says about the project, and `mainRegistration` (by that name, so the scope shows where
 *  it is used) for what it says about one registration. __tests__/site/project-scope.test.ts fails on a direct read. */
/** When a homes-booked count was last new in our reads of MahaRERA; `changed` false: unchanged since our first read on `on`. */
export interface BookedDated { on: string; changed: boolean }

/** Combined MahaRERA unit bookings for a mixed-use registration/project; these are not home-only bookings. */
export interface MixedUnitBookings {
  scope: 'project' | 'registration'
  units_total: number | null
  units_counted: number
  units_booked: number | null
  booked_of: number | null
  booked_counted: number
  registrations: number
  booked_dated?: BookedDated | null
  read_on: string | null
}

export interface ProjectScope {
  registrations: number
  regnos: string[]
  /** homes summed over the registrations that report a count, and how many those are */
  units_total: number | null
  units_counted: number
  /** bookings summed over the registrations that report both, against those registrations' homes (`booked_of`) */
  units_booked: number | null
  booked_of: number | null
  booked_counted: number
  /** registrations with mixed homes and other units whose combined booking count cannot be split */
  mixed_counted?: number
  mixed_unit_bookings?: MixedUnitBookings | null
  /** the newest day any part's count was new in our reads */
  booked_dated?: BookedDated | null
  completion_first: string | null
  completion_last: string | null
  /** every part's filed date has passed */
  completion_passed: boolean
}

export function wholeProject(p: Pick<RegisterProject, 'project'>): ProjectScope | null {
  return p.project && p.project.registrations >= 2 ? p.project : null
}

/** The page's own MahaRERA record: one registration. Its counts and dates are the whole project's only when `wholeProject` is
 *  null; anything said from them on a page of several registrations names the registration. */
export function mainRegistration(p: RegisterProject) {
  return {
    regno: p.regno, units_total: p.units_total, units_booked: p.units_booked, completion_now: p.completion_now,
    completion_at_registration: p.completion_at_registration, completion_passed: p.completion_passed, details: p.details,
    booked_readings: p.booked_readings, completion_moves: p.completion_moves, extension_only: p.extension_only, stage: p.stage,
    sold_out: p.sold_out, area_compare: p.area_compare,
  }
}

/** The homes and bookings the page says for the project. `booked` is compared with `of` (the same registrations' homes);
 *  `across` names the part of the project the counts cover, for a page of several registrations. */
export interface HomesCount { total: number | null; booked: number | null; of: number | null; across: string | null; dated: BookedDated | null }

export function homesOf(p: RegisterProject): HomesCount {
  const w = wholeProject(p)
  if (w) {
    return { total: w.units_total, booked: w.units_booked, of: w.booked_of, dated: w.units_booked != null ? w.booked_dated ?? null : null,
      across: w.units_booked != null ? acrossRegistrations(w.booked_counted, w.registrations) : w.units_total ? acrossRegistrations(w.units_counted, w.registrations) : null }
  }
  const ok = p.units_total != null && p.units_booked != null && p.units_booked <= p.units_total
  return { total: p.units_total ?? null, booked: ok ? p.units_booked : null, of: ok ? p.units_total : null, across: null,
    dated: ok ? p.booked_dated ?? null : null }
}

/** How old a booked count is (owner 2026-12-11: "maharera records are mostly month old"): the builder files it each quarter, so
 *  the day we read MahaRERA does not date it. `short` for a chip: "count of 3 Nov 2026" / "same since 4 Oct 2026". */
export function bookedAge(d: BookedDated | null | undefined, short = false): string | null {
  if (!d) return null
  if (short) return d.changed ? `builder's count, changed ${longDay(d.on)}` : `builder's count, same since ${longDay(d.on)}`
  return d.changed ? `The builder's own count, filed with MahaRERA each quarter; it last changed on ${longDay(d.on)}.`
    : `The builder's own count, filed with MahaRERA each quarter; unchanged since we first read it on ${longDay(d.on)}.`
}

/** The project's possession as a page states it: one filed date, or for a project in several registrations the span of
 *  theirs (`from` and `to`), never the main registration's date alone. */
export function possessionOf(p: RegisterProject): { date: string | null; from: string | null; to: string | null } {
  const w = wholeProject(p)
  if (w) {
    return w.completion_first && w.completion_last && w.completion_first !== w.completion_last
      ? { date: null, from: w.completion_first, to: w.completion_last } : { date: w.completion_first, from: null, to: null }
  }
  return { date: p.completion_now ?? null, from: null, to: null }
}

/** A card's possession: "Apr 2031", or "Aug 2030 to Jan 2033" for a project whose parts finish at different times. */
/** Every building 3 floors or fewer (villas, row houses): "towers" and "the tallest has 2 floors" read wrong for them (Panchshil V3
 *  Villa Phase II: "Towers 30 ... The tallest has 2 floors", 2026-11-19). */
export function lowRise(p: Pick<RegisterProject, 'buildings'>): boolean {
  const floors = (p.buildings ?? []).map((b) => b.floors).filter((f): f is number => typeof f === 'number' && f > 0)
  return floors.length >= 2 && Math.max(...floors) <= 3
}

/** MahaRERA filed a unit count for some building: without one, each row's "0 homes" says nothing (villas are filed so). */
export function unitsFiledPerBuilding(p: Pick<RegisterProject, 'buildings'>): boolean {
  return (p.buildings ?? []).some((b) => (b.units_residential ?? 0) > 0 || (b.units_other ?? 0) > 0)
}

export function cardPossession(r: { completion_now?: string | null; possession_to?: string | null }): string {
  return r.possession_to && r.completion_now ? `${monthYear(r.completion_now)} to ${monthYear(r.possession_to)}` : monthYear(r.completion_now)
}

/** "Possession Apr 2031", or "Possession from Aug 2030" for a project whose parts finish at different times. */
export function possessionLabel(p: RegisterProject): string {
  const x = possessionOf(p)
  return x.from ? `from ${monthYear(x.from)}` : monthYear(x.date)
}

/** The possession when its filed date has passed: "Was due Mar 2026", "check status", with MahaRERA and the day we read the record
 *  as the source. Null while the date is still ahead. (MahaRERA's public page shows no occupancy certificate, so "ready to move"
 *  is never said from it; a newer extended date would make the filed date a future one.) */
export function possessionStatus(p: RegisterProject): { value: string; sub: string; due: string } | null {
  if (!completionPassedOf(p)) return null
  const x = possessionOf(p)
  const due = x.to ?? x.date
  if (!due) return null
  return { value: `Was due ${monthYear(due)}`, due,
    sub: `Check status · MahaRERA${p.details_read_at ? `, checked ${longDay(p.details_read_at)}` : ''}` }
}

export function completionPassedOf(p: RegisterProject): boolean {
  const w = wholeProject(p)
  return w ? w.completion_passed : !!p.completion_passed
}

/** Every home of every part booked, as MahaRERA shows them. */
export function soldOutOf(p: RegisterProject): boolean {
  const w = wholeProject(p)
  return w ? w.units_booked != null && w.booked_counted === w.registrations && w.units_booked === w.booked_of : !!p.sold_out
}

/** The stage by dates (registration to filed completion): one registration's, so none for a page of several, whose parts
 *  are at different stages. */
export function stageOf(p: RegisterProject): Stage | null {
  return wholeProject(p) ? null : p.stage ?? null
}

/** The project beside its area: one record's share and date move, so none for a page of several registrations. */
export function areaCompareOf(p: RegisterProject): AreaCompare | null {
  return wholeProject(p) ? null : p.area_compare ?? null
}

// ---- MahaRERA land sheets and "How it compares" (docs/plan/maharera-sheets.md). Each block carries its own scope, so these
// accessors only hand it over; what a page says from a 'registration' block names that registration.

const SQFT_PER_SQM = 10.7639
const num = (x: number) => x.toLocaleString('en-IN')
const sqft = (sqm: number) => num(Math.round(sqm * SQFT_PER_SQM))

/** The land sheet's figures, or null without a sheet. */
export function landOf(p: Pick<RegisterProject, 'maharera_land'>): MahaReraLand | null {
  const l = p.maharera_land
  return l && l.land_sqm > 0 ? l : null
}

export function sheetFactsOf(p: Pick<RegisterProject, 'sheet_facts'>): SheetFact[] {
  return (p.sheet_facts ?? []).filter((f) => f && f.key && f.title && f.text)
}

/** The roads at the plot with a width, widest first; null with none. */
export function roadsOf(p: Pick<RegisterProject, 'roads'>): PlotRoads | null {
  const r = p.roads
  const rows = (r?.rows ?? []).filter((x) => x && x.side && x.width_m > 0).sort((a, b) => b.width_m - a.width_m)
  return r && rows.length ? { ...r, rows } : null
}

/** "15 m road on the east, 6 m road on the west": the sides with a road, widest first. */
export function roadsText(r: PlotRoads): string {
  return r.rows.map((x) => `${Number.isInteger(x.width_m) ? x.width_m : x.width_m.toFixed(1)} m road on the ${x.side.toLowerCase()}`).join(', ')
}

/** "How it compares", only when at least one row has stars: with none the page keeps "Beside other <place> projects". */
export function compareStarsOf(p: Pick<RegisterProject, 'compare_stars'>): CompareStars | null {
  const c = p.compare_stars
  return c && (c.rows ?? []).some((r) => r.stars != null) ? c : null
}

/** Buyers' complaints on MahaRERA, only while the switch is on (COMPLAINTS_SHOWN): stored but not said until the owner decides. */
export function complaintsOf(p: Pick<RegisterProject, 'complaints'>): ProjectComplaints | null {
  return COMPLAINTS_SHOWN && p.complaints ? p.complaints : null
}

/** What a row with no stars says instead; null where the row is left out (no figure to show). */
export function starPill(r: CompareStar): string | null {
  if (r.stars != null) return null
  if (r.reason === 'too_new') return 'Registered under a year ago'
  if (r.reason === 'builder_few_projects') return "Too few of the builder's projects to compare"
  if (r.reason === 'few_projects') return 'Not enough projects to compare yet'
  if (r.reason === 'few_homes') return 'Too few homes to compare'
  return null
}

/** The sentence beside a row's stars: the text carries what the meter shows (k peers worse, t tied, of N). Plain words only. */
export function starSentence(r: CompareStar, place: string): string | null {
  if (r.stars == null || !r.peers) return null
  const N = num(r.peers), k = r.better_than, t = r.same_as
  const others = r.key === 'builder_record' ? `builders with projects in ${place}`
    : r.key === 'open_space' ? `other ${place} projects with a MahaRERA land sheet`
    : r.key === 'room' ? `other ${place} projects with a land sheet`
    : r.key === 'date_kept' ? `other ${place} projects being built` : `other ${place} projects`
  const of = (x: number) => `${num(x)} of ${N} ${others}`
  const same = t > 0 ? `the same as ${num(t)}` : ''
  // MahaRERA's extension for all projects is not the builder's move, so the sentence says who did not move it (2026-12-17: "not
  // moved since registration" sat beside a date MahaRERA had moved)
  if (r.key === 'date_kept' && r.value === 0) return `The builder has not moved it since registration (MahaRERA's extension for all projects is not counted), like ${of(t)}.`
  if (k === 0) {
    if (t > 0) return `The same as ${of(t)}.`
    const lowest: Record<StarKey, string> = { open_space: 'Less than', room: 'More homes an acre than', date_kept: 'Moved more than',
      selling_pace: 'Slower than', builder_record: 'Less than' }
    return `${lowest[r.key]} the ${N} ${r.key === 'builder_record' ? `other ${others}` : others}.`
  }
  const lead: Record<StarKey, string> = { open_space: 'More than', room: 'Fewer homes an acre than', date_kept: 'Moved less than',
    selling_pace: 'Faster than', builder_record: 'More than' }
  return `${lead[r.key]} ${of(k)}${same ? `, and ${same}` : ''}.`
}

/** The point "What stands out" gets from the land sheet; null without one. Its label has no number (the text says them). */
export function landPoint(p: Pick<RegisterProject, 'maharera_land'>): { label: string; text: string } | null {
  const l = landOf(p)
  if (!l || !l.homes_per_acre) return null
  const prefix = l.scope === 'registration' && l.regno ? `For registration ${l.regno}: ` : ''
  const on = l.homes ? `, ${num(l.homes)} homes on ${num(l.land_acres)} acres` : ''
  const a = l.area
  const med = a && a.open_space_per_home_sqm != null && a.homes_per_acre != null
    ? `, against ${num(a.open_space_per_home_sqm)} m² and ${num(a.homes_per_acre)} for the middle ${a.place} project` : ''
  const text = l.open_space_per_home_sqm != null
    ? `${num(l.open_space_per_home_sqm)} m² (${num(l.open_space_per_home_sqft ?? Math.round(l.open_space_per_home_sqm * SQFT_PER_SQM))} sq ft) of recreational open space a home and ${num(l.homes_per_acre)} homes an acre${on}${med}.`
    : `${num(l.homes_per_acre)} homes an acre${on}.`
  return { label: 'Land, as filed on MahaRERA', text: prefix + text }
}

// the model's points about land or open space, which the land sheet's own point says from MahaRERA (one figure per page)
const LAND_FACTS = new Set(['homes_per_acre', 'land_acres', 'open_space_pct'])
const LAND_WORDS = /\bhomes (?:per|an|a) acre\b|\bopen space\b|\bacres? of land\b/i

/** The points "What stands out" shows: the model's, then the land sheet's point in place of any model point on land or open
 *  space. */
export function pointsOf(p: Pick<RegisterProject, 'points' | 'maharera_land'> & Partial<RegisterProject>): { label: string; text: string; land?: boolean }[] {
  const land = landPoint(p)
  // "Check before you book" works out the homes per acre from today's land size; a stored point keeps the day it was written's
  // (Siddhivinayak Residency Chakan: 214 on 0.99 acres here, 216 on 0.98 there, 2026-12-27), so the caution alone says it
  const dense = (p.cautions ?? []).some((c) => c.key === 'dense')
  const perAcre = (x: { label: string; text: string; facts?: string[] }) => (x.facts ?? []).includes('homes_per_acre')
    || /\bhomes (?:per|an|a) acre\b/i.test(`${x.label} ${x.text}`)
  // a stored point that says how many homes are booked is the writer's, from a fact sheet that may be older than the page's counts
  // (Pristine O2 World: "548 of 778" in the box, 1,136 of 2,072 in the tile); it is said again from the whole project's counts
  // the tile reads (CLAUDE.md rule 11), or left out when the page holds no count to say it from
  const homes = p.units_total !== undefined || p.project ? homesOf(p as RegisterProject) : null
  const bookedPoint = (x: { text: string; facts?: string[] }) => (x.facts ?? []).some((f) => f === 'booked' || f === 'project_homes')
    || /\b\d[\d,]*\s+of\s+(?:the\s+)?\d[\d,]*\b[^.]{0,40}\bbooked\b/i.test(x.text)
  let said = false
  const model = (p.points ?? []).filter((x) => x.label && x.text)
    .filter((x) => !dense || !perAcre(x))
    .filter((x) => !land || !((x.facts ?? []).some((f) => LAND_FACTS.has(f)) || LAND_WORDS.test(`${x.label} ${x.text}`)))
    .flatMap((x) => {
      if (!homes || !bookedPoint(x)) return [{ label: x.label, text: x.text }]
      if (said || homes.booked == null || !homes.of) return []
      said = true
      const what = unitsSaid(p as RegisterProject)
      return [{ label: `${bookedPct(homes.booked, homes.of)}% of ${what} booked`,
        text: `MahaRERA shows ${homes.booked.toLocaleString('en-IN')} of ${homes.of.toLocaleString('en-IN')} ${what} booked${homes.across ? ` ${homes.across}` : ''}.` }]
    })
  return land ? [...model, { ...land, land: true }] : model
}

/** The FAQ answer on open space, from the land sheet; null without open space. */
function landFaq(p: RegisterProject, shown: string): (Faq & { topic: string }) | null {
  const l = landOf(p)
  if (!l || l.open_space_sqm == null) return null
  const whole = wholeProject(p)
  const forWhat = l.scope === 'project' && whole ? `its ${whole.registrations} registrations` : (l.regno ?? p.regno)
  const share = [l.open_space_pct != null ? `${num(l.open_space_pct)}% of ${num(l.land_acres)} acres of land` : null,
    l.open_space_per_home_sqm != null ? `${num(l.open_space_per_home_sqm)} m² (${num(l.open_space_per_home_sqft ?? Math.round(l.open_space_per_home_sqm * SQFT_PER_SQM))} sq ft) a home${l.homes ? ` for its ${num(l.homes)} homes` : ''}` : null]
    .filter(Boolean).join(', or ')
  const a = l.area
  const med = !isShops(p) && a && a.open_space_per_home_sqm != null
    ? ` The middle ${a.place} project with a land sheet has ${num(a.open_space_per_home_sqm)} m² a home (${num(a.with_open_space ?? a.projects)} projects).` : ''
  return { topic: 'land', q: `How much open space does ${shown} have?`,
    a: `${shown}'s layout has ${num(l.open_space_sqm)} m² (${sqft(l.open_space_sqm)} sq ft) of recreational open space, as filed with `
      + `MahaRERA for ${forWhat}${share ? `: ${share}` : ''}.${med} Read by Avasetu from MahaRERA on ${longDay(l.read_on)}.` }
}

/** "across all 7 registrations" or "across 6 of its 7 registrations": which part of the project a summed count covers. */
export function acrossRegistrations(counted: number, of: number): string {
  return counted === of ? `across all ${of} of its MahaRERA registrations` : `across ${counted} of its ${of} MahaRERA registrations`
}

/** Questions and answers written by code from the page's facts only; a question with no fact behind it is left out. The questions
 *  people really ask Google (p.faq, from the backend) take the place of our own question on the same topic. */
export function projectFaq(p: RegisterProject, nearby: { label?: string | null; name?: string | null; km?: number | null }[] = [],
  price?: string | null, beside?: ProjectPrices | null): Faq[] {
  const asked = (p.faq ?? []).filter((f) => f.q && f.a)
  if (!asked.length) return ownFaq(p, nearby, price, beside).map(({ q, a }) => ({ q, a }))
  const topics = new Set(asked.map((f) => f.topic))
  const all = ownFaq(p, nearby, price, beside)
  // the distance questions come last and are kept whatever the writer asked: each names one place, the searches buyers make
  const far = all.filter((f) => f.topic === 'near' && !asked.some((x) => x.q.toLowerCase() === f.q.toLowerCase()))
  const rest = all.filter((f) => f.topic !== 'near' && !topics.has(f.topic))
  return [...rest.slice(0, 1), ...asked.map((f) => ({ q: f.q, a: f.a })), ...rest.slice(1).map(({ q, a }) => ({ q, a }))].slice(0, 12)
    .concat(far.map(({ q, a }) => ({ q, a })))
}

function ownFaq(p: RegisterProject, nearby: { label?: string | null; name?: string | null; km?: number | null }[] = [],
  price?: string | null, beside?: ProjectPrices | null): (Faq & { topic: string })[] {
  const out: (Faq & { topic: string })[] = []
  const shown = displayName(p)
  const asked = askedPrices(p)
  // the sizes the agent does not sell, when they start lower than the agent's own price (pagePrice)
  const others = beside ? askedPrices({ prices: beside }) : null
  out.push({ topic: 'price', q: `What is the price of ${shown}?`,
    a: price && others ? `${others.rows.map((r) => r.text).join('; ')}${askedSource(others)}. A local agent quotes ${price} for the ${isShops(p) ? 'units' : 'homes'} they sell there. `
        + 'Prices change often: ask for today\'s price and what it includes.'
      : price ? `A local agent quotes ${price} for ${shown}. Prices change often: ask for today's price and what it includes.`
      : asked ? `${asked.rows.map((r) => r.text).join('; ')}${askedSource(asked)}. `
        + 'Builders change prices often and add parking and other charges: ask for the current price sheet before you book.'
      : `No price for ${shown} is published yet. Ask through the enquiry form on this page for the current price.` })
  const d = p.details
  const where = p.area ? `${p.area.name}, Pune` : [p.place, p.taluka, 'Pune district'].filter(Boolean).join(', ')
  const change = completionChange(p)
  const whole = wholeProject(p)
  // a project in several registrations has a filed date per registration: the span first, then the page's own registration's
  const span = whole?.completion_first && whole.completion_last && whole.completion_first !== whole.completion_last
    ? `The ${whole.registrations} MahaRERA registrations of ${shown} have filed completion dates from ${longDay(whole.completion_first)} to ${longDay(whole.completion_last)}. For ${p.regno}: ` : ''
  if (p.completion_now && change) {
    const ext = change.kind === 'moved' && change.extension
      ? ` MahaRERA added ${change.extension} months to most projects' dates in August 2026 (Order 66/2026).` : ''
    out.push({ topic: 'possession', q: `What is the possession date of ${shown}?`,
      a: span + (change.kind === 'extension' ? extensionSentence(p.completion_now, change.months)
        : `The completion date filed with MahaRERA is ${longDay(p.completion_now)}.`
          + (change.kind === 'moved' ? ` At registration it was ${longDay(change.from)}.` : '') + ext)
        // said where the date moved or passed, as on the page itself; on every answer it was the same line on all pages
        + (change.kind === 'moved' || completionPassedOf(p) ? ' Ask the builder for the possession date in your agreement, in writing.' : '') })
  }
  out.push({ topic: 'rera', q: `What is the MahaRERA number of ${shown}?`,
    a: whole ? `${shown} is registered with MahaRERA in ${whole.registrations} parts (towers or phases): ${whole.regnos.join(', ')}.`
      : `${shown} is registered with MahaRERA as ${p.regno}.` })
  if (d?.towers) {
    const low = lowRise(p)
    out.push({ topic: 'size', q: low ? `How many buildings does ${shown} have?` : `How many towers and floors does ${shown} have?`,
      a: `MahaRERA lists ${d.towers} building${d.towers === 1 ? '' : 's'}` + (whole ? ` in registration ${p.regno}, one of the project's ${whole.registrations}` : '')
        + (d.max_floors ? (low ? `, none taller than ${d.max_floors} floor${d.max_floors === 1 ? '' : 's'}.` : `, the tallest with ${d.max_floors} floors.`) : '.') })
  }
  const units = d?.units_total ?? p.units_total
  const what = unitWord(p)
  const counted = isShops(p) ? 'shops and offices' : what === 'units' ? 'units' : 'flats'
  if (whole?.units_total) {
    out.push({ topic: 'size', q: `How many ${counted} are there in ${shown}?`,
      a: `MahaRERA lists ${whole.units_total} ${isShops(p) ? 'shops and offices' : 'units'} ${acrossRegistrations(whole.units_counted, whole.registrations)}`
        + (units ? `; ${p.regno} has ${units}.` : '.') })
  } else if (units) {
    out.push({ topic: 'size', q: `How many ${counted} are there in ${shown}?`,
      a: `MahaRERA lists ${units} ${isShops(p) ? 'shops and offices' : 'units'}` + (!isShops(p) && d?.units_residential != null && d?.units_other ? ` (${d.units_residential} residential, ${d.units_other} other).` : '.') })
  }
  const on = p.details_read_at ? ` on ${longDay(p.details_read_at)}` : ''
  if (whole?.units_total) {
    out.push({ topic: 'booked', q: `How many ${what} in ${shown} are booked?`,
      a: whole.units_booked != null ? `${whole.units_booked} of ${whole.booked_of} ${what} were booked as per MahaRERA${on}, ${acrossRegistrations(whole.booked_counted, whole.registrations)}.`
        + (whole.booked_dated ? ` ${bookedAge(whole.booked_dated)}` : '')
        : whole.mixed_counted && whole.mixed_unit_bookings?.booked_counted ? `MahaRERA reports ${whole.mixed_unit_bookings.units_booked} of ${whole.mixed_unit_bookings.booked_of} combined units booked across ${whole.mixed_unit_bookings.booked_counted} of ${whole.mixed_unit_bookings.registrations} registrations. This includes homes and shops or offices; home-only bookings are not separated.`
          : whole.mixed_counted ? 'MahaRERA has no usable combined booking count for the project’s mixed-use registrations.'
          : 'The builder has not reported bookings on MahaRERA.' })
  } else if (p.units_total) {
    out.push({ topic: 'booked', q: `How many ${what} in ${shown} are booked?`,
      a: p.units_booked != null ? `${p.units_booked} of ${p.units_total} ${what} were booked as per MahaRERA${on}.` + (p.booked_dated ? ` ${bookedAge(p.booked_dated)}` : '')
        : p.mixed_unit_bookings?.booked_counted ? `MahaRERA reports ${p.mixed_unit_bookings.units_booked} of ${p.mixed_unit_bookings.booked_of} combined units booked. This includes homes and shops or offices; home-only bookings are not separated.`
          : d?.units_residential && d?.units_other ? 'MahaRERA reports combined bookings for homes and shops or offices, without a home-only breakdown.'
          : 'The builder has not reported bookings on MahaRERA.' })
  }
  if (p.promoter) {
    const b = p.builder
    out.push({ topic: 'builder', q: `Who is the builder of ${shown}?`,
      a: `The promoter registered with MahaRERA is ${readableName(p.promoter)}.` + (b && b.count > 1 ? ` Our register has ${b.count} Pune projects by ${readableName(b.name)}${b.record_ok ? `; ${b.moved_later} of ${b.with_dates} with both dates moved their completion date 3 months or more later` : ''}.` : '') })
  }
  // before 'location', so the slice below keeps it on a page with many answers
  const land = landFaq(p, shown)
  if (land) out.push(land)
  out.push({ topic: 'location', q: `Where is ${shown}?`, a: `${shown} is in ${where}${p.pincode ? ` (pincode ${p.pincode})` : ''}.` })
  const late = possessionStatus(p)
  if (late) {
    // what buyers search ("<project> possession status", "<project> delay"), answered from the record with its source and date
    const at = p.completion_at_registration && p.completion_at_registration < late.due ? p.completion_at_registration : null
    out.push({ topic: 'oc', q: `Is ${shown} delayed?`,
      a: `MahaRERA's record gives ${longDay(late.due)} as the completion date, and that date has passed`
        + (at ? `; at registration it was ${longDay(at)}` : '') + ". MahaRERA's public page does not say whether the occupancy "
        + 'certificate (OC) has been given, so ask the builder for the OC and the possession date in writing before you book. '
        + `Source: the MahaRERA record${p.details_read_at ? `, checked ${longDay(p.details_read_at)}` : ''}${p.maharera_url ? ` (${p.maharera_url})` : ''}.` })
  }
  return [...out.slice(0, 11), ...distanceFaq(p, shown, nearby)]
}

const LINE = ' in a straight line from the map position; the drive is longer.'
const kmText = (x: number) => `${Number.isInteger(x) ? x : x.toFixed(1)} km`

/** The distance questions buyers search ("nearest hospital to <project>", "<project> distance from airport"), each answered from
 *  a measured distance the page's location section shows: the nearest place of a kind (backend propertyfacts/surroundings) or a
 *  work hub (backend core/work_hubs, measured only from a checked map position). A kind with no measured place asks nothing. */
export function distanceFaq(p: Pick<RegisterProject, 'commute'>, shown: string,
  nearby: { label?: string | null; name?: string | null; km?: number | null }[] = []): (Faq & { topic: string })[] {
  const out: (Faq & { topic: string })[] = []
  const nearest = (label: string) => nearby.filter((n) => n.name && n.km != null && n.label === label)
    .sort((a, b) => (a.km as number) - (b.km as number))[0]
  for (const [label, q] of [['Hospital', 'Which hospital is nearest to'], ['School', 'Which school is nearest to'],
    ['Railway station', 'Which railway station is nearest to']] as const) {
    const n = nearest(label)
    if (n) out.push({ topic: 'near', q: `${q} ${shown}?`, a: `${n.name}, about ${kmText(n.km as number)} away${LINE}` })
  }
  const hubs = (p.commute ?? []).filter((c) => c.name && c.km != null)
  const airport = hubs.find((c) => /airport/i.test(c.name))
  if (airport) out.push({ topic: 'near', q: `How far is ${shown} from Pune Airport?`, a: `About ${kmText(airport.km)}${LINE}` })
  const work = hubs.filter((c) => !/airport|railway/i.test(c.name)).sort((a, b) => a.km - b.km)[0]
  if (work) out.push({ topic: 'near', q: `How far is ${shown} from ${work.name}?`, a: `About ${kmText(work.km)}${LINE} It is the nearest of Pune's main work hubs to ${shown}.` })
  if (!out.length) {
    // no place of the kinds above measured: the nearest places we have, as before
    const near = nearby.filter((n) => n.name && n.km != null).slice(0, 3)
    if (near.length) {
      out.push({ topic: 'near', q: `What is near ${shown}?`,
        a: near.map((n) => `${n.name}${n.label ? ` (${n.label})` : ''}, ${kmText(n.km as number)}`).join('; ') + `;${LINE}` })
    }
  }
  return out
}

/** How far a project is through the time from MahaRERA registration to its filed completion date (backend areastats/pages.stage):
 *  by dates, not a site check (MahaRERA's progress reports need its login). */
export type Stage = 'new' | 'early' | 'mid' | 'advanced' | 'passed'
// 'advanced' says the filed date is near, never that the building is: "Near completion" sat on Alapshree (registered Dec 2024,
// due Mar 2027) while every listing said under construction, 2026-12-19
export const STAGES: Stage[] = ['new', 'early', 'mid', 'advanced', 'passed']
export const STAGE_LABEL: Record<Stage, string> = { new: 'New launch', early: 'Early stage', mid: 'Mid stage', advanced: 'Completion date near',
  passed: 'Completion date passed' }
export const STAGE_NOTE = 'Stage by dates: how much of the time between MahaRERA registration and the completion date the builder filed has gone. '
  + 'Not a site check: MahaRERA’s construction progress reports are behind its login.'

/** 3D drawings of a project's checked floor plans (backend areastats/plans3d.py); rooms as the plan prints them */
export interface Plans3D {
  items: { url: string; width: number | null; height: number | null; label: string; title: string | null; site: string | null;
    kind: string | null; rooms: { name: string; sqft: number | null; dims: string | null }[] }[]
}

/** A rounded asking band (backend areastats/priceidea.py): never a site's own figure */
export interface PriceBand { bhk: string; low: number; high: number; projects: number }

/** "Price idea": sizes only one site prices, rounded and checked against the area, and the area's usual band per size */
export interface PriceIdea {
  place: string | null
  read_at: string | null
  rows: { bhk: string; low: number; high: number }[]
  /** the rows price only the bigger homes: sites name smaller sizes the guide has no price for */
  larger_only?: boolean
  area: PriceBand[]
  /** where a published size's starting price sits outside the area's middle half, and what explains it (backend
   *  priceidea.position): `why` holds only reasons that point the same way as the gap */
  position?: PricePosition[]
}

export interface PricePosition {
  bhk: string; from_inr: number; side: 'below' | 'above'; lower: number; higher: number; of: number
  sqft: number | null; usual_sqft: number | null; per_sqft: number | null; usual_per_sqft: number | null
  why: ('smaller' | 'larger' | 'lower_rate' | 'higher_rate')[]
}

export interface ProjectPrices {
  read_at: string | null
  /** url only for the builder's own site: property sites are named, not linked */
  /** sqft: the size the lowest price is for, when the site's line states it (carpet or saleable: sites differ) */
  /** per_sqft: ₹ per sq ft of the lowest price when its sqft is known (rounded) */
  /** all_in: the price already holds GST, stamp duty and registration: never add them again. Every published row is (2026-12-11) */
  /** quoted_inr / quoted_to_inr: what the site said before taxes, when the backend added them (pagefacts.add_taxes) */
  /** area_kind: "carpet area", "saleable area" or "area kind not stated", for sqft */
  rows: { bhk: string; from_inr: number; to_inr: number | null; official: boolean; sqft?: number | null; per_sqft?: number | null;
    all_in?: boolean; quoted_inr?: number | null; quoted_to_inr?: number | null; area_kind?: string | null;
    sources: { site: string; url: string | null }[] }[]
}

export interface RegisterListItem {
  slug: string
  regno: string
  name: string
  marketed_name?: string | null
  search_name?: string | null
  market_name?: string | null
  aliases?: string[]
  units_total?: number | null
  units_booked?: number | null
  area: string | null
  promoter?: string | null
  /** for a card whose page stands for several registrations: the earliest part's filed date, with the latest in `possession_to` */
  completion_now: string | null
  possession_to?: string | null
  /** how many MahaRERA registrations the card's page stands for, when more than one: its counts are then the whole project's */
  registrations?: number | null
  /** enrichment checks passed (null: our crawler has not reached it yet) out of checks_total */
  checked?: number | null
  checks_total?: number
  /** false: finished more than a year ago; the page stays, the lists leave it out */
  active?: boolean
  listed_or_updated: string | null
  /** how far through its filed build time, by dates (backend pages.stage) */
  stage?: Stage | null
  /** every home booked on MahaRERA */
  sold_out?: boolean
  /** the lowest asked price we publish for it (backend areastats/prices.py), in rupees */
  price_from?: number | null
  /** the Pune place (key) and its name: every Pune district project has one */
  place?: string | null
  place_name?: string | null
  /** our own last change to the page (details read, enrichment, page text): the sitemap lastmod; never MahaRERA dates */
  page_updated?: string | null
  indexable: boolean
  /** for the home finder: each size's lowest published price, months the builder moved the filed date, the checked position */
  homes?: { bhk: string; from_inr: number; all_in?: boolean }[]
  months_later?: number | null
  map?: { lat: number; lon: number } | null
  /** the card's picture: the builder's or the brochure's (never copied from another site, never an AI drawing) */
  photo?: string | null
}

/** Retried as getJson in ./api (./retry): a deploy's restart gives a slow page, not a 5xx. */
async function get<T>(path: string, ms = 5000): Promise<Got<T>> {
  return withRetry(() => getOnce<T>(path, ms))
}

async function getOnce<T>(path: string, ms: number): Promise<Got<T>> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), ms)
  try {
    const res = await fetch(serverApiBase() + path, { headers: { Accept: 'application/json' }, next: { revalidate: KEEP_S }, signal: ctrl.signal })
    if (res.status === 404) return { ok: false, notFound: true }
    if (!res.ok) return badStatus(res.status)
    return { ok: true, data: (await res.json()) as T }
  } catch (e) {
    return failed(e)
  } finally {
    clearTimeout(timer)
  }
}

const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+){0,15}$/

/** One project near another: the whole project's possession and price, `km` measured between two checked positions. */
export interface NearbyProject {
  slug: string; path?: string | null; name: string; area: string | null; km: number; bhk: string | null
  price_from?: number | null; price_all_in?: boolean | null; possession: string | null; sold_out: boolean
}
/** `total` projects are within `km`; the 5 km list holds the `count` of them farther than 2 km; `items` is its first part. */
export interface NearbyList { km: 2 | 5; total: number; count: number; sold_out: boolean; items: NearbyProject[] }
/** Rows of it a page shows before a tap: these are the links in its server HTML, so only these are left out of the area's list. */
export const NEARBY_SHOWN = 6

/** The project page data; null for an unknown slug. An outage throws, so it is never shown (or cached) as a 404. */
export async function getRegisterProject(slug: string): Promise<RegisterProject | null> {
  if (!SLUG.test(slug)) return null
  const r = await get<RegisterProject>('/api/v1/public/register/projects/' + encodeURIComponent(slug), PAGE_DATA_MS)
  if (r.ok) return r.data
  if (r.notFound) return null
  throw new Error('Project data is temporarily unavailable')
}

/** The register page of a MahaRERA number (any tower of a project), when it has one: a listing of that project shows it. */
export async function getRegisterProjectByRegno(regno: string | null | undefined): Promise<RegisterProject | null> {
  const n = regnoKey(regno)
  if (!/^P[A-Z0-9]{6,20}$/.test(n)) return null
  const r = await get<{ slug: string }>('/api/v1/public/register/by-regno/' + encodeURIComponent(n))
  return r.ok && r.data?.slug ? getRegisterProject(r.data.slug).catch(() => null) : null
}

/** The register record an agent-listed project's page draws (owner 2026-11-27: every project page has one layout; the partner
 *  agent shows as "Listed by" from its price sheet). It keeps its own register slug and address: from 2026-12-18 a listed project
 *  lives at its register address (`/pune/<place>/<slug>`) like every other project, and its catalog address (/projects/lodha-camelot)
 *  answers 308 there (docs/plan/one-project-one-page.md 1e). Null when the project has no register record or it cannot be read: the
 *  catalog layout still serves it then. */
export async function registerOfListing(p: CatalogProject): Promise<RegisterProject | null> {
  return Promise.resolve().then(() => getRegisterProjectByRegno(p.rera_no)).catch(() => null)
}

/** The agent listing of a register project (any tower of it), when one is live: such a page stays in search even when its register
 *  record alone would be thin (owner: never prune a listed project). Null when none, or when the catalog cannot be read. */
export async function listingOfRegister(r: Pick<RegisterProject, 'regno' | 'towers'>): Promise<CatalogProject | null> {
  const regnos = new Set([r.regno, ...(r.towers ?? []).map((t) => t.regno)])
  const catalog = await getCatalog().catch(() => [] as CatalogProject[])
  return catalog.find((x) => regnos.has(x.rera_no) && x.agents.length) ?? null
}

/** A project's register record by either address of its page: its register slug, or an agent-listed page's catalog slug (Lodha
 *  Camelot's old /projects/lodha-camelot). The record keeps its register slug, so a sub-page (/video, /from-space) reached from the
 *  catalog address names the same canonical address as the one in the sitemaps. */
export async function getPageRegister(slug: string): Promise<RegisterProject | null> {
  const r = await getRegisterProject(slug)
  if (r) return r
  const listed = await getCatalogProject(slug).catch(() => null)
  return listed?.agents.length ? getRegisterProjectByRegno(listed.rera_no).catch(() => null) : null
}

/** The address of the project page an agent's listing of this MahaRERA number shows and names as its canonical page: the number's
 *  register page (a tower merged into its project resolves to the project's page) when that page is in search or an agent lists the
 *  project; null otherwise or when it cannot be read. It is the page's final address (`/pune/<place>/<slug>`), never one that
 *  answers 308: a canonical names where a page ends up. The listing page and the sitemap both decide with this, so the sitemap
 *  never lists a page naming another. */
export async function projectPageOfListing(regno: string | null | undefined): Promise<string | null> {
  const r = await getRegisterProjectByRegno(regno)
  if (!r) return null
  return r.indexable || (await listingOfRegister(r)) ? projectPath(r) : null
}

/** A MahaRERA number as the register keys it. */
export const regnoKey = (regno: string | null | undefined): string => (regno || '').trim().toUpperCase()

/** Lists kept in this process for 5 minutes: the whole register is ~7.5 MB, over the 2 MB Next.js data cache limit, so without
 *  this /projects (rendered per request for ?q=), the homepage and the sitemap each fetched it again on every render (~8 s).
 *  Concurrent renders share one fetch; a failed fetch is not kept. */
const LIST_TTL_MS = 5 * 60 * 1000
const lists = new Map<string, { at: number; data: Promise<RegisterListItem[] | null> }>()

/** Indexable project pages (for the sitemap), optionally one area's. An outage gives an empty list. */
export async function getRegisterProjects(area?: string, all = false, place?: string): Promise<RegisterListItem[]> {
  const q = [area ? 'area=' + encodeURIComponent(area) : '', all ? 'all=true' : '', place ? 'place=' + encodeURIComponent(place) : '',
    'limit=20000'].filter(Boolean).join('&')
  const hit = lists.get(q)
  if (hit && Date.now() - hit.at < LIST_TTL_MS) {
    const data = await hit.data
    if (data) return data
  }
  // the whole register (11,000+ projects) takes several seconds: a 5 s cut left the sitemap without project pages
  const data = get<RegisterListItem[]>('/api/v1/public/register/projects?' + q, 30000)
    .then((r) => (r.ok && Array.isArray(r.data) ? r.data : null))
  lists.set(q, { at: Date.now(), data })
  const got = await data
  if (!got && lists.get(q)?.data === data) lists.delete(q)
  return got ?? []
}

/** A Pune place with projects in the register: GET /api/v1/public/register/places, in zone order. */
export interface RegisterPlace {
  key: string
  slug: string
  name: string
  zone: string
  spellings?: string[]   // other spellings people search ("Lohgaon" for Lohegaon), never another place's name
  /** The name for a title: ours with the spelling people search beside it ("Hinjawadi (Hinjewadi)"), from the day the title
   *  hold ends (backend core/seo_hold, pune_places.SEARCHED_AS); until then, or from an older backend, the plain name. */
  title_name?: string
  projects: number
  indexable: number
  /** far from the city and searched for by nobody in Google's last 28 days: its pages stay out of search (backend pages.places) */
  unsearched?: boolean
  current?: number       // being built or finished within a year: the rest are older projects, listed at the bottom of the page
}

/** A project page showing its site from space (backend areastats.pages.from_space): the video sitemap and the hub page. */
export interface FromSpaceItem {
  slug: string
  path?: string | null
  name: string
  place: string | null
  story: string
  video: { src: string; poster: string; from: string; to: string; months: number } | null
  picture: string
  years: [number, number]
  updated: string | null
  seasons: number
  /** the project page's own search state: its watch page follows it (absent from an older backend: then listed) */
  indexable?: boolean
}

export async function getFromSpace(): Promise<FromSpaceItem[]> {
  const r = await get<FromSpaceItem[]>('/api/v1/public/register/from-space')
  return r.ok && Array.isArray(r.data)
    ? r.data.filter((x) => x && typeof x.slug === 'string' && /^[a-z0-9-]+$/.test(x.slug) && typeof x.picture === 'string')
    : []
}

export async function getRegisterPlaces(): Promise<RegisterPlace[]> {
  return getRegisterPlacesOrThrow().catch(() => [])
}

/** The places for a page that 404s on an unknown place: an outage throws, so a real place page is never served (or cached
 *  for its 5 minutes) as a 404. Search Console reported area pages from the sitemap as "Not found" when a slow backend under a
 *  crawl gave the empty list. */
export async function getRegisterPlacesOrThrow(): Promise<RegisterPlace[]> {
  const r = await get<RegisterPlace[]>('/api/v1/public/register/places')
  if (r.ok && Array.isArray(r.data) && r.data.length) return r.data
  throw new Error('Place data is temporarily unavailable')
}

export function placePath(slug: string): string {
  return punePlacePath(slug)   // /pune/<place> (lib/site/paths.ts)
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** "2029-10-30" -> "30 Oct 2029"; anything else -> "". */
export function longDay(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || '')
  return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]} ${m[1]}` : ''
}

/** "2029-10-30" -> "Oct 2029"; anything else -> "". */
export function monthYear(iso: string | null | undefined): string {
  const m = /^(\d{4})-(\d{2})/.exec(iso || '')
  return m ? `${MONTHS[Number(m[2]) - 1]} ${m[1]}` : ''
}

/** "2 BHK ₹68 L · 3 BHK ₹95 L": each size's starting price, smallest first, at most `most` sizes; "" with fewer than two sizes
 *  (one size reads better as "2 BHK ₹68 L to ..." or "from ..."). Rows that are not a BHK size ("All homes", "Shop") are left out;
 *  "2.5 BHK" counts as its own size. Buyers compare by size, and a portal's card showed one price per size where ours showed the
 *  cheapest only (docs/plan/rival-housiey-ravet.md L5). */
export function sizePriceLine(rows: { bhk: string | number; from_inr: number }[] | null | undefined, most = 3): string {
  const best = new Map<number, number>()
  for (const r of rows ?? []) {
    const m = /^\s*(\d+(?:\.\d+)?)(?:\s*BHK)?\s*$/i.exec(String(r.bhk))
    if (!m || !(r.from_inr > 0)) continue
    const n = Number(m[1])
    if (!best.has(n) || r.from_inr < best.get(n)!) best.set(n, r.from_inr)
  }
  if (best.size < 2) return ''
  return [...best.entries()].sort((a, b) => a[0] - b[0]).slice(0, most).map(([n, inr]) => `${n} BHK ${formatPrice(inr)}`).join(' · ')
}

/** The name buyers know the project by: how they search for it (search_name), else the name the sites printing its MahaRERA
 *  number sell it under (market_name, backend seo/marketname.py), else with its builder's brand in front when the name lacks it
 *  (branded_name, docs/plan/rival-housiey-ravet.md L4), else the marketed name, else MahaRERA's. Backend pages.shown_name is the
 *  same order. */
export function displayName(p: { name: string; marketed_name?: string | null; search_name?: string | null; market_name?: string | null;
  branded_name?: string | null }): string {
  return (p.search_name || '').trim() || (p.market_name || '').trim() || (p.branded_name || '').trim() || (p.marketed_name || '').trim() || p.name
}

/** Other names worth showing ("Also known as"): aliases and the legal name, minus the ones already displayed. */
export function otherNames(p: { name: string; marketed_name?: string | null; aliases?: string[] | null }, shown: string[] = []): string[] {
  const seen = new Set([displayName(p), ...shown].map((x) => x.toLowerCase().trim()))
  const out: string[] = []
  // a name that is only the start of one already shown ("Nivaan Meadows Phase" beside "Nivaan Meadows Phase III") is a cut-off
  // copy, not another name
  const cut = (k: string) => [...seen].some((x) => x !== k && x.startsWith(k + ' '))
  for (const a of [...(p.aliases ?? []), p.name]) {
    const k = (a || '').toLowerCase().trim()
    if (k && !seen.has(k) && !cut(k)) { seen.add(k); out.push(a.trim()) }
  }
  return out
}

/** The one-line summary under a project link: "by {builder} · possession {Mon YYYY} · {booked}/{total} booked". A project in
 *  several registrations says its whole span ("Dec 2022 to Apr 2029", cardPossession), never its first part's date alone. A count
 *  of 0 says "no bookings reported": MahaRERA's figure is what the builder filed, and "0/616 booked" beside an old date read as a
 *  stale record (Majestique Towers East, 2026-12-11). */
export function projectSummary(r: { promoter?: string | null; completion_now?: string | null; possession_to?: string | null; units_total?: number | null; units_booked?: number | null }): string {
  const homes = !r.units_total ? null
    : r.units_booked == null ? `${r.units_total} homes`
    : r.units_booked === 0 ? `${r.units_total} homes, no bookings reported`
    : `${r.units_booked}/${r.units_total} booked`
  return [r.promoter ? `by ${readableName(r.promoter)}` : null, r.completion_now ? `possession ${cardPossession(r)}` : null, homes]
    .filter(Boolean).join(' · ')
}

/** The area name a project page shows: our locality, else the Pune place it is filed under. */
export function areaName(p: RegisterProject): string | null {
  return p.area?.name ?? p.pune_place?.name ?? p.place ?? null
}

const BHK_ROW = /^(\d+(?:\.\d+)?)\s*BHK$/i

/** The kind of a published size, as the words after "sq ft": sites mix carpet and saleable area, and one not stated says neither. */
export function areaKindWord(kind: string | null | undefined): string {
  return kind === 'carpet area' ? ' carpet' : kind === 'saleable area' ? ' saleable' : ''
}

/** A price row's name as a buyer reads it: "2 BHK" stays; the sites' "All homes" (a price not given per size) is "Homes". */
export function priceRowLabel(bhk: string): string {
  return /^all homes$/i.test(bhk.trim()) ? 'Homes' : bhk
}

/** The asked prices for the home sizes an agent's sheet does not sell: the sheet stays the page's price, and a project an agent
 *  lists only in its 4.5 BHK duplexes still shows its 3 and 4 BHK (The Strand, 2026-12-01). An "All homes" row would be said
 *  beside the agent's price, so it is left out. Null when every size is the agent's. */
export function pricesBesideOffer(prices: ProjectPrices | null | undefined, o: Offer | null | undefined): ProjectPrices | null {
  if (!prices?.rows.length) return null
  const sold = new Set([...(o?.homes ?? []).map((h) => h.bhk), ...(o?.bhk ? [o.bhk] : [])].filter((x) => x > 0))
  const rows = prices.rows.filter((r) => {
    const m = r.bhk.match(/(\d+(?:\.\d+)?)\s*bhk/i)
    return !!m && !sold.has(Number(m[1]))
  })
  return rows.length ? { ...prices, rows } : null
}

/** Where an asked price stands, in the words the page's answer and FAQ quote: the day we checked it. The kind of source is in the
 *  Sources panel, once (owner 2026-10-30: other sites are never named; 2026-12-27: "builder's site" too often reads as a copy). */
export function askedSource(a: { on: string | null }): string {
  return a.on ? `, checked on ${longDay(a.on)}` : ''
}

/** The asked prices we publish (backend areastats/prices.py) in words: per home size, the lowest price, whether the builder's site gives it. Null when none.
 *  `bhks` names only the rows that are a BHK size ("3, 4 BHK"); an "All homes" or "Plot" row is not one, so `bhks` is "" when no
 *  row is (a page once read "All homes BHK from ₹1.99 Cr"). A row's `text` reads "2 BHK: ₹69 L to ₹80 L", or "Homes from ₹1.99 Cr". */
export function askedPrices(p: Pick<RegisterProject, 'prices'>): { rows: { bhk: string; range: string; text: string }[]; from: string; bhks: string; official: boolean; on: string | null; allIn?: boolean } | null {
  const rows = (p.prices?.rows ?? []).filter((r) => r.from_inr > 0)
  if (!rows.length) return null
  const lowest = Math.min(...rows.map((r) => r.from_inr))
  // the hero's "from" price says all in when that price is an all-inclusive one (2026-11-30)
  const allIn = !!rows.find((r) => r.from_inr === lowest)?.all_in
  const sized = Array.from(new Set(rows.map((r) => BHK_ROW.exec(r.bhk.trim())?.[1]).filter(Boolean)))
  return {
    rows: rows.map((r) => {
      const range = formatPrice(r.from_inr) + (r.to_inr && r.to_inr !== r.from_inr ? ` to ${formatPrice(r.to_inr)}` : '')
      return { bhk: r.bhk, range, text: BHK_ROW.test(r.bhk.trim()) ? `${r.bhk}: ${range}` : `${priceRowLabel(r.bhk)} from ${range}` }
    }),
    from: formatPrice(lowest),
    bhks: sized.length ? sized.join(', ') + ' BHK' : '',
    official: rows.some((r) => r.sources.some((s) => s.url)),
    on: p.prices?.read_at ?? null,
    ...(allIn ? { allIn: true } : {}),
  }
}

/** Whole months from one filed date to another ("2030-10-31" to "2031-02-28" is 4: a month end stays a month end); null when the
 *  days do not line up, so a move of 4 months and 10 days is never taken for the 4-month extension. */
export function monthsApart(from: string | null | undefined, to: string | null | undefined): number | null {
  const a = /^(\d{4})-(\d{2})-(\d{2})/.exec(from || '')
  const b = /^(\d{4})-(\d{2})-(\d{2})/.exec(to || '')
  if (!a || !b) return null
  const [ya, ma, da] = [Number(a[1]), Number(a[2]), Number(a[3])]
  const [yb, mb, db] = [Number(b[1]), Number(b[2]), Number(b[3])]
  const lastDay = (y: number, m: number) => new Date(Date.UTC(y, m, 0)).getUTCDate()
  const aligned = da === db || (db === lastDay(yb, mb) && da >= db) || (da === lastDay(ya, ma) && db === lastDay(yb, mb))
  return aligned ? (yb - ya) * 12 + (mb - ma) : null
}

/** Whether the only change to a filed completion date is MahaRERA's August 2026 blanket extension. The backend says so
 *  (`extension_only`); a page read before it did falls back to the dates: they differ by exactly the extension's months. */
export function isExtensionOnly(at: string | null | undefined, now: string | null | undefined, extensionMonths?: number | null,
  flag?: boolean | null): boolean {
  if (!at || !now || at === now) return false
  if (flag != null) return flag
  return !!extensionMonths && monthsApart(at, now) === extensionMonths
}

/** "The completion date filed with MahaRERA is 28 Feb 2031; MahaRERA's August 2026 order added 4 months to it (the builder has not
 *  moved it)." The extension is the regulator's, for most projects at once, so it is never worded as the builder moving the date. */
export function extensionSentence(now: string, months: number | null): string {
  return `The completion date filed with MahaRERA is ${longDay(now)}; MahaRERA's August 2026 order `
    + (months ? `added ${months} month${months === 1 ? '' : 's'} to it` : 'extended it') + ' (the builder has not moved it).'
}

/** How the filed completion date changed since registration: the 'same', only MahaRERA's 2026 'extension', or 'moved' by the
 *  builder (`extension`: the blanket extension's months inside that move). Null without a filed date; 'unknown' without the first. */
export type CompletionChange = { kind: 'unknown' } | { kind: 'same' } | { kind: 'extension'; from: string; months: number | null }
  | { kind: 'moved'; from: string; extension: number | null }

export function completionChange(p: Pick<RegisterProject, 'completion_now' | 'completion_at_registration' | 'details' | 'extension_only'>): CompletionChange | null {
  const now = p.completion_now
  const at = p.completion_at_registration
  if (!now) return null
  if (!at) return { kind: 'unknown' }
  if (at === now) return { kind: 'same' }
  const ext = p.details?.extension_months || null
  if (isExtensionOnly(at, now, ext, p.extension_only)) return { kind: 'extension', from: at, months: ext ?? monthsApart(at, now) }
  return { kind: 'moved', from: at, extension: ext }
}

/** The page heading's name: the one buyers know, with the phase when MahaRERA's name carries one and that name does not ("Park
 *  Eden" filed as "PARK EDEN PHASE I" is "Park Eden Phase I"), so two phases' pages do not read as one project. A page that stands
 *  for several registrations (`project`) is the whole project's and carries no phase. */
export function headingName(p: { name: string; marketed_name?: string | null; search_name?: string | null; market_name?: string | null; branded_name?: string | null;
  project?: ProjectScope | null }): string {
  const shown = displayName(p)
  // a page for every phase of a project names the project: its main registration's phase would make it read as one phase
  if (wholeProject(p)) return shown
  const m = /\b(?:phase|ph\.?)[\s-]*([ivx]+|\d+[a-z]?)\b/i.exec(p.name)
  if (!m || /\b(?:phase|ph\.?)(?:\b|\s|\d)/i.test(shown)) return shown
  return `${shown} Phase ${/^[ivx]+$/i.test(m[1]) ? m[1].toUpperCase() : m[1]}`
}

/** The agent's offer as kept on the property's fact sheet (propertyfacts public view): what campaign posts quote. */
export interface Offer {
  transaction?: string | null
  property_type?: string | null
  price_inr?: number | null
  plot_sqft?: number | null
  carpet_sqft?: number | null
  bhk?: number | null
  source?: string | null
  read_at?: string | null
  /** the live listing's price sheet: every home type with its size and price (a project listed with several) */
  homes?: { bhk: number; label: string; carpet_sqft?: number | null; price_inr?: number | null }[] | null
  payment_plan?: string | null
  /** the prices already hold GST, stamp duty and registration (the agent quotes them "all inclusive"): never add them again */
  all_in?: boolean | null
  /** the agent who lists it: the page names them, never with their number (owner 2026-10-31: enquiries come through us) */
  agent?: { slug: string; name: string; listing_id: string } | null
  /** the agent's own words for buyers, less the sentences the copy guards leave out (backend listings/pagenote.py) */
  agent_note?: string | null
  /** the listing's photos (our /uploads copies), shown before the builder's */
  photos?: { url: string; small_url?: string | null; width?: number | null; height?: number | null }[] | null
  /** the agent's sample-flat videos, played from their own website (only https .mp4 on it; propertyfacts listing_videos) */
  videos?: { url: string; label: string }[] | null
  /** our own marketing video of the listing (propertyfacts mainvideo.py), kept on our server and served with byte ranges */
  main_video?: MainVideo | null
  /** the agent's own videos copied to our server (propertyfacts agentvideos.py), played in place of the website copies */
  agent_videos?: AgentVideo[] | null
}

/** One of the agent's videos as we keep it: `source` is the address it was copied from, `key` names its watch page. */
export interface AgentVideo {
  key: string
  source: string
  url: string
  poster?: string | null
  seconds?: number | null
  width?: number | null
  height?: number | null
  label: string
  uploaded_at?: string | null
}

/** The listing's campaign video as the page plays it: addresses on our API, its length and the day it was kept. */
export interface MainVideo {
  url: string
  poster?: string | null
  seconds?: number | null
  headline?: string
  uploaded_at?: string | null
}

/** "2, 3 & 4 BHK" from a price sheet's home labels; "" when none is a BHK. */
export function bhkRange(homes: { label: string }[]): string {
  const nums = Array.from(new Set(homes.map((h) => h.label.replace(' BHK', '')).filter((x) => /^[\d.]+$/.test(x))))
  if (!nums.length) return ''
  return (nums.length > 1 ? `${nums.slice(0, -1).join(', ')} & ${nums[nums.length - 1]}` : nums[0]) + ' BHK'
}

/** The page's price when an agent's live sheet has one: the sheet is what the agent sells at today, so the portal prices are not
 *  shown beside it (a design review 2026-10-25 found ₹1.29 Cr in the hero and ₹1.2 Cr in the offer on one page). `from` is the
 *  offer's headline price, the one its all-in cost is worked out on. A rent is not a sale price: null, and the page keeps the portals'. */
/** The lowest price the page quotes, in rupees: the agent's offer when there is one (the page's one price), else the lowest
 *  published size price; null with neither. What the hero's EMI and the neighbours' price gaps are worked out from. */
export function lowestPriceInr(p: Pick<RegisterProject, 'prices'>, offer?: { inr: number } | null): number | null {
  if (offer?.inr && offer.inr > 0) return offer.inr
  const lows = (p.prices?.rows ?? []).map((r) => r.from_inr).filter((v) => v > 0)
  return lows.length ? Math.min(...lows) : null
}

/** How a neighbour's starting price stands against this project's: "Starts ₹20 L lower than Godrej Ivara", "About the same
 *  starting price as Godrej Ivara" (within 5%). Starting prices only, so a project whose cheapest home is a bigger size reads
 *  higher; the card says "starts". */
export function priceGap(mine: number | null | undefined, theirs: number | null | undefined, name: string): string | null {
  if (!mine || !theirs || mine <= 0 || theirs <= 0) return null
  const d = theirs - mine
  if (Math.abs(d) < mine * 0.05) return `About the same starting price as ${name}`
  return `Starts ${formatPrice(Math.round(Math.abs(d) / 100000) * 100000)} ${d < 0 ? 'lower' : 'higher'} than ${name}`
}

export function offerPrice(o: Offer | null | undefined): { from: string; bhks: string; inr: number; allIn?: boolean } | null {
  if (!o?.price_inr || o.price_inr <= 0 || o.transaction === 'rent') return null
  const sheet = o.homes && o.homes.length > 1 ? o.homes : null
  const bhks = sheet ? bhkRange(sheet) : o.bhk ? `${o.bhk} BHK` : /plot/i.test(o.property_type || '') ? 'Plot' : ''
  return { from: formatPrice(o.price_inr), bhks, inr: o.price_inr, ...(o.all_in ? { allIn: true } : {}) }
}

/** The one price the title, hero, answer, FAQ and shared link quote. The agent's sheet, unless the page also publishes a lower
 *  price for a home size the agent does not sell: then "from" is that one, over every size (owner 2026-12-22: The Strand's title said
 *  "from ₹3.75 Cr", the agent's duplexes, over 3 BHK homes at ₹1.9 Cr). The two are compared all-inclusive, since one may be before
 *  taxes. `asked`: the price is a published one, not the agent's. Null without an agent's price: the published prices then stand
 *  alone (askedPrices). An agent's own copy of the page keeps offerPrice: they sell their homes. */
export interface PagePrice { from: string; bhks: string; inr: number; allIn?: boolean; asked?: boolean; sqft?: number | null; on?: string }
export function pagePrice(p: Pick<RegisterProject, 'prices'>, o: Offer | null | undefined): PagePrice | null {
  const agent = offerPrice(o)
  if (!agent) return null
  const beside = pricesBesideOffer(p.prices, o)
  const rows = (beside?.rows ?? []).filter((r) => r.from_inr > 0)
  const cost = (r: { from_inr: number; all_in?: boolean | null }) => onAllIn(r.from_inr, !!r.all_in)
  const low = rows.length ? rows.reduce((a, b) => (cost(b) < cost(a) ? b : a)) : null
  if (!low || cost(low) >= onAllIn(agent.inr, !!agent.allIn)) return agent
  const agents = (o?.homes?.length ? o.homes.map((h) => h.bhk) : o?.bhk ? [o.bhk] : []).filter((x) => x > 0)
  const sizes = Array.from(new Set([...rows.map((r) => Number(/(\d+(?:\.\d+)?)\s*bhk/i.exec(r.bhk)?.[1])), ...agents])).sort((a, b) => a - b)
  return { from: formatPrice(low.from_inr), bhks: bhkRange(sizes.map((x) => ({ label: `${x} BHK` }))), inr: low.from_inr, asked: true,
    sqft: low.sqft ?? null, ...(low.all_in ? { allIn: true } : {}), ...(p.prices?.read_at ? { on: p.prices.read_at } : {}) }
}

// The search title and description (registerTitle, registerDescription) live in projectSeo.ts with the page's structured data.
// No re-export here: projectSeo reads this module, and the cycle breaks the tests that mock it with requireActual.

/** One hit from GET /api/v1/public/register/search. */
export interface RegisterSearchHit {
  slug: string
  name: string
  marketed_name?: string | null
  regno: string
  promoter?: string | null
  area?: string | null
  place_name?: string | null
  completion_now?: string | null
  units_total?: number | null
  units_booked?: number | null
  checked?: number | null
  checks_total?: number
  active?: boolean
  /** months the possession date moved later since registration (0: not moved; null: unknown): the project check's pill */
  months_later?: number | null
}

/** The area page a search names ("kharadi", "2 bhk kharadi", "top projects wagholi"): shown above the projects. */
export interface PlaceMatch { path: string; label: string; place: string }

/** GET /api/v1/public/search/place: the area page the search names, or null (also on any failure). */
export async function searchPlace(q: string, signal?: AbortSignal): Promise<PlaceMatch | null> {
  const t = q.trim()
  if (t.length < 3) return null
  const server = typeof window === 'undefined'
  const base = server ? serverApiBase() : (process.env.NEXT_PUBLIC_API_URL || process.env.NEXT_PUBLIC_API_BASE_URL || '').replace(/\/+$/, '')
  try {
    const res = await fetch(`${base}/api/v1/public/search/place?q=${encodeURIComponent(t.slice(0, 80))}`,
      { headers: { Accept: 'application/json' }, signal, ...(server ? { next: { revalidate: KEEP_S } } : {}) })
    if (!res.ok) return null
    const data = await res.json()
    return data && typeof data.path === 'string' && (data.path.startsWith('/pune/') || data.path.startsWith('/projects/area/'))
      ? ({ ...data, path: siteAddress(data.path) } as PlaceMatch) : null
  } catch {
    return null
  }
}

/** Search the register by name (marketed, legal or alias), builder or MahaRERA number. Works in the browser (the public API base,
 *  as lib/config/api) and on the server; any failure gives an empty list. */
/** null is a search that failed, never "no project matches": the boxes say so and offer another try (2027-01-02). */
export async function searchRegister(q: string, limit = 20, signal?: AbortSignal): Promise<RegisterSearchHit[] | null> {
  const t = q.trim()
  if (t.length < 2) return []
  const server = typeof window === 'undefined'
  const base = server ? serverApiBase() : (process.env.NEXT_PUBLIC_API_URL || process.env.NEXT_PUBLIC_API_BASE_URL || '').replace(/\/+$/, '')
  try {
    const res = await fetch(`${base}/api/v1/public/register/search?q=${encodeURIComponent(t.slice(0, 80))}&limit=${limit}`,
      { headers: { Accept: 'application/json' }, signal, ...(server ? { next: { revalidate: KEEP_S } } : {}) })
    if (!res.ok) return null
    const data = await res.json()
    return Array.isArray(data) ? (data as RegisterSearchHit[]) : null
  } catch {
    return null
  }
}

/** "homes", or "units" for a registration of offices or shops only (backend pages.homes): Aastha Business Bay read "14 of 28
 *  homes booked" with no home in it (2026-11-03). */
export function unitWord(p: Pick<RegisterProject, 'homes' | 'plotted' | 'use'>): 'homes' | 'units' | 'plots' {
  if (p.plotted) return 'plots'
  return p.homes === false || p.use === 'unknown' ? 'units' : 'homes'
}

/** Shops and offices only: no BHK, no home loan, no rent for flats, and its buyer is never spoken to about homes. */
export function isShops(p: Pick<RegisterProject, 'homes' | 'plotted' | 'use'>): boolean {
  return !p.plotted && (p.use === 'commercial' || (!p.use && p.homes === false))
}

/** unitWord as a sentence says it: "shops and offices" where that is all there is. */
export function unitsSaid(p: Pick<RegisterProject, 'homes' | 'plotted' | 'use'>): string {
  return isShops(p) ? 'shops and offices' : unitWord(p)
}
