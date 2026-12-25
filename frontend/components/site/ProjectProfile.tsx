import React from 'react'
import { confirmedHighlight } from '@/lib/site/confirmed'
import SourceKind from './SourceKind'
import { formatDay } from '@/lib/site/projects'
import type { ProfilePicture, ProjectProfile as Profile } from '@/lib/site/profile'
import { Credit, Picture, distinctPhotos, sourceOf } from '@/components/site/ProfilePictures'
import type { Drawing } from '@/components/site/Plans3D'
import FloorPlans from '@/components/site/FloorPlans'
import { isPlan, planGroup } from '@/lib/site/floorPlans'

/** Highlights, the builder's pictures and floor plans of a project still being built (backend areastats/profile.py). `part` shows
 * one of them, so a page can put the pictures first and the plans next to the prices. Verified builder plans are open to read;
 * the full price sheet remains available through the enquiry form. `skip` is a
 * picture already shown elsewhere on the page (the register page's hero), so the gallery does not repeat it. `omit` leaves out
 * highlight topics the page already says (the register page's hero names the BHK types, so its "homes" bullet would repeat them).
 * `plans3d`: our 3D drawings of checked plans, shown beside their source plans. */
const FACT_TOPICS = ['open_space', 'homes', 'towers', 'design']

export { confirmedHighlight }

/** One list of highlights. Where a point was read is said only when it matters, the builder's own site; the sources stay on the
 *  record (owner 2026-11-04: "(2 property sites)", do we need to give this detail?). */
function Points({ items }: { items: Profile['highlights'] }) {
  return (
    <ul className="mt-3 space-y-2">
      {items.map((h) => (
        <li key={h.topic} className="flex gap-2 text-slate-800">
          <span aria-hidden className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--site-primary,#0f2340)]" />
          <span>
            {h.text}.{' '}
            {h.official && <span className="text-xs text-slate-500">(<SourceKind sources={h.sources.slice(0, 1)} official />)</span>}
          </span>
        </li>
      ))}
    </ul>
  )
}

/** What the builder's brochure says (backend profile.brochure_facts), each list with its page: carpet areas only when they agree
 *  with the rest of the page, so a brochure for another phase never contradicts the prices above it. */
function BrochureSays({ facts, name }: { facts: NonNullable<Profile['brochure_facts']>; name: string }) {
  const sqft = (n: number) => n.toLocaleString('en-IN')
  return (
    <section aria-labelledby="brochure-title" data-testid="brochure-facts">
      <h2 id="brochure-title" className="text-xl font-bold">From the builder&apos;s brochure</h2>
      {facts.carpet.length > 0 && (
        <ul className="mt-3 space-y-1 text-slate-800">
          {facts.carpet.map((c) => (
            <li key={c.bhk}>
              {c.bhk}: {c.low === c.high ? sqft(c.low) : `${sqft(c.low)} to ${sqft(c.high)}`} sq ft carpet
              {c.page > 0 && <span className="text-xs text-slate-500"> (page {c.page})</span>}
            </li>
          ))}
        </ul>
      )}
      {facts.amenities && (
        <>
          <h3 className="mt-4 font-semibold">Amenities the brochure lists{facts.amenities.page > 0 && <span className="text-xs font-normal text-slate-500"> (page {facts.amenities.page})</span>}</h3>
          <p className="mt-1 text-slate-800">{facts.amenities.items.join(', ')}.</p>
        </>
      )}
      {facts.specs && (
        <>
          <h3 className="mt-4 font-semibold">Specifications{facts.specs.page > 0 && <span className="text-xs font-normal text-slate-500"> (page {facts.specs.page})</span>}</h3>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-800">{facts.specs.items.map((x) => <li key={x}>{x}</li>)}</ul>
        </>
      )}
      <p className="mt-2 text-xs text-slate-600">As printed in {name}&apos;s brochure, which carries its MahaRERA number. The builder&apos;s word, not checked by us.</p>
    </section>
  )
}

export default function ProjectProfile({ profile, name, part, skip, omit = [], plans3d = [], photoPreview = false, count, sitePlans = [] }: {
  profile: Profile | null | undefined; name: string; part?: 'highlights' | 'photos' | 'plans'; skip?: string | null
  omit?: string[]; plans3d?: Drawing[]; photoPreview?: boolean
  /** the master and site plans, shown in Pictures under the photos when the page's Homes block carries the unit plans: they are
   *  about the whole project, not one home */
  sitePlans?: ProfilePicture[]
  /** the page's whole photo count, the hero's picture included, so "See all N" says the hero's "1 / N" (2026-12-17: "1/8" above
   *  "See all 7") */
  count?: number
}) {
  const showPlans = !part || part === 'plans'
  if (!profile && !showPlans) return null
  const plans = profile?.plans ?? []
  const brochure = profile?.brochure
  const plansSection = showPlans && (
    <section aria-labelledby="plans-title" data-testid="plans" id="floor-plans" className="scroll-mt-20">
      {/* the heading names only what is under it: a project with a brochure and no plan said "Floor plans" over none */}
      <h2 id="plans-title" className="text-xl font-bold">{plans.length || plans3d.length || !brochure ? `Floor plans${brochure ? ' and brochure' : ''}` : 'Brochure'}</h2>
      {plans.length + plans3d.length > 0 && <FloorPlans plans={plans} drawings={plans3d} name={name} />}
      {plans.length > 0 && <Credit pics={plans} name={name} plans />}
      {brochure && <a href={brochure.url} target="_blank" rel="noopener nofollow" data-testid="brochure-download"
        className="mt-4 inline-flex min-h-[48px] items-center justify-center rounded-xl border-2 border-[var(--site-primary,#0f2340)] px-5 font-bold text-[var(--site-primary,#0f2340)] no-underline">
        Download the {name} brochure (PDF{brochure.pages ? `, ${brochure.pages} pages` : ''})
      </a>}
      {plans.length + plans3d.length === 0 && !brochure && <p className="mt-2 text-slate-700">We have not found the builder&apos;s floor plans yet.</p>}
    </section>
  )
  if (!profile) return plansSection || null
  const highlights = !part || part === 'highlights' ? profile.highlights.filter((h) => confirmedHighlight(h) && !omit.includes(h.topic)) : []
  // land, towers and the like are facts about the project, not amenities; land first, it is what buyers ask (owner 2026-11-04)
  const projectFacts = FACT_TOPICS.flatMap((t) => highlights.filter((h) => h.topic === t))
  const amenities = highlights.filter((h) => !FACT_TOPICS.includes(h.topic))
  // no AI illustration on any page (owner 2026-12-01): the backend no longer sends them, this is the last check
  // nor a plan: it shows in Floor plans (lib/site/floorPlans, owner 2026-12-24)
  const photos = !part || part === 'photos' ? distinctPhotos(profile.photos ?? []).filter((x) => sourceOf(x) !== 'ai' && !isPlan(x) && (!skip || x.url !== skip)) : []
  const drawn = photos.length > 0 && photos.every((p) => sourceOf(p) === 'ai')
  return (
    <>
      {highlights.length > 0 && (
        <section aria-labelledby="highlights-title" data-testid="highlights">
          {projectFacts.length > 0 && (
            <>
              <h2 id={amenities.length ? 'facts-title' : 'highlights-title'} className="text-xl font-bold">Project facts</h2>
              <Points items={projectFacts} />
            </>
          )}
          {amenities.length > 0 && (
            <>
              <h2 id="highlights-title" className={`text-xl font-bold${projectFacts.length ? ' mt-6' : ''}`}>Amenities</h2>
              <Points items={amenities} />
            </>
          )}
          {/* "dates and bookings come only from MahaRERA" stood here on every page; the Sources panel says where each fact is from */}
          {profile.read_at && <p className="mt-2 text-xs text-slate-600">Last checked {formatDay(profile.read_at)}.</p>}
        </section>
      )}
      {(!part || part === 'highlights') && profile.brochure_facts && <BrochureSays facts={profile.brochure_facts} name={name} />}
      {photos.length > 0 && (
        <section aria-labelledby="photos-title" data-testid="photos">
          <h2 id="photos-title" className="text-xl font-bold">{drawn ? 'What it could look like' : 'Pictures'}</h2>
          {/* the project page's preview is one row of four on a desktop, no full-width first photo, so the prices above it and
              the sections under it stay near the top (spec Part 3, 2026-12-18); a phone keeps its large first photo */}
          <div className={photoPreview
            // a phone swipes one row (CSS scroll-snap, no slider script, every photo a real <img> in the HTML); a desktop shows four across
            ? 'mt-3 -mx-4 flex snap-x snap-mandatory gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:grid sm:grid-cols-4 sm:overflow-visible sm:px-0'
            : 'mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3'} data-testid="photo-grid">
            {photos.slice(0, photoPreview ? 4 : undefined).map((p, i) => (
              <div key={p.url} className={photoPreview ? 'aspect-[4/3] w-[72%] max-w-[300px] shrink-0 snap-start sm:w-auto sm:max-w-none' : i === 0 ? 'col-span-2 aspect-[16/9] sm:col-span-3' : 'aspect-[4/3]'}>
                <Picture pic={p} eager={i === 0} fallback={`${name} – project photo ${i + 1}`} />
              </div>
            ))}
          </div>
          {photoPreview && photos.length > 4 && (
            <details className="mt-3">
              <summary className="inline-flex min-h-11 cursor-pointer items-center rounded-full border border-slate-300 px-4 font-semibold text-[#0f2340]">
                All {count ?? photos.length} photos
              </summary>
              <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3">
                {photos.slice(4).map((p, i) => <div key={p.url} className="aspect-[4/3]"><Picture pic={p} fallback={`${name} – project photo ${i + 5}`} /></div>)}
              </div>
            </details>
          )}
          <Credit pics={photos} name={name} />
          {sitePlans.length > 0 && (
            <div className="mt-5" data-testid="site-plans">
              <h3 className="text-lg font-semibold text-slate-900">{sitePlans.some((x) => planGroup(x).key === 'site') && !sitePlans.some((x) => planGroup(x).key === 'master') ? 'Site plan' : 'Master plan'}</h3>
              <FloorPlans plans={sitePlans} name={name} />
              <Credit pics={sitePlans} name={name} plans />
            </div>
          )}
        </section>
      )}
      {plansSection}
    </>
  )
}
