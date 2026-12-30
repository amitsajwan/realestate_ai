import React, { Fragment } from 'react'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import LaunchDrive, { hasDrive } from '@/components/site/LaunchDrive'
import LaunchSite from '@/components/site/LaunchSite'
import TrackingBeacon from '@/components/site/TrackingBeacon'
import { HOUSE_AGENT_SLUG } from '@/lib/brand'
import { readableName } from '@/lib/site/format'
import { cardPossession, longDay, type BuilderLogo, type RegisterListItem } from '@/lib/site/register'
import type { CommuteBlock, SchoolsBlock } from '@/lib/site/research'
import type { Launch } from '@/lib/site/launch'

/**
 * What is known of a launch MahaRERA has not registered, in the launch page's design (owner, 2026-12-30: "we just need to say
 * what we know"; docs/plan/launch-pages.md). RERA bars advertising such a project or collecting interest in it, so this page
 * asks for nothing: no form, chat, call or WhatsApp button, directions to the sales office or price, and it links to no page
 * that takes an enquiry, the sellers' included. What sellers say of the project is given as theirs, never as fact.
 */
export default function LaunchInfoPage({ launch, projects, logo, schools, commute }: {
  launch: Launch; projects: RegisterListItem[]; logo?: BuilderLogo | null; schools: SchoolsBlock | null; commute: CommuteBlock | null
}) {
  const { brief, name } = launch
  const nav = [['#homes', 'Homes'], ['#planned', 'What is planned'], ['#site', 'Map and satellite'],
    ...(hasDrive(schools, commute) ? [['#location', 'Drive times']] : []), ['#questions', 'Questions']]
  const wrap = 'mx-auto max-w-6xl scroll-mt-16 px-4 py-14 sm:py-20'
  const title = 'max-w-2xl text-3xl font-bold leading-tight tracking-tight text-[#0b2f26] sm:text-4xl'
  const sellers = `${brief.sources.map((s) => s.name).join(' and ')}, read ${longDay(brief.sources[0].read)}`
  const searched = longDay(launch.info.checked)
  return (
    // data-surface="v2": as the other public pages, so the old phone styles do not repaint headings
    <div data-surface="v2" className="min-h-screen bg-white text-slate-900">
      <TrackingBeacon agentSlug={HOUSE_AGENT_SLUG} />
      <p className="bg-[#eef4ef] px-4 py-2 text-center text-sm text-slate-700">
        An information page by Avasetu. This is not Godrej Properties&apos; website.
      </p>
      <div className="sticky top-0 z-20 border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4">
          <span className="hidden flex-none text-lg font-bold text-[#0b2f26] lg:block">{name}</span>
          <nav aria-label="On this page" className="min-w-0 flex-1">
            <ul className="flex list-none gap-6 overflow-x-auto p-0">
              {nav.map(([href, label]) => (
                <li key={href} className="flex-none">
                  <a href={href} className="inline-flex min-h-[52px] items-center text-sm font-medium text-slate-800 no-underline">{label}</a>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </div>

      <header className="relative bg-[#0b2f26] text-white">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src="/area/kharadi-skyline.jpg" alt="Offices and towers in Kharadi, seen across the river" fetchPriority="high" className="absolute inset-0 h-full w-full object-cover" />
        <div aria-hidden="true" className="absolute inset-0 bg-[#0b2f26]/70 lg:bg-transparent lg:bg-gradient-to-r lg:from-[#0b2f26]/95 lg:via-[#0b2f26]/75 lg:to-[#0b2f26]/20" />
        <div className="relative mx-auto max-w-6xl px-4 py-16 lg:py-24">
          <p className="font-semibold text-[#d9f07a]">Upper Kharadi, Pune</p>
          <h1 className="mt-3 text-5xl font-bold leading-none tracking-tight text-white sm:text-7xl">{name}</h1>
          <p className="mt-5 max-w-lg text-lg text-white/90">
            What is known so far: the homes sellers describe, the ground from above, and the real drive to work.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <a href="#homes" className="inline-flex min-h-[48px] items-center justify-center rounded-full bg-[#d9f07a] px-6 font-bold text-[#0b2f26] no-underline">See the homes</a>
            <a href="#site" className="inline-flex min-h-[48px] items-center justify-center rounded-full border border-white/70 px-6 font-semibold text-white no-underline">Map and satellite</a>
          </div>
          <p className="mt-7 text-sm text-white/90">
            Not yet registered on MahaRERA (searched {searched}). We take no enquiries or bookings for it.
          </p>
          <p className="mt-1 text-sm text-white/90">
            Photo: Kharadi today, not the project. <a href="https://commons.wikimedia.org/wiki/File:Kharadi_Skyline.jpg" className="text-white underline">Akshit 77</a>, CC BY-SA 4.0.
          </p>
        </div>
      </header>

      <section aria-label="Key facts" className="border-b border-slate-200">
        <dl className="mx-auto grid max-w-6xl grid-cols-2 gap-x-6 px-4 pt-4 lg:grid-cols-4">
          {brief.facts.map(([label, value]) => (
            <div key={label} className="py-4">
              <dt className="text-sm text-slate-600">{label}</dt>
              <dd className="m-0 mt-1 break-words text-xl font-bold text-[#0b2f26]">{value}</dd>
            </div>
          ))}
        </dl>
        <p className="mx-auto max-w-6xl px-4 pb-5 text-sm text-slate-600">As sellers describe it ({sellers}). Not confirmed by Godrej.</p>
      </section>

      <section id="homes" aria-labelledby="homes-title" className={wrap}>
        <h2 id="homes-title" className={title}>The homes sellers describe</h2>
        <ul className="mt-8 grid list-none gap-4 p-0 md:grid-cols-3">
          {brief.homes.map((h) => (
            <li key={h.label + h.sqft} className="rounded-2xl bg-[#eef4ef] p-6">
              <p className="text-2xl font-bold text-[#0b2f26]">{h.label}</p>
              {h.sqft && <p className="mt-1 text-lg text-slate-700">{h.sqft.toLocaleString('en-IN')} sq ft</p>}
            </li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-slate-600">Sizes read on {brief.sources[0].name}. They can change before registration.</p>
      </section>

      <div className="bg-[#0b2f26] text-white">
        <section id="planned" aria-labelledby="planned-title" className={wrap}>
          <h2 id="planned-title" className="max-w-2xl text-3xl font-bold leading-tight tracking-tight text-white sm:text-4xl">What sellers say is planned</h2>
          <ul className="mt-8 grid list-none gap-x-10 p-0 sm:grid-cols-2">
            {brief.features.map((f) => (
              <li key={f.name} className="border-t border-white/25 py-6">
                <p className="text-2xl font-bold text-[#d9f07a]">{f.name}</p>
                <p className="mt-1 text-white/90">{f.text}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section id="site" aria-labelledby="site-title" className={wrap}>
        <h2 id="site-title" className={title}>See the place for yourself</h2>
        <p className="mt-4 max-w-3xl text-slate-700">{launch.land}</p>
        <p className="mt-2 text-sm text-slate-600">
          Sources:{' '}
          {launch.landSources.map((s, i) => (
            <Fragment key={s.url}>{i > 0 && '; '}<a href={s.url} rel="noopener noreferrer" className="underline">{s.name}</a></Fragment>
          ))}
        </p>
        <LaunchSite site={launch.site} name={name} directions={false} />
      </section>

      <LaunchDrive schools={schools} commute={commute} />

      <section id="questions" aria-labelledby="questions-title" className={wrap}>
        <h2 id="questions-title" className={title}>Questions buyers ask</h2>
        <div className="mt-6 max-w-3xl divide-y divide-slate-200 border-y border-slate-200">
          {questions(launch, searched).map(([q, a]) => (
            <details key={q}>
              <summary className="min-h-[56px] cursor-pointer py-4 text-lg font-semibold">{q}</summary>
              <p className="pb-5 text-slate-700">{a}</p>
            </details>
          ))}
        </div>
      </section>

      {projects.length > 0 && (
        <section aria-labelledby="registered-title" className="mx-auto max-w-6xl px-4 pb-14">
          <div className="flex flex-wrap items-center gap-3">
            {logo && <BuilderLogoMark logo={logo} name={launch.builderName} size="sm" />}
            <h2 id="registered-title" className="text-xl font-bold">{launch.builderName} projects already registered nearby</h2>
          </div>
          <ul className="mt-3 grid list-none gap-3 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((row) => (
              <li key={row.slug} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                <p className="font-bold text-[#0b2f26]">{readableName(row.marketed_name || row.name)}</p>
                <p className="text-sm text-slate-600">
                  {[row.place_name, cardPossession(row) && `possession filed ${cardPossession(row)}`].filter(Boolean).join(' · ')}
                </p>
                <p className="mt-1 break-all font-mono text-xs text-slate-500">
                  MahaRERA {row.regno}{row.registrations && row.registrations > 1 ? ` + ${row.registrations - 1} more` : ''}
                </p>
              </li>
            ))}
          </ul>
        </section>
      )}

      <footer className="bg-[#0b2f26] py-10 text-sm text-white/90">
        <div className="mx-auto max-w-6xl space-y-2 px-4">
          <p>Run by Avasetu. Not the website of Godrej Properties. Project and company names belong to their owners.</p>
          <p>
            Check any project at{' '}
            <a href="https://maharera.maharashtra.gov.in" className="text-white underline">maharera.maharashtra.gov.in</a>.
          </p>
          <p><a href="/privacy" className="text-white underline">Privacy</a></p>
        </div>
      </footer>
    </div>
  )
}

function questions(launch: Launch, searched: string): [string, string][] {
  return [
    [`Is ${launch.name} registered with MahaRERA?`, `We found no registration when we searched on ${searched}. Until there is one, nobody may advertise it, book a home in it or take money for it.`],
    [`Is ${launch.name} the same as Godrej Ivara?`, 'No. Godrej Ivara is a separate, registered project (PR1260002502426) about 1.4 km away. Some property sites mix the two up.'],
    ['When will the homes be ready?', 'Not known yet. The builder states the date when it registers the project.'],
  ]
}
