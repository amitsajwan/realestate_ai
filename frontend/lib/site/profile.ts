import { serverApiBase, fixturesForced, KEEP_S } from './api'

/** A project's profile (backend areastats/profile.py): highlights checked against the builder's site (or two sites), and
 *  pictures and floor plans from the builder's own project page. Read only while the project is being built. */
export interface ProfilePicture {
  /** our copy, served from /uploads */
  url: string
  /** the 640 px copy a phone is sent, once the backend has made it (platform.media.make_small); absent before then */
  small_url?: string | null
  width: number | null
  height: number | null
  alt: string
  /** the builder's site it came from, and the page it was on */
  site: string | null
  page_url: string | null
  /** builder: the builder's own site; ai: an illustration drawn by AI from the MahaRERA facts, not the project (backend
   *  profile.illustrations); brochure: a page of the builder's brochure an agent uploaded (backend profile.brochure_pictures).
   *  Pictures copied from other sites stay on the record and are never sent (backend pages.shown_pictures, 2026-10-29). */
  source?: 'builder' | 'brochure' | 'ai' | 'agent' | 'manual'
  credit?: string | null
  source_url?: string | null
  /** the owner's own label in Studio's photo tool; the three plan kinds are sent in `plans`, never in `photos` (lib/site/floorPlans) */
  photo_kind?: 'render' | 'real' | 'floor_plan' | 'master_plan' | 'site_plan'
  /** what the owner's plan says about itself (backend projectphotos/plans.py): the line under it and the home it draws */
  label?: string | null
  plan_type?: 'unit' | 'typical_floor' | null
  bhk?: number | null
  tower?: string | null
  /** the registration the plan belongs to, when the page stands for several */
  regno_part?: string | null
  taken_on?: string | null
  unit_type?: string | null
  size_sqft?: number | null
  /** Date the approved plan was found and checked for the project page. */
  found_at?: string | null
}

/** What the builder's brochure says, each with the page it is on (backend profile.brochure_facts): carpet areas only when they
 *  agree with the page, amenities and specifications as the brochure lists them. */
export interface BrochureFacts {
  carpet: { bhk: string; low: number; high: number; page: number }[]
  amenities: { items: string[]; page: number } | null
  specs: { items: string[]; page: number } | null
}

export interface ProjectProfile {
  read_at: string | null
  highlights: { topic: string; text: string; official: boolean; sources: { site: string; url: string | null }[] }[]
  photos: ProfilePicture[]
  plans: ProfilePicture[]
  /** our copy of the builder's brochure, proved by its MahaRERA number; given only after the plans form */
  brochure?: { url: string; pages: number } | null
  brochure_facts?: BrochureFacts | null
}

/** The profile for a registration (its tower group's), or null. Optional extra on a page: any failure just hides it. */
export async function getProfile(regno: string | null | undefined): Promise<ProjectProfile | null> {
  if (fixturesForced() || !regno) return null
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), 4000)
  try {
    const res = await fetch(serverApiBase() + '/api/v1/public/register/profile/' + encodeURIComponent(regno), {
      headers: { Accept: 'application/json' }, next: { revalidate: KEEP_S }, signal: ctrl.signal,
    })
    if (!res.ok) return null
    const body = (await res.json()) as ProjectProfile
    return body && (body.highlights?.length || body.photos?.length || body.plans?.length || body.brochure_facts || body.brochure) ? body : null
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}
