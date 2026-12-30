import React from 'react'
import { longDay } from '@/lib/site/register'
import type { CommuteBlock, SchoolsBlock } from '@/lib/site/research'

const minutes = ([low, high]: [number, number]) => (low === high ? `${low}` : `${low} to ${high}`) + ' min'

export const hasDrive = (schools?: SchoolsBlock | null, commute?: CommuteBlock | null): boolean => !!(schools?.schools.length || commute?.rows.length)

/** The measured drives and the schools of a launch's area, on its launch page and its information page. */
export default function LaunchDrive({ schools, commute }: { schools: SchoolsBlock | null; commute: CommuteBlock | null }) {
  if (!hasDrive(schools, commute)) return null
  const nearSchools = schools?.schools.slice(0, 5) ?? []
  const roads = commute?.rows ?? []
  const longest = Math.max(...roads.map((r) => r.am[1]), 1)
  return (
    <section id="location" aria-labelledby="location-title" className="mx-auto max-w-6xl scroll-mt-16 px-4 py-14 sm:py-20">
      <h2 id="location-title" className="max-w-2xl text-3xl font-bold leading-tight tracking-tight text-[#0b2f26] sm:text-4xl">The drive at 9 on a weekday morning</h2>
      <div className="mt-8 grid gap-12 lg:grid-cols-[3fr_2fr]">
        {commute && roads.length > 0 && (
          <div>
            <ul className="list-none space-y-5 p-0">
              {roads.map((r) => (
                <li key={r.hub}>
                  <div className="flex flex-wrap justify-between gap-x-4">
                    <span className="font-semibold">{r.hub}</span><span className="text-slate-700">{minutes(r.am)}, {r.km} km</span>
                  </div>
                  {/* the solid part is the quick drive, the pale part how much longer traffic can make it */}
                  <div aria-hidden="true" className="relative mt-2 h-2 rounded-full bg-slate-100">
                    <div className="absolute inset-y-0 left-0 rounded-full bg-[#a9cdb9]" style={{ width: `${(r.am[1] / longest) * 100}%` }} />
                    <div className="absolute inset-y-0 left-0 rounded-full bg-[#0f4a3c]" style={{ width: `${(r.am[0] / longest) * 100}%` }} />
                  </div>
                </li>
              ))}
            </ul>
            <p className="mt-5 text-sm text-slate-600">
              From the middle of Upper Kharadi, not from the project&apos;s gate. {commute.sources.map((s) => s.name).join(', ')}, read {longDay(commute.updated)}.
            </p>
          </div>
        )}
        {schools && nearSchools.length > 0 && (
          <div>
            <h3 className="text-xl font-bold">Schools nearby</h3>
            <ul className="mt-3 list-none divide-y divide-slate-200 p-0">
              {nearSchools.map((s) => (
                <li key={s.name} className="flex justify-between gap-4 py-3">
                  <span>{s.name}</span><span className="whitespace-nowrap text-slate-700">{s.km} km</span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-sm text-slate-600">
              Straight-line distances from the middle of Upper Kharadi. {schools.sources.map((s) => s.name).join(', ')}.
            </p>
          </div>
        )}
      </div>
    </section>
  )
}
