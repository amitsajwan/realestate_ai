import React from 'react'

/**
 * The labelled bar at the foot of a closed fold: "See the full record", then "Hide" once it is open. A small grey arrow at the far
 * right was the only sign that a fold held anything, and the owner read the folds as headings with nothing under them (2026-12-27).
 *
 * It goes last inside a <summary>, so the whole card stays one tap target. Both words are in the server's HTML and the fold's own
 * state picks one, so it needs no script; the state is read from this summary's own <details>, never from a fold around it.
 */
export default function FoldBar({ action, className = '-mx-4 -mb-3 mt-3 px-4 sm:-mx-5 sm:px-5' }: { action: string; className?: string }) {
  return (
    <span className={`flex min-h-[44px] items-center border-t border-slate-200 text-base font-semibold text-blue-700 ${className}`} data-testid="fold-bar">
      <span className="[details[open]>summary_&]:hidden">{action} <span aria-hidden>⌄</span></span>
      <span className="hidden [details[open]>summary_&]:inline">Hide <span aria-hidden>⌃</span></span>
    </span>
  )
}

/** A small fold for the long explanation under a table: one blue line that names what it holds, its text always in the HTML. */
export function LinkFold({ title, testId, children }: { title: string; testId?: string; children: React.ReactNode }) {
  return (
    <details className="mt-2" data-testid={testId}>
      <summary className="flex min-h-[44px] cursor-pointer list-none items-center gap-1 font-semibold text-blue-700 [&::-webkit-details-marker]:hidden">
        {title} <span aria-hidden className="[details[open]>summary_&]:rotate-180">⌄</span>
      </summary>
      <div className="space-y-2 pb-2">{children}</div>
    </details>
  )
}
