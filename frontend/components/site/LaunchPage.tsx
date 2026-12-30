import React from 'react'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import EnquiryForm, { type EnquiryChoice } from '@/components/site/EnquiryForm'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { Credit, Picture, distinctPhotos, sourceOf } from '@/components/site/ProfilePictures'
import TrackedLink from '@/components/site/TrackedLink'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { pageWhatsApp } from '@/lib/site/links'
import type { CommuteBlock, SchoolsBlock } from '@/lib/site/research'
import { readableName } from '@/lib/site/format'
import { projectPath } from '@/lib/site/paths'
import { cardPossession, homesOf, longDay, possessionOf, type RegisterListItem, type RegisterProject, type BuilderLogo } from '@/lib/site/register'
import type { Launch } from '@/lib/site/launch'
import type { LaunchLists } from '@/lib/site/launchLists'

/** The enquiry form's colours on this page. */
const LAUNCH_VARS = { ...AVASETU_SITE_VARS, '--site-primary': '#1c3529' } as React.CSSProperties

const NAV = [['#overview', 'Overview'], ['#homes', 'Homes'], ['#gallery', 'Gallery'], ['#location', 'Location'], ['#enquire', 'Express interest']]
const minutes = ([low, high]: [number, number]) => (low === high ? `${low}` : `${low} to ${high}`) + ' min'
const sqft = (n: number) => n.toLocaleString('en-IN')

/** A launch domain's one page, in the shape buyers know from builders' own launch sites. Everything it says about the project
 *  comes from the registration (`project`); without one (a local preview) each such line says it is waiting for MahaRERA, never
 *  a guess. The first line and the footer say whose page it is: a page on a domain with the builder's name in it, without them,
 *  would pass as the builder's own. */
export default function LaunchPage({ launch, project, lists, whatsappDigits, whatsappUrl, callUrl, siteUrl, schools, commute }: {
  launch: Launch; project: RegisterProject | null; lists: LaunchLists; siteUrl: string
  /** the number offered after an enquiry */
  whatsappDigits: string | null
  /** the WhatsApp chat and the call line of the project pages (lib/site/links.ts); a button without one is not drawn */
  whatsappUrl?: string | null; callUrl?: string | null
  schools?: SchoolsBlock | null; commute?: CommuteBlock | null
}) {
  const name = project ? project.marketed_name || project.name : launch.name
  const facts = registrationFacts(project)
  const topic = `${name} (launch page)`
  const choices: EnquiryChoice[] = [
    { label: 'Express interest', anchor: 'enquire', title: 'Express your interest', topic: `${topic}: express interest`,
      waMessage: `Hi, I am interested in ${name}.`, submitLabel: 'Express interest' },
    { label: 'Price sheet', anchor: 'price-sheet', title: 'Get the price sheet and floor plans', topic: `${topic}: price sheet`,
      waMessage: `Hi, please send the price sheet for ${name}.`, submitLabel: 'Send me the price sheet' },
    { label: 'Site visit', anchor: 'visit', title: 'Book a site visit', topic: `${topic}: site visit`,
      waMessage: `Hi, I would like to visit ${name}.`, submitLabel: 'Ask for a visit' },
  ]
  const { agent } = launch
  const whatsapp = pageWhatsApp(whatsappUrl, name, project?.slug ?? 'godrej-upper-kharadi')
  const photos = distinctPhotos(project?.profile?.photos ?? []).slice(0, 6)
  // the top of the page takes the builder's own picture, never an agent's or an AI drawing
  const hero = photos.find((p) => ['builder', 'manual', 'brochure'].includes(sourceOf(p)))
  const homes = project?.home_sizes ?? []
  const nearSchools = schools?.schools.slice(0, 5) ?? []
  const nav = NAV.filter(([href]) => (href !== '#homes' || homes.length > 0) && (href !== '#gallery' || photos.length > 0)
    && (href !== '#location' || nearSchools.length > 0 || !!commute?.rows.length))
  const gold = 'inline-flex min-h-[48px] items-center justify-center bg-[#c9a25d] px-6 font-semibold text-[#14211b] no-underline'
  const line = 'inline-flex min-h-[48px] items-center justify-center border border-white/60 px-6 font-semibold text-white no-underline'
  const title = 'font-serif text-3xl font-normal tracking-tight text-[#14211b] sm:text-4xl'
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings and buttons
    <div data-surface="v2" className="bg-white pb-20 text-slate-900 lg:pb-0" style={LAUNCH_VARS}>
      <TrackingBeacon agentSlug={agent.slug} />
      {!project && (
        <p role="status" className="bg-[#c9a25d] px-4 py-2 text-center text-sm font-semibold text-[#14211b]">
          Preview, not published. This page goes live only after MahaRERA registers the project.
        </p>
      )}
      <p className="bg-[#f6f3ec] px-4 py-2 text-center text-sm text-slate-700">
        {agent.name}, MahaRERA-registered agent {agent.reraNo}, with Avasetu. This is not Godrej Properties&apos; website.
      </p>
      <nav aria-label="On this page" className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <ul className="mx-auto flex max-w-6xl list-none gap-6 overflow-x-auto px-4 py-0">
          {nav.map(([href, label]) => (
            <li key={href} className="flex-none">
              <a href={href} className="inline-flex min-h-[48px] items-center text-sm font-medium text-[#14211b] no-underline">{label}</a>
            </li>
          ))}
        </ul>
      </nav>

      <header className="relative overflow-hidden bg-[#1c3529] text-white">
        {hero ? (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={hero.url} alt="" fetchPriority="high" className="absolute inset-0 h-full w-full object-cover" />
            <div aria-hidden="true" className="absolute inset-0 bg-[#14211b]/75 sm:bg-transparent sm:bg-gradient-to-r sm:from-[#14211b]/90 sm:via-[#14211b]/70 sm:to-[#14211b]/30" />
          </>
        ) : <Skyline />}
        <div className="relative mx-auto max-w-6xl px-4 pb-40 pt-16 sm:pb-52 sm:pt-28">
          <p className="text-sm font-medium text-[#e6cf9f]">New launch in Upper Kharadi, Pune</p>
          <h1 className="mt-3 max-w-3xl font-serif text-4xl font-normal leading-tight tracking-tight text-white sm:text-6xl">{name}</h1>
          <p className="mt-4 max-w-xl text-lg text-white/85">
            Express your interest for the price sheet, floor plans and a site visit.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href="#enquire" className={gold}>Express interest</a>
            <a href="#visit" className={line}>Book a site visit</a>
            {whatsapp && <TrackedLink href={whatsapp} target="_blank" rel="noopener noreferrer" event="whatsapp_click" agentSlug={agent.slug}
              className={line + ' hidden lg:inline-flex'}>WhatsApp</TrackedLink>}
            {callUrl && <TrackedLink href={callUrl} event="call_click" agentSlug={agent.slug} className={line + ' hidden lg:inline-flex'}>Call</TrackedLink>}
          </div>
          <p className="mt-6 text-sm text-white/85">
            MahaRERA registration: <span className="font-semibold text-white">{project ? project.regno : 'awaited'}</span>
          </p>
          {hero && <p className="mt-1 text-sm text-white/85">Picture: the builder&apos;s. Its credit is in the <a href="#gallery" className="text-white underline">gallery</a>.</p>}
        </div>
      </header>

      <div className="mx-auto grid max-w-6xl gap-12 px-4 py-14 lg:grid-cols-[1fr_24rem] lg:items-start">
        <div className="min-w-0 space-y-16">
          <section id="overview" aria-labelledby="facts-title" className="scroll-mt-16">
            <h2 id="facts-title" className={title}>The project at a glance</h2>
            <dl className="mt-6 grid gap-x-8 sm:grid-cols-2">
              {facts.map(([label, value]) => (
                <div key={label} className="border-t border-slate-200 py-4">
                  <dt className="text-sm text-slate-600">{label}</dt>
                  <dd className="m-0 mt-1 break-words text-lg font-semibold">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-sm text-slate-600">
              Source: MahaRERA.{' '}
              {project?.maharera_url && (
                <a href={project.maharera_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#1c3529] underline">
                  Open the MahaRERA record<span className="sr-only"> (opens in a new tab)</span>
                </a>
              )}
            </p>
            {launch.land && (
              <>
                <h3 className="mt-8 text-lg font-semibold">What {launch.builderName} has announced here</h3>
                <p className="mt-2 max-w-prose text-slate-700">{launch.land}</p>
              </>
            )}
          </section>

          {homes.length > 0 && (
            <section id="homes" aria-labelledby="homes-title" className="scroll-mt-16">
              <h2 id="homes-title" className={title}>Homes</h2>
              <ul className="mt-6 grid list-none gap-4 p-0 sm:grid-cols-2">
                {homes.map((h) => (
                  <li key={h.bhk + h.kind} className="bg-[#f6f3ec] p-5">
                    <p className="font-serif text-2xl">{h.bhk}</p>
                    <p className="mt-1 text-slate-700">{h.low === h.high ? sqft(h.low) : `${sqft(h.low)} to ${sqft(h.high)}`} sq ft {h.kind}</p>
                    <a href="#price-sheet" className="mt-3 inline-flex min-h-[44px] items-center font-semibold text-[#1c3529] underline">Ask for the price</a>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {photos.length > 0 && (
            <section id="gallery" aria-labelledby="gallery-title" className="scroll-mt-16">
              <h2 id="gallery-title" className={title}>Gallery</h2>
              <div className="mt-6 grid gap-3 sm:grid-cols-2">
                {photos.map((p) => <Picture key={p.url} pic={p} fallback={`${name} project picture`} />)}
              </div>
              <Credit pics={photos} name={name} />
            </section>
          )}

          {(nearSchools.length > 0 || !!commute?.rows.length) && (
            <section id="location" aria-labelledby="location-title" className="scroll-mt-16">
              <h2 id="location-title" className={title}>Upper Kharadi, by road</h2>
              {!!commute?.rows.length && (
                <>
                  <ul className="mt-6 list-none divide-y divide-slate-200 border-y border-slate-200 p-0">
                    {commute.rows.map((r) => (
                      <li key={r.hub} className="py-3 sm:flex sm:justify-between sm:gap-4">
                        <span className="font-semibold">{r.hub}</span>
                        <span className="block text-slate-700 sm:text-right">{r.km} km, {minutes(r.am)} at 9 am</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-2 text-sm text-slate-600">
                    Weekday drive times from the middle of Upper Kharadi, not from the site. {commute.sources.map((s) => s.name).join(', ')}, read {longDay(commute.updated)}.
                  </p>
                </>
              )}
              {schools && nearSchools.length > 0 && (
                <>
                  <h3 className="mt-8 text-lg font-semibold">Schools nearby</h3>
                  <ul className="mt-3 list-none divide-y divide-slate-200 border-y border-slate-200 p-0">
                    {nearSchools.map((s) => (
                      <li key={s.name} className="flex justify-between gap-4 py-3">
                        <span>{s.name}</span><span className="whitespace-nowrap text-slate-700">{s.km} km</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-2 text-sm text-slate-600">
                    Straight-line distances from the middle of Upper Kharadi. {schools.sources.map((s) => s.name).join(', ')}.
                  </p>
                </>
              )}
            </section>
          )}
        </div>

        <div className="lg:sticky lg:top-20">
          <EnquiryForm agentSlug={agent.slug} agentName={agent.name} agentPhone={whatsappDigits} topic={topic}
            waMessage={`Hi, I am interested in ${name}.`} choices={choices} />
        </div>
      </div>

      <ProjectCards id="builder" title={`${launch.builderName} projects in Pune`} logo={lists.logo} name={launch.builderName} items={lists.builder} siteUrl={siteUrl}
        more={{ href: `${siteUrl}/builders/${launch.builder}`, label: `All ${launch.builderName} projects on Avasetu` }} />
      <ProjectCards id="nearby" title="Also being built in Upper Kharadi" items={lists.nearby} siteUrl={siteUrl}
        more={{ href: `${siteUrl}/pune/${launch.areaKey.replace(/_/g, '-')}`, label: 'All registered projects in Upper Kharadi' }} />

      <footer className="bg-[#1c3529] py-10 text-sm text-white/85">
        <div className="mx-auto max-w-6xl space-y-2 px-4">
          <p>
            Marketed by {agent.name}, a registered real estate agent (MahaRERA {agent.reraNo}), with Avasetu. Not the website of
            Godrej Properties. Project and company names belong to their owners.
          </p>
          <p>
            Check any project and agent at{' '}
            <a href="https://maharera.maharashtra.gov.in" className="text-white underline">maharera.maharashtra.gov.in</a>.
          </p>
          <p className="flex flex-wrap gap-4">
            <a href="/privacy" className="text-white underline">Privacy</a>
            <a href="/terms" className="text-white underline">Terms</a>
          </p>
        </div>
      </footer>

      <div data-testid="launch-bar" className="fixed inset-x-0 bottom-0 z-30 flex border-t border-slate-200 bg-white lg:hidden">
        {callUrl && <TrackedLink href={callUrl} event="call_click" agentSlug={agent.slug}
          className="flex min-h-[56px] flex-1 items-center justify-center font-semibold text-[#1c3529] no-underline">Call</TrackedLink>}
        {whatsapp && <TrackedLink href={whatsapp} target="_blank" rel="noopener noreferrer" event="whatsapp_click" agentSlug={agent.slug}
          className="flex min-h-[56px] flex-1 items-center justify-center bg-[#25D366] font-semibold text-[#053b1a] no-underline">WhatsApp</TrackedLink>}
        <a href="#enquire" className="flex min-h-[56px] flex-[1.5] items-center justify-center bg-[#1c3529] font-semibold text-white no-underline">Express interest</a>
      </div>
    </div>
  )
}

/** Plain towers behind the hero, until there is a picture from the builder: a drawing nobody could take for the project. */
function Skyline() {
  const towers = [[0, 90, 70], [80, 60, 110], [150, 80, 60], [240, 56, 140], [306, 56, 120], [380, 100, 50], [490, 64, 150], [564, 64, 130], [640, 90, 70], [740, 56, 110], [806, 74, 80], [890, 110, 45]]
  return (
    <svg aria-hidden="true" viewBox="0 0 1000 160" preserveAspectRatio="xMidYMax slice" className="absolute inset-x-0 bottom-0 h-36 w-full sm:h-48">
      {towers.map(([x, w, h], i) => <rect key={x} x={x} y={160 - h} width={w} height={h} fill={i % 2 ? '#2f5443' : '#274838'} />)}
    </svg>
  )
}

/** Other registered projects, each with its MahaRERA number (a page of several registrations says the first and how many
 *  more). Nothing when there is none to show. */
function ProjectCards({ id, title, logo, name, items, siteUrl, more }: {
  id: string; title: string; logo?: BuilderLogo | null; name?: string; items: RegisterListItem[]; siteUrl: string; more: { href: string; label: string }
}) {
  if (!items.length) return null
  return (
    <section aria-labelledby={id + '-title'} className="mx-auto max-w-6xl px-4 pb-14">
      <div className="flex flex-wrap items-center gap-3">
        {logo && name && <BuilderLogoMark logo={logo} name={name} size="sm" />}
        <h2 id={id + '-title'} className="text-xl font-bold">{title}</h2>
      </div>
      <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((card) => {   // a list row already says the whole project (backend card_counts)
          const due = cardPossession(card)
          return (
            <li key={card.slug} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
              <a href={siteUrl + projectPath(card)} className="font-bold text-[#1c3529] underline underline-offset-2">
                {readableName(card.marketed_name || card.name)}
              </a>
              {card.place_name && <p className="text-sm text-slate-600">{card.place_name}</p>}
              <p className="mt-2 text-sm">
                {[due && `Possession filed: ${due}`, card.units_total ? `${card.units_total.toLocaleString('en-IN')} homes` : '']
                  .filter(Boolean).join(' · ')}
              </p>
              <p className="mt-1 break-all font-mono text-xs text-slate-500">
                MahaRERA {card.regno}{card.registrations && card.registrations > 1 ? ` + ${card.registrations - 1} more` : ''}
              </p>
            </li>
          )
        })}
      </ul>
      <a href={more.href} className="mt-3 inline-block font-semibold text-[#1c3529] underline">{more.label}</a>
    </section>
  )
}

/** The registration's lines, from the same helpers the project pages use (a project in several registrations says the whole). */
export function registrationFacts(p: RegisterProject | null): [string, string][] {
  const waiting = 'Shown once registered'
  if (!p) return [['Registration number', waiting], ['Possession date filed', waiting], ['Homes', waiting], ['Builder on record', waiting]]
  const when = possessionOf(p)
  const homes = homesOf(p)
  const filed = when.date ? longDay(when.date) : when.from && when.to ? `${longDay(when.from)} to ${longDay(when.to)}` : ''
  const rows: [string, string][] = [['Registration number', p.regno]]
  if (filed) rows.push(['Possession date filed', filed])
  if (homes.total) rows.push(['Homes', homes.total.toLocaleString('en-IN') + (homes.across ? ` (${homes.across})` : '')])
  if (p.promoter) rows.push(['Builder on record', p.promoter])
  return rows
}
