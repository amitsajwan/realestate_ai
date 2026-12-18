import React from 'react'
import Link from 'next/link'
import { formatNewsDate, NEWS_TEXT, newsPath, storyKind, type NewsItem } from '@/lib/news/data'
import { POLICY_LINKS, REPORTING_LINE } from '@/lib/news/policies'
import type { StoryProject } from '@/lib/news/projects'
import { policyDisclaimer } from '@/lib/news/disclaimer'
import BuyerLine from './BuyerLine'
import InterestStrip from './InterestStrip'
import { TEAM } from '@/lib/brand'
import { ourAreasOnly, type AreaHref } from '@/lib/news/placeLinks'
import { projectPath } from '@/lib/site/paths'

const CHANNEL = { facebook: 'Facebook', instagram: 'Instagram' } as const

/** The detail view of one news item: headline, our summary, the full story in sections when there is one and its 'Worth checking' line, our labelled view, what to check, the source (as a named link, never a bare URL),
 *  the projects it names (each linked to its page), the standing disclaimer and the interest strip. */
export default function NewsArticle({ item, projects = [], areaHref = ourAreasOnly }: { item: NewsItem; projects?: StoryProject[]; areaHref?: AreaHref }) {
  const date = formatNewsDate(item.as_of)
  const digest = item.kind === 'digest'
  // a researched article has paragraphs after its standfirst and may be written from several reports
  const article = item.body.length > 0
  const sources = item.sources.length > 0 ? item.sources : [{ name: item.source_name, url: item.source_url, is_redirect: false }]
  // otherwise the full story (sections) replaces the short 'our view' and 'what to check' boxes, which it covers
  const full = !article && item.article.length > 0
  // what the story is (2026-11-28): our summary of a report, that report with our own check (analysis), or our own records (data)
  const kind = storyKind(item)
  const data = kind === 'data'
  const records = item.records ?? []
  return (
    <article data-testid="news-article" className="mx-auto max-w-3xl px-4 py-8 sm:py-12">
      <p className="text-sm"><Link href="/news" className="text-[#0f2340] underline underline-offset-2">{NEWS_TEXT.all}</Link></p>
      <p className="mt-4 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
        <span className="rounded-full bg-[#f0b440] px-2.5 py-1 font-bold uppercase tracking-wide text-[#0f2340]">News &middot; {item.pillar_label}</span>
        {item.areas.map((a) => {
          const href = areaHref(a.slug)
          const cls = 'font-semibold uppercase tracking-wide text-slate-700'
          return href ? <Link key={a.slug} href={href} className={`${cls} underline-offset-2 hover:underline`}>{a.name}</Link> : <span key={a.slug} className={cls}>{a.name}</span>
        })}
      </p>
      <h1 className="mt-3 text-3xl font-extrabold leading-tight tracking-tight text-[#0f2340] sm:text-4xl">{item.headline}</h1>
      <p className="mt-3 text-sm text-slate-700">
        By the {TEAM}{date && <> &middot; {NEWS_TEXT.asOf} <time dateTime={item.as_of ?? undefined}>{date}</time></>}
      </p>
      {!digest && (
        <p className="mt-1 text-sm font-medium text-slate-600" data-testid="summary-badge">
          {data ? NEWS_TEXT.dataBadge
            : kind === 'analysis' ? NEWS_TEXT.analysisBadge(article ? '' : item.source_name)
            : article ? NEWS_TEXT.articleBadge(sources.length) : <>{NEWS_TEXT.badge}{item.source_name && <> by {item.source_name}</>}</>}
        </p>
      )}

      {item.image_wide_url ? (
        // the 16:9 card drawn for the site; the square social card stands in for stories drawn before it existed
        // eslint-disable-next-line @next/next/no-img-element
        <img src={item.image_wide_url} alt={item.headline} width={1200} height={675} decoding="async" className="mt-6 aspect-video w-full rounded-2xl border border-slate-200 object-cover" />
      ) : item.image_url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={item.image_url} alt={item.headline} width={720} height={720} decoding="async" className="mt-6 aspect-square w-full rounded-2xl border border-slate-200 object-cover" />
      )}

      {digest ? (
        <section className="mt-8" aria-labelledby="digest-h">
          <h2 id="digest-h" className="text-xl font-bold text-[#0f2340]">{NEWS_TEXT.digestHeading}</h2>
          <ul className="mt-3 list-none space-y-3 p-0">
            {item.items.map((i) => (
              <li key={i.id} className="rounded-xl border border-slate-200 bg-white p-4">
                {i.linked
                  ? <Link href={newsPath(i.id)} className="font-bold text-[#0f2340] underline-offset-2 hover:underline">{i.headline}</Link>
                  : <p className="font-bold text-[#0f2340]">{i.headline}</p>}
                {i.source_name && <p className="mt-1 text-xs text-slate-600">Source: {i.source_name}</p>}
              </li>
            ))}
          </ul>
          {item.tip && (
            <div className="mt-6 rounded-xl border-l-4 border-[#f0b440] bg-[#fbf6ea] p-4">
              <p className="text-sm font-bold uppercase tracking-wide text-[#0f2340]">{NEWS_TEXT.tipHeading}</p>
              <p className="mt-1 text-slate-800">{item.tip}</p>
            </div>
          )}
        </section>
      ) : (
        <>
          <p className="mt-8 text-lg font-medium leading-relaxed text-slate-900" data-testid="news-summary">{item.summary}</p>
          {article && (
            <div className="mt-4 space-y-4 text-base leading-relaxed text-slate-800" data-testid="news-body">
              {item.body.map((p, i) => <p key={i}>{p}</p>)}
            </div>
          )}
          <p className="mt-3 text-xs text-slate-600">{data ? NEWS_TEXT.dataNote : article ? NEWS_TEXT.articleNote : NEWS_TEXT.summaryNote}</p>

          {item.table && (
            <figure className="mt-6 overflow-x-auto" data-testid="news-table">
              <table className="w-full border-collapse text-left text-sm">
                {item.table.caption && <caption className="mb-2 text-left font-semibold text-slate-900">{item.table.caption}</caption>}
                <thead>
                  <tr>{item.table.columns.map((c, i) => <th key={`${c}-${i}`} scope="col" className="border-b-2 border-slate-300 px-2 py-2 font-semibold text-slate-900">{c}</th>)}</tr>
                </thead>
                <tbody>
                  {item.table.rows.map((r, i) => (
                    <tr key={i} className="border-b border-slate-200">
                      {r.map((v, j) => (j === 0
                        ? <th key={j} scope="row" className="px-2 py-2 font-medium text-slate-900">{v}</th>
                        : <td key={j} className="px-2 py-2 tabular-nums text-slate-800">{v}</td>))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </figure>
          )}

          {kind === 'analysis' && item.our_check && (
            <section className="mt-6 rounded-xl border-2 border-[#0f2340] p-4" data-testid="avasetu-checked" aria-labelledby="checked-h">
              <h2 id="checked-h" className="text-sm font-bold uppercase tracking-wide text-[#0f2340]">{NEWS_TEXT.checkedHeading}</h2>
              {item.our_check.projects.length > 0 && (
                <ul className="mt-2 list-disc space-y-1 pl-5 text-slate-800">
                  {item.our_check.projects.map((p) => (
                    <li key={p.name}>
                      {p.slug ? <Link href={projectPath(p)} className="font-semibold text-[#0f2340] underline underline-offset-2">{p.name}</Link> : <b>{p.name}</b>}
                      {NEWS_TEXT.checkedProject(p.distance_km, p.homes, p.possession) && <>: {NEWS_TEXT.checkedProject(p.distance_km, p.homes, p.possession)}</>}
                    </li>
                  ))}
                </ul>
              )}
              {[item.our_check.drive_time, item.our_check.maharera, ...item.our_check.lines].filter(Boolean).map((l, i) => (
                <p key={i} className="mt-2 text-slate-800">{l}</p>
              ))}
              <p className="mt-2 text-xs text-slate-600">{NEWS_TEXT.checkedNote}</p>
            </section>
          )}

          {full && item.article.map((s, i) => (
            <section key={i} className="mt-8" aria-labelledby={`art-h-${i}`} data-testid="news-section">
              <h2 id={`art-h-${i}`} className="text-xl font-bold text-[#0f2340]">{s.heading}</h2>
              {s.paragraphs.map((p, j) => <p key={j} className="mt-3 text-[17px] leading-relaxed text-slate-800">{p}</p>)}
            </section>
          ))}
          <BuyerLine line={item.buyer_line} />

          {item.background && (
            <section className="mt-6 rounded-xl border border-slate-200 p-4" data-testid="news-background" aria-labelledby="bg-h">
              <h2 id="bg-h" className="text-sm font-bold uppercase tracking-wide text-slate-700">{NEWS_TEXT.backgroundHeading}</h2>
              <p className="mt-1 text-slate-800">{item.background}</p>
              <p className="mt-1 text-xs text-slate-600">{NEWS_TEXT.backgroundNote}</p>
            </section>
          )}

          {!full && item.our_view && (
            <section className="mt-6 rounded-xl bg-slate-50 p-4" data-testid="news-our-view" aria-labelledby="view-h">
              <h2 id="view-h" className="text-sm font-bold uppercase tracking-wide text-slate-700">{NEWS_TEXT.ourView}</h2>
              <p className="mt-1 text-slate-800">{item.our_view}</p>
              <p className="mt-1 text-xs text-slate-600">{NEWS_TEXT.ourViewNote}</p>
            </section>
          )}

          {!full && item.what_to_check && (
            <section className="mt-6 rounded-xl border-l-4 border-[#f0b440] bg-[#fbf6ea] p-4" data-testid="what-to-check" aria-labelledby="check-h">
              <h2 id="check-h" className="text-sm font-bold uppercase tracking-wide text-[#0f2340]">{NEWS_TEXT.weCheck}</h2>
              <p className="mt-1 text-slate-900">{item.what_to_check}</p>
            </section>
          )}

          {!data && <section className="mt-6 border-t border-slate-200 pt-5" aria-labelledby="source-h">
            <h2 id="source-h" className="text-lg font-semibold text-slate-900">{NEWS_TEXT.sourcesHeading(sources.length)}</h2>
            {date && <p className="mt-1 text-sm text-slate-700">{NEWS_TEXT.asOf} {date}</p>}
            <ul className="mt-1 list-none p-0" data-testid="news-sources">
              {sources.map((s, i) => (
                <li key={`${s.name}-${i}`} className="text-sm text-slate-700">
                  {s.url ? (
                    <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" data-testid={i === 0 ? 'read-original' : undefined}
                      className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">
                      {NEWS_TEXT.readOriginal(s.name)}<span className="sr-only"> (opens in a new tab)</span>
                    </a>
                  ) : <span className="inline-flex min-h-[44px] items-center">{s.name || 'The source'}</span>}
                </li>
              ))}
            </ul>
          </section>}

          {records.length > 0 && (
            <section className="mt-6 border-t border-slate-200 pt-5" aria-labelledby="records-h" data-testid="news-records">
              <h2 id="records-h" className="text-lg font-semibold text-slate-900">{data ? NEWS_TEXT.recordsHeading : NEWS_TEXT.officialHeading}</h2>
              {data && date && <p className="mt-1 text-sm text-slate-700">{NEWS_TEXT.asOf} {date}</p>}
              <ul className="mt-1 list-none p-0">
                {records.map((r, i) => (
                  <li key={`${r.name}-${i}`} className="text-sm text-slate-700">
                    {r.url ? (
                      <a href={r.url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">
                        {r.name}<span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    ) : <span className="inline-flex min-h-[44px] items-center">{r.name}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {item.permalinks.length > 0 && (
        <p className="mt-4 flex flex-wrap gap-3 text-sm">
          {item.permalinks.map((l) => (
            <a key={l.channel} href={l.url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center text-slate-700 underline underline-offset-4">
              Also on {CHANNEL[l.channel]}<span className="sr-only"> (opens in a new tab)</span>
            </a>
          ))}
        </p>
      )}

      {projects.length > 0 && (
        <section className="mt-6" aria-labelledby="projects-h" data-testid="news-projects">
          <h2 id="projects-h" className="text-lg font-semibold text-slate-900">{NEWS_TEXT.projectsHeading(projects.length)}</h2>
          <ul className="mt-2 list-none space-y-2 p-0">
            {projects.map((p) => (
              <li key={p.slug}>
                <Link href={projectPath(p)} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">{p.name}</Link>
                {p.line && <p className="text-sm text-slate-600">{p.line}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {item.areas.some((a) => areaHref(a.slug)) && (
        <nav aria-label="Areas in this story" data-testid="news-areas" className="mt-6 flex flex-wrap gap-x-5 text-sm">
          {item.areas.filter((a) => areaHref(a.slug)).map((a) => (
            <Link key={a.slug} href={areaHref(a.slug) as string} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">
              {NEWS_TEXT.moreAbout(a.name)}
            </Link>
          ))}
        </nav>
      )}

      {item.corrections && item.corrections.length > 0 && (
        <section className="mt-8 border-t border-slate-200 pt-5" aria-labelledby="corrections-h" data-testid="news-corrections">
          <h2 id="corrections-h" className="text-lg font-semibold text-slate-900">{NEWS_TEXT.correctionsHeading}</h2>
          <ul className="mt-2 list-none space-y-2 p-0">
            {item.corrections.map((c, i) => (
              <li key={i} className="text-sm text-slate-800">
                <b>{NEWS_TEXT.corrected(formatNewsDate(c.date) || c.date)}</b>{c.text}
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* how we report, said on every story: what this one is, and the policies it follows (owner 2026-11-28) */}
      <aside className="mt-8 rounded-xl border border-slate-200 p-4" aria-labelledby="reporting-h" data-testid="about-our-reporting">
        <h2 id="reporting-h" className="text-sm font-bold uppercase tracking-wide text-slate-700">{NEWS_TEXT.reportingHeading}</h2>
        <p className="mt-1 text-sm text-slate-800">{REPORTING_LINE[kind ?? 'digest']} Written and checked by the {TEAM}.</p>
        <ul className="mt-2 flex list-none flex-wrap gap-x-5 p-0 text-sm">
          {POLICY_LINKS.map((l) => (
            <li key={l.href}><Link href={l.href} className="inline-flex min-h-[44px] items-center font-semibold text-[#0f2340] underline underline-offset-4">{l.label}</Link></li>
          ))}
        </ul>
      </aside>

      <p data-testid="news-disclaimer" className="mt-8 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">{item.disclaimer || policyDisclaimer}</p>
      <InterestStrip areas={item.areas} areaHref={areaHref} />
    </article>
  )
}
