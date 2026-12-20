import React from 'react'
import { researchPath } from '@/lib/site/research'
import type { PlaceResearch, ProjectResearch } from '@/lib/site/research'
import { measuredFrom } from '@/lib/site/researchPages'
import { AirNearby, BeingBuilt, ChangesList, RentTable, SchoolsList, WorkNearby } from './ResearchBlocks'

/** "Around <project>" after Location on a project page (docs/plan/pune-intelligence.md C): what is changing nearby, being built,
 *  schools, asked rent, in that order (the road distances moved into Location, where the page says each place once, 2026-12-20;
 *  "Work nearby" stays only for a project with no road distances to show), each only when the backend measured it. Distances and drive
 *  times are from the project's own Google pin when it has one, else from the place's centre, and the block says which. A block
 *  links its place's page of the same kind only when that page is worth indexing (`pages`). */
export default function AroundProject({ research, name, placeName, pages = null }: {
  research: ProjectResearch | null | undefined; name: string; placeName: string; pages?: PlaceResearch['pages'] | null
}) {
  if (!research) return null
  const b = research.blocks ?? {}
  const changes = research.changes ?? []
  const roads = !!b.commute?.rows?.length   // shown in Location (RegisterProjectPage), so not twice
  const any = !!(changes.length || b.being_built?.projects || b.schools?.schools?.length || b.rent?.rows?.length || (!roads && b.jobs?.hubs?.length) || b.air?.pm25)
  if (!any) return null
  const from = measuredFrom(research.pinned, placeName)
  const more = (kind: 'schools' | 'rent', label: string) => (pages?.[kind] ? { href: researchPath(research.place, kind), label } : null)
  return (
    <section aria-labelledby="around-title" data-testid="around">
      <h2 id="around-title" className="text-xl font-semibold text-slate-900">Around {name}</h2>
      <p className="mt-1 text-sm text-slate-600">Measured {from}, each with its source and date.</p>
      <div className="mt-4 space-y-8">
        <ChangesList changes={changes} />
        <BeingBuilt b={b.being_built} />
        <SchoolsList b={b.schools} from={from} more={more('schools', `All schools in ${placeName}`)} />
        <RentTable b={b.rent} more={more('rent', `Rent in ${placeName}`)} />
        {!roads && <WorkNearby b={b.jobs} />}
        <AirNearby b={b.air} />
      </div>
    </section>
  )
}
