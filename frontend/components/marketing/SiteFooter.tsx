import React from 'react'
import Link from 'next/link'
import type { MarketingConfig } from '@/lib/marketing/config'
import { FOOTER, NAV } from '@/lib/marketing/strings'
import ContactBlock from './ContactBlock'
import TeamBlock from './TeamBlock'
import { siteLinks, type SiteLink } from './siteLinks'
import { POLICY_LINKS } from '@/lib/news/policies'

const link = 'flex min-h-[44px] items-center text-slate-800 underline decoration-slate-300 underline-offset-4 hover:decoration-slate-800'

/** A footer column. Its title is plain text, not a heading: five footer H2s on every project page stood beside "Price" and "Floor
 *  plans" as if they were as important (2026-12-05). */
function Column({ title, links }: { title: string; links: SiteLink[] }) {
  return (
    <div>
      <p className="text-sm font-semibold uppercase tracking-wide text-slate-600">{title}</p>
      <ul className="mt-1 list-none p-0">
        {links.map((l) => (
          <li key={l.href}>
            {l.external ? (
              <a href={l.href} target="_blank" rel="noopener noreferrer" className={link}>{l.label}<span className="sr-only"> (opens in a new tab)</span></a>
            ) : l.otherApp ? (
              <a href={l.href} className={link}>{l.label}</a>
            ) : (
              <Link href={l.href} className={link}>{l.label}</Link>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Cream footer: name and tagline, the contact block and the team behind the site (lib/site/team), then Explore / For agents / Our reporting / Legal link columns. */
export default function SiteFooter({ cfg, infoOnly = false }: { cfg: MarketingConfig; infoOnly?: boolean }) {
  const s = siteLinks()
  return (
    // the extra bottom padding on phones keeps the last line clear of the round chat button in the corner
    <footer data-print="hide" className="border-t border-[#ead9ae] bg-[#fbf6ea] px-4 pb-24 pt-10 text-sm sm:pb-10">
      <div className="mx-auto grid max-w-5xl gap-8 md:grid-cols-[1.3fr_2fr]">
        <div>
          <p className="text-base font-bold text-slate-900">{cfg.businessName}</p>
          <p className="mt-1 text-slate-700">{FOOTER.tagline}</p>
          {/* not on a page that must ask for nothing: it invites asking about "any home on this website" (MarketingShell infoOnly) */}
          {!infoOnly && <div className="mt-5"><ContactBlock tone="light" /></div>}
          <TeamBlock />
        </div>
        <nav aria-label={NAV.footerLabel} className="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3">
          <Column title="Explore" links={s.footerExplore} />
          <Column title="For agents" links={s.footerAgents} />
          {/* the newsroom's masthead and policies, on every page (lib/news/policies, 2026-11-28) */}
          <Column title="Our reporting" links={POLICY_LINKS} />
          <Column title="Legal" links={NAV.legal} />
        </nav>
      </div>
      <p className="mx-auto mt-8 max-w-5xl text-slate-600">&copy; {new Date().getFullYear()} {cfg.businessName}</p>
    </footer>
  )
}
