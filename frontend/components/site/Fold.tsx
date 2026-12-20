import React from 'react'

/**
 * A fold on the project page (docs/plan/phone-project-page.md step 2): a native <details> whose closed state shows the heading and
 * one line a buyer can read without opening it, and whose full content is in the server-rendered HTML either way, so Google and AI
 * readers, which run no script, still read every fact. Never a Disclosure or Accordion library: those drop the closed content from
 * the HTML. Nothing here needs the browser, so it adds no JavaScript.
 *
 * `summary` is a string made from the same register helpers the page uses (lib/site/register), never a separate count. The page's
 * section ids sit on a wrapper around the fold, not on it, so the section bar still finds them.
 */
export default function Fold({ title, summary, level = 2, headingId, testId, className = '', children }: {
  title: string
  summary?: React.ReactNode
  level?: 2 | 3
  headingId?: string
  testId?: string
  className?: string
  children: React.ReactNode
}) {
  const Heading = level === 2 ? 'h2' : 'h3'
  return (
    <details className={`group rounded-2xl border border-slate-200 bg-white ${className}`} data-testid={testId}>
      <summary className="flex min-h-[56px] cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 sm:px-5 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0">
          <Heading id={headingId} className={`${level === 2 ? 'text-xl' : 'text-lg'} font-semibold text-slate-900`}>{title}</Heading>
          {summary ? <span className="mt-0.5 block text-sm text-slate-600" data-testid="fold-summary">{summary}</span> : null}
        </span>
        <span aria-hidden className="shrink-0 text-xl leading-none text-slate-500 transition-transform group-open:rotate-180">⌄</span>
      </summary>
      <div className="border-t border-slate-200 px-4 py-4 sm:px-5">{children}</div>
    </details>
  )
}
