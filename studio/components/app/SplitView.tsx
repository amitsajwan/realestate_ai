import React from 'react'

/**
 * A list and the open item (2026-12-05, Studio on desktop). A phone shows one at a time: the list, or the item. A computer shows
 * both, the list in a column on the left that scrolls on its own and the item beside it, so the list stays in sight.
 */
export function SplitView({ list, open, empty, children, slim = false }: { list: React.ReactNode; open: boolean; empty: string; children: React.ReactNode
  /** A narrower list: a lead beside it needs the width for its chat and its details side by side (from 1280 px). */
  slim?: boolean }) {
  return (
    <div className={`lg:grid lg:items-start ${slim ? 'lg:grid-cols-[300px_minmax(0,1fr)] lg:gap-4 2xl:grid-cols-[360px_minmax(0,1fr)] 2xl:gap-6' : 'lg:grid-cols-[minmax(340px,420px)_minmax(0,1fr)] lg:gap-6'}`}>
      <div className={`${open ? 'hidden lg:block' : ''} lg:sticky lg:top-0 lg:max-h-[calc(100vh-2rem)] lg:overflow-y-auto lg:pb-6 lg:pr-1`}>{list}</div>
      <div className={open ? 'min-w-0' : 'hidden min-w-0 lg:block'}>
        {open ? children : <p className="mt-16 rounded-2xl border border-dashed border-gray-300 p-8 text-center text-gray-500">{empty}</p>}
      </div>
    </div>
  )
}
