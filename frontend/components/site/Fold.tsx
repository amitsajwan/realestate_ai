import React from 'react'
import FoldBar from './FoldBar'

/**
 * A fold on the project page (docs/plan/phone-project-page.md step 2): a native <details> whose closed state shows the heading and
 * one line a buyer can read without opening it, and whose full content is in the server-rendered HTML either way, so Google and AI
 * readers, which run no script, still read every fact. Never a Disclosure or Accordion library: those drop the closed content from
 * the HTML. Nothing here needs the browser, so it adds no JavaScript.
 *
 * `action` names what opens ("See the schools"): the blue bar says it, since the heading alone did not look like something to open.
 * `summary` is a string made from the same register helpers the page uses (lib/site/register), never a separate count. The page's
 * section ids sit on a wrapper around the fold, not on it, so the section bar still finds them.
 */
export default function Fold({ title, action, summary, level = 2, headingId, testId, className = '', children }: {
  title: string
  action: string
  summary?: React.ReactNode
  /** 0: no heading of its own, for a list that never had one */
  level?: 0 | 2 | 3
  headingId?: string
  testId?: string
  className?: string
  children: React.ReactNode
}) {
  const Heading = level === 0 ? 'span' : level === 2 ? 'h2' : 'h3'
  return (
    <details className={`overflow-hidden rounded-2xl border border-slate-200 bg-white ${className}`} data-testid={testId}>
      <summary className="block cursor-pointer list-none px-4 py-3 active:bg-slate-50 sm:px-5 [&::-webkit-details-marker]:hidden">
        <span className="block min-w-0">
          <Heading id={headingId} className={`block ${level === 2 ? 'text-xl' : 'text-lg'} font-semibold text-slate-900`}>{title}</Heading>
          {summary ? <span className="mt-0.5 block text-sm text-slate-600" data-testid="fold-summary">{summary}</span> : null}
        </span>
        <FoldBar action={action} />
      </summary>
      <div className="border-t border-slate-200 px-4 py-4 sm:px-5">{children}</div>
    </details>
  )
}
