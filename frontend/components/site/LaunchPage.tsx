import React from 'react'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import EnquiryForm, { type EnquiryChoice } from '@/components/site/EnquiryForm'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { Credit, Picture, distinctPhotos, sourceOf } from '@/components/site/ProfilePictures'
import TrackedLink from '@/components/site/TrackedLink'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { pageWhatsApp } from '@/lib/site/links'
import type { CommuteBlock, SchoolsBlock } from '@/lib/site/research'
import { formatPrice, readableName } from '@/lib/site/format'
import { projectPath } from '@/lib/site/paths'
import { cardPossession, homesOf, longDay, possessionOf, type RegisterListItem, type RegisterProject, type BuilderLogo } from '@/lib/site/register'
import LaunchCost from '@/components/site/LaunchCost'
import ThenNowSlider from '@/components/site/ThenNowSlider'
import type { FromAboveFrame } from '@/lib/site/fromAbove'
import { briefFor, type Launch, type LaunchHome } from '@/lib/site/launch'
import areaFrames from '@/public/areas/upper-kharadi.json'
import type { LaunchLists } from '@/lib/site/launchLists'

/** The enquiry form's colours on this page. */
const LAUNCH_VARS = { ...AVASETU_SITE_VARS, '--site-primary': '#0f4a3c' } as React.CSSProperties
const NAV = [['#homes', 'Homes and cost'], ['#planned', 'What is planned'], ['#gallery', 'Gallery'], ['#location', 'Location'], ['#area', 'The area'], ['#questions', 'Questions']]
const minutes = ([low, high]: [number, number]) => (low === high ? `${low}` : `${low} to ${high}`) + ' min'
const frame = (p: (typeof areaFrames.pictures)[number]) => ({ year: p.year, src: p.src, width: p.width, height: p.height }) as FromAboveFrame

/** The registered project's published prices in the shape the page draws, or its sizes without prices. */
export function registeredHomes(p: RegisterProject | null): LaunchHome[] {
  if (p?.prices?.rows.length) return p.prices.rows.map((r) => ({ label: r.bhk, sqft: r.sqft ?? null, from_inr: r.from_inr, all_in: r.all_in ?? null }))
  return (p?.home_sizes ?? []).map((h) => ({ label: h.bhk, sqft: h.low, from_inr: null, all_in: null }))
}

/** A launch domain's one page. It is meant to beat the sellers' pages buyers find for the same project (owner, 2026-12-30) on what
 *  those leave out: the cost with taxes, measured drive times, the area as it really looks, and what is not known yet. What it
 *  says of the project comes from the registration, or from the brief once the builder confirmed it (`briefFor`). The first line
 *  and the footer say whose page it is: on a domain with the builder's name in it, it would otherwise pass as the builder's own. */
export default function LaunchPage({ launch, project, lists, whatsappDigits, whatsappUrl, callUrl, siteUrl, schools, commute }: {
  launch: Launch; project: RegisterProject | null; lists: LaunchLists; siteUrl: string
  /** the number offered after an enquiry */
  whatsappDigits: string | null
  /** the WhatsApp chat and the call line of the project pages (lib/site/links.ts); a button without one is not drawn */
  whatsappUrl?: string | null; callUrl?: string | null
  schools?: SchoolsBlock | null; commute?: CommuteBlock | null
}) {
  const name = project ? project.marketed_name || project.name : launch.name
  const brief = briefFor(launch, !!project)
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
  // the top of the page takes the builder's own picture of this project; without one, a real photograph of Kharadi that says so,
  // never another project's render (the sellers' pages show Godrej Ivara's as this one's)
  const hero = photos.find((p) => ['builder', 'manual', 'brochure'].includes(sourceOf(p)))
  const own = registeredHomes(project)
  const homes = own.length ? own : brief?.homes ?? []
  const priced = homes.filter((h) => h.from_inr)
  const from = priced.length ? Math.min(...priced.map((h) => h.from_inr!)) : null
  const facts = project ? registrationFacts(project) : brief!.facts
  const nearSchools = schools?.schools.slice(0, 5) ?? []
  const roads = commute?.rows ?? []
  const longest = Math.max(...roads.map((r) => r.am[1]), 1)
  const has: Record<string, boolean> = { '#homes': homes.length > 0, '#planned': !!brief, '#gallery': photos.length > 0,
    '#location': nearSchools.length > 0 || roads.length > 0 }
  const lime = 'inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#d9f07a] px-6 font-bold text-[#0b2f26] no-underline'
  const line = 'inline-flex min-h-[48px] items-center justify-center rounded-full border border-white/70 px-6 font-semibold text-white no-underline'
  const wrap = 'mx-auto max-w-6xl scroll-mt-16 px-4 py-14 sm:py-20'
  const title = 'max-w-2xl text-3xl font-bold leading-tight tracking-tight text-[#0b2f26] sm:text-4xl'
  const toConfirm = brief && !brief.confirmed && (
    <p className="mt-4 text-sm text-slate-600">
      To confirm with Godrej before this is published. Read {longDay(brief.sources[0].read)} on{' '}
      {brief.sources.map((s, i) => <React.Fragment key={s.url}>{i > 0 && ' and '}<a href={s.url} rel="noopener noreferrer nofollow" className="underline">{s.name}</a></React.Fragment>)}. {brief.note}
    </p>
  )
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings and buttons
    <div data-surface="v2" className="bg-white pb-20 text-slate-900 lg:pb-0" style={LAUNCH_VARS}>
      <TrackingBeacon agentSlug={agent.slug} />
      {!project && (
        <p role="status" className="bg-[#d9f07a] px-4 py-2 text-center text-sm font-semibold text-[#0b2f26]">
          Preview, not published. This page goes live only after MahaRERA registers the project.
        </p>
      )}
      <p className="bg-[#eef4ef] px-4 py-2 text-center text-sm text-slate-700">
        {agent.name}, MahaRERA-registered agent {agent.reraNo}, with Avasetu. This is not Godrej Properties&apos; website.
      </p>
      <div className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4">
          <span className="hidden flex-none text-lg font-bold text-[#0b2f26] lg:block">{name}</span>
          <nav aria-label="On this page" className="min-w-0 flex-1">
            <ul className="flex list-none gap-6 overflow-x-auto p-0">
              {NAV.filter(([href]) => has[href] !== false).map(([href, label]) => (
                <li key={href} className="flex-none">
                  <a href={href} className="inline-flex min-h-[52px] items-center text-sm font-medium text-slate-800 no-underline">{label}</a>
                </li>
              ))}
            </ul>
          </nav>
          {callUrl && <TrackedLink href={callUrl} event="call_click" agentSlug={agent.slug} className="hidden font-semibold text-[#0f4a3c] no-underline lg:inline">Call</TrackedLink>}
          {whatsapp && <TrackedLink href={whatsapp} target="_blank" rel="noopener noreferrer" event="whatsapp_click" agentSlug={agent.slug}
            className="hidden min-h-[40px] items-center rounded-full bg-[#25D366] px-5 font-semibold text-[#053b1a] no-underline lg:inline-flex">WhatsApp</TrackedLink>}
        </div>
      </div>

      <header className="relative bg-[#0b2f26] text-white">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={hero?.url ?? '/area/kharadi-skyline.jpg'} alt={hero ? `${name}, the builder's picture` : 'Offices and towers in Kharadi, seen across the river'}
          fetchPriority="high" className="absolute inset-0 h-full w-full object-cover" />
        <div aria-hidden="true" className="absolute inset-0 bg-[#0b2f26]/70 lg:bg-transparent lg:bg-gradient-to-r lg:from-[#0b2f26]/95 lg:via-[#0b2f26]/75 lg:to-[#0b2f26]/20" />
        <div className="relative mx-auto grid max-w-6xl gap-10 px-4 py-12 lg:grid-cols-[1fr_25rem] lg:items-center lg:py-16">
          <div>
            <p className="font-semibold text-[#d9f07a]">New launch in Upper Kharadi, Pune</p>
            <h1 className="mt-3 text-5xl font-bold leading-none tracking-tight text-white sm:text-7xl">{name}</h1>
            {from && (
              <p className="mt-5 text-2xl font-semibold">
                {[...new Set(priced.map((h) => h.label))].join(' and ')} from {formatPrice(from)}
              </p>
            )}
            <p className="mt-3 max-w-lg text-lg text-white/90">
              See the full cost with taxes, the real drive to work, and what is still not known, before you talk to anyone.
            </p>
            <div className="mt-7 flex flex-wrap gap-3">
              <a href="#enquire" className={lime}>Express interest</a>
              <a href="#visit" className={line}>Book a site visit</a>
            </div>
            <p className="mt-7 text-sm text-white/90">
              MahaRERA registration: <span className="font-semibold text-white">{project ? project.regno : 'awaited'}</span>
            </p>
            <p className="mt-1 text-sm text-white/90">
              {hero ? <>Picture: the builder&apos;s. Its credit is in the <a href="#gallery" className="text-white underline">gallery</a>.</>
                : <>Photo: Kharadi today, not the project. <a href="https://commons.wikimedia.org/wiki/File:Kharadi_Skyline.jpg" className="text-white underline">Akshit 77</a>, CC BY-SA 4.0.</>}
            </p>
          </div>
          <div className="text-slate-900">
            <EnquiryForm agentSlug={agent.slug} agentName={agent.name} agentPhone={whatsappDigits} topic={topic}
              waMessage={`Hi, I am interested in ${name}.`} choices={choices} />
          </div>
        </div>
      </header>

      <section aria-label="Key facts" className="border-b border-slate-200">
        <dl className="mx-auto grid max-w-6xl grid-cols-2 gap-x-6 px-4 py-4 lg:grid-cols-4">
          {facts.map(([label, value]) => (
            <div key={label} className="py-4">
              <dt className="text-sm text-slate-600">{label}</dt>
              <dd className="m-0 mt-1 break-words text-xl font-bold text-[#0b2f26]">{value}</dd>
            </div>
          ))}
        </dl>
        {project?.maharera_url && (
          <p className="mx-auto max-w-6xl px-4 pb-5 text-sm">
            <a href={project.maharera_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#0f4a3c] underline">
              Open the MahaRERA record<span className="sr-only"> (opens in a new tab)</span>
            </a>
          </p>
        )}
      </section>

      {homes.length > 0 && (
        <section id="homes" aria-labelledby="homes-title" className={wrap}>
          <h2 id="homes-title" className={title}>Homes, and what you would pay in all</h2>
          <ul className="mt-8 grid list-none gap-4 p-0 md:grid-cols-3">
            {homes.map((h) => (
              <li key={h.label + h.sqft} className="flex flex-col rounded-2xl bg-[#eef4ef] p-6">
                <p className="text-2xl font-bold text-[#0b2f26]">{h.label}</p>
                {h.sqft && <p className="mt-1 text-slate-700">{h.sqft.toLocaleString('en-IN')} sq ft</p>}
                {h.from_inr && <p className="mt-5 text-3xl font-bold tracking-tight">{formatPrice(h.from_inr)}</p>}
                {h.from_inr && h.sqft && <p className="mt-1 text-sm text-slate-600">₹{Math.round(h.from_inr / h.sqft).toLocaleString('en-IN')} a sq ft</p>}
                <a href="#price-sheet" className="mt-5 inline-flex min-h-[44px] items-center justify-center rounded-full border border-[#0f4a3c] px-5 font-semibold text-[#0f4a3c] no-underline">
                  Get the price sheet and plan
                </a>
              </li>
            ))}
          </ul>
          <LaunchCost homes={homes} />
          {!own.length && toConfirm}
        </section>
      )}

      {brief && (
        <div className="bg-[#0b2f26] text-white">
          <section id="planned" aria-labelledby="planned-title" className={wrap}>
            <h2 id="planned-title" className="max-w-2xl text-3xl font-bold leading-tight tracking-tight text-white sm:text-4xl">What is planned</h2>
            <ul className="mt-8 grid list-none gap-x-10 p-0 sm:grid-cols-2">
              {brief.features.map((f) => (
                <li key={f.name} className="border-t border-white/25 py-6">
                  <p className="text-2xl font-bold text-[#d9f07a]">{f.name}</p>
                  <p className="mt-1 text-white/90">{f.text}</p>
                </li>
              ))}
            </ul>
            {!brief.confirmed && <p className="mt-2 text-sm text-white/80">From sellers&apos; sites. To confirm with Godrej before this is published.</p>}
          </section>
        </div>
      )}

      {photos.length > 0 && (
        <section id="gallery" aria-labelledby="gallery-title" className={wrap}>
          <h2 id="gallery-title" className={title}>Gallery</h2>
          <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {photos.map((p) => <Picture key={p.url} pic={p} fallback={`${name} project picture`} />)}
          </div>
          <Credit pics={photos} name={name} />
        </section>
      )}

      {has['#location'] && (
        <section id="location" aria-labelledby="location-title" className={wrap}>
          <h2 id="location-title" className={title}>The drive at 9 on a weekday morning</h2>
          <div className="mt-8 grid gap-12 lg:grid-cols-[3fr_2fr]">
            {commute && roads.length > 0 && (
              <div>
                <ul className="list-none space-y-5 p-0">
                  {roads.map((r) => (
                    <li key={r.hub}>
                      <div className="flex flex-wrap justify-between gap-x-4">
                        <span className="font-semibold">{r.hub}</span><span className="text-slate-700">{minutes(r.am)}, {r.km} km</span>
                      </div>
                      {/* the solid part is the quick drive, the pale part how much longer traffic can make it */}
                      <div aria-hidden="true" className="relative mt-2 h-2 rounded-full bg-slate-100">
                        <div className="absolute inset-y-0 left-0 rounded-full bg-[#a9cdb9]" style={{ width: `${(r.am[1] / longest) * 100}%` }} />
                        <div className="absolute inset-y-0 left-0 rounded-full bg-[#0f4a3c]" style={{ width: `${(r.am[0] / longest) * 100}%` }} />
                      </div>
                    </li>
                  ))}
                </ul>
                <p className="mt-5 text-sm text-slate-600">
                  From the middle of Upper Kharadi, not from the project&apos;s gate. {commute.sources.map((s) => s.name).join(', ')}, read {longDay(commute.updated)}.
                </p>
              </div>
            )}
            {schools && nearSchools.length > 0 && (
              <div>
                <h3 className="text-xl font-bold">Schools nearby</h3>
                <ul className="mt-3 list-none divide-y divide-slate-200 p-0">
                  {nearSchools.map((s) => (
                    <li key={s.name} className="flex justify-between gap-4 py-3">
                      <span>{s.name}</span><span className="whitespace-nowrap text-slate-700">{s.km} km</span>
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-sm text-slate-600">
                  Straight-line distances from the middle of Upper Kharadi. {schools.sources.map((s) => s.name).join(', ')}.
                </p>
              </div>
            )}
          </div>
        </section>
      )}

      <div className="bg-[#eef4ef]">
        <section id="area" aria-labelledby="area-title" className={wrap + ' grid gap-10 lg:grid-cols-2 lg:items-center'}>
          <div>
            <h2 id="area-title" className={title}>Upper Kharadi from space, 2017 and 2026</h2>
            <p className="mt-4 max-w-lg text-lg text-slate-700">
              Drag the slider to see how much has been built here in nine years, and how much open land is left around it.
            </p>
            {launch.land && <p className="mt-4 max-w-lg text-slate-700">{launch.land}</p>}
            <p className="mt-4 text-sm text-slate-600">{areaFrames.pictures.map((p) => p.credit).join('. ')}.</p>
          </div>
          <ThenNowSlider then={frame(areaFrames.pictures[0])} now={frame(areaFrames.pictures[areaFrames.pictures.length - 1])} name="Upper Kharadi" />
        </section>
      </div>

      <section id="questions" aria-labelledby="questions-title" className={wrap}>
        <h2 id="questions-title" className={title}>Questions buyers ask</h2>
        <div className="mt-6 max-w-3xl divide-y divide-slate-200 border-y border-slate-200">
          {questions(launch, project).map(([q, a]) => (
            <details key={q}>
              <summary className="min-h-[56px] cursor-pointer py-4 text-lg font-semibold">{q}</summary>
              <p className="pb-5 text-slate-700">{a}</p>
            </details>
          ))}
        </div>
      </section>

      <ProjectCards id="builder" title={`${launch.builderName} projects in Pune`} logo={lists.logo} name={launch.builderName} items={lists.builder} siteUrl={siteUrl}
        more={{ href: `${siteUrl}/builders/${launch.builder}`, label: `All ${launch.builderName} projects on Avasetu` }} />
      <ProjectCards id="nearby" title="Compare: also being built in Upper Kharadi" items={lists.nearby} siteUrl={siteUrl}
        more={{ href: `${siteUrl}/pune/${launch.areaKey.replace(/_/g, '-')}`, label: 'All registered projects in Upper Kharadi' }} />

      <footer className="bg-[#0b2f26] py-10 text-sm text-white/90">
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
          className="flex min-h-[56px] flex-1 items-center justify-center font-semibold text-[#0f4a3c] no-underline">Call</TrackedLink>}
        {whatsapp && <TrackedLink href={whatsapp} target="_blank" rel="noopener noreferrer" event="whatsapp_click" agentSlug={agent.slug}
          className="flex min-h-[56px] flex-1 items-center justify-center bg-[#25D366] font-semibold text-[#053b1a] no-underline">WhatsApp</TrackedLink>}
        <a href="#enquire" className="flex min-h-[56px] flex-[1.5] items-center justify-center bg-[#0f4a3c] font-semibold text-white no-underline">Express interest</a>
      </div>
    </div>
  )
}

/** Answered from the registration when there is one; before that, an answer says it is not known. */
function questions(launch: Launch, project: RegisterProject | null): [string, string][] {
  const filed = registrationFacts(project).find(([label]) => label === 'Possession date filed')?.[1]
  return [
    ['Is it registered with MahaRERA?', project
      ? `Yes. Its number is ${project.regno}. Open the record on MahaRERA's site and check it yourself before you pay anything.`
      : 'Not yet. Until it is, nobody may advertise it, book a home in it or take money for it.'],
    ['When will I get the keys?', project && filed
      ? `The builder has filed ${filed} with MahaRERA. Hold your agreement to the same date.`
      : 'Not known yet. The builder states the date when it registers the project.'],
    ['How much do I pay to book?', 'By law a builder can take at most 10% of the price before you both sign and register the agreement for sale. Pay into the project\u2019s own account and take a receipt.'],
    ['Who will contact me?', `${launch.agent.name}, a real estate agent registered with MahaRERA (${launch.agent.reraNo}). This page is run with Avasetu and is not Godrej Properties\u2019 own.`],
  ]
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
              <a href={siteUrl + projectPath(card)} className="font-bold text-[#0f4a3c] underline underline-offset-2">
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
      <a href={more.href} className="mt-3 inline-block font-semibold text-[#0f4a3c] underline">{more.label}</a>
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
