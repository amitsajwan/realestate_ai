// Types mirror docs/contracts/listing.md (public shapes) and agent_public_service.

export type Transaction = 'sale' | 'rent'
export type Lang = 'en' | 'hi' | 'mr'

export interface ListingMedia {
  url: string
  kind: 'image' | 'video'
  order: number
}

/** `about` as the public listing endpoint returns it (the agent-side faq is never included). */
export interface PublicAbout {
  project_name?: string | null
  builder_known_as?: string | null
  highlights?: string[]
  amenities?: string[]
  nearby?: Array<{ type: string; name: string; minutes?: number | null }>
  connectivity?: string[]
  water?: string | null
  power_backup?: string | null
  maintenance?: string | null
  society?: string | null
  parking?: string | null
  possession_note?: string | null
  rera_note?: string | null
}

export interface PublicListing {
  id: string
  agent_id?: string
  status: string
  transaction: Transaction
  property_type: string
  title: string
  description: { en?: string; hi?: string; mr?: string }
  price_inr: number
  city: string
  locality: string
  project_name?: string | null
  bhk?: number | null
  carpet_sqft?: number | null
  super_built_up_sqft?: number | null
  floor?: number | null
  total_floors?: number | null
  furnishing?: 'unfurnished' | 'semi' | 'furnished' | null
  possession?: string | null
  rera_no?: string | null
  amenities: string[]
  media: ListingMedia[]
  about?: PublicAbout | null
  created_at?: string
  updated_at?: string
  published_at?: string | null
  agent?: { slug: string; agent_name: string; phone?: string | null; photo?: string | null }
  /** the price sheet: every home type with size and price (a project listed with several) */
  configurations?: { bhk: number; carpet_sqft?: number | null; price_inr?: number | null }[]
  /** how many sample-flat videos are attached (played from the agent's site) */
  video_count?: number
  /** the prices hold GST, stamp duty and registration (the agent quotes them all inclusive) */
  price_all_in?: boolean | null
}

export interface AgentBranding {
  tagline?: string
  /** Legacy stored colours: not used for rendering (the preset / custom_primary decide). */
  colors?: { primary?: string; secondary?: string; accent?: string }
  logo?: string | null
  social?: { instagram?: string; facebook?: string; youtube?: string; linkedin?: string; x?: string }
  // A1 brand profile (all optional; see docs/handoff/A1-brand.md)
  business_name?: string
  about?: string
  banner?: string | null
  /** Owner-only: the banner already carries the business's own words, so it is shown whole with nothing laid over it. */
  banner_words?: boolean
  /** Owner-only, with banner_words: a tall copy of the banner for phones. */
  banner_mobile?: string | null
  /** Owner-only, with banner_words: the words on the banner, for screen readers. */
  banner_alt?: string
  preset?: 'navy-gold' | 'emerald' | 'terracotta' | 'royal-purple' | 'slate-teal' | 'cream-ink'
  custom_primary?: string | null
  rera_agent_no?: string | null
  /** The MahaRERA agent number Avasetu checked on the register (set only by the owner's check, onboarding/verification.py). The
   *  page says "MahaRERA verified" only while it equals rera_agent_no: a changed number is unchecked again. */
  rera_verified_no?: string | null
  areas?: string[]
  languages?: string[]
  years_experience?: number | null
  /** The agent's own website (https), linked from the footer. */
  website?: string
  /** What the office does for a buyer, one short line each (About section). */
  services?: string[]
  /** The people a buyer may meet: name, role, a line on what they do, a photo under /uploads/images. */
  team?: TeamMember[]
  /** Owner-only: print this agent's phone in About and the footer even while the site-wide call/WhatsApp buttons are off. */
  show_phone?: boolean
  /** The office line buyers see and enquiries go to on WhatsApp, when it differs from the login phone. */
  office_phone?: string | null
  /** Owner-only: the fictional demo agent page (shows a DEMO ribbon). Agents cannot set it. */
  demo?: boolean
  /** Owner-only: a site prepared for an agent who has not agreed to publish yet (unlisted, shows a PREVIEW note). */
  preview?: boolean
}

export interface TeamMember {
  name: string
  role?: string
  about?: string
  photo?: string | null
}

export interface AgentProfile {
  agent_name: string
  slug: string
  bio?: string | null
  photo?: string | null
  phone?: string | null
  email?: string | null
  languages?: string[]
  specialties?: string[]
  office_address?: string | null
  city?: string | null
  experience?: string | null
  branding_data?: AgentBranding | null
  view_count?: number
}

export interface ListingsPage {
  items: PublicListing[]
  total: number
}

export interface Attribution {
  source?: string
  utm: Record<string, string>
}

/** Where a project fact comes from (backend agentprojects Source). */
export type FactSource = 'maharera' | 'builder' | 'agent' | 'avasetu' | 'osm'

export interface ProjectConfiguration {
  label: string
  bhk: number
  carpet_sqft: number
  price_inr: number
  price_per_sqft: number
  source: FactSource
}

export interface ProjectRera {
  regno: string
  name: string
  promoter: string
  project_type: string
  registered_on?: string | null
  completion_at_registration?: string | null
  completion_now?: string | null
  units_total?: number | null
  units_booked?: number | null
  url: string
  checked_at?: string | null
}

/** One MahaRERA registration a marketed project is sold under (a big project is registered tower by tower). */
export interface ProjectRegistration {
  regno: string
  /** as the builder labels it: "Tower 1" */
  tower: string
  /** what this registration sells: "3 BHK, 3 BHK + study" */
  holds?: string
  maharera_id?: number | null
  /** completion date filed with MahaRERA, YYYY-MM-DD */
  completion?: string | null
  /** the day that date was read */
  checked_at?: string | null
  /** who says the registration belongs to the project */
  source: FactSource
  /** the MahaRERA record; '' when we do not have its MahaRERA id */
  url: string
}

export interface PublicProject {
  id: string
  slug: string
  name: string
  builder: string
  locality: string
  address: string
  pincode: string
  rera_no: string
  /** every registration the project is sold under; empty for a one-registration project */
  registrations?: ProjectRegistration[]
  scope_note: string
  configurations: ProjectConfiguration[]
  price_min?: number | null
  price_max?: number | null
  bhk_options: number[]
  possession_target?: string | null
  positioning: string
  who_it_suits: string[]
  highlights: string[]
  amenities: string[]
  specs: Record<string, string>
  provenance: Record<string, FactSource>
  /** km: measured road distance (osm); minutes: travel time as the source quotes it (the brochure) */
  nearby: { name: string; km?: number | null; minutes?: number | null; source: FactSource }[]
  place?: { lat: number; lon: number; source: FactSource; note: string } | null
  maps_query: string
  media: { url: string; caption: string; credit: string; artist_impression: boolean; kind: 'image' | 'video'; slide?: boolean }[]
  rera?: ProjectRera | null
  booked_pct?: number | null
  completion_moved_months?: number | null
  updated_at?: string | null
  /** Optional downloadable or embeddable project materials. */
  brochure_url?: string | null
  floor_plan_url?: string | null
  floor_plan_urls?: string[]
  virtual_tour_url?: string | null
  video_url?: string | null
  emi_calculator_url?: string | null
  /** Avasetu's shared page for this project (/projects/<catalog_slug>), when it has one; the agent's copy points Google there. */
  catalog_slug?: string | null
}

/** An agent who handles a project: where an enquiry on the shared page goes. */
export interface ProjectAgent {
  slug: string
  name: string
  phone?: string | null
  photo?: string | null
  /** The project's page on this agent's own site. */
  project_slug: string
}

/** One project on Avasetu's shared pages (/projects/<slug>), with every public agent who handles it. */
export interface CatalogProject extends PublicProject {
  /** the page's address when the caller knows it; the agents' catalog itself has none, and its page is then /projects/<slug> */
  path?: string | null
  agents: ProjectAgent[]
}

/** Facts we gathered and checked for a property (GET /public/property-facts): usable facts only, each block with its source. */
export interface PropertyFactsView {
  project?: string | null
  locality?: string | null
  gathered_at?: string | null
  maharera?: {
    rera_no: string
    url: string
    name?: string | null
    project_type?: string | null
    registered_on?: string | null
    completion_at_registration?: string | null
    completion_now?: string | null
    moved_months?: number | null
    units_total?: number | null
    promoter?: string | null
    read_at?: string | null
  }
  nearby?: { label: string; name: string; km: number }[]
  nearby_sources?: { name: string; url: string }[]
  numbers?: {
    price_per_sqft?: number
    plot_guntha?: number
    plot_sqm?: number
    emi?: { emi: number; loan: number; rate: number; years: number }
  }
}
