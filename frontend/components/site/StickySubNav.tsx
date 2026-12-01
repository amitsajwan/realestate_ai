'use client'

import React, { useEffect, useState } from 'react'

type Item = { id: string; label: string }

/** Project section links stay in reach and track the section currently on screen. */
export default function StickySubNav({ items }: { items: Item[] }) {
  const [active, setActive] = useState(items[0]?.id ?? '')

  useEffect(() => {
    const targets = items.map(({ id }) => document.getElementById(id)).filter((x): x is HTMLElement => !!x)
    if (!targets.length || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver((entries) => {
      const visible = entries.filter((entry) => entry.isIntersecting)
        .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
      if (visible[0]) setActive(visible[0].target.id)
    }, { rootMargin: '-20% 0px -68% 0px', threshold: 0 })
    targets.forEach((target) => observer.observe(target))
    return () => observer.disconnect()
  }, [items])

  if (!items.length) return null
  return (
    <nav aria-label="Project sections" className="sticky top-14 z-20 -mx-4 border-y border-slate-200 bg-white/95 px-4 shadow-sm backdrop-blur sm:top-16 sm:mx-0 sm:rounded-xl sm:border-x">
      <ul className="flex list-none gap-1 overflow-x-auto p-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {items.map(({ id, label }) => (
          <li key={id} className="shrink-0">
            <a href={`#${id}`} aria-current={active === id ? 'location' : undefined}
              onClick={() => setActive(id)}
              className={`inline-flex min-h-12 items-center border-b-2 px-3 text-sm font-semibold no-underline transition-colors ${active === id ? 'border-[#f0b440] text-[#0f2340]' : 'border-transparent text-slate-600 hover:text-[#0f2340]'}`}>
              {label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  )
}
