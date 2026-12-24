import React from 'react'

/** One of a few ways to look at the same numbers. */
export function PillSwitch<T extends string>({ label, options, value, onChange }: { label: string; options: Array<{ key: T; label: string }>; value: T; onChange: (v: T) => void }) {
  return (
    <div role="group" aria-label={label} className="gap-1.5 overflow-x-auto [display:flex]">
      {options.map((o) => (
        <button key={o.key} type="button" aria-pressed={value === o.key} onClick={() => onChange(o.key)}
          className={`min-h-[40px] whitespace-nowrap rounded-full border px-3.5 text-sm font-semibold ${value === o.key ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`}>{o.label}</button>
      ))}
    </div>
  )
}
