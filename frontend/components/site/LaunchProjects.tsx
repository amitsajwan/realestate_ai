import React from 'react'
import BuilderLogoMark from '@/components/site/BuilderLogoMark'
import { readableName } from '@/lib/site/format'
import { projectPath } from '@/lib/site/paths'
import { cardPossession, type BuilderLogo, type RegisterListItem } from '@/lib/site/register'

/** Other registered projects on a launch's pages, linked to their pages on the main site, each with its MahaRERA number (a page of several registrations says the first and how many
 *  more). Nothing when there is none to show. */
export default function LaunchProjects({ id, title, logo, name, items, siteUrl, more }: {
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
