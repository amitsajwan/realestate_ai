'use client'
import React, { useEffect, useRef, useState } from 'react'
import { inputCls } from '@/components/app/ui'

export interface PickOption { key: string; name: string; count?: number }
export interface PickGroup { name?: string; count?: number; options: PickOption[] }

/** What is ticked, in words: a whole group by its name, so three zones do not read as thirty areas. */
export function pickedNames(groups: PickGroup[], value: string[]): string[] {
  const on = new Set(value)
  return groups.flatMap((g) => (g.name && g.options.every((o) => on.has(o.key)) ? [g.name] : g.options.filter((o) => on.has(o.key)).map((o) => o.name)))
}

/** A list to tick several from. A group with a name ("East Pune") has its own box that ticks or unticks all of it. Nothing
 *  ticked means all, and `all` says so on the button. */
export function MultiPick({ label, all, groups, value, onChange }: {
  label: string; all: string; groups: PickGroup[]; value: string[]; onChange: (v: string[]) => void
}) {
  const [open, setOpen] = useState(false)
  // a region opens with its arrow to show its areas; closed at first so the regions read as one short list
  const [shut, setShut] = useState<Record<string, boolean>>({})
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (e: MouseEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', outside)
    document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('mousedown', outside); document.removeEventListener('keydown', esc) }
  }, [open])

  const on = new Set(value)
  const set = (keys: string[], tick: boolean) =>
    onChange(tick ? [...new Set([...value, ...keys])] : value.filter((k) => !keys.includes(k)))
  const said = pickedNames(groups, value)
  const text = !said.length ? all : said.length > 2 ? `${said.length} picked` : said.join(', ')

  const row = (name: string, count: number | undefined, checked: boolean, some: boolean, pick: (t: boolean) => void, cls: string, arrow?: React.ReactNode) => (
    <div key={name} className="flex items-center">
    {arrow}
    <label className={`flex min-h-[40px] flex-1 cursor-pointer items-center gap-2 px-3 text-sm hover:bg-gray-100 ${cls}`}>
      <input type="checkbox" checked={checked} ref={(el) => { if (el) el.indeterminate = some && !checked }}
        onChange={(e) => pick(e.target.checked)} className="h-4 w-4 flex-none" />
      <span className="flex-1">{name}</span>
      {count !== undefined && <span className="tabular-nums text-gray-500">{count}</span>}
    </label>
    </div>
  )

  return (
    <div ref={box} className="relative text-xs font-semibold text-gray-600">
      <span aria-hidden>{label}</span>
      <button type="button" aria-label={label} aria-expanded={open} onClick={() => setOpen(!open)}
        className={`${inputCls} mt-1 flex !min-h-[44px] items-center justify-between gap-2 text-left !text-sm`}>
        <span className="truncate">{text}</span><span aria-hidden>▾</span>
      </button>
      {open && (
        <div role="group" aria-label={`${label} choices`}
          className="absolute left-0 z-30 mt-1 max-h-[55vh] w-max min-w-full max-w-[86vw] overflow-auto rounded-xl border border-gray-300 bg-white py-1 font-normal text-gray-900 shadow-lg">
          {row(all, undefined, value.length === 0, false, () => onChange([]), 'font-semibold')}
          {groups.map((g, i) => {
            const keys = g.options.map((o) => o.key)
            return (
              <div key={g.name ?? i} className="border-t border-gray-100">
                {g.name && row(g.name, g.count, keys.every((k) => on.has(k)), keys.some((k) => on.has(k)), (t) => set(keys, t), '!pl-1 font-semibold',
                  <button type="button" aria-expanded={!(shut[g.name] ?? true)} aria-label={`${(shut[g.name] ?? true) ? 'Open' : 'Close'} ${g.name}`}
                    onClick={() => setShut((x) => ({ ...x, [g.name!]: !(x[g.name!] ?? true) }))} className="min-h-[40px] w-8 flex-none text-gray-600">
                    {(shut[g.name] ?? true) ? '▸' : '▾'}
                  </button>)}
                {(!g.name || !(shut[g.name] ?? true)) && g.options.map((o) => row(o.name, o.count, on.has(o.key), false, (t) => set([o.key], t), g.name ? 'pl-12' : ''))}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
