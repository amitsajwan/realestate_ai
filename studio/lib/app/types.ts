import type { ClosedStage, Stage } from './stages'
import type { ProjectLink } from './projectLink'
import type { PhotoQuality } from './quality'
import type { LeadTeam } from './team'
/** Types mirroring docs/contracts/listing.md (frozen for Sprint 1) and the built onboarding/tracking modules. */

export type ListingStatus = 'draft' | 'live' | 'under_offer' | 'sold' | 'rented' | 'paused' | 'expired'
export type Visibility = 'private' | 'network' | 'public'
export type Transaction = 'sale' | 'rent'
export type PropertyType = 'apartment' | 'villa' | 'house' | 'plot' | 'commercial' | 'office' | 'shop'
export type Furnishing = 'unfurnished' | 'semi' | 'furnished'

export interface Media {
  url: string
  kind: 'image' | 'video' | 'document'
  order: number
  /** Photo quality (lib/app/quality.ts): the analysis, the enhanced copy beside the original, and which one to show. */
  quality?: PhotoQuality | null
  enhanced_url?: string | null
  use_enhanced?: boolean | null
}

/** A floor plan the agent uploaded with the listing, apart from its photos. `label`: which home it draws ("2 BHK", "Master
 *  plan"). It shows on the project page once the owner approves it (backend areastats/planlibrary.py). */
export interface FloorPlan {
  url: string
  label: string
  order: number
}

/** What the project page prints of the agent's note, and each sentence it leaves out with why (backend listings/pagenote.py). */
export interface PageNoteCheck {
  shown: string | null
  dropped: { text: string; why: string }[]
}

export interface Description {
  en: string
  hi?: string
  mr?: string
}

/** Project and area knowledge the assistant answers from (docs/contracts/engagement.md). Every field optional. */
export type NearbyType = 'school' | 'hospital' | 'transit' | 'office' | 'market' | 'park' | 'other'
export interface AboutNearby { type: NearbyType; name: string; minutes?: number | null }
export interface AboutFaq { q: string; a: string }
export interface About {
  project_name?: string | null
  builder_known_as?: string | null
  highlights?: string[]
  amenities?: string[]
  nearby?: AboutNearby[]
  connectivity?: string[]
  water?: string | null
  power_backup?: string | null
  maintenance?: string | null
  society?: string | null
  parking?: string | null
  possession_note?: string | null
  rera_note?: string | null
  faq?: AboutFaq[]
}

export type AboutSource = 'agent' | 'area_guide'
export interface AboutSuggestRequest { locality?: string; project_name?: string; bhk?: number; description: string }
/** DRAFT from POST /listings/ai/about-suggest: nothing is saved until the agent keeps items. */
export interface AboutSuggestion {
  highlights: Array<{ text: string; source: AboutSource }>
  amenities: Array<{ text: string; source: AboutSource }>
  nearby: Array<AboutNearby & { source: AboutSource }>
  connectivity: Array<{ text: string; source: AboutSource }>
  fields: Partial<Record<'water' | 'power_backup' | 'maintenance' | 'parking' | 'society', { text: string; source: AboutSource }>>
  project_name?: string | null
  area_known: boolean
  area_name?: string | null
}

export interface Configuration {
  bhk: number
  carpet_sqft?: number | null
  price_inr?: number | null
}

export interface Listing {
  id: string
  agent_id: string
  status: ListingStatus
  visibility: Visibility
  transaction: Transaction
  property_type: PropertyType
  title: string
  description: Description
  price_inr: number
  city: string
  locality: string
  project_name?: string | null
  bhk?: number | null
  carpet_sqft?: number | null
  super_built_up_sqft?: number | null
  floor?: number | null
  total_floors?: number | null
  furnishing?: Furnishing | null
  possession?: string | null // 'ready' | 'under_construction' | date string
  rera_no?: string | null
  /** single: one flat or plot. layout: a whole project. Set here, marketing does not ask again. */
  listing_scope?: 'single' | 'layout' | null
  rera_status?: 'not_registered' | null
  /** A project's home types as the builder prices them (2, 3 and 4 BHK...): the details post's price table. */
  configurations?: Configuration[] | null
  /** The builder's payment plan as written: "20:20:30:30". */
  payment_plan?: string | null
  /** The prices already hold GST, stamp duty and registration ("all inclusive"): pages say so and never add those taxes again. */
  price_all_in?: boolean | null
  amenities: string[]
  media: Media[]
  /** The builder's floor plans, kept apart from the photos. */
  floor_plans?: FloorPlan[] | null
  /** The agent's own words for buyers on the project's page, shown under their name. */
  page_note?: string | null
  /** Computed by the server on read, never sent back: what the page shows of `page_note`. */
  page_note_check?: PageNoteCheck | null
  about?: About | null
  /** Selling points read from the brochure; only confirmed ones are used in posts. */
  selling_points?: SellingPoint[]
  /** The pictures the agent's AI suggested (Ask AI), each filled with a photo the team found (`url`, also in media in plan order). */
  picture_plan?: PictureSlot[] | null
  created_at: string
  updated_at: string
  published_at?: string | null
  freshness_confirmed_at?: string | null
  /** docs/contracts/activity.md section 2. Absent on older backends (treated as fresh). */
  freshness?: Freshness
  days_since_confirmed?: number | null
}

/** fresh: nothing to do. confirm: the app asks "Is this still available?". hidden: buyers cannot see it until confirmed. */
export type Freshness = 'fresh' | 'confirm' | 'hidden'

/** Body of POST /listings and PATCH /listings/{id}. */
export type ListingInput = Partial<
  Omit<
    Listing,
    'id' | 'agent_id' | 'status' | 'created_at' | 'updated_at' | 'published_at' | 'freshness' | 'days_since_confirmed' | 'page_note_check'
  >
> & {
  /** Create only: what the AI draft already read from the files, so marketing does not read them again. */
  file_claims?: { brochure: string[] }
}

export type SellingPointKey =
  | 'starting_price'
  | 'booking_amount'
  | 'offer'
  | 'water'
  | 'power'
  | 'roads'
  | 'vastu'
  | 'land_area'

export type SellingPointValue = number | string | number[] | boolean | null

/** A selling point on a listing; the agent ticks the true ones. */
export interface SellingPoint {
  key: SellingPointKey
  text: string
  text_local?: string
  value?: SellingPointValue
  confirmed: boolean
}

export interface AIDraft {
  draft: ListingInput
  confidence: Record<string, number>
  missing: string[]
  transcript?: string | null
  warnings: string[]
  /** Where each field came from. */
  sources?: Record<string, DraftSource>
  /** MahaRERA projects that match the name, when the draft has no rera_no. */
  rera_candidates?: ReraCandidate[]
  /** Our MahaRERA register's record for the draft's registration number: shown as one read-only card. */
  maharera?: MahaReraFacts | null
  /** A draft started from a project's page. */
  page?: ProjectPage | null
}

/** What a project's page holds for an agent listing it (backend areastats.pagestart, app/wiring.py). */
export interface ProjectPage {
  slug: string
  name: string
  photos: { url: string; alt?: string }[]
  /** this agent's own live listing of the project */
  mine?: string | null
  /** how many other agents list it */
  others?: number
}

/** One hit from GET /public/register/search. */
export interface ProjectHit {
  regno: string
  slug: string
  marketed_name: string
  place_name?: string | null
  promoter?: string | null
}

/** What the register knows about a project (backend ai_listing.register.register_fields). */
export interface MahaReraFacts {
  regno: string
  name?: string
  locality?: string
  /** false: the place is our map's guess from the PIN, not a checked one */
  locality_verified?: boolean
  promoter?: string
  completion_at_registration?: string
  completion_now?: string
  towers?: number
  max_floors?: number
  units_total?: number
  units_booked?: number
  read_at?: string
}

export type DraftSource = 'maharera' | 'agent' | 'map'

export interface ReraCandidate {
  regno: string
  name: string
  taluka?: string | null
}

export interface AIDraftRequest {
  text?: string
  audio?: Blob
  images?: File[]
  image_count: number
}

export interface OtpRequested {
  sent: boolean
  dev_code?: string | null
  mode?: 'otp' | 'invite' // invite: the agent already has a personal code (pilot)
}

export interface LoginResult {
  access_token: string
  token_type: string
  is_new_user: boolean
  has_site: boolean
  site_url?: string | null
  /** admin, pre-sales or sales: Studio opens with no website step */
  staff?: boolean
}

export interface SiteCreateInput {
  name: string
  city: string
  languages?: string[]
  specialties?: string[]
  photo?: string
  whatsapp?: string
  preferred_slug?: string
  instagram?: string
  facebook_url?: string
  logo?: string
  /** Optional brand fields (A1): business name and preset can be set when the site is created. */
  business_name?: string
  preset?: string
}

export interface ChatConversation {
  id: string
  updated_at: string | null
  needs_human: boolean
  lead_created: boolean
  summary: string
  questions: string[]
  name: string | null
  messages: number
  /** Where the chat's visitor came from; absent on chats from before 2026-10-17. */
  origin?: { source?: string | null; landing?: string | null; referrer?: string | null } | null
  /** The page of the latest message */
  page_path?: string | null
  /** Source key (google, instagram, direct, a src= tag...) worked out from origin */
  from?: string | null
}

export interface WeeklyReport {
  period_days: number
  numbers: {
    visitors: number; listing_views: number; new_enquiries: number; qualified_enquiries: number; site_visits: number
    facebook_interest: number; chats: number; chat_leads: number; live_listings: number
  }
  top_listing: { listing_id: string; title: string | null; views: number; enquiries: number } | null
  todo: Array<{ kind: string; text: string; count: number }>
  share_text: string
}

export interface FacebookStatus {
  ok: boolean
  reconnect: boolean
  checked_at: string | null
  /** Present once Instagram comments have been checked. */
  instagram?: { ok: boolean; reconnect: boolean; checked_at: string | null }
}

export interface SiteUpdateInput {
  photo?: string
  logo?: string
  instagram?: string
  facebook_url?: string
  // brand profile (empty string / null / [] clears a value; omitted fields stay)
  business_name?: string
  tagline?: string
  about?: string
  banner?: string
  preset?: string
  custom_primary?: string
  rera_agent_no?: string
  areas?: string[]
  languages?: string[]
  years_experience?: number | null
}

export interface SiteResult {
  slug: string
  site_url: string
  agent_name: string
  tagline: string
  created: boolean
}

export type { Stage } from './stages'
export type Temperature = 'hot' | 'warm' | 'cold'

export type LostReason = 'not_interested' | 'price' | 'bought_elsewhere' | 'not_responding' | 'changed_mind' | 'wrong_number' | 'other'

/** Stored result of a closed lead (docs/contracts/outcomes.md). */
export interface LeadOutcome {
  result: ClosedStage
  deal_price_inr: number | null
  listing_id: string | null
  lost_reason: LostReason | null
  closed_at: string
}

/** Body `outcome` of PATCH /inbox/leads/{id}: won fields only with stage won, lost_reason only with lost or not_interested. */
export interface OutcomeInput {
  deal_price_inr?: number
  listing_id?: string
  lost_reason?: LostReason
}

/** Where a buyer abroad seems to be, how we know, and whether it is sure (their number) or likely (what they read, and where). */
export interface Abroad { country: string; zones: Array<{ place: string; tz: string }>; why: string; sure: boolean }

/** With who in the agent's team works it (LeadTeam). Those fields, `reminder_at` and `last_note` are absent on a server from before
 *  teams (docs/plan/agent-teams.md). */
/** A project the buyer expressed interest in (backend tracking/eoi.py), newest first. */
export interface LeadInterest { slug: string; name: string; bhk?: number | null; via?: string | null; at?: string | null }

export interface Lead extends LeadTeam {
  id: string
  name: string
  /** Empty while `phone_locked`. */
  phone: string
  /** Given to this person by the team and not approved for them yet: the number shows once someone who approves numbers shows it
   *  (backend tracking/numbers.py, 18 Dec 2026). They still message the buyer from Studio. */
  phone_locked?: boolean
  /** The lead has a WhatsApp number: Studio can message them from our number even while the number is hidden. */
  can_whatsapp?: boolean
  stage: Stage
  source?: string | null
  message?: string | null
  /** Buyer-requested call window, kept in the buyer's own words. */
  callback_time?: string | null
  score: number
  temperature: Temperature
  /** 0 a buyer of a home of 1 crore and up, 1 everyone else, 2 a budget under 20 lakh; absent on older backends. */
  rank?: number
  /** What the home they want costs: their budget, else the project's price for the size they asked about; null when neither is known. */
  worth_inr?: number | null
  /** They seem to live outside India; absent on older backends. */
  abroad?: Abroad | null
  first_listing_id?: string | null
  /** Where the lead first came from; absent on leads from before 2026-10-17. */
  first_touch?: FirstTouch | null
  /** How they reached us */
  channel?: LeadChannel
  /** e.g. "2 BHK · 80L-90L · Baner · 1-3 months" (docs/contracts/qualification.md section 3). */
  requirement_line?: string | null
  /** Set when the lead is closed (won, lost, not interested); null otherwise. Absent on older backends. */
  outcome?: LeadOutcome | null
  /** The pipeline column it was put in; null: the first column of its stage. This and the five below are absent on older backends. */
  column?: string | null
  /** The top of their budget, for the budget filter. */
  budget_inr?: number | null
  /** When the site visit is or was; how it went, in the person's answer; and what the buyer said about it on WhatsApp. */
  visit_at?: string | null
  visit?: { result: VisitResult; stopping: Stopping | null; at: string } | null
  visit_said?: string | null
  /** Interested, reached over 48 hours ago and no visit booked. */
  no_visit?: boolean
  eoi?: LeadInterest[]
  /** What the deal is expected to be worth, typed by the agent on the pipeline board. Null or absent when nobody typed one. */
  deal_value_inr?: number | null
  /** Has anyone reached them, and who is waiting for whom; worked out by the server. Absent on older backends. */
  contact?: ContactStatus | null
  /** What the buyer last did and whether they are on the site now (backend tracking/seen.py); null when we never saw them. */
  buyer?: BuyerSeen | null
  /** The project page the lead is about: name, full address and its price range. Null when no project page is known. */
  project?: ProjectLink | null
  /** Where they want to buy: the first area they named, else the area of the project they asked about. */
  area?: string | null
  /** The known Pune place `area` names, with its zone ("East Pune"); null when it names none. Absent on older backends. */
  place?: { key: string; name: string; zone: string } | null
  /** Who works the lead now, when it is not this account: a buyer the desk passed to an agent or sales (listLeads with passed). */
  holder?: { id: string; name: string } | null
  /** The next follow-up; the detail always had it, rows have it since teams. */
  follow_up?: FollowUpState
  /** The date and time a person picked, when an alert goes out. The system also moves `follow_up.due_at`, never this. */
  reminder_at?: string | null
  /** Rows only: the newest note. */
  last_note?: { text: string; ts: string; by_name?: string | null } | null
  created_at: string
  last_activity_at: string
  /** When the buyer last did something, a message included; absent on older backends. */
  buyer_at?: string
}

/**
 * not_contacted: nothing sent, no call (at = when the lead came in) · waiting_you: their message is the last one ·
 * no_reply: we wrote, they never answered · no_answer: last call not picked up · in_touch: talking ·
 * contacted: moved on by hand · closed: won, lost or not interested ·
 * not_delivered: our last WhatsApp never reached them (Meta's reason in `error`), so nobody has: call them
 */
export type ContactState = 'not_contacted' | 'waiting_you' | 'no_reply' | 'no_answer' | 'in_touch' | 'contacted' | 'closed' | 'not_delivered'
/**
 * The buyer's own last activity as Avasetu saw it (WhatsApp shares no "last seen"): their latest message to us, their latest
 * moment on the site and the page, and active_now while a page of theirs was open in the last 5 minutes (as Right now).
 */
export interface BuyerSeen {
  wrote_at: string | null
  wrote_on: string | null
  viewed_at: string | null
  page: string | null
  active_now: boolean
}

export interface ContactStatus {
  state: ContactState
  at: string | null
  by: 'them' | 'bot' | 'you' | null
  channel: string | null
  /** Whether one of us ever called or wrote. False: only the bot and automatic messages did. Missing from an older server. */
  person?: boolean
  /** When one of us noted a contact ("Talk done"), if that is later than every message and call on record. */
  noted_at?: string | null
  /** not_delivered only: Meta's reason, e.g. "131026 Message undeliverable" */
  error?: string | null
}

export type Timeline = 'now' | '1_3_months' | '3_6_months' | 'exploring'
export type Financing = 'home_loan' | 'own_funds' | 'undecided'

/** A home, or a shop or office ("commercial": not said which). */
export type UnitKind = 'home' | 'shop' | 'office' | 'commercial'

export interface Requirement {
  unit_kind?: UnitKind | null
  bhk: number | null
  budget_min_inr: number | null
  budget_max_inr: number | null
  timeline: Timeline | null
  financing: Financing | null
  localities: string[]
  /** stated = buyer filled the fields; inferred = parsed from the message; mixed = both */
  source: 'stated' | 'inferred' | 'mixed'
}

export type NextActionType = 'call' | 'whatsapp' | 'schedule_visit' | 'follow_up'
export interface NextAction {
  type: NextActionType
  reason: string
}

export interface LeadMatch {
  listing_id: string
  title: string
  price_inr: number
  locality: string
  match_pct: number
  reasons: string[]
}

export interface FollowUpState {
  due_at: string | null
  overdue: boolean
}

export type NearbyKm = 2 | 5
/** A project near the one a lead is about (GET /inbox/leads/{id}/nearby). */
export interface NearbyProject {
  slug: string
  name: string
  url: string
  area: string | null
  /** Null in `same_area`: no checked position, so no distance. */
  km: number | null
  bhk?: string | string[] | null
  price_label?: string | null
  possession?: string | null
  sold_out?: boolean
}
export interface Nearby {
  km: number
  /** What the distance is measured from; null when neither a project nor an area is known. */
  from: { kind: 'project' | 'area'; name: string } | null
  /** Nearest first, sold-out ones last. */
  items: NearbyProject[]
  /** The same area, without a checked position. */
  same_area: NearbyProject[]
  total: number
}

/** Body of PATCH /inbox/leads/{id}. */
export interface LeadPatch {
  stage?: Stage
  note?: string
  follow_up_at?: string
  /** The date and time to be alerted; null takes the reminder off. Past times are refused. */
  reminder_at?: string | null
  /** A person logged a call: a New lead moves to Contacted; no answer sets a follow-up for tomorrow. */
  call?: 'answered' | 'no_answer'
  /** Only together with a closed stage. */
  outcome?: OutcomeInput
  /** Expected deal value in rupees; 0 takes it off. Valid alone (no note needed). */
  deal_value_inr?: number
  /** The pipeline column it is put in; its stage must be the lead's own or the one in `stage`. */
  column?: string
  /** When the site visit is. */
  visit_at?: string
  /** How the site visit went. */
  visit?: { result: VisitResult; stopping?: Stopping }
  /** Let the bot answer this buyer again. */
  bot?: 'on'
}

export type VisitResult = 'liked' | 'thinking' | 'not_for_me' | 'missed'
export type Stopping = 'price' | 'location' | 'size' | 'possession' | 'loan' | 'family' | 'comparing' | 'other'

/** One column of the pipeline, set once by the admin for everyone (backend tracking/columns.py). It counts as `stage` everywhere. */
export interface PipelineColumn { id: string; name: string; stage: Stage; hidden: boolean }

/** How far the leads (`new` counts all of them) that came in over `days` got (GET /inbox/reach, backend tracking/reach.py): the Dashboard's numbers. */
export interface ReachVisits { name: string; visits: number; liked: number; booked: number; stopping: Stopping | null }
export interface Reach {
  days: number
  steps: Array<{ stage: Stage; count: number }>
  sources: Array<{ source: string; leads: number; visits: number; won: number }>
  visits: Record<'project' | 'source' | 'agent', ReachVisits[]>
}

/** One column's total on the pipeline board (GET /inbox/pipeline, backend tracking/pipeline.py), over every lead of the account. */
export interface PipelineStage {
  stage: Stage
  count: number
  /** Open stages: the typed expected values; won: deal prices; lost and not interested: always 0. Closed ones count the last `closed_days` only. */
  value_inr: number
  /** How many of `count` had a value */
  valued: number
}
export interface PipelineTotals {
  stages: PipelineStage[]
  open: { count: number; value_inr: number; valued: number }
  closed_days: number
  top_lost_reason: LostReason | null
}

export interface FollowupDraft {
  message: string
  whatsapp_url: string
  language: string
  based_on: string[]
}

export type DraftLanguage = 'en' | 'hi' | 'mr'

/** One Ask AI step, in the order the agent should do them. `best` is the assistant that handles this prompt well
 *  (`best_note` what to turn on in it), `paste` what to copy back, `after` what Studio does with the answer. */
export interface AskAiPrompt {
  id: string
  title: string
  use: string
  text: string
  best?: string
  best_note?: string
  paste?: string
  after?: string
  /** Set when this step should be done before the others; the backend puts it first in the list. */
  hint?: string
}
/** checked: every number is in our records; unchecked: a number found nowhere (never kept); words: no numbers. */
export type AskAiStatus = 'checked' | 'unchecked' | 'words'
interface Checked { status: AskAiStatus; missing: string[] }
/** A fact line; `keep` is the text to save as a highlight ('' for unchecked). */
export interface AskAiLine extends Checked { text: string; source: string; keep: string }
export type PictureType = 'building render' | 'amenity' | 'interior' | 'view' | 'master plan' | 'floor plan' | 'location map' | 'price card'
export interface PictureSlot { type: PictureType; shows: string; where: string; text: string; why: string; url?: string | null }
/** A pasted AI answer read in parts (listings/askai.py read_answer). */
/** A listing fact that differs from the MahaRERA record of its number (ai_listing.register.listing_mismatches). */
export interface MahareraMismatch {
  field: 'project_name' | 'locality' | 'possession'
  yours: string
  maharera: string
}

export interface AskAiAnswer {
  lines: AskAiLine[]
  headline: (Checked & { text: string }) | null
  captions: Array<Checked & { text: string }>
  pictures: Array<PictureSlot & Checked>
  reel: Array<Checked & { picture: string; screen: string; spoken: string }>
  missing: string[]
}

export interface TodayHotBuyer {
  id: string
  name: string
  phone: string
  score: number
  temperature: Temperature
  requirement_line: string | null
  top_match: { title: string; match_pct: number } | null
}

export interface TodayFollowUp {
  id: string
  name: string
  phone: string
  due_at: string
  overdue: boolean
  reason: string
}

/** GET /inbox/today ("Your business today"). */
export interface BusinessToday {
  counts: {
    new_enquiries_24h: number
    hot: number
    site_visits: number
    follow_ups_due: number
    uncontacted: number
  }
  hot_buyers: TodayHotBuyer[]
  follow_ups: TodayFollowUp[]
  headline: string
  /** "AI recommends" list (docs/contracts/marketing.md section 4). Absent on older backends. */
  actions?: RecommendedAction[]
  /** Deals closed in the last 30 days (docs/contracts/outcomes.md). Absent on older backends. */
  results?: TodayResults
}

export interface TodayResults {
  period_days: number
  deals_won: number
  deal_value_inr: number
  deals_lost: number
  /** Said no on the call; never part of deals_lost. Absent on older backends. */
  not_interested?: number
  top_source: string | null
  lost_reasons: Partial<Record<LostReason, number>>
}

export type RecommendedActionType = 'call' | 'follow_up' | 'create_marketing' | 'confirm_listing'

export interface RecommendedAction {
  type: RecommendedActionType
  title: string
  detail: string
  priority: 1 | 2 | 3
  lead_id?: string
  listing_id?: string
}

export interface LeadEvent {
  type: string // page_view | listing_view | share | call_click | whatsapp_click | inquiry
  listing_id?: string | null
  source?: string | null
  /** The page it happened on, e.g. /agent/avasetu */
  path?: string | null
  ts: string
}

export type LeadChannel = 'form' | 'chat' | 'whatsapp' | 'dm' | 'comment' | 'post_link' | 'studio'

export interface FirstTouch {
  /** First page of the visit that led to the enquiry */
  landing?: string | null
  /** The outside site that sent them (full URL as the browser gave it) */
  referrer?: string | null
  /** The page the enquiry form was sent from */
  enquiry_page?: string | null
  /** The app whose built-in browser opened the page (instagram, facebook, ...); since 21 Oct */
  app?: string | null
}

/** Why the bot no longer answers this buyer (backend tracking/botoff.py), and since when. */
export interface BotOff {
  why: 'note' | 'reply' | 'handover'
  at: string
}

export interface LeadNote {
  text: string
  ts: string
  stage?: Stage
  /** Who wrote it: their agent page's or their account's name (presales, sales); null on notes from before 5 Dec 2026. */
  by_name?: string | null
}

/** Where a buyer added by hand came from (backend tracking/schemas.HandSource). */
export type HandSource = 'walk_in' | 'phone_call' | 'referral' | 'old_client' | 'site_board' | 'other'

/** Body of POST /inbox/leads: a buyer the agent met outside the website. `consent` must be true (the buyer agreed to be contacted). */
export interface NewLead {
  name: string
  phone: string
  source: HandSource
  note?: string
  consent: boolean
  unit_kind?: UnitKind
  bhk?: number
  budget_min_inr?: number
  budget_max_inr?: number
  timeline?: Timeline
  financing?: Financing
  locality?: string
}

/** Edit buyer: only the fields sent change; a requirement field sent as null is cleared. */
export interface LeadEdit {
  name?: string
  phone?: string
  other_phones?: string[]
  unit_kind?: UnitKind | null
  bhk?: number | null
  budget_min_inr?: number | null
  budget_max_inr?: number | null
  timeline?: Timeline | null
  localities?: string[]
}
/** `same_number`: the new main number is already this lead's, so nothing was saved. */
export interface LeadEditResult { saved: boolean; same_number: { id: string; name: string } | null }

/** Leads that share a phone number (backend tracking/duplicates.py), the one that stays first. */
export interface DuplicateGroup {
  keep_id: string
  leads: Array<{ id: string; name: string | null; phone: string; stage: Stage; holder: string | null; created_at: string | null
    source: string | null; notes: number; calls: number }>
  /** Two different people are working these leads. */
  two_people: boolean
}
export interface Duplicates {
  groups: DuplicateGroup[]
  /** Merges that can still be undone, latest first. */
  merged: Array<{ removed_id: string; into: string; name: string | null; phone: string | null; at: string }>
}

/** One buyer from an imported list (Import buyers). */
export interface ImportRow {
  name: string
  phone: string
  note?: string
  locality?: string
  bhk?: number
  budget_max_inr?: number
}
export type ImportStatus = 'add' | 'exists' | 'repeat' | 'invalid'
export interface ImportCounts { add: number; exists: number; repeat: number; invalid: number }
export interface ImportResult {
  rows: Array<{ line: number; name: string; phone: string; status: ImportStatus; reason?: string; lead_id?: string; lead_name?: string }>
  counts: ImportCounts
  saved: boolean
  added: number
}
export interface ImportRequest {
  rows: ImportRow[]
  source: HandSource
  stage: 'new' | 'contacted'
  consent: boolean
  save: boolean
}

export interface LeadDetail extends Lead {
  requirement?: Requirement | null
  ai_summary?: string
  next_action?: NextAction
  matches?: LeadMatch[]
  notes: LeadNote[]
  /** Set while a person has this buyer: the bot does not answer them until someone turns it back on. */
  bot_off?: BotOff | null
  consent?: unknown
  /** The pages they read in the visit that ended in a website chat lead (checked pages only, oldest first). */
  pages_read?: { label: string; path: string | null }[]
  /** The card the agent got when this buyer was passed to them: every fact known then. */
  handover?: { text: string; at: string | null } | null
  /** The buyer's other numbers (an old one after a change, or the number of a lead merged into this one). */
  other_phones?: string[]
  /** Set when the owner opens a lead he passed: the agent's name. The page is then read only. */
  passed_to?: string | null
  /** Who may see this lead's number, and the request for it (backend tracking/numbers.py). */
  number?: import('./inbox').NumberState
  timeline: LeadEvent[]
  /** Only in the PATCH response, when the lead was marked won with a listing. The app offers to call setListingStatus. */
  suggest_listing_status?: { listing_id: string; status: 'sold' | 'rented' } | null
  /** Their visits to the site, newest first (up to 10). Same shape as LiveStory from the Results screen. */
  visits?: import('./live').LiveStory[]
}

/** One entry of the legacy POST /api/v1/uploads/images response `files[]`. */
export interface UploadedFile {
  id: string
  url: string
  thumbnail_url?: string | null
  original_name?: string
  quality?: PhotoQuality | null
  enhanced_url?: string | null
  use_enhanced?: boolean | null
}

export interface PerformanceItem {
  listing_id: string
  title: string
  price_inr: number
  status: ListingStatus
  views: number
  unique_visitors: number
  enquiries: number
  qualified: number
  site_visits: number
  by_source: Record<string, number>
  /** Won leads attributed to this listing. Absent on older backends. */
  deals?: number
  deal_value_inr?: number
  deals_by_source?: Record<string, number>
}

export type ActivityEventType = 'view' | 'whatsapp_click' | 'call_click' | 'share' | 'enquiry'

/** GET /inbox/listings/{id}/activity (docs/contracts/activity.md section 1). */
export interface ListingActivity {
  listing: { id: string; title: string; status: ListingStatus; price_inr: number }
  totals: {
    views: number
    unique_visitors: number
    enquiries: number
    qualified: number
    site_visits: number
    deals: number
    whatsapp_clicks: number
    call_clicks: number
    shares: number
  }
  by_source: Record<string, { views: number; enquiries: number }>
  /** Last 14 India (IST) days, oldest first, zero-filled. */
  daily: Array<{ date: string; views: number; enquiries: number }>
  /** Newest first. */
  feed: ActivityFeedItem[]
  /** Hottest first, max 10. */
  people: ActivityPerson[]
}

export interface ActivityFeedItem {
  ts: string
  type: ActivityEventType
  /** Visitors are anonymous ("Visitor 2"); a visitor who became a lead shows the lead's name. */
  who: { kind: 'visitor' | 'lead'; label: string; lead_id?: string }
  source: string | null
  text: string
}

export interface ActivityPerson {
  lead_id: string
  name: string
  temperature: Temperature
  score: number
  requirement_line: string | null
  last_activity_at: string
}

/** Whose listings someone who works any agent's can choose (GET /listings/accounts), the house first. */
export interface ListingAccounts {
  house: string
  items: { agent_id: string; name: string; listings: number }[]
}

/** The client interface implemented by both the real API and the fixture API. */
export interface AppApi {
  requestOtp(phone: string): Promise<OtpRequested>
  verifyOtp(phone: string, code: string): Promise<LoginResult>
  createSite(input: SiteCreateInput): Promise<SiteResult>
  updateSite(input: SiteUpdateInput): Promise<unknown>
  getChatConversations(): Promise<ChatConversation[]>
  getFacebookStatus(): Promise<FacebookStatus>
  getWeeklyReport(): Promise<WeeklyReport>
  /** `agent`: another agent's, for someone who may work any (pre-sales). */
  listListings(status?: ListingStatus, agent?: string): Promise<Listing[]>
  listingAccounts(): Promise<ListingAccounts>
  getListing(id: string): Promise<Listing>
  createListing(input: ListingInput, agent?: string): Promise<Listing>
  updateListing(id: string, patch: ListingInput): Promise<Listing>
  publishListing(id: string): Promise<Listing>
  setListingStatus(id: string, status: ListingStatus): Promise<Listing>
  /** Gone for good: off the website, its posts not yet out skipped (posts already out and leads stay). 409 while marketing makes posts. */
  deleteListing(id: string): Promise<void>
  /** Ready prompts for the agent's own ChatGPT, Gemini or Claude, built from what we know of the listing. */
  askAiPrompts(id: string, lang?: DraftLanguage): Promise<AskAiPrompt[]>
  /** Each line of a pasted AI answer, marked by where its numbers are found. */
  askAiCheck(id: string, text: string): Promise<AskAiAnswer>
  /** Where this listing disagrees with the MahaRERA record of its number. */
  mahareraCheck(id: string): Promise<MahareraMismatch[]>
  aiDraft(req: AIDraftRequest): Promise<AIDraft>
  aiDraftProject(regno: string, agent?: string): Promise<AIDraft>
  searchProjects(q: string): Promise<ProjectHit[]>
  suggestAbout(req: AboutSuggestRequest): Promise<AboutSuggestion>
  uploadImages(files: File[]): Promise<UploadedFile[]>
  /** `passed`: also the buyers this desk gave to agents and sales, each with `holder` (admin and presales; ignored for others). */
  listLeads(stage?: Stage, opts?: { passed?: boolean }): Promise<Lead[]>
  getLead(id: string): Promise<LeadDetail>
  /** Projects within 2 or 5 km of the one the lead is about, or of the area they want. */
  getNearby(id: string, km: NearbyKm): Promise<Nearby>
  /** The pipeline board's totals per stage, over every lead (the cards come from listLeads, which stops at 200). */
  getPipeline(opts?: { passed?: boolean }): Promise<PipelineTotals>
  getColumns(): Promise<PipelineColumn[]>
  /** Admin only. A column without an id is a new one. */
  saveColumns(columns: Array<Omit<PipelineColumn, 'id'> & { id?: string }>): Promise<PipelineColumn[]>
  getReach(days: number, opts?: { passed?: boolean }): Promise<Reach>
  /** Add a buyer by hand. `created` is false when the number was already a lead here: `id` is that lead (the note is kept on it). */
  addLead(lead: NewLead): Promise<{ id: string; created: boolean }>
  importLeads(req: ImportRequest): Promise<ImportResult>
  editLead(id: string, edit: LeadEdit): Promise<LeadEditResult>
  /** `otherId` folds into `keepId` and is removed. */
  mergeLeads(keepId: string, otherId: string): Promise<{ id: string; merged: string }>
  /** Owner only: leads sharing a number, merging a group of them, and taking a merge back. */
  duplicates(): Promise<Duplicates>
  mergeDuplicates(keepId: string, otherIds: string[]): Promise<{ id: string; merged: string[] }>
  undoMerge(removedId: string): Promise<{ id: string; restored: string }>
  /** Legacy form `updateLead(id, stage, note?)` still works; the patch form also carries follow_up_at and, with won/lost, `outcome`. */
  updateLead(id: string, stageOrPatch: Stage | LeadPatch, note?: string): Promise<LeadDetail>
  getToday(): Promise<BusinessToday>
  createFollowupDraft(id: string, language?: DraftLanguage): Promise<FollowupDraft>
  /** Start marketing: step 1 gathers the property facts (shown on the listing page), step 2 makes the posts. 409 unless live. */
  startMarketingRun(listingId: string, again?: boolean, language?: DraftLanguage, pick?: number): Promise<MarketingRun>
  /** The latest run, or null when marketing was never started for this listing. */
  getMarketingRun(listingId: string): Promise<MarketingRun | null>
  /** Send the finished run's posts to the approval calendar as planned rows (one a day). 409 before the posts exist. */
  sendRunToCalendar(listingId: string): Promise<MarketingRun>
  /** Answer one of the run's questions (value null = not sure); the last answer lets the run make the posts. 422 for a bad answer. */
  answerRunQuestion(listingId: string, key: string, value: unknown): Promise<MarketingRun>
  /** Save an edited caption for one post; `problems` are the checks' warnings (the text is kept). Planned calendar rows follow. */
  editRunPost(listingId: string, angle: string, caption: string): Promise<{ run: MarketingRun; problems: string[] }>
  /** Make one post again with a note ("mention MIDC"), from the kept facts and under every check. 422 when no version passes. */
  redoRunPost(listingId: string, angle: string, note: string): Promise<MarketingRun>
  /** Each calendar row of the latest run: when, where, waiting/approved/posted, with its clicks and interests. */
  getCampaignResults(listingId: string): Promise<CampaignResult[]>
  /** The same results with paid-boost and free-post totals. */
  getCampaignReport(listingId: string): Promise<CampaignReport>
  /** Record that the agent boosted on Facebook, with the spend they set. */
  markBoosted(listingId: string, dailySpendInr: number, days: number): Promise<MarketingRun>
  /** Make the boost kit again (after a failure). */
  remakeBoost(listingId: string): Promise<MarketingRun>
  /** `note`: what to stress or change ("lead with the 20:20:30:30 plan"); the creative room meets again with it */
  remakeReels(listingId: string, note?: string): Promise<MarketingRun>
  /** One reel's voice-over (`reel`: an ad reel's angle, or 'video'), made in the background. */
  voiceReel(listingId: string, reel: string, language: VoiceLanguage, gender: VoiceGender, style: VoiceStyle): Promise<MarketingRun>
  getPerformance(): Promise<PerformanceItem[]>
  /** Per-listing activity (views, sources, people, feed). 404 for a listing that is not yours. */
  getListingActivity(id: string, limit?: number): Promise<ListingActivity>
  /** "Yes, still available": stamps the listing as confirmed. 409 unless it is live or under offer. */
  confirmAvailable(id: string): Promise<Listing>
}

/** One "Start marketing" run (POST/GET /listings/{id}/campaign): facts first, then posts (drafts; posting needs approval). */
export interface RunQuestion {
  key: string
  text: string
  options: { label: string; value: unknown }[]
  /** When set, the agent may type an answer instead (the placeholder, e.g. a MahaRERA number). */
  free_text?: string
}

/** A reel's voice-over language: Hinglish, English or Marathi. */
export type VoiceLanguage = 'hinglish' | 'en' | 'mr'
export type VoiceGender = 'female' | 'male'
/** Story: a small story spoken to one viewer, facts where they matter; Facts: each screen line said plainly. */
export type VoiceStyle = 'story' | 'facts'
export interface VoiceChoice { key: VoiceLanguage; label: string; sample: string }

/** A reel of a marketing run. `voice`: 'off' (our music only), 'spoken' (its voice-over, asked from Studio), 'kept' (the
 *  video's own speech); voice_state while one is asked: queued, making, done or failed (voice_error says why). */
export interface MarketingReel {
  kind: 'ad' | 'slides' | 'walkthrough' | 'video'
  angle?: string
  format?: string
  script?: { hook: string; beats: string[]; payoff: string; cta: string; by: string; checked?: string[] }
  video?: string | null
  status?: string
  note?: string
  caption?: string
  heard?: string[]
  voice?: 'off' | 'spoken' | 'kept' | string | null
  voice_state?: 'queued' | 'making' | 'done' | 'failed' | null
  voice_language?: VoiceLanguage
  voice_gender?: VoiceGender
  voice_style?: VoiceStyle
  voice_error?: string
  /** When it was drawn and how long that took; when its voice was asked and done, and how long that took (UTC ISO). */
  seconds?: number
  made_at?: string
  made_in_s?: number
  voice_asked_at?: string
  voiced_at?: string
  voice_took_s?: number
  music?: { title: string; artist?: string; mood?: string } | null
}

export interface MarketingRun {
  id: string
  listing_id: string
  status: 'queued' | 'facts' | 'asking' | 'posts' | 'done' | 'failed'
  step?: 'facts' | 'room' | 'posts' | 'plan' | 'content' | 'design' | 'reels' | 'boost' | null
  /** The campaign plan: the angles chosen (overview first), each one's headline as written, and how far it got. */
  plan?: { angle: string; headline: string; was?: string; state: 'planned' | 'content' | 'designed' | 'dropped' }[]
  /** Angles left out of the plan, and why. */
  skipped?: Record<string, string>
  /** While status is 'asking': what the agent must answer before the posts are made (one plot or a layout, sizes...). */
  questions?: RunQuestion[]
  /** The posts' language (cards and captions); English when absent. */
  language?: DraftLanguage
  facts?: { usable: number; held: number; maharera?: string | null; how?: string; nearby: number; notes: string[] } | null
  page_url?: string | null
  posts: { angle: string; layout?: string; format?: string; images: string[]; caption: string; used_llm?: boolean; edited?: boolean; redos?: number; note?: string }[]
  dropped?: Record<string, string>
  error?: string
  created_at?: string | null
  facts_done_at?: string | null
  finished_at?: string | null
  /** An ad reel per post (format: price_reveal, three_reasons, pov, myth_fact, checklist), older runs' slides reels, the video
   *  reel and the walkthrough reel (rendered by its own queue: status may lag). */
  reels?: MarketingReel[]
  /** The voice-over options, each with how a reel then opens. */
  voice_choices?: VoiceChoice[]
  /** A reels remake asked from Studio: making, done or failed (reels_error says why). */
  reels_state?: 'making' | 'done' | 'failed' | null
  /** the agent's note the reels were last remade with */
  reels_note?: string
  reels_error?: string
  /** What the listing's project files said (the builder's claims, not checked facts). */
  files?: { brochure?: { claims?: string[]; rera_no?: string | null; rera_missing?: boolean; error?: string | null; pages?: number } }
  /** Rows planned in the approval calendar, once sent. */
  calendar?: { angle: string; channel: string; row_id: string; due_at: string }[]
  /** Paid boost kit (reel, photos, texts, Facebook guide); absent until the backend offers one. */
  boost?: RunBoost | null
  /** The creative room: the brief, three pitches, the director's scores and the campaign chosen (English runs). */
  room?: CreativeRoomDoc | null
  /** The pitch the agent chose (1-based), when this run was made for one. */
  pick?: number | null
}

export interface RoomPiece {
  role: string
  format: string
  headline: string
  lines: string[]
  visual?: string
  ask?: string
  reel?: { hook: string; beats: string[]; payoff: string; cta: string } | null
  /** Whose pitch the director took it from. */
  source?: { pitch: number; by: string } | null
}

export interface CreativeRoomDoc {
  brief: { positioning?: string; tier?: string; buyers?: { who: string; why?: string }[]; idea?: string; tone?: string; avoid?: string[] }
  pitches: { by: string; name: string; idea: string; pieces: RoomPiece[]; score?: number | null; note?: string }[]
  chosen: number
  why: string
  campaign: { name: string; idea: string; pieces: RoomPiece[] }
  facts: number
  /** The room talking before the director decides: each seat builds on another pitch and names a concern. */
  discussion?: { talk: { seat: string; builds_on: number; build: string; concern: string }[]; best: { pitch: number; idea: string }[] } | null
}

export interface BoostCopy { primary_text: string; headline: string }

export interface RunBoost {
  state: 'making' | 'ready' | 'boosted' | 'finished' | 'failed'
  error?: string
  /** Free posts get two days first; boosting earlier is allowed. */
  ready_at?: string | null
  reel?: { video_url: string; poster_url: string; duration_s: number }
  carousel?: { images: string[]; zip_url: string }
  copy?: { reel: BoostCopy; post: BoostCopy; cta: string }
  wa_prefill: string
  wa_link: string
  tracked_link: string
  codes: { reel: string; post: string }
  guide: {
    objective_label: string; area: string; radius_km: number; age_min: number; age_max: number
    daily_budget_inr: number; days: number; carousel_daily_inr: number; carousel_delay_days: number
  }
  meta_open_url: string
  reel_permalink?: string | null
  boosted_at?: string | null
  daily_spend_inr?: number | null
  days?: number | null
}

/** GET /listings/{id}/campaign/results in full: the rows plus paid and free totals. */
export interface CampaignReport {
  items: CampaignResult[]
  boost_results?: { clicks: number; interests: number; spend_inr: number; cost_per_enquiry: number | null } | null
  organic?: { clicks: number; interests: number } | null
}

/** GET /listings/{id}/campaign/results: one calendar row of the latest run with the leads its interest link brought. */
export interface CampaignResult {
  angle: string
  kind: 'post' | 'reel' | string
  channel: 'instagram' | 'facebook_page' | string
  state: 'waiting' | 'approved' | 'posted' | 'failed' | 'skipped' | 'removed'
  due_at: string | null
  posted_at: string | null
  permalink: string | null
  clicks: number
  interests: number
}
